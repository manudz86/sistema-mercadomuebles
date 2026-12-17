"""Cliente de la API de Clientes de Atené Logistic (/clients/v1) — envíos Flex.

Por ahora solo se usa desde scripts de prueba contra STAGING: las escrituras (crear orden,
cambiar estado) se niegan si ATENE_BASE_URL no es staging, salvo ATENE_PERMITIR_PROD=1.

Bultos: misma lógica que el cotizador de envíos (_armar_bultos_cotizador en app.py /
armar_bultos_zipnova en tienda_bp): cada sommier se expande a sus componentes (una base o
colchón por bulto, según cantidad_necesaria), las almohadas incluidas en un combo no son
bulto propio sino que suman peso a un único bulto "Patas y accesorios" (30x20x10, 1 kg por
sommier). Medidas y pesos de productos_base (cm / gramos), con los mismos defaults.
"""
import threading
import time
from collections import OrderedDict

import pymysql
import requests
from dotenv import dotenv_values

ENV_PATH = '/home/cannon/app/config/.env'
PATAS_PESO_G = 1000               # = ZIPNOVA_PATAS_PESO del cotizador
IVA = 1.21                        # valor declarado = costo de compra + IVA
PATAS_PCT_BASE = 0.05            # valor declarado de patas = 5% del costo de cada base (se descuenta a la base)
SKUS_ALMOHADA = {'CLASICA', 'SUBLIME', 'CERVICAL', 'RENOVATION', 'PLATINO', 'DORAL', 'DUAL',
                 'EXCLUSIVE', 'TRIANGULO', 'TRIANGULOX2', 'CONTOUR'}   # = cotizador
_tok = {'v': None, 'exp': 0, 'refresh': None}
# Estados de ML (shipment.status) → Atene acepta los de ML tal cual (doc 5.3); se mandan así.
ESTADOS_ML_OK = {'to_be_agreed', 'pending', 'handling', 'ready_to_ship', 'shipped', 'first_visited',
                 'rescheduled_by_meli', 'delivered', 'not_delivered', 'cancelled'}


def _env():
    """config/.env. Con ATENE_USAR_PROD=1 el sistema trabaja contra Atené producción: base/usuario/
    clave salen de ATENE_PROD_* (las ATENE_* de staging quedan guardadas para volver)."""
    e = dict(dotenv_values(ENV_PATH))
    if e.get('ATENE_USAR_PROD') == '1':
        for k in ('BASE_URL', 'EMAIL', 'PASSWORD'):
            e[f'ATENE_{k}'] = e.get(f'ATENE_PROD_{k}')
    return e


def base_url():
    return (_env().get('ATENE_BASE_URL') or '').rstrip('/')


def es_staging():
    return 'staging' in base_url()


def _token(forzar=False):
    if _tok.get('base') != base_url():   # cambió de ambiente: el token del otro no sirve
        _tok.update(v=None, exp=0, refresh=None, base=base_url())
    if not forzar and _tok['v'] and time.time() < _tok['exp']:
        return _tok['v']
    r = None
    if _tok['refresh']:   # renovar sin contraseña; cada refresh_token sirve UNA vez (doc sección 2)
        r = requests.post(f'{base_url()}/clients/oauth/token', timeout=30,
                          json={'grant_type': 'refresh_token', 'refresh_token': _tok['refresh']})
        _tok['refresh'] = None
    if r is None or r.status_code != 200:   # sin refresh o falló (400) → login con usuario/clave
        e = _env()
        r = requests.post(f'{base_url()}/clients/oauth/token', timeout=30,
                          json={'email': e.get('ATENE_EMAIL'), 'password': e.get('ATENE_PASSWORD'),
                                'grant_type': 'password'})
    r.raise_for_status()
    d = r.json()
    _tok['refresh'] = d.get('refresh_token')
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


