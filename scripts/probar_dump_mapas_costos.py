#!/usr/bin/env python3
"""Solo lectura: vuelca a JSON los mapas de costos (_build_precio_compra_map) y de precios
(_build_precio_costos_map) calculados con el código del directorio indicado.
Uso: venv/bin/python scripts/probar_dump_mapas_costos.py <dir_codigo> <salida.json>
"""
import json
import os
import sys

os.environ['CANNON_SIN_SCHEDULER'] = '1'
codigo, salida = sys.argv[1], sys.argv[2]
sys.path.insert(0, codigo)
os.chdir('/home/cannon/app')   # config/.env y demás rutas relativas del sistema real
import app as APP  # noqa: E402

print('app desde:', APP.__file__)
with APP.app.test_request_context('/'):
    out = {'compra': {k: float(v) for k, v in APP._build_precio_compra_map().items()},
           'venta': {k: float(v) for k, v in APP._build_precio_costos_map().items()}}
json.dump(out, open(salida, 'w'), indent=0, sort_keys=True)
print(len(out['compra']), 'costos,', len(out['venta']), 'precios →', salida)
