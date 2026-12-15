#!/usr/bin/env python3
"""SOLO LECTURA: bultos y valor declarado (costo) que se mandarían a Atené para cada venta, vs el
precio de venta. Con sn=<ID de envío> muestra además qué orden ME1 encuentra orden_me1.
Uso: venv/bin/python scripts/probar_atene_bultos.py <venta_id> [...] [sn=48715321227]
"""
import os
import sys

os.environ['CANNON_SIN_SCHEDULER'] = '1'
sys.path.insert(0, '/home/cannon/app')
import app as APP  # noqa: E402
import atene_api as A  # noqa: E402
import atene_flex as F  # noqa: E402

with APP.app.app_context():
    for a in sys.argv[1:]:
        if a.startswith('sn='):
            o = F.orden_me1(a[3:])
            print(f"orden_me1({a[3:]}) →", o and f"{o['id']} {o.get('delivery_service')} {o.get('source_platform')}")
            continue
        vid = int(a)
        v = APP.query_one("SELECT numero_venta, importe_total FROM ventas WHERE id=%s", (vid,))
        items = APP.query_db("SELECT sku, cantidad, precio_unitario FROM items_venta WHERE venta_id=%s", (vid,))
        print(f"\n== {vid} {v['numero_venta']} | venta ${float(v['importe_total']):,.0f} | "
              + ', '.join(f"{i['cantidad']}× {i['sku']} ${float(i['precio_unitario']):,.0f}" for i in items))
        tot = 0
        for p in A.bultos_de_venta(vid):
            tot += p['price'] * p['quantity']
            print(f"   {p['quantity']}× {p['description']:38} declarado ${p['price']:>10,.0f}")
        print(f"   total declarado ${tot:,.0f}")
