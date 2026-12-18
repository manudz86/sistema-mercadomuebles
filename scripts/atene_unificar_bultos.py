#!/usr/bin/env python3
"""ESCRIBE EN ATENÉ (con --ok): reemplaza los bultos de una orden por UN solo bulto con las medidas dadas
(p. ej. colchón enrollado con las almohadas adentro de la caja). Peso y valor declarado = suma de los
bultos que arma bultos_de_venta. Solo sirve mientras la orden no fue retirada (PUT order_products, doc 4.8 bis).
Uso: venv/bin/python scripts/atene_unificar_bultos.py <venta_id> <largo> <ancho> <alto> [--ok]
"""
import json
import os
import sys

os.environ['CANNON_SIN_SCHEDULER'] = '1'
sys.path.insert(0, '/home/cannon/app')
import app as APP  # noqa: E402
import atene_api as A  # noqa: E402


def main():
    a = [x for x in sys.argv[1:] if not x.startswith('--')]
    if len(a) != 4:
        print(__doc__)
        return 1
    vid, largo, ancho, alto = int(a[0]), int(a[1]), int(a[2]), int(a[3])
    with APP.app.app_context():
        r = APP.query_one("SELECT sale_number, atene_order_id FROM atene_envios WHERE venta_id=%s ORDER BY id DESC LIMIT 1", (vid,))
        if not r:
            print('la venta no tiene envío en atene_envios')
            return 1
        sn = r['sale_number']
        prods = A.bultos_de_venta(vid)
        uno = {'name': ' + '.join(f"{p['quantity']}x {p['name']}" for p in prods)[:100],
               'description': f'Bulto único (venta {vid})', 'height': alto, 'width': ancho, 'length': largo,
               'weight': round(sum(p['weight'] * p['quantity'] for p in prods), 3),
               'price': round(sum(p['price'] * p['quantity'] for p in prods)), 'quantity': 1, 'parts': 1}
        print(f"orden {r['atene_order_id']} sale_number {sn}: {sum(p['quantity'] for p in prods)} bultos → 1")
        print(json.dumps(uno, ensure_ascii=False))
        if '--ok' not in sys.argv:
            print('SIMULACIÓN (agregar --ok para mandar)')
            return 0
        resp = A.corregir_productos(sn, [uno])
        d = resp.json() if resp.headers.get('content-type', '').startswith('application/json') else {}
        n = d.get('data') or {}
        print(resp.status_code, 'orden', n.get('id'), '| bultos', n.get('total_pieces'), '| precio', n.get('total_price'))
        if resp.status_code != 200:
            print(resp.text[:800])
            return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