def bultos_de_venta(venta_id, cur=None):
    """Lista de productos para Atene, uno por tipo de bulto (parts=1, packing separado).
    Bultos = los del cotizador de envíos. Valor declarado = COSTO de compra + IVA (lista Cannon, el mismo
    de _build_precio_compra_map) de cada bulto; el bulto de patas declara PATAS_PCT_BASE del costo de
    cada base (se le descuenta a la base) + el costo de las almohadas del combo. Si un SKU no tiene
    costo cargado se usa, para ese bulto, el precio de venta repartido por peso (como antes)."""
    cur = cur or _db().cursor()
    try:
        from app import _build_precio_compra_map
        _cmap = _build_precio_compra_map() or {}
    except Exception:
        _cmap = {}

    def _costo(s):   # costo de lista Cannon es neto (sin IVA): se declara con IVA
        s = (s or '').upper()
        return float(_cmap.get(s) or _cmap.get(s.replace('_DEP', '').replace('_FULL', '')) or 0) * IVA
    cur.execute("SELECT sku, cantidad, precio_unitario FROM items_venta WHERE venta_id=%s", (venta_id,))
    items = cur.fetchall()
    if not items:
        raise ValueError(f'venta {venta_id} sin items')
    agrup = OrderedDict()
    patas_g, patas_precio = 0, 0

    def _sumar(sku_b, nombre, alto, ancho, largo, gramos, precio, sku_venta):
        k = (sku_b, alto, ancho, largo, gramos)
        if k not in agrup:
            agrup[k] = {'name': nombre[:100], 'description': f'{sku_b} (venta {sku_venta})',
                        'height': alto, 'width': ancho, 'length': largo,
                        'weight': round(gramos / 1000, 3), 'price': 0, 'quantity': 0, 'parts': 1}
        agrup[k]['quantity'] += 1
        agrup[k]['price'] = max(agrup[k]['price'], max(1, round(precio)))

    for it in items:
        sku = it['sku'].strip().upper()
        cur.execute("SELECT c.cantidad_necesaria cant, pb.* FROM productos_compuestos pc "
                    "JOIN componentes c ON c.producto_compuesto_id=pc.id "
                    "JOIN productos_base pb ON pb.id=c.producto_base_id WHERE pc.sku=%s", (sku,))
        comps = cur.fetchall()
        for _ in range(int(it['cantidad'])):
            if comps:                                 # sommier / combo
                fisicos, extra_g, almos = [], PATAS_PESO_G, []
                for c in comps:
                    cant = int(c['cant'] or 1)
                    if c['sku'] in SKUS_ALMOHADA:
                        extra_g += (c['peso_gramos'] or 0) * cant
                        almos += [(c['sku'], (c['peso_gramos'] or 0) * cant, cant)]
                        continue
                    alto_def = 21 if c['sku'].startswith('BASE_') else 27
                    fisicos += [(c['sku'], c['nombre'], c['alto_cm'] or alto_def, c['ancho_cm'] or 100,
                                 c['largo_cm'] or 190, max(10, c['peso_gramos'] or 20000))] * cant
                tot_g = sum(f[5] for f in fisicos) + extra_g
                pv = float(it['precio_unitario'])
                for f in fisicos:
                    cst = _costo(f[0])
                    if cst and f[0].startswith('BASE_'):        # parte de la base va al bulto de patas
                        patas_precio += cst * PATAS_PCT_BASE
                        cst *= 1 - PATAS_PCT_BASE
                    _sumar(*f, cst or pv * f[5] / tot_g, sku)
                patas_g += extra_g
                for a_sku, a_g, a_cant in almos:
                    patas_precio += _costo(a_sku) * a_cant or pv * a_g / tot_g
                if not any(f[0].startswith('BASE_') and _costo(f[0]) for f in fisicos):
                    patas_precio += pv * PATAS_PESO_G / tot_g   # patas sin base con costo: como antes
            else:                                     # colchón o producto simple
                cur.execute("SELECT sku, nombre, alto_cm, ancho_cm, largo_cm, peso_gramos "
                            "FROM productos_base WHERE sku=%s", (sku,))
                pb = cur.fetchone()
                if not pb:
                    raise ValueError(f'{sku}: no está en productos_base ni productos_compuestos')
                _sumar(pb['sku'], pb['nombre'], pb['alto_cm'] or 27, pb['ancho_cm'] or 100,
                       pb['largo_cm'] or 190, max(10, pb['peso_gramos'] or 20000),
                       _costo(pb['sku']) or float(it['precio_unitario']), sku)
    if patas_g:
        _sumar('PATAS', 'Patas y accesorios', 30, 20, 10, max(10, int(patas_g)), patas_precio, 'sommier')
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


