#!/usr/bin/env python3
"""Genera (sin servidor ni login) los PDF de lista de precios y de costos con el código en disco,
y muestra los valores de las columnas pedidas. Solo lectura.
Uso: venv/bin/python scripts/probar_lista_pdf.py <carpeta_salida> [SKU_PREFIJO ...]
"""
import os
import sys

os.environ['CANNON_SIN_SCHEDULER'] = '1'
sys.path.insert(0, '/home/cannon/app')
import app as APP  # noqa: E402

out = sys.argv[1]
prefijos = sys.argv[2:] or ['CEXP', 'CEXEP', 'SEXP', 'SEXEP']
for nombre, fn, titulo in (('lista_precios', APP._build_precio_costos_map, 'LISTA CANNON / CONTADO'),
                           ('lista_costos', APP._build_precio_compra_map, 'LISTA DE COSTOS — INTERNA')):
    with APP.app.test_request_context('/'):
        mapa = fn()
        pdf = APP._generar_pdf_lista(mapa, titulo, mostrar_pie_envios=(nombre == 'lista_precios'))
    ruta = os.path.join(out, nombre + '.pdf')
    open(ruta, 'wb').write(pdf.read())
    print('→', ruta)
    for p in prefijos:
        vals = {k: int(v) for k, v in sorted(mapa.items()) if k.startswith(p) and k[len(p):].isdigit()}
        print(f'   {p}: {vals}')
