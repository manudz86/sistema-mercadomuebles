#!/usr/bin/env python3
"""Prueba la carga de ventas de flete propio (tienda web / manuales) en Atené (servicio prime).
Por defecto SIMULA: separa la dirección, arma bultos y payload, sin crear nada.
Uso:
  venv/bin/python scripts/probar_atene_propia.py --parseo [N]          # cómo separa las últimas N direcciones
  venv/bin/python scripts/probar_atene_propia.py <venta_id> [...]      # simula esas ventas
  venv/bin/python scripts/probar_atene_propia.py <venta_id> --crear    # la carga de verdad (solo staging)
Con --crear NO pasa la venta a Proceso de envío ni toca stock: solo crea la orden en Atené
(y la fila en atene_envios, ambiente staging).
"""
import json
import os
import sys

os.environ['CANNON_SIN_SCHEDULER'] = '1'
sys.path.insert(0, '/home/cannon/app')
import app as APP  # noqa: E402
import atene_api as A  # noqa: E402
import atene_flex as F  # noqa: E402

if not A.es_staging():
    sys.exit('ATENE_BASE_URL no es staging: este script es solo para pruebas')
a = sys.argv[1:]
if '--parseo' in a:
    n = int(a[a.index('--parseo') + 1]) if len(a) > a.index('--parseo') + 1 else 30
    for v in APP.query_db("SELECT id, numero_venta, direccion_entrega, provincia_cliente, zona_envio FROM ventas "
                          "WHERE metodo_envio='Flete Propio' AND numero_venta NOT LIKE 'ML-%%' "
                          "ORDER BY id DESC LIMIT %s", (n,)):
        d = A.parsear_direccion(v['direccion_entrega'], v['provincia_cliente'], v['zona_envio'])
        falta = [k for k in A.CAMPOS_OBLIGATORIOS if not d[k]]
        print(f"{v['id']} {v['numero_venta'][:22]:22} | {(v['direccion_entrega'] or '')[:70]}")
        print(f"      → {d['street']} | {d['number']} | {d['floor']} | {d['city']} | {d['province']} | "
              f"{d['zip']}{'   FALTA: ' + ','.join(falta) if falta else ''}")
    sys.exit()

crear = '--crear' in a
for vid in [int(x) for x in a if x.isdigit()]:
    v = APP.query_one("SELECT id, numero_venta, direccion_entrega, provincia_cliente, zona_envio "
                      "FROM ventas WHERE id=%s", (vid,))
    d = A.parsear_direccion(v['direccion_entrega'], v['provincia_cliente'], v['zona_envio'])
    print(f"\n=== {vid} {v['numero_venta']} | {v['direccion_entrega']}")
    print('destino:', d)
    r = F.cargar_venta_propia(vid, d, origen='prueba', usuario='claude', simular=not crear)
    if r.get('payload'):
        print(json.dumps(r['payload'], ensure_ascii=False, indent=1))
    print('→', {k: r[k] for k in ('ok', 'saltada', 'msg', 'order_id')})
