#!/usr/bin/env python3
"""SOLO LECTURA: qué orden devuelve atene_api.ordenes_me1() (la que usa el botón de etiqueta) para un envío ME1.
Uso: venv/bin/python scripts/diag_atene_me1_orden.py <shipment_id> [...]
"""
import os
import sys

os.environ['CANNON_SIN_SCHEDULER'] = '1'
sys.path.insert(0, '/home/cannon/app')
import atene_api as A  # noqa: E402

d = A.ordenes_me1(ttl=0)
for sn in sys.argv[1:]:
    o = d.get(sn)
    st = (o or {}).get('status')
    st = st.get('status') if isinstance(st, dict) else st
    print(sn, '→', None if not o else f"orden {o.get('id')} servicio {o.get('delivery_service')} estado {st} stage {o.get('delivery_stage')}")