def sale_number_ml(numero_venta):
    """sale_number para Atene = número de venta de ML, sin nuestro prefijo 'ML-' (doc 5.1)."""
    return numero_venta[3:] if numero_venta.startswith('ML-') else numero_venta


def armar_orden_flex(venta, shipment, productos, warehouse_id, servicio='flex_select', anonimizar=False,
                     etiqueta_b64=None):
    """Orden FlexSelect (doc sección 5). etiqueta_b64 = PDF de la etiqueta de ML en base64 (opcional)."""
    a = shipment.get('receiver_address') or {}
    detalle = [f"ML Flex envío {shipment.get('id')}"]
    if a.get('comment'):
        detalle.append(f"Ref.: {a['comment']}")
    orden = {'warehouse_id': int(warehouse_id), 'sale_number': sale_number_ml(venta['numero_venta']),
             'packing_all_together': False,
             'destination_type': 'comercial' if a.get('delivery_preference') == 'business'
             else 'residencial',
             'detail': ' | '.join(detalle)[:150]}   # "Aclaraciones": máx 150 (422 si no; no está en la doc)
    if etiqueta_b64 and servicio == 'flex_select':
        orden['external_label_base64'] = etiqueta_b64
    return {
        'order': orden,
        'shipment': {'shipping_method': 'normal', 'delivery_service': servicio, 'is_pre_agreed': False},
        'destination': destino_desde_ml(shipment, venta, anonimizar),
        'products': productos,
    }


# ------------------------------------------------- ventas propias (tienda web / manuales)
SERVICIO_PROPIO = 'prime'          # flete propio no-ML; a confirmar con Atené
SERVICIO_ME1 = 'me1'               # flete propio de ML: Atené la importa sola (sale_number = ID de envío).
                                   # Es nuestra marca en atene_envios.servicio; en Atené el servicio es otro:


def servicio_me1_atene():
    """Servicio con el que Atené guarda las ME1 que importa de ML: 'me1' (staging y producción,
    visto en prod el 15/12/2026 con la orden 225901)."""
    return SERVICIO_ME1


def servicio_crear_me1():
    """Servicio con el que CREAMOS nosotros una ME1 que Atené no importó: en producción no tenemos 'me1'
    habilitado para crear → 'prime'."""
    return SERVICIO_ME1 if es_staging() else SERVICIO_PROPIO


def ordenes_me1(ttl=60):
    """{sale_number: orden} de las ME1: las importadas de ML (me1) y las que creamos nosotros (prime con
    sale_number = ID de envío). Si hay de las dos, gana la importada."""
    d = dict(ordenes_cargadas(servicio_crear_me1(), ttl=ttl)) if servicio_crear_me1() != SERVICIO_ME1 else {}
    d.update(ordenes_cargadas(SERVICIO_ME1, ttl=ttl))
    return d


def warehouse_id():
    """Depósito de origen en Atené: 396 en staging, 406 'Depo Bahia' (Emilio Lamarca 1870) en producción."""
    return 396 if es_staging() else 406
CAMPOS_DESTINO = ('street', 'number', 'floor', 'city', 'province', 'zip')
CAMPOS_OBLIGATORIOS = ('street', 'number', 'city', 'province', 'zip')
_CABA = 'Ciudad Autónoma de Buenos Aires'


def _norm_provincia(p):
    s = (p or '').strip()
    if s.upper().replace('.', '') in ('CAPITAL FEDERAL', 'CABA', 'CAPITAL', 'CIUDAD DE BUENOS AIRES',
                                      'CIUDAD AUTONOMA DE BUENOS AIRES', _CABA.upper()):
        return _CABA
    if s.upper() in ('BUENOS AIRES', 'BS AS', 'BSAS', 'PROVINCIA DE BUENOS AIRES', 'GBA'):
        return 'Buenos Aires'
    return s


