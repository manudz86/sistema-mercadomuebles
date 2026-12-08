#!/usr/bin/env python3
"""Prueba (sin cobrar) la validación de /pago/payway para 1 pago: flag, cuotas y tarjetas.
Usa un pedido_ref inexistente, así que ningún caso llega a llamar a Payway: si la
validación pasa, la respuesta esperada es 'Pedido no encontrado'.
Uso: venv/bin/python scripts/probar_payway_1_pago.py
"""
import os
import sys

os.environ['CANNON_SIN_SCHEDULER'] = '1'
sys.path.insert(0, '/home/cannon/app')
import app as APP  # noqa: E402
import tienda_bp as T  # noqa: E402
from flask import session  # noqa: E402

CASOS = [  # (flag, installments, payment_method_id, texto esperado)
    (False, 1, 1,   'no está disponible'),
    (True,  1, 1,   'Pedido no encontrado'),
    (True,  1, 31,  'Pedido no encontrado'),
    (True,  1, 104, 'Pedido no encontrado'),
    (True,  1, 105, 'Pedido no encontrado'),
    (True,  1, 65,  'Medio de pago no disponible'),
    (True,  3, 31,  'Medio de pago no disponible'),
    (True,  3, 1,   'Pedido no encontrado'),
    (True,  6, 104, 'Pedido no encontrado'),
    (True,  12, 1,  'Cantidad de cuotas no válida'),
]
original = T.payway_1_activo
ok = 0
for flag, inst, pm, esperado in CASOS:
    T.payway_1_activo = (lambda f=flag: f)
    body = {'token': 'x', 'payment_method_id': pm, 'installments': inst, 'bin': '450799'}
    with APP.app.test_request_context('/tienda/pago/payway', method='POST', json=body):
        session['pedido_ref_bricks'] = 'NOEXISTE-PRUEBA'
        resp = T.pago_payway()
        r, code = resp if isinstance(resp, tuple) else (resp, resp.status_code)
        d = r.get_json() or {}
        msg = d.get('msg') or d.get('error') or ''
    bien = esperado in msg
    ok += bien
    print(f"{'OK ' if bien else 'MAL'} flag={flag!s:<5} cuotas={inst:<3} pm={pm:<4} → {code} {msg}")
T.payway_1_activo = original
print(f'\n{ok}/{len(CASOS)} casos OK')
