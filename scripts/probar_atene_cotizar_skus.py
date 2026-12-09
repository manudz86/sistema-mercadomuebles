#!/usr/bin/env python3
"""Cotiza en Atene (POST /clients/v1/quotations, no crea órdenes) con los MISMOS bultos que
el cotizador de envíos Zipnova (_armar_bultos_cotizador de app.py).
Uso: venv/bin/python scripts/probar_atene_cotizar_skus.py <CP_destino> <valor_declarado> SKU[:cant] [SKU[:cant] ...]
Ej:  venv/bin/python scripts/probar_atene_cotizar_skus.py 8422 363000 SPR8020
"""
import json
import os
import sys

os.environ['CANNON_SIN_SCHEDULER'] = '1'
sys.path.insert(0, '/home/cannon/app')
import app as APP  # noqa: E402
import atene_api as A  # noqa: E402

if len(sys.argv) < 4:
    sys.exit(__doc__)
cp, valor = sys.argv[1], float(sys.argv[2])
items = []
for a in sys.argv[3:]:
    sku, _, cant = a.partition(':')
    items.append({'sku': sku.upper(), 'cantidad': int(cant or 1)})

with APP.app.app_context():
    bultos = APP._armar_bultos_cotizador(items)
if not bultos:
    sys.exit('Sin bultos (¿SKU inexistente?)')

peso_total = sum(b['weight'] for b in bultos)
productos = []
print(f'Atene {A.base_url()}  →  CP {cp}, valor declarado ${valor:,.0f}')
for b in bultos:
    precio = round(valor * b['weight'] / peso_total, 2)   # valor declarado repartido por peso
    kg = round(b['weight'] / 1000, 3)
    print(f"  {b['description']:<40} {kg:>7} kg  {b['length']}x{b['width']}x{b['height']} cm  ${precio:,.0f}")
    productos.append({'name': b['description'], 'description': b['sku'], 'height': b['height'],
                      'width': b['width'], 'length': b['length'], 'weight': kg, 'price': precio,
                      'quantity': 1, 'parts': 1})

body = {'quotation': {
    'order': {'packing_all_together': False},
    'shipment': {'shipping_method': 'normal', 'is_pre_agreed': False},
    'origin': {'zip': '1407'},
    'destination': {'zip': cp},
    'products': productos,
}}
r = A.req('POST', '/clients/v1/quotations', json=body)
print(f'\nHTTP {r.status_code}')
try:
    d = r.json()
except ValueError:
    sys.exit(r.text[:2000])
for s in (d.get('data') or []):
    res = s.get('result') or {}
    costo = (res.get('costs') or {}).get('total_price')
    dim = res.get('dimensions') or {}
    env = res.get('shipment') or {}
    print(f"\n[{s.get('delivery_service') or s.get('service') or '?'}] success={s.get('success')} "
          f"error={s.get('error')}")
    if costo is not None:
        print(f"  precio total: ${float(costo):,.2f}")
        print(f"  dimensiones: {json.dumps(dim, ensure_ascii=False)}")
        print(f"  envío: {json.dumps(env, ensure_ascii=False)}")
if not d.get('data'):
    print(json.dumps(d, ensure_ascii=False, indent=1)[:3000])
