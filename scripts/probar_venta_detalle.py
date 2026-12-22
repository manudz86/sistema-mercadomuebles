#!/usr/bin/env python3
"""SOLO LECTURA: renderiza en un request simulado (sin tocar el servicio) el 👁 detalle de venta y
los listados, y chequea que aparezcan el ojo, el popup y los autorizados a retirar.
Uso: venv/bin/python scripts/probar_venta_detalle.py <venta_id> [...] [--vivo]
"""
import os
import re
import sys

os.environ['CANNON_SIN_SCHEDULER'] = '1'
sys.path.insert(0, '/home/cannon/app')
import app as APP  # noqa: E402
from flask_login import login_user  # noqa: E402

args = [a for a in sys.argv[1:] if not a.startswith('--')]
vivo = '--vivo' in sys.argv


def ver(url, vista, marcas=(), **kw):
    with APP.app.test_request_context(url):
        login_user(APP.load_user('1'))
        r = APP.app.make_response(vista(**kw))
        t = r.get_data(as_text=True)
    falta = [m for m in marcas if m not in t]
    print(f'{r.status_code} {url}  {len(t):,} bytes' + (f'  FALTA: {falta}' if falta else '  ok'))
    return t


def texto(html):
    return re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', html))


for vid in args:
    vid = int(vid)
    t = ver(f'/ventas/{vid}/detalle?parcial=1', APP.venta_detalle, ('Productos', 'Pago'), venta_id=vid)
    i = t.find('Autorizados a retirar')
    if i >= 0:
        print('   ', texto(t[i:i + 900])[:250])
    ver(f'/ventas/{vid}/detalle', APP.venta_detalle, ('modalVentaDetalle', 'Productos'), venta_id=vid)
    if vivo:
        print('   ', ver(f'/ventas/{vid}/detalle/vivo', APP.venta_detalle_vivo, venta_id=vid)[:700])
for url, vista in (('/ventas/activas', APP.ventas_activas), ('/ventas/proceso', APP.ventas_proceso),
                   ('/ventas/historicas', APP.ventas_historicas)):
    t = ver(url, vista, ('modalVentaDetalle', 'verVentaDetalle('))
    print('    👁:', t.count('verVentaDetalle(') - 1, '| bloques "Pueden retirar":', t.count('Pueden retirar'))
    for m in list(re.finditer('Pueden retirar', t))[:2]:
        print('     ', texto(t[m.start():m.start() + 500])[:160])