def parsear_direccion(texto, provincia=None, zona=None):
    """Separa direccion_entrega en los campos de Atené. La tienda la guarda como
    "calle altura [piso/dto], localidad, provincia CP 1234"; las manuales son texto libre
    ("Bayona 446, Budge"). Devuelve lo que pueda deducir: lo que falte queda '' y se completa a mano.
    Provincia: la del texto; si no, la zona_envio de las manuales (Capital → CABA, resto → Bs As);
    si no, provincia_cliente."""
    if zona:
        provincia = _CABA if zona.strip().upper() in ('CAPITAL', 'CABA') else 'Buenos Aires'
    import re
    d = dict.fromkeys(CAMPOS_DESTINO, '')
    partes = [p.strip() for p in (texto or '').split(',') if p.strip()]
    if not partes:
        d['province'] = _norm_provincia(provincia)
        return d
    m = re.match(r'^(.*?)\s*\bCP\s*:?\s*([A-Za-z]?\d{4}[A-Za-z]{0,3})\s*$', partes[-1], re.I)
    if m:
        d['zip'] = m.group(2).upper()
        if m.group(1):
            partes[-1] = m.group(1)
        else:
            partes.pop()
    if len(partes) >= 3:
        d['province'], d['city'] = partes[-1], partes[-2]
        calle = ', '.join(partes[:-2])
    elif len(partes) == 2:
        d['city'] = partes[1]
        calle = partes[0]
    else:
        calle = partes[0]
    m = re.match(r'^(.+?)\s+(\d{1,6})\b\s*(.*)$', calle)
    if m:
        d['street'], d['number'], d['floor'] = m.group(1), m.group(2), m.group(3)
    else:
        d['street'] = calle
    if d['city'] and _norm_provincia(d['city']) in (_CABA, 'Buenos Aires'):   # "…, Capital Federal CP …"
        d['province'] = d['province'] or d['city']
        d['city'] = ''
    d['province'] = _norm_provincia(d['province'] or provincia)
    if d['province'] == _CABA and not d['city']:
        d['city'] = 'CABA'
    return {k: v.strip()[:100] for k, v in d.items()}


