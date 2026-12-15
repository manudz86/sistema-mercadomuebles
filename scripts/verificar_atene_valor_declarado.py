#!/usr/bin/env python3
"""SOLO LECTURA: valor declarado que tiene Atené en cada orden nuestra (suma price × quantity de sus
productos) vs el importe de la venta, y el seguro que cobra si lo informa.
Uso: venv/bin/python scripts/verificar_atene_valor_declarado.py
"""
import os
import sys

os.environ['CANNON_SIN_SCHEDULER'] = '1'
sys.path.insert(0, '/home/cannon/app')
import app as APP  # noqa: E402
import atene_api as A  # noqa: E402
import atene_flex as F  # noqa: E402

with APP.app.app_context():
    for f in APP.query_db("SELECT a.numero_venta, a.servicio, a.atene_order_id, v.importe_total, v.costo_flete "
                          "FROM atene_envios a JOIN ventas v ON v.id=a.venta_id WHERE a.ambiente=%s "
                          "AND a.atene_order_id IS NOT NULL ORDER BY a.id", (F.ambiente(),)):
        d = A.ver_orden(f['atene_order_id']).json().get('data') or {}
        prods = d.get('products') or []
        decl = sum(float(p.get('price') or 0) * int(p.get('quantity') or 1) for p in prods)
        venta = float(f['importe_total'] or 0) - float(f['costo_flete'] or 0)
        seg = {k: v for k, v in d.items() if 'insur' in k or 'declared' in k}
        print(f"{f['numero_venta']:22} {f['servicio']:12} orden {f['atene_order_id']} | declarado Atené "
              f"${decl:,.0f} | productos venta ${venta:,.0f} | {len(prods)} prod | {seg or ''}")
