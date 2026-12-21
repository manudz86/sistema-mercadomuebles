#!/usr/bin/env python3
"""SOLO LECTURA: todas las opciones que devuelve Zipnova (transporte, servicio, precio, días) para un SKU y un CP.
Uso: venv/bin/python scripts/diag_zipnova_opciones.py <SKU> <CP> <ciudad> <provincia> [valor_declarado]
"""
import os
import sys

import requests

os.environ['CANNON_SIN_SCHEDULER'] = '1'
sys.path.insert(0, '/home/cannon/app')
import app as APP  # noqa: E402

sku, cp, ciudad, prov = sys.argv[1].upper(), sys.argv[2], sys.argv[3], sys.argv[4]
decl = float(sys.argv[5]) if len(sys.argv) > 5 else 0
with APP.app.app_context():
    bultos = APP._armar_bultos_cotizador([{'sku': sku, 'cantidad': 1}])
    payload = {'account_id': APP.ZIPNOVA_ACCOUNT_ID_ADM, 'origin_id': APP.ZIPNOVA_ORIGIN_ID_ADM, 'declared_value': decl,
               'destination': {'zipcode': cp, 'city': ciudad, 'state': prov},
               'items': [{k: b[k] for k in ('sku', 'description', 'weight', 'height', 'width', 'length')} for b in bultos]}
    r = requests.post(f'{APP.ZIPNOVA_BASE_URL_ADM}/shipments/quote', json=payload, auth=APP._zipnova_auth_adm(), timeout=40)
    print(r.status_code, f'{len(bultos)} bultos')
    ops = []
    if '--montos' in os.environ.get('ZN_DEBUG', '--montos'):
        for o in (r.json().get('all_results') or [])[:3]:
            print('  amounts:', (o.get('carrier') or {}).get('name'), o.get('amounts'))
    for o in r.json().get('all_results') or r.json().get('results') or []:
        st = o.get('service_type') or {}
        car = o.get('carrier') or {}
        a = o.get('amounts') or {}
        dt = o.get('delivery_time') or {}
        ops.append((float(a.get('price_incl_tax') or a.get('price') or 0), car.get('name') if isinstance(car, dict) else car,
                    st.get('code') if isinstance(st, dict) else st, dt.get('min') if isinstance(dt, dict) else dt,
                    dt.get('max') if isinstance(dt, dict) else ''))
    for p, car, code, dmin, dmax in sorted(ops):
        print(f'  ${p:>10,.0f}  {car:<28} {code:<22} {dmin}-{dmax} días')
