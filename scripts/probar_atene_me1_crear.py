#!/usr/bin/env python3
"""SOLO SIMULA (no crea nada): qué haría el botón "Enviar a Atené" con una venta ME1 de ML
(corregir la importada, esperar, o crearla directo si Atené no la importó en HORAS_ESPERA_IMPORT h).
Uso: venv/bin/python scripts/probar_atene_me1_crear.py <venta_id> [venta_id ...]
"""
import json
import os
import sys

os.environ['CANNON_SIN_SCHEDULER'] = '1'
sys.path.insert(0, '/home/cannon/app')
import app as APP  # noqa: E402
import atene_api as A  # noqa: E402
import atene_flex as F  # noqa: E402

print(f"Atené: {F.ambiente().upper()} {A.base_url()} | depósito {A.warehouse_id()}")
with APP.app.app_context():
    for vid in [int(x) for x in sys.argv[1:]]:
        r = F.cargar_venta_me1(vid, origen='script', usuario='claude', simular=True)
        print(f"\n== venta {vid} →", {k: v for k, v in r.items() if k not in ('payload', 'productos')})
        if r.get('payload'):
            print(json.dumps(r['payload'], ensure_ascii=False, indent=1))
