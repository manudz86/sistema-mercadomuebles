#!/usr/bin/env python3
"""Solo lectura: corre obtener_datos_ml_batch (lo que usa /buscar-sku-ml) para los MLAs
activos de un SKU y muestra título, stock, estado, precio y tipo.
Uso: venv/bin/python scripts/probar_datos_ml_batch.py <SKU>
"""
import os
import sys

os.environ['CANNON_SIN_SCHEDULER'] = '1'
sys.path.insert(0, '/home/cannon/app')
import app as APP  # noqa: E402

sku = sys.argv[1].upper()
with APP.app.app_context():
    mlas = [r['mla_id'] for r in APP.query_db(
        "SELECT mla_id FROM sku_mla_mapeo WHERE sku = %s AND activo = TRUE", (sku,))]
    tok = APP.cargar_ml_token()
    datos = APP.obtener_datos_ml_batch(mlas, tok)
for m in mlas:
    d = datos.get(m, {})
    print(m, '|', (d.get('titulo') or '')[:50], '|', d.get('stock'), '|', d.get('status_raw'),
          '|', d.get('precio'), '|', d.get('listing_type'))
