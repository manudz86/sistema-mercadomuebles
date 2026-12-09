#!/usr/bin/env python3
"""Prueba SIN EFECTOS la ruta POST /ventas/activas/<id>/enviar-atene: solo sirve para casos que
cortan antes de escribir (venta no pendiente, no Flex, entrega otro día → confirmar). Nunca manda
forzar=1. Si una venta pasaría todos los controles con entrega HOY, NO se llama a la ruta (eso
cargaría en Atené y pasaría la venta a proceso, descontando stock): se avisa y se saltea.
Uso: venv/bin/python scripts/probar_enviar_atene.py <venta_id> [...]
"""
import os
import sys

os.environ['CANNON_SIN_SCHEDULER'] = '1'
sys.path.insert(0, '/home/cannon/app')
import app as APP  # noqa: E402
import atene_flex as F  # noqa: E402

APP.app.config.update(LOGIN_DISABLED=True, TESTING=True)


class _U:   # usuario falso para current_user.username
    is_authenticated = True
    username = 'script'


for vid in [int(x) for x in sys.argv[1:]]:
    # chequeo previo: si cargar_venta (simulado) diría OK, la ruta escribiría → no llamarla
    sim = F.cargar_venta(vid, simular=True)
    if sim.get('ok'):
        print(f'{vid}: SALTEADA — pasaría todo y se cargaría de verdad ({sim["msg"]})')
        continue
    with APP.app.test_request_context(f'/ventas/activas/{vid}/enviar-atene', method='POST', data={}):
        import flask_login.utils as _flu
        _orig = _flu._get_user
        _flu._get_user = lambda: _U()
        try:
            resp = APP.enviar_atene(vid)
        finally:
            _flu._get_user = _orig
        print(f'{vid}: {resp.get_json()}')
