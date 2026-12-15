#!/usr/bin/env python3
"""SOLO LECTURA: órdenes de Atené (ambiente de config/.env) cuyo sale_number contiene el texto dado.
Uso: venv/bin/python scripts/diag_atene_buscar.py <sale_number> [...]
"""
import os
import sys

os.environ['CANNON_SIN_SCHEDULER'] = '1'
sys.path.insert(0, '/home/cannon/app')
import atene_api as A  # noqa: E402

for sn in sys.argv[1:]:
    r = A.buscar_por_venta(sn)
    for o in r.json().get('data') or []:
        st = o.get('status') if isinstance(o.get('status'), dict) else {'status': o.get('status')}
        print(f"{sn}: orden {o.get('id')} | sale_number {o.get('sale_number')} | servicio {o.get('delivery_service')} "
              f"| origen {o.get('source_platform')} | {st.get('status')} \"{st.get('status_name')}\" "
              f"| stage {o.get('delivery_stage')}")
