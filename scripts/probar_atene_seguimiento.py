#!/usr/bin/env python3
"""SOLO SIMULA (no escribe nada): qué haría el seguimiento de estados Atené → nosotros
(atene_flex.seguimiento_atene) con las órdenes actuales. Lista además el estado de cada una.
Uso: venv/bin/python scripts/probar_atene_seguimiento.py
"""
import os
import sys

os.environ['CANNON_SIN_SCHEDULER'] = '1'
sys.path.insert(0, '/home/cannon/app')
import app as APP  # noqa: E402
import atene_api as A  # noqa: E402
import atene_flex as F  # noqa: E402

print(f"Atené: {F.ambiente().upper()} {A.base_url()}")
with APP.app.app_context():
    for f in APP.query_db("SELECT a.venta_id, a.numero_venta, a.servicio, a.atene_order_id, a.estado_atene, "
                          "v.estado_entrega FROM atene_envios a JOIN ventas v ON v.id=a.venta_id "
                          "WHERE a.ambiente=%s AND a.atene_order_id IS NOT NULL ORDER BY a.id", (F.ambiente(),)):
        d = A.ver_orden(f['atene_order_id']).json().get('data') or {}
        st = d.get('status') if isinstance(d.get('status'), dict) else {'status': d.get('status')}
        print(f"  {f['numero_venta']:22} {f['servicio']:12} orden {f['atene_order_id']} | Atené "
              f"{st.get('status')} \"{st.get('status_name')}\" stage={d.get('delivery_stage')} | guardado "
              f"{f['estado_atene']} | sistema {f['estado_entrega']}")
    r = F.seguimiento_atene(simular=True)
    print('\nHaría:')
    for x in r['detalle'] or ['(nada)']:
        print('  -', x)
