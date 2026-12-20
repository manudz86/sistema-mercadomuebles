#!/usr/bin/env python3
"""SOLO LECTURA: CPs de ventas marcadas Zippin (hoja 'Por CP' del Excel de analizar_envios_por_cp) que son del AMBA
(1000-1999) y NO están en CPS_FLETE_PROPIO: candidatos a que Zipnova los cotice con nuestro Flete Propio.
Uso: venv/bin/python scripts/diag_zippin_cps_amba.py <envios_por_cp.xlsx>
"""
import os
import sys

from openpyxl import load_workbook

os.environ['CANNON_SIN_SCHEDULER'] = '1'
sys.path.insert(0, '/home/cannon/app')
import app as APP  # noqa: E402

wb = load_workbook(sys.argv[1], read_only=True)
for r in wb['Por CP'].iter_rows(min_row=2, values_only=True):
    cp = str(r[2] or '')
    if cp.isdigit() and 1000 <= int(cp) <= 1999:
        print(f"{cp} {r[3]:<28} {r[1]:<14} envíos {r[4]} | en CPS_FLETE_PROPIO: {'sí' if cp in APP.CPS_FLETE_PROPIO else 'NO'}")
