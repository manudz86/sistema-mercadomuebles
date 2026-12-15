#!/usr/bin/env python3
"""SOLO LECTURA: mide cuánto tarda en renderizar /ventas/activas con distintos filtros (código en disco,
login deshabilitado solo en este proceso). Con --perfil muestra las funciones más lentas.
Uso: venv/bin/python scripts/diag_tiempo_ventas_activas.py ["query string" ...] [--perfil]
     ej: "" "metodo_envio=Flete Propio" "canal=tienda_web"
"""
import cProfile
import os
import pstats
import sys
import time
from urllib.parse import quote

os.environ['CANNON_SIN_SCHEDULER'] = '1'
sys.path.insert(0, '/home/cannon/app')
import app as APP  # noqa: E402

APP.app.config.update(LOGIN_DISABLED=True, TESTING=True)
perfil = '--perfil' in sys.argv
qs_list = [a for a in sys.argv[1:] if a != '--perfil'] or ['']


def render(qs):
    q = '&'.join(f"{k}={quote(v)}" for k, v in (p.split('=', 1) for p in qs.split('&') if '=' in p))
    with APP.app.test_request_context('/ventas/activas' + (f'?{q}' if q else '')):
        from flask import make_response
        return make_response(APP.app.view_functions['ventas_activas']()).get_data(as_text=True)


render('')   # calentar (imports, caches)
for qs in qs_list:
    t = time.time()
    if perfil:
        pr = cProfile.Profile()
        pr.enable()
    html = render(qs)
    dt = time.time() - t
    print(f'{qs or "(sin filtro)":40} {dt:6.2f} s | {len(html) // 1024} KB')
    if perfil:
        pr.disable()
        pstats.Stats(pr).sort_stats('cumulative').print_stats(25)
