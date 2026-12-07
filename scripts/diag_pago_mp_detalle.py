#!/usr/bin/env python3
"""SOLO LECTURA: detalle de un pago de Mercado Pago (medio, cuotas, tarjeta, pagador,
neto recibido, fechas de acreditación/liberación, reembolsos).
Uso: venv/bin/python scripts/diag_pago_mp_detalle.py <payment_id>
"""
import sys

import requests
from dotenv import dotenv_values

tok = dotenv_values('/home/cannon/app/config/.env').get('MP_ACCESS_TOKEN', '')
r = requests.get(f'https://api.mercadopago.com/v1/payments/{sys.argv[1]}',
                 headers={'Authorization': f'Bearer {tok}'}, timeout=30)
if r.status_code != 200:
    sys.exit(f'HTTP {r.status_code} {r.text[:200]}')
p = r.json()
card = p.get('card') or {}
payer = p.get('payer') or {}
td = p.get('transaction_details') or {}
campos = {
    'estado': f"{p.get('status')} / {p.get('status_detail')}",
    'creado': p.get('date_created'), 'aprobado': p.get('date_approved'),
    'liberación del dinero': p.get('money_release_date'),
    'medio': f"{p.get('payment_type_id')} {p.get('payment_method_id')}",
    'cuotas': p.get('installments'),
    'tarjeta': f"{card.get('first_six_digits')}…{card.get('last_four_digits')} "
               f"titular={(card.get('cardholder') or {}).get('name')} "
               f"doc={((card.get('cardholder') or {}).get('identification') or {}).get('number')}" if card else '-',
    'emisor': (p.get('issuer_id')),
    'pagador': f"{payer.get('email')} {((payer.get('identification') or {}).get('number'))}",
    'monto': p.get('transaction_amount'), 'total pagado por el cliente': td.get('total_paid_amount'),
    'neto recibido': td.get('net_received_amount'),
    'cargos': [(f.get('type'), f.get('amount')) for f in (p.get('fee_details') or [])],
    'reembolsado': p.get('transaction_amount_refunded'),
    'ref externa': p.get('external_reference'), 'descripción': p.get('description'),
    'statement': p.get('statement_descriptor'),
}
ai = p.get('additional_info') or {}
campos.update({
    'pagador (crudo)': {k: payer.get(k) for k in ('id', 'type', 'email', 'first_name', 'last_name',
                                                   'identification', 'phone', 'entity_type')},
    'cuenta MP que pagó': (p.get('collector_id'), p.get('payer_id') if 'payer_id' in p else None),
    'operación / producto': (p.get('operation_type'), (p.get('point_of_interaction') or {}).get('type'),
                             (p.get('point_of_interaction') or {}).get('sub_type')),
    'ip / navegador': (ai.get('ip_address'), (ai.get('payer') or {}).get('registration_date'),
                       ai.get('device')),
    'payer adicional': ai.get('payer'),
    '3DS / autenticación': (p.get('three_ds_info'), p.get('authorization_code')),
    'metadata': p.get('metadata'),
})
for k, v in campos.items():
    print(f'{k:<28} {v}')
if '--crudo' in sys.argv:
    import json
    print(json.dumps(p, ensure_ascii=False, indent=1)[:12000])
