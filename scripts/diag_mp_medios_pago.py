#!/usr/bin/env python3
"""SOLO LECTURA (GET a MP): qué medios de pago permiten las últimas preferences de la tienda y con qué
tipo de pago se cobraron los últimos pagos (¿aparece account_money = dinero en cuenta?).
Uso: venv/bin/python scripts/diag_mp_medios_pago.py [n_preferences=5] [dias=60]
"""
import sys
from collections import Counter

import requests
from dotenv import dotenv_values

env = dotenv_values('/home/cannon/app/config/.env')
H = {'Authorization': f"Bearer {env.get('MP_ACCESS_TOKEN', '')}"}
API = 'https://api.mercadopago.com'
n = int(sys.argv[1]) if len(sys.argv) > 1 else 5
dias = int(sys.argv[2]) if len(sys.argv) > 2 else 60

r = requests.get(f'{API}/checkout/preferences/search', headers=H, params={'limit': n}, timeout=30)
print('preferences/search', r.status_code)
for p in (r.json().get('elements') or [])[:n] if r.ok else []:
    d = requests.get(f"{API}/checkout/preferences/{p['id']}", headers=H, timeout=30).json()
    print(f"  {d.get('date_created', '')[:16]} {d.get('external_reference')} purpose={d.get('purpose')} "
          f"payment_methods={d.get('payment_methods')}")

r = requests.get(f'{API}/v1/payments/search', headers=H, timeout=30,
                 params={'sort': 'date_created', 'criteria': 'desc', 'limit': 100,
                         'range': 'date_created', 'begin_date': f'NOW-{dias}DAYS', 'end_date': 'NOW'})
res = r.json().get('results') or [] if r.ok else []
print(f'\npagos últimos {dias} días: {len(res)} (máx 100), status {r.status_code}')
c = Counter((x.get('payment_type_id'), x.get('status')) for x in res)
for (t, s), k in c.most_common():
    print(f'  {t:<14} {s:<12} {k}')
for x in res:
    if x.get('payment_type_id') == 'account_money':
        print(f"  account_money: {x.get('date_created', '')[:16]} {x.get('external_reference')} "
              f"${x.get('transaction_amount')} {x.get('status')}")
