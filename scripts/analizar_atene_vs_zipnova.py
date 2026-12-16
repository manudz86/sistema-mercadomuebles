#!/usr/bin/env python3
"""Compara el costo de envío al interior: Atené (servicio smart) vs Zipnova (la opción a domicilio más
barata), con los MISMOS bultos (los del cotizador de envíos del sistema) y el mismo valor declarado.
Solo cotiza: no crea envíos ni órdenes en ningún lado.
Uso: venv/bin/python scripts/analizar_atene_vs_zipnova.py [--prod] [--detalle]
     --prod: Atené producción (claves ATENE_PROD_* de config/.env); si no, staging (precios de prueba).
"""
import os
import sys

import requests
from dotenv import dotenv_values

os.environ['CANNON_SIN_SCHEDULER'] = '1'
sys.path.insert(0, '/home/cannon/app')
import app as APP  # noqa: E402

# SKU → valor declarado (precio de venta promedio de los últimos 45 días)
PRODUCTOS = {'CEX140': 450820, 'SEXP140': 830419, 'SREP160': 1059482, 'SEXP200': 1270779}
DESTINOS = [('8300', 'Neuquén', 'Neuquén'), ('9000', 'Comodoro Rivadavia', 'Chubut'),
            ('5000', 'Córdoba', 'Córdoba'), ('4000', 'San Miguel de Tucumán', 'Tucumán')]
SERVICIO = 'smart'
IVA_ATENE = 1.21   # Atené cotiza sin IVA (confirmado); Zipnova ya viene con IVA (price_incl_tax)
ORIGEN_CP = '1407'
# Cotización puntual: sku=SKU:valor_declarado  cp=CP:Ciudad:Provincia  (reemplazan las listas de arriba)
_sku = [a[4:] for a in sys.argv if a.startswith('sku=')]
_cp = [a[3:] for a in sys.argv if a.startswith('cp=')]
if _sku:
    PRODUCTOS = {s.split(':')[0]: int(s.split(':')[1]) for s in _sku}
    # sku=SKU:valor:cantidad → valor declarado TOTAL de las N unidades
    CANT = {s.split(':')[0]: int(s.split(':')[2]) for s in _sku if s.count(':') >= 2}
else:
    CANT = {}
if _cp:
    DESTINOS = [tuple(c.split(':', 2)) for c in _cp]
SERVICIO = next((a[5:] for a in sys.argv if a.startswith('serv=')), SERVICIO)   # serv=prime para AMBA

env = dotenv_values('/home/cannon/app/config/.env')
prod = '--prod' in sys.argv
detalle = '--detalle' in sys.argv
pre = 'ATENE_PROD_' if prod else 'ATENE_'
BASE = (env.get(f'{pre}BASE_URL') or '').rstrip('/')
r = requests.post(f'{BASE}/clients/oauth/token', timeout=30,
                  json={'email': env.get(f'{pre}EMAIL'), 'password': env.get(f'{pre}PASSWORD'),
                        'grant_type': 'password'})
if not r.ok or 'json' not in r.headers.get('content-type', ''):
    sys.exit(f'Atené {BASE}: login {r.status_code} — no se puede cotizar')
H_AT = {'Authorization': f"Bearer {r.json()['access_token']}", 'Accept': 'application/json'}
print(f"Atené: {'PRODUCCIÓN' if prod else 'STAGING (precios de prueba)'} {BASE} | servicio {SERVICIO}\n")


def fmt(x):
    return '—' if x is None else f"${x:,.0f}".replace(',', '.')


def cot_atene(bultos, declarado, cp):
    tot_g = sum(b['weight'] for b in bultos) or 1
    prods = [{'name': b['description'][:100], 'description': b['sku'], 'height': b['height'],
              'width': b['width'], 'length': b['length'], 'weight': round(b['weight'] / 1000, 3),
              'price': max(1, round(declarado * b['weight'] / tot_g)), 'quantity': 1, 'parts': 1}
             for b in bultos]
    body = {'order': {'packing_all_together': False},
            'shipment': {'shipping_method': 'normal', 'is_pre_agreed': False},
            'products': prods, 'origin': {'zip': ORIGEN_CP}, 'destination': {'zip': cp}}
    resp = requests.post(f'{BASE}/clients/v1/quotations', json=body, headers=H_AT, timeout=30)
    if resp.status_code != 200:
        return None, f'{resp.status_code} {resp.text[:120]}', None
    for s in resp.json().get('data') or []:
        if s.get('delivery_service') == SERVICIO:
            if not s.get('success'):
                return None, (s.get('error') or 'sin tarifa')[:120], None
            res = s['result']
            DIMS[cp] = res.get('dimensions') or {}
            return (float(res['costs']['total_price']) * IVA_ATENE, res['shipment'].get('delivery_date_text_tag', ''),
                    res['costs'])
    return None, f'no ofrece {SERVICIO}', None


