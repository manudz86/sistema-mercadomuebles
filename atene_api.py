"""Cliente de la API de Clientes de Atené Logistic (/clients/v1) — envíos Flex.

Por ahora solo se usa desde scripts de prueba contra STAGING: las escrituras (crear orden,
cambiar estado) se niegan si ATENE_BASE_URL no es staging, salvo ATENE_PERMITIR_PROD=1.

Bultos: cada producto vendido se expande a sus componentes (productos_compuestos →
componentes → productos_base) y cada base de 140/150 de ancho va en 2 mitades (2 bultos
de ancho/2 y peso/2). Las medidas salen de productos_base (cm / gramos).
"""
import time
from collections import OrderedDict

import pymysql
import requests
from dotenv import dotenv_values

ENV_PATH = '/home/cannon/app/config/.env'
ANCHO_BASE_PARTIDA = 140          # bases de este ancho o más vienen en 2 mitades
_tok = {'v': None, 'exp': 0}


def _env():
    return dotenv_values(ENV_PATH)


def base_url():
    return (_env().get('ATENE_BASE_URL') or '').rstrip('/')


def es_staging():
    return 'staging' in base_url()


def _token(forzar=False):
    if not forzar and _tok['v'] and time.time() < _tok['exp']:
        return _tok['v']
    e = _env()
    r = requests.post(f'{base_url()}/clients/oauth/token', timeout=30,
                      json={'email': e.get('ATENE_EMAIL'), 'password': e.get('ATENE_PASSWORD'),
                            'grant_type': 'password'})
    r.raise_for_status()
    d = r.json()
    _tok['v'] = d['access_token']
    _tok['exp'] = time.time() + int(d.get('expires_in') or 86400) - 3600
    return _tok['v']


def req(metodo, path, escritura=False, **kw):
    """Llamada autenticada; reintenta una vez ante 401. Devuelve el Response."""
    if escritura and not es_staging() and _env().get('ATENE_PERMITIR_PROD') != '1':
        raise RuntimeError('Escritura en Atene fuera de staging bloqueada (ATENE_PERMITIR_PROD)')
    for intento in (0, 1):
        h = {'Authorization': f'Bearer {_token(forzar=intento == 1)}', 'Accept': 'application/json'}
        r = requests.request(metodo, f'{base_url()}{path}', headers=h, timeout=60, **kw)
        if r.status_code != 401:
            return r
    return r


# ---------------------------------------------------------------- datos locales
def _db():
    e = _env()
    return pymysql.connect(host=e.get('DB_HOST', 'localhost'), user=e.get('DB_RO_USER'),
                           password=e.get('DB_RO_PASSWORD', ''), port=int(e.get('DB_PORT') or 3306),
                           database=e.get('DB_NAME', 'inventario_cannon'),
                           cursorclass=pymysql.cursors.DictCursor)


def _bultos_de_base(pb):
    """Bultos físicos de un productos_base: [(nombre, alto, ancho, largo, kg)]."""
    alto, ancho, largo = pb['alto_cm'], pb['ancho_cm'], pb['largo_cm']
    if not (alto and ancho and largo and pb['peso_gramos']):
        raise ValueError(f"{pb['sku']}: faltan medidas o peso en productos_base")
    kg = pb['peso_gramos'] / 1000
    if pb['tipo'] == 'base' and ancho >= ANCHO_BASE_PARTIDA:
        mitad = f"{pb['nombre']} (mitad)"
        return [(mitad, alto, ancho / 2, largo, kg / 2)] * 2
    return [(pb['nombre'], alto, ancho, largo, kg)]


