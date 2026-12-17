#!/usr/bin/env python3
"""SOLO LECTURA: cuánto tardan las consultas a Atené que hace Ventas activas (_atene_flex_ctx) sin cache.
Uso: venv/bin/python scripts/diag_atene_tiempos.py
"""
import os
import sys
import time

os.environ['CANNON_SIN_SCHEDULER'] = '1'
sys.path.insert(0, '/home/cannon/app')
import app as APP  # noqa: E402
import atene_api as A  # noqa: E402

with APP.app.app_context():
    print('ambiente:', 'staging' if A.es_staging() else 'prod')
    for nombre, fn in [('ordenes_flex_cargadas', lambda: A.ordenes_flex_cargadas()),
                       (f'ordenes_cargadas({A.SERVICIO_PROPIO})', lambda: A.ordenes_cargadas(A.SERVICIO_PROPIO, ttl=0)),
                       ('ordenes_me1', lambda: A.ordenes_me1(ttl=0)),
                       ('ordenes_flex_cargadas (cache)', lambda: A.ordenes_flex_cargadas())]:
        for i in range(2):
            t = time.time()
            d = fn()
            print(f'{nombre:<34} intento {i + 1}: {time.time() - t:5.2f} s | {len(d)} órdenes')
    # cache vencido: tiene que devolver al instante lo viejo y refrescar en un hilo
    c = A._caches_servicio['flex_select']
    c['t'] -= 120
    t = time.time()
    d = A.ordenes_flex_cargadas()
    print(f'vencido → {time.time() - t:5.2f} s | {len(d)} órdenes | refrescando={c.get("refrescando")}')
    for _ in range(30):
        if not c.get('refrescando'):
            break
        time.sleep(0.2)
    print(f'hilo terminó: refrescando={c.get("refrescando")} | edad cache {time.time() - c["t"]:.1f} s')
