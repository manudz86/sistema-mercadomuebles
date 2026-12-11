#!/usr/bin/env python3
"""SOLO LECTURA: envíos Zippin (ventas.metodo_envio='Zippin') por mes desde nuestra base —
cantidad, bultos, kg, m³ (bultos = los mismos que se le mandan a Atené, de los productos vendidos)
y $ de flete (ventas.costo_flete). Excluye canceladas.
Uso: venv/bin/python scripts/analizar_zippin_volumen.py [desde=2026-06-01] [hasta=2026-12-01]
"""
import sys
from collections import defaultdict

sys.path.insert(0, '/home/cannon/app')
import atene_api as A  # noqa: E402

desde = sys.argv[1] if len(sys.argv) > 1 else '2026-06-01'
hasta = sys.argv[2] if len(sys.argv) > 2 else '2026-12-01'
cur = A._db().cursor()
cur.execute("SELECT id, DATE_FORMAT(fecha_venta,'%%Y-%%m') mes, canal, numero_venta, costo_flete, "
            "provincia_cliente FROM ventas WHERE metodo_envio='Zippin' AND estado_entrega<>'cancelada' "
            "AND fecha_venta >= %s AND fecha_venta < %s", (desde, hasta))
filas = cur.fetchall()
por = defaultdict(lambda: defaultdict(float))
errores = []
for v in filas:
    try:
        prods = A.bultos_de_venta(v['id'], cur)
    except Exception as e:
        errores.append(f"{v['numero_venta']}: {e}")
        prods = []
    origen = 'ML' if (v['numero_venta'] or '').startswith('ML-') else 'Web/otros'
    for k in (v['mes'], f"{v['mes']} {origen}"):
        m = por[k]
        m['envios'] += 1
        m['bultos'] += sum(p['quantity'] for p in prods)
        m['kg'] += sum(p['weight'] * p['quantity'] for p in prods)
        m['m3'] += sum(p['height'] * p['width'] * p['length'] * p['quantity'] for p in prods) / 1e6
        m['flete'] += float(v['costo_flete'] or 0)
        m['sin_flete'] += 0 if v['costo_flete'] else 1


def f(x):
    return f'{x:,.0f}'.replace(',', '.')


print(f"Zippin {desde} → {hasta} (sin canceladas): {len(filas)} ventas\n")
print(f"{'Mes':<16} {'Envíos':>6} {'Bultos':>6} {'kg':>7} {'m³':>6} {'$ flete':>12} {'$ prom':>9} {'sin $':>5}")
tot = defaultdict(float)
for k in sorted(por):
    m = por[k]
    if ' ' not in k:
        for c, val in m.items():
            tot[c] += val
    print(f"{k:<16} {m['envios']:>6.0f} {m['bultos']:>6.0f} {f(m['kg']):>7} {m['m3']:>6.1f} {f(m['flete']):>12} "
          f"{f(m['flete'] / m['envios']):>9} {m['sin_flete']:>5.0f}")
n = len([k for k in por if ' ' not in k]) or 1
print(f"{'TOTAL':<16} {tot['envios']:>6.0f} {tot['bultos']:>6.0f} {f(tot['kg']):>7} {tot['m3']:>6.1f} {f(tot['flete']):>12} "
      f"{f(tot['flete'] / max(tot['envios'], 1)):>9} {tot['sin_flete']:>5.0f}")
print(f"{'PROMEDIO/MES':<16} {tot['envios'] / n:>6.1f} {tot['bultos'] / n:>6.0f} {f(tot['kg'] / n):>7} "
      f"{tot['m3'] / n:>6.1f} {f(tot['flete'] / n):>12}")
for e in errores:
    print('  bultos no calculados:', e)
