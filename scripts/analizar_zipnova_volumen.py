#!/usr/bin/env python3
"""SOLO LECTURA (GET a la API de Zipnova): volumen de envíos por mes — cantidad, bultos, peso, m³ y $
— de los últimos N meses. No toca la base ni crea nada.
Uso: venv/bin/python scripts/analizar_zipnova_volumen.py [meses=6] [--muestra] [--detalle]
     --muestra: imprime el JSON del primer envío (para ver los campos) y sale.
"""
import json
import os
import sys
from collections import defaultdict
from datetime import date, timedelta

import requests
from dotenv import load_dotenv

load_dotenv('/home/cannon/app/config/.env')
sys.path.insert(0, '/home/cannon/app')
from zipnova_bp import ZN_BASE, _zn_auth  # noqa: E402

args = [a for a in sys.argv[1:] if not a.startswith('--')]
meses = int(args[0]) if args else 6
hoy = date.today()
desde = date(hoy.year, hoy.month, 1)
for _ in range(meses):
    desde = (desde - timedelta(days=1)).replace(day=1)

envios, page = [], 1
while page <= 100:
    r = requests.get(f'{ZN_BASE}/shipments', auth=_zn_auth(), timeout=60,
                     params={'account_id': os.getenv('ZIPNOVA_ACCOUNT_ID', '5786'), 'from': desde.isoformat(),
                             'page': page, 'per_page': 100})
    if r.status_code not in (200, 206):
        sys.exit(f'Zipnova HTTP {r.status_code}: {r.text[:200]}')
    d = r.json()
    data = d.get('data', []) if isinstance(d, dict) else d
    if '--muestra' in sys.argv:
        print(json.dumps(data[:1], ensure_ascii=False, indent=1)[:6000])
        sys.exit()
    envios.extend(data)
    meta = (d.get('meta') or {}) if isinstance(d, dict) else {}
    if not data or page >= int(meta.get('last_page') or page):
        break
    page += 1


def num(x):
    try:
        return float(x or 0)
    except (TypeError, ValueError):
        return 0.0


por_mes = defaultdict(lambda: defaultdict(float))
estados = defaultdict(int)
for e in envios:
    mes = (e.get('created_at') or '')[:7]
    estados[e.get('status')] += 1
    if e.get('status') in ('cancelled', 'canceled'):
        por_mes[mes]['cancelados'] += 1
        continue
    zona = ''
    if '--zona' in sys.argv:   # AMBA = CP 1000-1899
        cp = ''.join(ch for ch in str((e.get('destination') or {}).get('zipcode') or '') if ch.isdigit())
        zona = ' AMBA' if cp and 1000 <= int(cp[:4]) <= 1899 else ' Int'
    for clave in ([mes, mes + zona] if zona else [mes]):
        m = por_mes[clave]
        m['envios'] += 1
        m['bultos'] += num(e.get('total_packages'))
        m['kg'] += num(e.get('total_weight')) / 1000
        m['m3'] += num(e.get('total_volume')) / 1e6
        m['precio'] += num(e.get('price_incl_tax'))
        m['declarado'] += num(e.get('declared_value'))

print(f'Envíos Zipnova desde {desde} ({len(envios)} en total) | estados: {dict(estados)}\n')
print(f"{'Mes':<8} {'Envíos':>6} {'Canc':>5} {'Bultos':>6} {'kg':>8} {'m³':>7} {'$ envío':>13} {'$ prom':>10}")
tot = defaultdict(float)
for mes in sorted(por_mes):
    m = por_mes[mes]
    if ' ' not in mes:   # las filas AMBA/Int ya están dentro del mes
        for k, v in m.items():
            tot[k] += v
    prom = m['precio'] / m['envios'] if m['envios'] else 0
    print(f"{mes:<8} {m['envios']:>6.0f} {m['cancelados']:>5.0f} {m['bultos']:>6.0f} {m['kg']:>8.0f} {m['m3']:>7.1f} "
          f"{m['precio']:>13,.0f} {prom:>10,.0f}".replace(',', '.'))
n = len(por_mes) or 1
print(f"{'Total':<8} {tot['envios']:>6.0f} {tot['cancelados']:>5.0f} {tot['bultos']:>6.0f} {tot['kg']:>8.0f} "
      f"{tot['m3']:>7.1f} {tot['precio']:>13,.0f}".replace(',', '.'))
