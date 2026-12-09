#!/usr/bin/env python3
"""Prueba (con el código en disco, sin reiniciar) la ruta /ventas/activas/<id>/etiqueta-atene y el botón
'🚚 Atené' en Ventas activas. Login deshabilitado solo dentro de este proceso.
Uso: venv/bin/python scripts/probar_atene_etiqueta_ruta.py <venta_id> [pdf_salida]
"""
import io
import os
import sys

os.environ['CANNON_SIN_SCHEDULER'] = '1'
sys.path.insert(0, '/home/cannon/app')
import app as APP  # noqa: E402
from pypdf import PdfReader  # noqa: E402

vid = int(sys.argv[1])
salida = sys.argv[2] if len(sys.argv) > 2 else None
APP.app.config.update(LOGIN_DISABLED=True, TESTING=True)


class _C:   # test_client no anda con esta versión de werkzeug: se llama la vista directo
    @staticmethod
    def get(path):
        with APP.app.test_request_context(path):
            from flask import make_response, request
            vista, args = APP.app.url_map.bind('x').match(request.path)
            return make_response(APP.app.view_functions[vista](**args))


c = _C()
rz = c.get(f'/ventas/activas/{vid}/etiqueta-atene')
print('zpl →', rz.status_code, rz.headers.get('Content-Disposition'), len(rz.data), 'bytes,',
      rz.data.count(b'^XA'), 'etiqueta(s)')
r = c.get(f'/ventas/activas/{vid}/etiqueta-atene?formato=pdf')
print('etiqueta →', r.status_code, r.headers.get('Content-Type'), r.headers.get('Content-Disposition'))
if r.headers.get('Content-Type', '').startswith('application/pdf'):
    rd = PdfReader(io.BytesIO(r.data))
    print('páginas:', len(rd.pages), '| con "Bultos":',
          sum('Bultos' in (p.extract_text() or '') for p in rd.pages))
    if salida:
        open(salida, 'wb').write(r.data); print('→', salida)
else:
    print('redirect a', r.headers.get('Location'))

for pant in ('/ventas/activas', '/ventas/proceso'):
    r = c.get(pant)
    html = r.get_data(as_text=True)
    print(f'{pant} →', r.status_code, '| botones Atené:', html.count('🚚 Atené'),
          '| badges ya retiradas:', html.count('(ya retirada, sin etiqueta)'),
          '| botones Enviar a Atené (por venta):', html.count("enviarAtene(['"),
          '| botón masivo:', 'Cargar en Atené las Flex seleccionadas' in html,
          '| link de esta venta:', f'/ventas/activas/{vid}/etiqueta-atene' in html)
