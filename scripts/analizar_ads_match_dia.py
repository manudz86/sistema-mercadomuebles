#!/usr/bin/env python3
"""SOLO LECTURA: para cada día y plataforma con compras en ads_metricas_diarias, busca qué
ventas de la tienda web (importe_total + costo_flete) dan EXACTAMENTE ese valor con esa
cantidad, usando solo ventas del mismo día del clic o hasta VENTANA días después.
Uso: venv/bin/python scripts/analizar_ads_match_dia.py <desde> <hasta> [ventana_dias=3] [tol=2]
"""
import itertools
import sys
from datetime import timedelta

import pymysql
from dotenv import dotenv_values

desde, hasta = sys.argv[1], sys.argv[2]
VENT = int(sys.argv[3]) if len(sys.argv) > 3 else 3
TOL = int(sys.argv[4]) if len(sys.argv) > 4 else 2
env = dotenv_values('/home/cannon/app/config/.env')
db = pymysql.connect(host=env.get('DB_HOST', 'localhost'), user=env.get('DB_RO_USER'),
                     password=env.get('DB_RO_PASSWORD', ''), port=int(env.get('DB_PORT') or 3306),
                     database=env.get('DB_NAME', 'inventario_cannon'),
                     cursorclass=pymysql.cursors.DictCursor)
cur = db.cursor()
cur.execute("SELECT fecha, plataforma, SUM(compras) n, SUM(valor_compras) v FROM ads_metricas_diarias "
            "WHERE fecha BETWEEN %s AND %s AND compras > 0 GROUP BY 1,2 ORDER BY 1,2", (desde, hasta))
DIAS = cur.fetchall()
cur.execute("SELECT numero_venta nv, fecha_venta f, ROUND(importe_total + IFNULL(costo_flete,0)) imp "
            "FROM ventas WHERE canal='tienda_web' AND IFNULL(estado,'')<>'CANCELADA' "
            "AND fecha_venta >= %s AND fecha_venta < DATE_ADD(%s, INTERVAL %s DAY) ORDER BY fecha_venta",
            (desde, hasta, VENT + 1))
V = [{**r, 'imp': int(r['imp'])} for r in cur.fetchall()]

uso = {}
for d in DIAS:
    n, v = int(round(float(d['n']))), int(round(float(d['v'])))
    cand = [x for x in V if d['fecha'] <= x['f'].date() <= d['fecha'] + timedelta(days=VENT)]
    combos = [c for c in itertools.combinations(cand, n) if abs(sum(x['imp'] for x in c) - v) <= TOL] \
        if len(cand) <= 40 and n <= 8 else None
    print(f"{d['fecha']} {d['plataforma']:<6} {n} compras ${v:,}  (candidatas: {len(cand)})")
    if combos is None:
        print('    demasiadas combinaciones para enumerar')
    elif not combos:
        print('    ninguna combinación exacta')
    else:
        print(f'    {len(combos)} combinación(es) exacta(s)' + ('' if len(combos) <= 3 else ', muestro 3'))
        for c in combos[:3]:
            print('     ', ' + '.join(f"{x['nv']} ({x['f']:%d/%m %H:%M}) ${x['imp']:,}" for x in c))
        if len(combos) == 1:
            for x in combos[0]:
                uso.setdefault(x['nv'], []).append(f"{d['plataforma']} {d['fecha']:%d/%m}")
print('\nVentas identificadas sin ambigüedad:')
for nv, quien in uso.items():
    print(f"  {nv}: {', '.join(quien)}{'   ← COMPARTIDA' if len({q.split()[0] for q in quien}) > 1 else ''}")