def armar_orden_propia(venta, destino, productos, warehouse_id, servicio=SERVICIO_PROPIO,
                       anonimizar=False):
    """Orden de una venta propia (tienda web / manual): dirección confirmada por el usuario
    (destino = campos de CAMPOS_DESTINO + between_streets/detail opcionales), etiqueta de Atené."""
    tel = ''.join(ch for ch in (destino.get('phone') or venta.get('telefono_cliente') or '') if ch.isdigit())
    dest = {
        'name': (venta.get('nombre_cliente') or '')[:100],
        'email': venta.get('email_cliente') or 'sin-email@mercadomuebles.com.ar',
        'street': destino['street'], 'number': destino['number'],
        'city': destino['city'], 'locality': destino['city'],
        'province': destino['province'], 'zip': destino['zip'],
    }
    if destino.get('floor'):
        dest['floor'] = destino['floor'][:20]
    if destino.get('between_streets'):
        dest['between_streets'] = destino['between_streets'][:100]
    if tel:
        dest['phone'] = tel[-10:]
    if anonimizar:
        dest.update(name='PRUEBA Cannon', email='prueba@mercadomuebles.com.ar', phone='1100000000')
    detalle = [f"Venta {venta['numero_venta']}"]
    if destino.get('detail'):
        detalle.append(destino['detail'])
    return {
        'order': {'warehouse_id': int(warehouse_id), 'sale_number': venta['numero_venta'],
                  'packing_all_together': False, 'destination_type': 'residencial',
                  'detail': ' | '.join(detalle)[:150]},
        'shipment': {'shipping_method': 'normal', 'delivery_service': servicio, 'is_pre_agreed': False},
        'destination': dest,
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


def estado_por_venta(sale_number, estado, subestado=None):
    """Informa un estado (de ML tal cual, o de Atene) por número de venta. Repetidos/viejos → 200 sin
    cambios, así que se puede reenviar sin miedo (doc 5.3)."""
    body = {'order': {'status': estado}}
    if subestado:
        body['order']['substatus'] = subestado
    return req('PUT', f'/clients/v1/order_statuses/by_sale_number/{sale_number}', escritura=True, json=body)


def corregir_productos(sale_number, productos, packing_all_together=False):
    """Reemplaza la lista completa de productos/bultos (doc 4.8 bis). Atene recalcula precio y bultos;
    422 si no puede cotizar, 403 si la orden ya fue retirada."""
    return req('PUT', f'/clients/v1/order_products/by_sale_number/{sale_number}', escritura=True,
               json={'order': {'packing_all_together': packing_all_together}, 'products': productos})


_cache_flex = {'t': 0, 'd': {}}
_caches_servicio = {'flex_select': _cache_flex}


def ordenes_flex_cargadas(dias=20, ttl=60):
    return ordenes_cargadas('flex_select', dias, ttl)


def ordenes_cargadas(servicio='flex_select', dias=20, ttl=60):
    """{sale_number: {'id', 'status', 'stage'}} de las órdenes no canceladas del servicio en los últimos
    `dias`. Cache en memoria `ttl` s. Ante cualquier error devuelve lo último que tenga (o {}): nunca
    debe romper la pantalla que lo usa.
    Vencido el cache (y si ya se bajó alguna vez en este worker): devuelve lo que tiene YA y lo refresca
    en un hilo aparte. Bajar las órdenes tarda ~0,7-1,5 s por servicio y con 5 workers casi cada carga
    de Ventas activas encontraba el cache vencido (~3 s de espera). ttl=0 o t=0 (invalidado tras crear
    una orden) siguen bajando en el momento."""
    _cache = _caches_servicio.setdefault(servicio, {'t': 0, 'd': {}})
    if time.time() - _cache['t'] < ttl:
        return _cache['d']
    if ttl > 0 and _cache['t'] > 0:
        if not _cache.get('refrescando'):
            _cache['refrescando'] = True

            def _refrescar():
                try:
                    _bajar_ordenes(servicio, dias, ttl, _cache)
                finally:
                    _cache['refrescando'] = False
            threading.Thread(target=_refrescar, daemon=True).start()
        return _cache['d']
    return _bajar_ordenes(servicio, dias, ttl, _cache)


def _bajar_ordenes(servicio, dias, ttl, _cache):
    try:
        desde = time.strftime('%Y-%m-%d', time.localtime(time.time() - dias * 86400))
        d, page = {}, 1
        while page <= 10:
            r = req('GET', '/clients/v1/orders', params={
                'by_delivery_service': servicio, 'created_at_greater_than': desde,
                'per_page': 100, 'page': page})
            r.raise_for_status()
            j = r.json()
            for o in j.get('data') or []:
                st = o.get('status') or {}
                est = st.get('status') if isinstance(st, dict) else st
                if est in ('canceled', 'cancelled'):
                    continue
                sn = o.get('sale_number')
                if sn and (sn not in d or o['id'] > d[sn]['id']):   # repetido → el más nuevo
                    d[sn] = {'id': o['id'], 'status': est, 'stage': o.get('delivery_stage')}
            if (j.get('meta') or {}).get('is_last_page') or not j.get('data') \
                    or not (j.get('meta') or {}).get('next_page'):
                break
            page += 1
        _cache.update(t=time.time(), d=d)
    except Exception:
        _cache['t'] = time.time() - ttl + 15   # reintentar en 15 s, sin martillar
    return _cache['d']


def solo_paginas_atene(pdf_bytes):
    """Saca las etiquetas de ML que Atene intercala en FlexSelect (Atene 1/3, ML, Atene 2/3, ML…) y deja
    solo las de Atene (las que dicen 'Bultos'). Si no reconoce ninguna, devuelve el PDF tal cual."""
    import io
    from pypdf import PdfReader, PdfWriter
    try:
        rd = PdfReader(io.BytesIO(pdf_bytes))
        w = PdfWriter()
        for pg in rd.pages:
            if 'Bultos' in (pg.extract_text() or ''):
                w.add_page(pg)
        if not w.pages or len(w.pages) == len(rd.pages):
            return pdf_bytes
        out = io.BytesIO()
        w.write(out)
        return out.getvalue()
    except Exception:
        return pdf_bytes


def _fila_zpl(hexfila, anterior):
    """Compresión ASCII de ^GFA para una fila: ':' = igual a la anterior, ',' = resto en 0,
    '!' = resto en 1, y repeticiones con G..Y (1-19) / g..z (20-400) delante del carácter."""
    if hexfila == anterior:
        return ':'
    cola = ''
    s = hexfila.rstrip('0')
    if len(s) < len(hexfila):
        cola = ','
    else:
        s2 = hexfila.rstrip('F')
        if len(s2) < len(hexfila) - 1:
            s, cola = s2, '!'
    out, i = [], 0
    while i < len(s):
        j = i
        while j < len(s) and s[j] == s[i]:
            j += 1
        n = j - i
        pref = ''
        while n >= 20:
            k = min(n // 20, 20)
            pref += chr(ord('g') + k - 1)
            n -= k * 20
        if n:
            pref += chr(ord('G') + n - 1)
        out.append((pref if j - i > 1 else '') + s[i])
        i = j
    return ''.join(out) + cola


def pdf_a_zpl(pdf_bytes, dpi=203, ancho_dots=812, largo_dots=1520, margen_sup_dots=320):
    """Convierte cada página del PDF en una etiqueta ZPL (imagen ^GFA, 1 bit) para la Zebra (203 dpi).
    Rasteriza con Ghostscript sin antialias para que los códigos de barras salgan nítidos.
    Troquel 100x190 mm (1520 dots) con los primeros 4 cm (320 dots) libres: la etiqueta de Atené
    (10x15 = ~1198 dots) se imprime debajo de ese margen y entra justo."""
    import subprocess
    import tempfile
    from PIL import Image
    etiquetas = []
    with tempfile.TemporaryDirectory() as td:
        import shutil
        gs = shutil.which('gs') or '/usr/bin/gs'   # el servicio corre con PATH=venv/bin solamente
        subprocess.run([gs, '-q', '-dSAFER', '-dBATCH', '-dNOPAUSE', '-sDEVICE=pnggray', f'-r{dpi}',
                        '-dTextAlphaBits=1', '-dGraphicsAlphaBits=1', f'-sOutputFile={td}/p%03d.png', '-'],
                       input=pdf_bytes, check=True, timeout=60, capture_output=True)
        import glob
        for png in sorted(glob.glob(f'{td}/p*.png')):
            im = Image.open(png).convert('L').point(lambda v: 0 if v < 128 else 255, '1')
            w, h = im.size
            bpr = (w + 7) // 8
            # PIL '1': bit 1 = blanco; en ZPL bit 1 = negro → invertir
            raw = bytearray(b ^ 0xFF for b in im.tobytes())
            mask = (0xFF << (8 - w % 8)) & 0xFF if w % 8 else 0xFF   # relleno del último byte en blanco
            filas, ant = [], None
            for y in range(h):
                raw[y * bpr + bpr - 1] &= mask
                hx = bytes(raw[y * bpr:(y + 1) * bpr]).hex().upper()
                filas.append(_fila_zpl(hx, ant))
                ant = hx
            x0 = max(0, (ancho_dots - w) // 2)
            y0 = max(0, min(margen_sup_dots, largo_dots - h))   # si no entra, se come margen, no etiqueta
            etiquetas.append(f'^XA^PW{ancho_dots}^LL{max(h + y0, largo_dots)}^LH0,0^FO{x0},{y0}'
                             f'^GFA,{bpr * h},{bpr * h},{bpr},{"".join(filas)}^FS^XZ\n')
    return ''.join(etiquetas)


def etiqueta_pdf(order_ids, formato='small_thermal'):
    return req('POST', '/clients/v1/normal_order_labels', escritura=True,
               json={'normal_order_label': {'order_ids': list(order_ids), 'one_per_page': True,
                                            'remove_product': False, 'label_format': formato}})
