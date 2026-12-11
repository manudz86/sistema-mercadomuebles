#!/usr/bin/env python3
"""Llama a /ventas/activas/atene-datos (código en disco, sin reiniciar) y muestra qué tipo de carga
en Atené le toca a cada venta (flex / me1 / propia / no) y la dirección deducida.
Uso: venv/bin/python scripts/probar_atene_datos.py <venta_id>[,<venta_id>...]
"""
import json
import os
import sys

os.environ['CANNON_SIN_SCHEDULER'] = '1'
sys.path.insert(0, '/home/cannon/app')
import app as APP  # noqa: E402

APP.app.config.update(LOGIN_DISABLED=True, TESTING=True)
with APP.app.test_request_context(f'/ventas/activas/atene-datos?ids={sys.argv[1]}'):
    d = APP.atene_datos().get_json()
for v in d['ventas']:
    print(json.dumps(v, ensure_ascii=False))
