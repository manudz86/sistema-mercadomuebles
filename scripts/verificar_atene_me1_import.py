#!/usr/bin/env python3
"""SOLO LECTURA: órdenes que Atené importó de Mercado Libre (ME1, en producción llegan como prime) vs
nuestros datos. Por cada una: ID de envío (sale_number) → orden de ML → nuestra venta, y compara
destinatario, dirección, CP y productos/bultos (los de Atené vs los que le mandaríamos nosotros).
Ambiente: el de config/.env (ATENE_USAR_PROD=1 → producción).
Uso: venv/bin/python scripts/verificar_atene_me1_import.py [dias=7]
"""
import os
import sys
import time

import requests

os.environ['CANNON_SIN_SCHEDULER'] = '1'
sys.path.insert(0, '/home/cannon/app')
import app as APP  # noqa: E402
import atene_api as A  # noqa: E402

dias = int(sys.argv[1]) if len(sys.argv) > 1 else 7
desde = time.strftime('%Y-%m-%d', time.localtime(time.time() - dias * 86400))
print(f'Atené {A.base_url()} | importadas de ML desde {desde}\n')
ords, page = [], 1
while page <= 20:
    r = A.req('GET', '/clients/v1/orders', params={'created_at_greater_than': desde, 'per_page': 100, 'page': page})
    r.raise_for_status()
    j = r.json()
    ords += [o for o in j.get('data') or [] if o.get('source_platform') == 'mercado_libre']
    if (j.get('meta') or {}).get('is_last_page') or not j.get('data'):
        break
    page += 1
if not ords:
    sys.exit('Ninguna orden importada de Mercado Libre todavía.')

with APP.app.app_context():
    H = {'Authorization': f'Bearer {APP.cargar_ml_token()}'}
    for o in ords:
        d = A.ver_orden(o['id']).json().get('data') or {}
        b = d.get('buyer') or {}
        print(f"== Atené {d.get('id')} | {d.get('delivery_service')} | envío {d.get('sale_number')} | "
              f"{(d.get('status') or {}).get('status_name')} | bultos {d.get('total_pieces')} | "
              f"real {d.get('real_weight')} kg | ${d.get('total_price')}")
        print(f"   Atené destino: {b.get('name')} | {b.get('street')} {b.get('number')} piso {b.get('floor')} "
              f"dto {b.get('department')} | {b.get('locality') or b.get('city')}, {b.get('province')} CP {b.get('zip')} "
              f"| tel {b.get('phone')}")
        for p in d.get('products') or []:
            print(f"   Atené prod: {p.get('quantity')}× {p.get('name')} | {p.get('weight')} kg | "
                  f"{p.get('height')}x{p.get('width')}x{p.get('length')} m")
        sh = requests.get(f"https://api.mercadolibre.com/shipments/{d.get('sale_number')}", headers=H, timeout=20)
        oid = (sh.json() or {}).get('order_id') if sh.status_code == 200 else None
        v = APP.query_one("SELECT id, numero_venta, metodo_envio, estado_entrega, nombre_cliente, direccion_entrega, "
                          "telefono_cliente FROM ventas WHERE numero_venta=%s", (f'ML-{oid}',)) if oid else None
        if not v:
            print(f"   ⚠️ no encuentro nuestra venta (ML shipment {sh.status_code}, orden {oid})\n")
            continue
        print(f"   Nuestra venta {v['id']} {v['numero_venta']} | {v['metodo_envio']} | {v['estado_entrega']} | "
              f"{v['nombre_cliente']} | {v['direccion_entrega']} | tel {v['telefono_cliente']}")
        if v['metodo_envio'] != 'Flete Propio':
            print(f"   ⚠️ en nuestro sistema es {v['metodo_envio']}: NO debería operarse con Atené")
        try:
            nb = A.bultos_de_venta(v['id'])
            print(f"   Nuestros bultos: {sum(p['quantity'] for p in nb)} | "
                  f"{sum(p['weight'] * p['quantity'] for p in nb):.1f} kg | "
                  + ', '.join(f"{p['quantity']}× {p['name']}" for p in nb))
        except Exception as e:
            print(f'   (bultos: {e})')
        print()
