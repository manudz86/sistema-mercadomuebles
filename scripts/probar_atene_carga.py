#!/usr/bin/env python3
"""Prueba la carga Flex → Atené (atene_flex). Por defecto SIMULA: valida contra ML (solo GET) y dice
qué haría con cada candidata, sin bajar etiquetas ni crear órdenes.
Uso:
  venv/bin/python scripts/probar_atene_carga.py                 # simula todas las candidatas
  venv/bin/python scripts/probar_atene_carga.py <venta_id>      # simula una
  venv/bin/python scripts/probar_atene_carga.py <venta_id> --crear   # la carga de verdad (staging)
  venv/bin/python scripts/probar_atene_carga.py --estados       # corre la sincronización de estados
"""
import os
import sys

os.environ['CANNON_SIN_SCHEDULER'] = '1'
sys.path.insert(0, '/home/cannon/app')
import app as APP  # noqa: E402,F401
import atene_api as A  # noqa: E402
import atene_flex as F  # noqa: E402

if not A.es_staging():
    sys.exit('ATENE_BASE_URL no es staging: este script es solo para pruebas')
a = sys.argv[1:]
if '--fake-fecha' in a:   # prueba: "hoy" = esa fecha (YYYY-MM-DD)
    from datetime import date
    _f = date.fromisoformat(a[a.index('--fake-fecha') + 1])
    F.hoy_ar = lambda: _f
if '--fake-atene' in a:   # prueba: Atené no se llama; responde como si hubiera creado la orden 999999
    class _R:
        status_code = 200
        headers = {'content-type': 'application/json'}
        text = ''

        @staticmethod
        def json():
            return {'data': {'id': 999999, 'total_pieces': 3, 'total_price': 12345.0}}
    A.crear_orden = lambda payload: (print('  [fake] payload bultos:',
                                           sum(p['quantity'] * p['parts'] for p in payload['products']),
                                           '| etiqueta ML:', 'external_label_base64' in payload['order']), _R())[1]
print(f'hoy AR: {F.hoy_ar()} | ambiente: {F.ambiente()} | auto activo: {F.auto_activo()}')
if '--estados' in a:
    print(F.sync_estados()); sys.exit()
ids = [int(x) for x in a if x.isdigit()] or F.candidatas()
print(f'candidatas: {ids}\n')
for vid in ids:
    r = F.cargar_venta(vid, origen='manual', usuario='script', simular='--crear' not in a)
    tipo = 'OK  ' if r['ok'] else ('—   ' if r['saltada'] else 'ERR ')
    print(f'{tipo}{vid}: {r["msg"]}')
