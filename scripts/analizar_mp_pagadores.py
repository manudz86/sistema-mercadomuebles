#!/usr/bin/env python3
"""SOLO LECTURA: para pagos de Mercado Pago, muestra si el pagador usó una cuenta MP real
o pagó como invitado (guest), además de las cuotas, la tarjeta y la IP.
Uso: venv/bin/python scripts/analizar_mp_pagadores.py <payment_id> [<payment_id> ...]
     (o un archivo con un id por línea: @archivo)
"""
import sys

import requests
from dotenv import dotenv_values

sys.path.insert(0, '/home/cannon/app/scripts')
from _common import ml_token  # noqa: E402

ids = []
for a in sys.argv[1:]:
    ids += open(a[1:]).read().split() if a.startswith('@') else [a]
mp = dotenv_values('/home/cannon/app/config/.env').get('MP_ACCESS_TOKEN', '')
ml = ml_token()
print(f"{'pago':<14}{'fecha':<12}{'cuotas':>6}  {'tipo cuenta':<12}{'canal':<13}{'tarjeta':<18}{'ip':<17}email")
for pid in ids:
    p = requests.get(f'https://api.mercadopago.com/v1/payments/{pid}',
                     headers={'Authorization': f'Bearer {mp}'}, timeout=30).json()
    payer = p.get('payer') or {}
    u = {}
    if payer.get('id'):
        u = requests.get(f"https://api.mercadolibre.com/users/{payer['id']}",
                         headers={'Authorization': f'Bearer {ml}'}, timeout=30).json()
    card = p.get('card') or {}
    tarjeta = f"{card.get('first_six_digits')}…{card.get('last_four_digits')}" if card else p.get('payment_type_id')
    print(f"{pid:<14}{(p.get('date_created') or '')[:10]:<12}{p.get('installments') or '':>6}  "
          f"{u.get('user_type') or '?':<12}{(p.get('point_of_interaction') or {}).get('type') or '-':<13}{tarjeta:<18}"
          f"{(p.get('additional_info') or {}).get('ip_address') or '':<17}{payer.get('email')}")
