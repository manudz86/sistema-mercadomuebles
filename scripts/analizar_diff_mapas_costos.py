#!/usr/bin/env python3
"""Compara dos JSON de probar_dump_mapas_costos.py y lista los SKUs cuyo valor cambió.
Uso: venv/bin/python scripts/analizar_diff_mapas_costos.py <viejo.json> <nuevo.json>
"""
import json
import sys

a, b = (json.load(open(p)) for p in sys.argv[1:3])
for mapa in ('compra', 'venta'):
    va, vb = a[mapa], b[mapa]
    cambios = [(k, va.get(k), vb.get(k)) for k in sorted(set(va) | set(vb)) if va.get(k) != vb.get(k)]
    print(f'{mapa}: {len(cambios)} cambios de {len(vb)}')
    for k, x, y in cambios:
        pct = f'{(y / x - 1) * 100:+.1f}%' if x and y else ''
        fx = '—' if x is None else round(x)
        fy = '—' if y is None else round(y)
        print(f'   {k:12} {fx:>10} → {fy:>10}  {pct}')