def cot_zipnova(bultos, declarado, cp, ciudad, prov):
    payload = {'account_id': APP.ZIPNOVA_ACCOUNT_ID_ADM, 'origin_id': APP.ZIPNOVA_ORIGIN_ID_ADM,
               'declared_value': declarado,
               'destination': {'zipcode': cp, 'city': ciudad, 'state': prov},
               'items': [{k: b[k] for k in ('sku', 'description', 'weight', 'height', 'width', 'length')}
                         for b in bultos]}
    resp = requests.post(f'{APP.ZIPNOVA_BASE_URL_ADM}/shipments/quote', json=payload,
                         auth=APP._zipnova_auth_adm(), timeout=20)
    if resp.status_code != 200:
        return None, f'{resp.status_code} {resp.text[:120]}'
    res = resp.json().get('all_results') or resp.json().get('results') or []
    ops = []
    for o in res:
        st = o.get('service_type') or {}
        code = st.get('code', 'standard_delivery') if isinstance(st, dict) else str(st)
        if 'pickup' in code.lower():
            continue   # solo a domicilio, como Atené
        a = o.get('amounts') or {}
        precio = a.get('price_incl_tax') or a.get('price') or o.get('total_price') or o.get('price')
        if precio:
            dt = o.get('delivery_time') or {}
            ops.append((float(precio), (o.get('carrier') or {}).get('name') or '—',
                        str(dt.get('max') or dt.get('min') or '?')))
    if not ops:
        return None, 'sin opciones a domicilio'
    ops.sort()
    return ops[0][0], f'{ops[0][1]}, {ops[0][2]} días'


DIMS = {}
filas = []
vol = []   # cuadro de volumen / aforo por SKU (--volumen)
with APP.app.app_context():
    for sku, declarado in PRODUCTOS.items():
        bultos = APP._armar_bultos_cotizador([{'sku': sku, 'cantidad': CANT.get(sku, 1)}])
        DIMS.clear()
        if '--volumen' in sys.argv:
            cot_atene(bultos, declarado, DESTINOS[0][0])
            d = next(iter(DIMS.values()), {})
            m3 = sum(b['height'] * b['width'] * b['length'] for b in bultos) / 1e6
            vol.append((sku, len(bultos), sum(b['weight'] for b in bultos) / 1000, m3, d))
            continue
        kg = sum(b['weight'] for b in bultos) / 1000
        print(f"== {sku} | {len(bultos)} bulto(s), {kg:.1f} kg | declarado {fmt(declarado)}")
        for cp, ciudad, prov in DESTINOS:
            pa, info_a, costos = cot_atene(bultos, declarado, cp)
            pz, info_z = cot_zipnova(bultos, declarado, cp, ciudad, prov)
            dif = (f"{(pa - pz) / pz * 100:+.0f}%" if pa and pz else '')
            gana = ('Atené' if pa < pz else 'Zipnova') if pa and pz else ''
            filas.append((sku, cp, pa, pz))
            print(f"   {cp} {ciudad:<22} Atené {fmt(pa):>12}  Zipnova {fmt(pz):>12}  {dif:>6}  {gana:<8}"
                  f" | Z: {info_z} | A: {info_a}")
            if detalle and costos:
                print('        Atené costos:', {k: round(v) for k, v in costos.items() if v})
        print()

for sku, nb, kg, m3, d in vol:
    print(f"{sku:<8} bultos {nb} | real {kg:.1f} kg | volumen {m3:.3f} m³ | Atené: volumen {d.get('total_volume')} m³, "
          f"real {d.get('real_weight')} kg, aforado {d.get('gauging_weight')} kg, cobrado {d.get('final_weight')} kg, "
          f"constante {d.get('gauging_constant')} kg/m³")
    for b in APP._armar_bultos_cotizador([{'sku': sku, 'cantidad': 1}]) if '--detalle' in sys.argv else []:
        print(f"     - {b['description']}: {b['height']}x{b['width']}x{b['length']} cm, {b['weight'] / 1000:.1f} kg")

ok = [(a, z) for _, _, a, z in filas if a and z]
if ok:
    ta, tz = sum(a for a, _ in ok), sum(z for _, z in ok)
    print(f"Total {len(ok)} cotizaciones comparables: Atené {fmt(ta)} vs Zipnova {fmt(tz)} "
          f"({(ta - tz) / tz * 100:+.0f}%) | Atené más barato en {sum(a < z for a, z in ok)} de {len(ok)}")
