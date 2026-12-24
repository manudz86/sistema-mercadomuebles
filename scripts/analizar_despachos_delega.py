#!/usr/bin/env python3
"""SOLO LECTURA: promedio de despachos Delega por día hábil (L-V sin feriados) en un rango.
Fecha de despacho = ventas.fecha_entrega (se marca al entregarlo a la mensajería), pasada a hora AR (-3h).
Uso: venv/bin/python scripts/analizar_despachos_delega.py [desde YYYY-MM-DD] [hasta YYYY-MM-DD]
"""
import os
import sys
from collections import Counter, defaultdict
from datetime import date, timedelta

import pymysql
from dotenv import load_dotenv

load_dotenv('/home/cannon/app/config/.env')
hoy = date.today()
desde = date.fromisoformat(sys.argv[1]) if len(sys.argv) > 1 else hoy - timedelta(days=91)
hasta = date.fromisoformat(sys.argv[2]) if len(sys.argv) > 2 else hoy - timedelta(days=1)

# Feriados nacionales AR 2026 (incluye puentes turísticos) dentro del rango típico
FERIADOS = {date(2026, 10, 12), date(2026, 11, 23), date(2026, 12, 7), date(2026, 12, 8), date(2026, 12, 25)}

con = pymysql.connect(host=os.getenv('DB_HOST', 'localhost'), user=os.getenv('DB_RO_USER', 'cannon_ro'),
                      password=os.getenv('DB_RO_PASSWORD', ''), database=os.getenv('DB_NAME', 'inventario_cannon'),
                      cursorclass=pymysql.cursors.DictCursor)
with con.cursor() as c:
    c.execute("""SELECT DATE(fecha_entrega - INTERVAL 3 HOUR) d, COUNT(*) n
                 FROM ventas WHERE metodo_envio='Delega' AND estado_entrega='entregada'
                   AND fecha_entrega IS NOT NULL
                   AND fecha_entrega - INTERVAL 3 HOUR >= %s AND fecha_entrega - INTERVAL 3 HOUR < %s
                 GROUP BY d""", (desde, hasta + timedelta(days=1)))
    por_dia = {r['d']: int(r['n']) for r in c.fetchall()}
    c.execute("""SELECT HOUR(fecha_entrega - INTERVAL 3 HOUR) h, COUNT(*) n FROM ventas
                 WHERE metodo_envio='Delega' AND estado_entrega='entregada'
                   AND fecha_entrega - INTERVAL 3 HOUR >= %s AND fecha_entrega - INTERVAL 3 HOUR < %s
                 GROUP BY h ORDER BY h""", (desde, hasta + timedelta(days=1)))
    horas = c.fetchall()

habiles, fuera = [], Counter()
d = desde
while d <= hasta:
    if d.weekday() < 5 and d not in FERIADOS:
        habiles.append(d)
    elif por_dia.get(d):
        fuera['feriado' if d in FERIADOS else 'finde'] += por_dia[d]
    d += timedelta(days=1)

tot_hab = sum(por_dia.get(x, 0) for x in habiles)
print(f'Rango {desde} → {hasta} | días hábiles {len(habiles)} | despachos en hábiles {tot_hab}'
      f' | promedio {tot_hab / max(len(habiles), 1):.1f}/día')
print('Despachos fuera de hábiles:', dict(fuera) or 0)
dias_con = [por_dia.get(x, 0) for x in habiles]
print(f'Días hábiles sin despachos: {dias_con.count(0)} | máx {max(dias_con or [0])} | mín {min(dias_con or [0])}')

print('\nPor mes:')
mes = defaultdict(lambda: [0, 0])
for x in habiles:
    mes[x.strftime('%Y-%m')][0] += por_dia.get(x, 0)
    mes[x.strftime('%Y-%m')][1] += 1
for k, (n, dh) in sorted(mes.items()):
    print(f'  {k}: {n} despachos / {dh} días hábiles = {n / dh:.1f}/día')

print('\nPor día de semana:')
nom = ['Lun', 'Mar', 'Mié', 'Jue', 'Vie']
sem = defaultdict(lambda: [0, 0])
for x in habiles:
    sem[x.weekday()][0] += por_dia.get(x, 0)
    sem[x.weekday()][1] += 1
for k in sorted(sem):
    n, dh = sem[k]
    print(f'  {nom[k]}: {n / dh:.1f}/día ({dh} días)')

print('\nHora AR del marcado:', ', '.join(f"{r['h']}h:{r['n']}" for r in horas))
