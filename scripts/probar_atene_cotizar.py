#!/usr/bin/env python3
"""Cotiza en Atene (STAGING, no crea órdenes) un SKU de productos_base a un CP destino.
Uso: venv/bin/python scripts/probar_atene_cotizar.py <SKU> <CP_destino> [cantidad=1]
"""
import json
import sys

import pymysql
import requests
from dotenv import dotenv_values

sku, cp = sys.argv[1].upper(), sys.argv[2]
cant = int(sys.argv[3]) if len(sys.argv) > 3 else 1
env = dotenv_values('/home/cannon/app/config/.env')
BASE = env['ATENE_BASE_URL'].rstrip('/')
db = pymysql.connect(host=env.get('DB_HOST', 'localhost'), user=env.get('DB_RO_USER'),
                     password=env.get('DB_RO_PASSWORD', ''), port=int(env.get('DB_PORT') or 3306),
                     database=env.get('DB_NAME', 'inventario_cannon'), cursorclass=pymysql.cursors.DictCursor)
cur = db.cursor()
cur.execute("SELECT sku, nombre, alto_cm, ancho_cm, largo_cm, peso_gramos FROM productos_base WHERE sku=%s", (sku,))
p = cur.fetchone()
if not p:
    sys.exit(f'SKU {sku} no está en productos_base')
peso = (p['peso_gramos'] or 0) / 1000 or 20.0   # sin peso cargado: 20 kg de prueba
tok = requests.post(f'{BASE}/clients/oauth/token', timeout=30,
                    json={'email': env['ATENE_EMAIL'], 'password': env['ATENE_PASSWORD'],
                          'grant_type': 'password'}).json()['access_token']
body = {
    'order': {'packing_all_together': False},
    'shipment': {'shipping_method': 'normal', 'is_pre_agreed': False},
    'products': [{'name': p['nombre'], 'description': p['sku'], 'height': p['alto_cm'], 'width': p['ancho_cm'],
                  'length': p['largo_cm'], 'weight': peso, 'price': 500000, 'quantity': cant, 'parts': 1}],
    'origin': {'zip': '1407'},
    'destination': {'zip': cp},
}
print(f"{p['sku']} {p['nombre']} {p['alto_cm']}x{p['ancho_cm']}x{p['largo_cm']} {peso}kg x{cant} → CP {cp}")
r = requests.post(f'{BASE}/clients/v1/quotations', json=body, timeout=30,
                  headers={'Authorization': f'Bearer {tok}'})
print(r.status_code)
print(json.dumps(r.json() if r.headers.get('content-type', '').startswith('application/json') else r.text,
                 ensure_ascii=False, indent=1)[:4000])
