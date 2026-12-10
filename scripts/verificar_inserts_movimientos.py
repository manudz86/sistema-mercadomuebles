#!/usr/bin/env python3
"""Chequeo estático (no toca la DB): en cada cursor.execute(...) de app.py que hace
INSERT INTO <tabla>, compara cantidad de columnas, de %s y de elementos de la tupla.
Uso: venv/bin/python scripts/verificar_inserts_movimientos.py [tabla=movimientos_stock]
"""
import ast
import re
import sys

tabla = sys.argv[1] if len(sys.argv) > 1 else 'movimientos_stock'
src = open('/home/cannon/app/app.py', encoding='utf-8').read()
mal = 0
n = 0
for nodo in ast.walk(ast.parse(src)):
    if not (isinstance(nodo, ast.Call) and getattr(nodo.func, 'attr', '') == 'execute' and nodo.args):
        continue
    sql = nodo.args[0]
    if not (isinstance(sql, ast.Constant) and isinstance(sql.value, str) and f'INSERT INTO {tabla}' in sql.value):
        continue
    n += 1
    cols = re.search(r'\(([^)]*)\)\s*VALUES', sql.value, re.S).group(1).split(',')
    vals = re.search(r'VALUES\s*\((.*)\)', sql.value, re.S).group(1).split(',')
    ph = sql.value.count('%s')
    tup = len(nodo.args[1].elts) if len(nodo.args) > 1 and isinstance(nodo.args[1], ast.Tuple) else None
    ok = len(cols) == len(vals) and tup == ph
    mal += not ok
    print(f"{'OK ' if ok else 'MAL'} L{nodo.lineno}: columnas={len(cols)} valores={len(vals)} %s={ph} tupla={tup}")
print(f'{n} inserts, {mal} con problemas')
sys.exit(1 if mal else 0)
