#!/usr/bin/env python3
"""Carga en Atené (el ambiente que diga config/.env: con ATENE_USAR_PROD=1 es PRODUCCIÓN, datos reales)
una venta de flete propio de la tienda web / manual / ML a acordar, con la dirección deducida de
direccion_entrega. NO la pasa a Proceso de envío ni toca stock ni ML: queda en Ventas activas con el
botón de etiqueta de Atené.
Sin prefijo preautorizado a propósito (escribe en Atené y en atene_envios).
Uso: venv/bin/python scripts/cargar_atene_venta.py <venta_id> [--crear] [campo=valor ...]
     sin --crear: muestra ambiente, destino y payload (no crea nada).
     campo=valor: corrige la dirección deducida (street, number, floor, city, province, zip, phone, detail).
"""
import json
import os
import sys

os.environ['CANNON_SIN_SCHEDULER'] = '1'
sys.path.insert(0, '/home/cannon/app')
import app as APP  # noqa: E402
import atene_api as A  # noqa: E402
import atene_flex as F  # noqa: E402

vid = int(sys.argv[1])
crear = '--crear' in sys.argv
extra = dict(a.split('=', 1) for a in sys.argv[2:] if '=' in a)
print(f"Atené: {F.ambiente().upper()} {A.base_url()} | depósito {A.warehouse_id()}")
with APP.app.app_context():
    v = APP.query_one("SELECT * FROM ventas WHERE id=%s", (vid,))
    if not v:
        sys.exit('venta inexistente')
    print(f"Venta {v['numero_venta']} | {v['estado_entrega']} | {v['metodo_envio']} | {v['nombre_cliente']}")
    destino = A.parsear_direccion(v['direccion_entrega'], v['provincia_cliente'], v['zona_envio'])
    destino['phone'] = v['telefono_cliente'] or ''
    destino.update(extra)
    print('destino:', json.dumps(destino, ensure_ascii=False))
    r = F.cargar_venta_propia(vid, destino, origen='script', usuario='claude', simular=not crear)
    if r.get('payload'):
        print(json.dumps(r['payload'], ensure_ascii=False, indent=1))
    print('→', {k: v for k, v in r.items() if k != 'payload'})
    if crear and r.get('order_id'):
        o = A.ver_orden(r['order_id']).json().get('data') or {}
        print(f"orden {o.get('id')} | {o.get('delivery_service')} | {(o.get('status') or {}).get('status_name')} | "
              f"bultos {o.get('total_pieces')} | ${o.get('total_price')} | {o.get('delivery_date_text_tag')}")
