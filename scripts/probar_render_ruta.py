#!/usr/bin/env python3
"""Renderiza una ruta GET del sistema con el código en disco (sin reiniciar), login deshabilitado
solo en este proceso. Imprime status, tamaño y cuántas veces aparece cada texto pedido.
Uso: venv/bin/python scripts/probar_render_ruta.py '/historial-stock?fecha=hoy' 'texto1' 'texto2' ... [--guardar archivo.html]
"""
import os
import sys

os.environ['CANNON_SIN_SCHEDULER'] = '1'
sys.path.insert(0, '/home/cannon/app')
import app as APP  # noqa: E402
from flask import make_response, request  # noqa: E402

args = sys.argv[1:]
guardar = None
if '--guardar' in args:
    i = args.index('--guardar')
    guardar = args[i + 1]
    del args[i:i + 2]
ruta, textos = args[0], args[1:]
APP.app.config.update(LOGIN_DISABLED=True, TESTING=True)
with APP.app.test_request_context(ruta):
    vista, va = APP.app.url_map.bind('x').match(request.path)
    r = make_response(APP.app.view_functions[vista](**va))
    html = r.get_data(as_text=True)
print(ruta, '→', r.status_code, len(html), 'bytes', r.headers.get('Location') or '')
for t in textos:
    print(f'  {t!r}: {html.count(t)}')
if guardar:
    open(guardar, 'w', encoding='utf-8').write(html)
    print('→', guardar)
