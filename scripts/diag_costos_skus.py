#!/usr/bin/env python3
"""SOLO LECTURA: costo de compra (_build_precio_compra_map) de los SKUs pedidos.
Uso: venv/bin/python scripts/diag_costos_skus.py SKU [SKU ...]
"""
import os
import sys

os.environ['CANNON_SIN_SCHEDULER'] = '1'
sys.path.insert(0, '/home/cannon/app')
import app as APP  # noqa: E402

with APP.app.app_context():
    m = APP._build_precio_compra_map()
    print(f'{len(m)} SKUs con costo')
    if '--faltantes' in sys.argv:   # productos_base activos sin costo
        for r in APP.query_db("SELECT sku, tipo FROM productos_base WHERE activo=1 ORDER BY tipo, sku"):
            if not m.get(r['sku'].upper()):
                print(f"  sin costo: {r['sku']} ({r['tipo']})")
    for s in [a for a in sys.argv[1:] if not a.startswith('--')]:
        s = s.upper()
        print(f'{s:18} ${m.get(s, m.get(s.replace("_DEP", "").replace("_FULL", ""), 0)):,.0f}')