def bultos_de_venta(venta_id, cur=None):
    """Lista de productos para Atene, uno por tipo de bulto (parts=1, packing separado).
    El valor declarado de cada línea se reparte entre sus bultos por peso."""
    cur = cur or _db().cursor()
    cur.execute("SELECT sku, cantidad, precio_unitario FROM items_venta WHERE venta_id=%s", (venta_id,))
    items = cur.fetchall()
    if not items:
        raise ValueError(f'venta {venta_id} sin items')
    agrup = OrderedDict()
    for it in items:
        sku = it['sku'].upper()
        cur.execute("SELECT c.cantidad_necesaria cant, pb.* FROM productos_compuestos pc "
                    "JOIN componentes c ON c.producto_compuesto_id=pc.id "
                    "JOIN productos_base pb ON pb.id=c.producto_base_id WHERE pc.sku=%s", (sku,))
        comps = cur.fetchall()
        if not comps:
            cur.execute("SELECT 1 cant, pb.* FROM productos_base pb WHERE pb.sku=%s", (sku,))
            comps = cur.fetchall()
        if not comps:
            raise ValueError(f'{sku}: no está en productos_base ni productos_compuestos')
        bultos = []                                   # bultos de UNA unidad vendida
        for pb in comps:
            for b in _bultos_de_base(pb):
                bultos += [(pb['sku'],) + b] * int(pb['cant'] or 1)
        kg_tot = sum(b[5] for b in bultos) or 1
        for sku_b, nombre, alto, ancho, largo, kg in bultos:
            precio = max(1, round(float(it['precio_unitario']) * kg / kg_tot))
            k = (sku_b, nombre, alto, ancho, largo, kg)
            if k not in agrup:
                agrup[k] = {'name': nombre[:100], 'description': f'{sku_b} (venta {sku})',
                            'height': alto, 'width': ancho, 'length': largo,
                            'weight': round(kg, 2), 'price': 0, 'quantity': 0, 'parts': 1}
            agrup[k]['quantity'] += int(it['cantidad'])
            agrup[k]['price'] = max(agrup[k]['price'], precio)
    return list(agrup.values())


def destino_desde_ml(shipment, venta, anonimizar=False):
    """destination de Atene a partir de /shipments/{id} de ML + datos de la venta."""
    a = shipment.get('receiver_address') or {}
    tel = ''.join(ch for ch in (venta.get('telefono_cliente') or '') if ch.isdigit())
    d = {
        'name': a.get('receiver_name') or venta['nombre_cliente'],
        'email': venta.get('email_cliente') or 'sin-email@mercadomuebles.com.ar',
        'street': a.get('street_name') or '',
        'number': a.get('street_number') or 'S/N',
        'city': (a.get('city') or {}).get('name') or '',
        'locality': (a.get('neighborhood') or {}).get('name') or (a.get('city') or {}).get('name') or '',
        'province': (a.get('state') or {}).get('name') or '',
        'zip': a.get('zip_code') or '',
    }
    if tel:
        d['phone'] = tel[-10:]
    if a.get('intersection'):
        d['between_streets'] = str(a['intersection'])[:100]
    if anonimizar:
        d.update(name='PRUEBA Cannon', email='prueba@mercadomuebles.com.ar', phone='1100000000')
    return d


def armar_orden_flex(venta, shipment, productos, warehouse_id, servicio='priority', anonimizar=False):
    a = shipment.get('receiver_address') or {}
    detalle = [f"ML Flex envío {shipment.get('id')}"]
    if a.get('comment'):
        detalle.append(f"Ref.: {a['comment']}")
    return {
        'order': {'warehouse_id': int(warehouse_id), 'sale_number': venta['numero_venta'],
                  'packing_all_together': False,
                  'destination_type': 'comercial' if a.get('delivery_preference') == 'business'
                  else 'residencial',
                  'detail': ' | '.join(detalle)[:500]},
        'shipment': {'shipping_method': 'normal', 'delivery_service': servicio, 'is_pre_agreed': False},
        'destination': destino_desde_ml(shipment, venta, anonimizar),
        'products': productos,
    }


# ---------------------------------------------------------------- operaciones
def crear_orden(payload):
    return req('POST', '/clients/v1/orders', escritura=True, json=payload)


def ver_orden(order_id):
    return req('GET', f'/clients/v1/normal_orders/{order_id}')


def buscar_por_venta(numero_venta):
    return req('GET', '/clients/v1/orders', params={'by_sale_number_like': numero_venta})


def cambiar_estado(order_id, estado, subestado=None):
    body = {'order': {'status': estado}}
    if subestado:
        body['order']['substatus'] = subestado
    return req('PUT', f'/clients/v1/order_statuses/{order_id}', escritura=True, json=body)


def etiqueta_pdf(order_ids, formato='small_thermal'):
    return req('POST', '/clients/v1/normal_order_labels', escritura=True,
               json={'normal_order_label': {'order_ids': list(order_ids), 'one_per_page': True,
                                            'remove_product': False, 'label_format': formato}})
