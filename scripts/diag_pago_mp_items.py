#!/usr/bin/env python3
"""SOLO LECTURA: ítems (additional_info.items) y descripción de un pago de Mercado Pago.
Uso: venv/bin/python scripts/diag_pago_mp_items.py <payment_id>
"""
import json
import sys

import requests
from dotenv import dotenv_values

tok = dotenv_values('/home/cannon/app/config/.env').get('MP_ACCESS_TOKEN', '')
r = requests.get(f'https://api.mercadopago.com/v1/payments/{sys.argv[1]}',
                 headers={'Authorization': f'Bearer {tok}'}, timeout=30)
if r.status_code != 200:
    sys.exit(f'HTTP {r.status_code} {r.text[:200]}')
p = r.json()
print('description:', p.get('description'))
print('external_reference:', p.get('external_reference'))
print('metadata:', json.dumps(p.get('metadata'), ensure_ascii=False)[:600])
for it in (p.get('additional_info') or {}).get('items') or []:
    print('item:', it.get('id'), '|', it.get('title'), '| x', it.get('quantity'), '|', it.get('unit_price'))
