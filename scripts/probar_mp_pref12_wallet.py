#!/usr/bin/env python3
"""Crea (NO cobra) una preference de MP igual a la de 12 cuotas del checkout, con
purpose=wallet_purchase, por $1000, y muestra qué devolvió MP (purpose, cuotas, init_point).
La preference queda sin usar; no genera ningún pago.
Uso: venv/bin/python scripts/probar_mp_pref12_wallet.py
"""
import json

import mercadopago
from dotenv import dotenv_values

env = dotenv_values('/home/cannon/app/config/.env')
sdk = mercadopago.SDK(env['MP_ACCESS_TOKEN'])
pref = {
    'items': [{'title': 'PRUEBA - no pagar', 'quantity': 1, 'unit_price': 1000.0, 'currency_id': 'ARS'}],
    'external_reference': 'PRUEBA-WALLET-12',
    'purpose': 'wallet_purchase',
    'payment_methods': {
        'installments': 12, 'default_installments': 12,
        'excluded_payment_types': [{'id': 'ticket'}, {'id': 'atm'}, {'id': 'debit_card'},
                                   {'id': 'bank_transfer'}, {'id': 'prepaid_card'}],
        'excluded_payment_methods': [{'id': m} for m in ('amex', 'naranja', 'cabal', 'maestro', 'cencosud',
                                                         'cordobesa', 'argencard', 'diners', 'tarshop', 'cmr')],
    },
}
import sys  # noqa: E402

variantes = {
    'completa': pref,
    'sin_exclusiones': {**pref, 'payment_methods': {'installments': 12, 'default_installments': 12}},
    'sin_payment_methods': {k: v for k, v in pref.items() if k != 'payment_methods'},
}
for nombre in (sys.argv[1:] or variantes):
    r = sdk.preference().create(variantes[nombre])
    resp = r.get('response', {}) or {}
    g = sdk.preference().get(resp.get('id')) if resp.get('id') else {}
    gr = g.get('response', {}) or {}
    print(f"{nombre:<22} HTTP {r.get('status')} purpose(create)={resp.get('purpose')!r} "
          f"purpose(get)={gr.get('purpose')!r} cuotas={(gr.get('payment_methods') or {}).get('installments')} "
          f"{resp.get('message') or ''}")
    if nombre == 'completa':
        print('   init_point:', resp.get('init_point'))
