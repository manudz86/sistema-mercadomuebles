#!/usr/bin/env python3
"""SOLO LECTURA: estados (status / status_name / delivery_stage) de las órdenes de Atené del ambiente
de config/.env en los últimos N días, con cantidad y un ejemplo de cada combinación.
Uso: venv/bin/python scripts/diag_atene_estados.py [dias=60]
"""
import os
import sys
import time
from collections import Counter

os.environ['CANNON_SIN_SCHEDULER'] = '1'
sys.path.insert(0, '/home/cannon/app')
import atene_api as A  # noqa: E402

dias = int(sys.argv[1]) if len(sys.argv) > 1 else 60
desde = time.strftime('%Y-%m-%d', time.localtime(time.time() - dias * 86400))
print(f'Atené {A.base_url()} | órdenes desde {desde}\n')
cnt, ej, page = Counter(), {}, 1
while page <= 30:
    r = A.req('GET', '/clients/v1/orders', params={'created_at_greater_than': desde, 'per_page': 100, 'page': page})
    r.raise_for_status()
    j = r.json()
    for o in j.get('data') or []:
        st = o.get('status') if isinstance(o.get('status'), dict) else {'status': o.get('status')}
        k = (o.get('delivery_service'), st.get('status'), st.get('status_name'), o.get('delivery_stage'))
        cnt[k] += 1
        ej.setdefault(k, o.get('id'))
    if (j.get('meta') or {}).get('is_last_page') or not j.get('data'):
        break
    page += 1
for k, n in sorted(cnt.items(), key=lambda x: str(x[0])):
    print(f'{n:4}  servicio={k[0]} | status={k[1]} | "{k[2]}" | stage={k[3]} | ej. orden {ej[k]}')
