#!/usr/bin/env python3
"""SOLO LECTURA: compara los bultos de atene_api con los del cotizador de envíos
(_armar_bultos_cotizador de app.py) para cada SKU activo (compuestos + productos_base).
Uso: venv/bin/python scripts/verificar_atene_bultos_vs_cotizador.py [SKU ...]
"""
import os
import sys
from collections import Counter

os.environ['CANNON_SIN_SCHEDULER'] = '1'
sys.path.insert(0, '/home/cannon/app')
import app as APP  # noqa: E402
import atene_api as A  # noqa: E402


class _CurFalso:
    """Cursor que simula items_venta con un único SKU y delega lo demás a la DB real."""
    def __init__(self, cur, sku):
        self.cur, self.sku, self.fake = cur, sku, False

    def execute(self, sql, params=None):
        if 'FROM items_venta' in sql:
            self.fake = True
            return
        self.fake = False
        self.cur.execute(sql, params)

    def fetchall(self):
        return [{'sku': self.sku, 'cantidad': 1, 'precio_unitario': 100000}] if self.fake else self.cur.fetchall()

    def fetchone(self):
        return self.cur.fetchone()


cur = A._db().cursor()
if len(sys.argv) > 1:
    skus = [s.upper() for s in sys.argv[1:]]
else:
    cur.execute("SELECT sku FROM productos_compuestos WHERE activo=1 UNION "
                "SELECT sku FROM productos_base WHERE activo=1 AND tipo IN ('colchon','base','almohada')")
    skus = [r['sku'] for r in cur.fetchall()]
ok = mal = 0
for sku in skus:
    cot = Counter((b['height'], b['width'], b['length'], int(b['weight'])) for b in APP._armar_bultos_cotizador([{'sku': sku, 'cantidad': 1}]))
    try:
        at = Counter()
        for p in A.bultos_de_venta(0, _CurFalso(cur, sku)):
            at[(p['height'], p['width'], p['length'], int(round(p['weight'] * 1000)))] += p['quantity']
    except ValueError as e:
        at = Counter({str(e): 1})
    if cot == at:
        ok += 1
        if len(sys.argv) > 1:
            print(f'{sku}: OK {sum(at.values())} bultos {dict(at)}')
    else:
        mal += 1
        print(f'{sku}: DISTINTO\n  cotizador {dict(cot)}\n  atene     {dict(at)}')
print(f'\n{ok} iguales, {mal} distintos (de {len(skus)})')
