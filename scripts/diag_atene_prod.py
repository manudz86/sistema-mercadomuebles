#!/usr/bin/env python3
"""SOLO LECTURA contra Atené PRODUCCIÓN con las claves ATENE_PROD_* de config/.env (el sistema sigue en
staging). Pide token y hace GETs. No crea ni modifica nada. No imprime la contraseña ni el token.
Uso: venv/bin/python scripts/diag_atene_prod.py [path] [largo=2500]
     sin path: profile, company, warehouses, delivery_services
Si ATENE_PROD_BASE_URL no responde al login, prueba también core.atenelogistic.com.
"""
import json
import sys

import requests
from dotenv import dotenv_values

env = dotenv_values('/home/cannon/app/config/.env')
largo = int(sys.argv[2]) if len(sys.argv) > 2 else 2500
cred = {'email': env.get('ATENE_PROD_EMAIL'), 'password': env.get('ATENE_PROD_PASSWORD'),
        'grant_type': 'password'}
bases = [(env.get('ATENE_PROD_BASE_URL') or '').rstrip('/'), 'https://core.atenelogistic.com']
tok = base = None
for b in dict.fromkeys(x for x in bases if x):
    try:
        r = requests.post(f'{b}/clients/oauth/token', json=cred, timeout=30)
    except requests.RequestException as e:
        print(f'{b} → error de conexión: {e}')
        continue
    ct = r.headers.get('content-type', '')
    print(f'{b} → login {r.status_code} ({ct.split(";")[0]})',
          '' if r.ok else (r.text[:200] if 'json' in ct else ''))
    if r.ok and 'json' in ct:
        d = r.json()
        tok = d.get('access_token') or (d.get('data') or {}).get('access_token')
        if tok:
            base = b
            print('   OK, roles:', d.get('roles'), '| expira:', d.get('expires_in'))
            break
if not tok:
    sys.exit('No se pudo entrar a la API de producción con esas credenciales.')
H = {'Authorization': f'Bearer {tok}', 'Accept': 'application/json'}
paths = [sys.argv[1]] if len(sys.argv) > 1 else [
    '/clients/v1/profile', '/clients/v1/company', '/clients/v1/warehouses', '/clients/v1/delivery_services']
for p in paths:
    g = requests.get(f'{base}{p}', headers=H, timeout=30)
    try:
        txt = json.dumps(g.json(), ensure_ascii=False)
    except ValueError:
        txt = g.text
    print(f'\nGET {p} → {g.status_code}\n{txt[:largo]}')
