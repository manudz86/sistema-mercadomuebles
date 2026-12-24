#!/usr/bin/env python3
"""SOLO LECTURA (GET a ML): mide cuánto tarda la vista /promociones-ml/campania para una campaña
(escribe solo el cache de cuotas en data/). Uso: venv/bin/python scripts/probar_promo_campania.py P-MLA18325002
"""
import os
import sys
import time

os.environ['CANNON_SIN_SCHEDULER'] = '1'
sys.path.insert(0, '/home/cannon/app')
import app as APP  # noqa: E402
from flask import get_flashed_messages  # noqa: E402
from flask_login import login_user  # noqa: E402

camp = sys.argv[1] if len(sys.argv) > 1 else 'P-MLA18325002'
for vuelta in (1, 2):
    t = time.time()
    with APP.app.test_request_context('/promociones-ml/campania', method='POST', data={'campania': camp}):
        login_user(APP.load_user('1'))
        html = APP.promociones_ml_campania()
        msgs = get_flashed_messages()
    print(f'vuelta {vuelta}: {time.time() - t:.1f}s | {len(html)} bytes | filas mla={html.count("MLA")} | avisos: {msgs}')
