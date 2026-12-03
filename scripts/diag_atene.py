#!/usr/bin/env python3
"""SOLO LECTURA (GETs) contra la API de Atene Logistic (base/credenciales de config/.env,
hoy STAGING). Pide token y hace un GET al path indicado (por defecto: los primeros pasos).
Uso: venv/bin/python scripts/diag_atene.py [path] [largo=3000]
     sin path: profile, company, warehouses, delivery_services, statuses, orders
"""
import json
import sys

import requests
from dotenv import dotenv_values

env = dotenv_values('/home/cannon/app/config/.env')
BASE = (env.get('ATENE_BASE_URL') or '').rstrip('/')
largo = int(sys.argv[2]) if len(sys.argv) > 2 else 3000
r = requests.post(f'{BASE}/clients/oauth/token', timeout=30,
                  json={'email': env.get('ATENE_EMAIL'), 'password': env.get('ATENE_PASSWORD'),
                        'grant_type': 'password'})
print('token:', r.status_code, (r.text or '')[:200] if not r.ok else 'OK')
if not r.ok:
    sys.exit(1)
d = r.json()
tok = d.get('access_token') or (d.get('data') or {}).get('access_token')
print('claves respuesta token:', list(d), '| expira:', d.get('expires_in'))
H = {'Authorization': f'Bearer {tok}', 'Accept': 'application/json'}
paths = [sys.argv[1]] if len(sys.argv) > 1 else [
    '/clients/v1/profile', '/clients/v1/company', '/clients/v1/warehouses',
    '/clients/v1/delivery_services', '/clients/v1/statuses', '/clients/v1/orders']
for p in paths:
    g = requests.get(f'{BASE}{p}', headers=H, timeout=30)
    try:
        txt = json.dumps(g.json(), ensure_ascii=False)
    except ValueError:
        txt = g.text
    print(f'\nGET {p} → {g.status_code}\n{txt[:largo]}')
