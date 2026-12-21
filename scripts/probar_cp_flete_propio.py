#!/usr/bin/env python3
"""SOLO LECTURA: prueba _cp_tiene_flete_propio (tarifario de Flete Propio en Zipnova) contra la lista fija
CPS_FLETE_PROPIO. Sin argumentos: todos los CP de la lista + CP del AMBA que hoy salen Zippin.
Uso: venv/bin/python scripts/probar_cp_flete_propio.py [CP ...]
"""
import os
import sys
from concurrent.futures import ThreadPoolExecutor

os.environ['CANNON_SIN_SCHEDULER'] = '1'
sys.path.insert(0, '/home/cannon/app')
import app as APP  # noqa: E402

EXTRA = ['1660', '1748', '1620', '1902', '1625', '1900', '1629', '1633', '1859', '1833', '1814', '1887', '1853', '1896',
         '1884', '1628', '1901', '1885', '1746', '1925', '1904', '1619', '2000', '8000', '7600']
import time  # noqa: E402

# CP:Ciudad:Provincia (Zipnova pide ciudad y provincia, como en el import)
args = [a.split(':') for a in sys.argv[1:]] or [[c] for c in sorted(APP.CPS_FLETE_PROPIO) + EXTRA]
cps = [a[0] for a in args]
res = []
for a in args:   # de a uno y pausado: el límite de Zipnova es compartido con la tienda
    res.append(APP._cp_tiene_flete_propio(a[0], a[1] if len(a) > 1 else '', a[2] if len(a) > 2 else ''))
    time.sleep(1)
dif = 0
for cp, r in zip(cps, res):
    lista = cp in APP.CPS_FLETE_PROPIO
    if r != lista or len(cps) < 40:
        dif += r != lista
        print(f'{cp}: Zipnova Flete Propio={r} | lista fija={lista}{"  <-- DIFIERE" if r != lista else ""}')
print(f'{len(cps)} CP probados | difieren {dif} | Zipnova sin respuesta {sum(1 for r in res if r is None)}')
