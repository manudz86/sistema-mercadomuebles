#!/usr/bin/env python3
"""SOLO LECTURA: renderiza en un request simulado la página de cambio masivo de precios ML
y el menú, y chequea que estén los campos. Uso: venv/bin/python scripts/probar_precios_masivo_pagina.py
"""
import os
import sys

os.environ['CANNON_SIN_SCHEDULER'] = '1'
sys.path.insert(0, '/home/cannon/app')
import app as APP  # noqa: E402
import bot_precios_bp as B  # noqa: E402
from flask_login import login_user  # noqa: E402

with APP.app.test_request_context('/admin/bot-precios/masivo'):
    login_user(APP.load_user('1'))
    t = B.bot_precios_masivo_page()
for m in ('flex-in', 'id="almohada"', 'Calcular revisión', 'Precios ML masivo', 'btnAplicar'):
    print(('ok    ' if m in t else 'FALTA ') + m)
print(len(t), 'bytes')
