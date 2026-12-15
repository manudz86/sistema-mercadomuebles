#!/usr/bin/env python3
"""SOLO LECTURA: renderiza /ventas/activas (código en disco, login deshabilitado en este proceso) y
muestra el texto de la card MOBILE de cada número de venta pedido.
Uso: venv/bin/python scripts/probar_card_mobile.py ML-2000... [ML-2000...]
"""
import os
import re
import sys

os.environ['CANNON_SIN_SCHEDULER'] = '1'
sys.path.insert(0, '/home/cannon/app')
import app as APP  # noqa: E402

APP.app.config.update(LOGIN_DISABLED=True, TESTING=True)
with APP.app.test_request_context('/ventas/activas'):
    from flask import make_response
    html = make_response(APP.app.view_functions['ventas_activas']()).get_data(as_text=True)
ini = html.find('CARDS MOBILE')
mob = html[ini:]
for nv in sys.argv[1:]:
    i = mob.find(nv)
    if i < 0:
        print(f'== {nv}: no está en las cards mobile')
        continue
    j = mob.find('Editar', i)
    txt = re.sub(r'<[^>]+>', ' ', mob[i:j])
    print(f'== {nv}:', re.sub(r'\s+', ' ', txt).strip()[:600])
