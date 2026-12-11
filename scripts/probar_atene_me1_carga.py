#!/usr/bin/env python3
"""Prueba cargar_venta_me1 (botón 🚚 Enviar a Atené en una venta ML de flete propio) en STAGING.
Las ME1 de staging son de mentira, así que el ID de envío de Atené se pasa a mano (envio_atene).
No pasa la venta a Proceso ni toca stock ni ML.
Uso: venv/bin/python scripts/probar_atene_me1_carga.py <venta_id> <envio_atene> [--cargar]
     sin --cargar: simula (valida contra ML y Atené, no escribe nada).
     con --cargar: corrige los productos en Atené staging y guarda la fila en atene_envios (ambiente staging).
"""
import os
import sys

os.environ['CANNON_SIN_SCHEDULER'] = '1'
sys.path.insert(0, '/home/cannon/app')
import app as APP  # noqa: E402,F401
import atene_api as A  # noqa: E402
import atene_flex as F  # noqa: E402

if not A.es_staging():
    sys.exit('ATENE_BASE_URL no es staging: no corro esto.')
vid, envio = int(sys.argv[1]), sys.argv[2]
with APP.app.app_context():
    r = F.cargar_venta_me1(vid, origen='script', usuario='prueba', simular='--cargar' not in sys.argv,
                           envio_atene=envio)
    print({k: v for k, v in r.items() if k != 'productos'})
    for p in r.get('productos') or []:
        print('  -', p['quantity'], '×', p['name'], p['weight'], 'kg')
    print('me1_marcadas:', F.me1_marcadas([vid]))
    ventas = APP.query_db("SELECT id, numero_venta, metodo_envio FROM ventas WHERE id=%s", (vid,))
    print('ctx pantalla:', APP._atene_flex_ctx(ventas))
