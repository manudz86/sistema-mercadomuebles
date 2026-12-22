#!/usr/bin/env python3
"""SOLO LECTURA en ML (solo GET): corre el cálculo del cambio masivo de precios sin aplicar nada
y muestra la revisión. Escribe solo el JSON de la corrida en data/bot_precios_masivo/.
Uso: venv/bin/python scripts/probar_precios_masivo.py "<skus o prefijos>" [flex_por_ancho=140:30000,80:20000] [almohada]
"""
import os
import sys
import uuid

os.environ['CANNON_SIN_SCHEDULER'] = '1'
sys.path.insert(0, '/home/cannon/app')
import app as APP  # noqa: E402,F401
import bot_precios_bp as B  # noqa: E402

for s in ('CPR14020', 'CPR8020', 'CPR8020+', 'SEXP90190', 'CEXP140Z', 'CDO100', 'CEXEP140', 'SPR10020Z', 'CTR80'):
    print(f'ancho {s} = {APP._ancho_de_sku(s)}')

skus = sys.argv[1] if len(sys.argv) > 1 else 'CEXP140'
flex = {}
if len(sys.argv) > 2 and sys.argv[2]:
    for par in sys.argv[2].split(','):
        a, v = par.split(':')
        flex[a] = float(v)
alm = float(sys.argv[3]) if len(sys.argv) > 3 else 0
job = {'id': uuid.uuid4().hex[:12], 'estado': 'calculando', 'progreso': 0, 'total': 0,
       'params': {'flex': flex, 'almohada': alm, 'skus': skus, 'umbral': 20, 'pausadas': True}}
B._mas_guardar(job)
B._mas_calcular(job['id'])
j = B._mas_leer(job['id'])
print('estado', j['estado'], j.get('error', ''), '| filas', len(j.get('filas') or []), '| espejos omitidos', j.get('omitidas_espejo'))
iguales = 0
for f in j.get('filas') or []:
    iguales += f.get('nuevo') == f.get('actual')
    print(f"{'✓' if f['marcada'] else ' '} {f['sku']:<10} {f['mla_id']:<14} {f['status']:<8} {f['cuotas'][:18]:<18} "
          f"{'alm' if f['almohada'] else '   '} {f['actual'] or 0:>10,.0f} → {f['nuevo'] or 0:>10,.0f} "
          f"{f.get('pct', ''):>6} {' | '.join(f['alertas'])}")
print(f'iguales al precio actual: {iguales}')
os.remove(B._mas_path(f"job_{job['id']}.json"))
