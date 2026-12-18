#!/usr/bin/env python3
"""SOLO LECTURA: resume el Excel de analizar_zipnova_capitales (errores + matriz de capitales y promedios).
Uso: venv/bin/python scripts/check_zipnova_capitales_xlsx.py <archivo.xlsx>
"""
import sys
from collections import Counter

from openpyxl import load_workbook

wb = load_workbook(sys.argv[1], read_only=True)
det = list(wb['Detalle'].iter_rows(min_row=2, values_only=True))
errs = [r for r in det if r[12] is None]
print('sin precio:', len(errs))
print(Counter((r[1], r[2], (r[16] or '')[:90]) for r in errs).most_common(40))
print('transportes:', Counter(r[13] for r in det if r[12]).most_common(10))
for r in wb['Matriz'].iter_rows(values_only=True):
    print(' | '.join('' if v is None else (f'{v:,.0f}' if isinstance(v, float) else str(v)) for v in r).replace('\n', ' '))
