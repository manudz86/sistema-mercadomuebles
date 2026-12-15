"""Ventas → Atené Logistic: botón "Enviar a Atené" (manual, por venta o varias) + estados.

Por ahora solo Flex de ML (servicio FlexSelect). Flete propio queda para cuando Atené habilite su
solución para ME1: misma idea pero con la dirección de la venta, sin etiqueta de ML (se usa la de
Atené) y con los estados en sentido inverso (Atené → nosotros).

Reglas para Flex:
  - venta de ML, método Flex, no cancelada; envío de ML Flex (self_service), no despachado;
  - fecha de entrega prometida por ML (estimated_delivery_time) = HOY (AR). Si es otro día se
    devuelve confirmar=True y solo se carga con permitir_otro_dia (Atené no maneja fechas: podría
    retirarla y entregarla antes de lo prometido);
  - zona cubierta por Atené (cubre_zona: por ahora todas);
  - no cargada ya (tabla atene_envios). Si ya estaba cargada se devuelve su orden (la venta puede
    pasar a proceso igual).
La etiqueta de ML se adjunta si ML la entrega (ready_to_ship). OJO: bajarla por API la marca
"impresa" en ML (date_first_printed) — por eso solo se hace al enviar, cuando se despacha.
Estados: cada 30 min se informa a Atené el status de ML de las órdenes abiertas.
Mientras ATENE_BASE_URL sea staging, nombre/teléfono/email van anonimizados.
"""
import base64
from datetime import date, datetime, timedelta, timezone

import requests

import atene_api as A

TZ_AR = timezone(timedelta(hours=-3))
ML = 'https://api.mercadolibre.com'
ESTADOS_FINALES = {'delivered', 'cancelled', 'not_delivered'}


def _app():
    from app import query_db, query_one, execute_db, cargar_ml_token
    return query_db, query_one, execute_db, cargar_ml_token


def ambiente():
    return 'staging' if A.es_staging() else 'prod'


def hoy_ar():
    return datetime.now(TZ_AR).date()


def cubre_zona(venta, shipment):
    """(True, '') si Atené cubre el destino. Por ahora todas: acá va el filtro de zonas."""
    return True, ''


def fecha_entrega(shipment):
    so = shipment.get('shipping_option') or {}
    for k in ('estimated_delivery_time', 'estimated_delivery_limit', 'estimated_delivery_final'):
        s = ((so.get(k) or {}).get('date') or '')[:10]
        if s:
            try:
                return date.fromisoformat(s)
            except ValueError:
                pass
    return None


def _guardar(venta, ok, **campos):
    """Upsert de la fila de la venta en atene_envios."""
    _, _, execute_db, _ = _app()
    cols = {'venta_id': venta['id'], 'ambiente': ambiente(), 'numero_venta': venta['numero_venta'],
            'sale_number': A.sale_number_ml(venta['numero_venta'])}
    cols.update(campos)
    nombres = ', '.join(cols)
    marcas = ', '.join(['%s'] * len(cols))
    upd = ', '.join(f'{k}=VALUES({k})' for k in cols if k not in ('venta_id', 'ambiente'))
    upd += ', intentos=intentos+1' if not ok else ', error=NULL'
    execute_db(f"INSERT INTO atene_envios ({nombres}{', intentos' if not ok else ''}) "
               f"VALUES ({marcas}{', 1' if not ok else ''}) ON DUPLICATE KEY UPDATE {upd}",
               tuple(cols.values()))


def cargar_venta(venta_id, origen='manual', usuario=None, simular=False, permitir_otro_dia=False):
    """Carga una venta en Atené. Devuelve {'ok', 'msg', 'saltada', 'order_id', 'confirmar'}.
    ok=True: quedó cargada (order_id). saltada=True: no se cargó porque no correspondía (no es
    Flex, cancelada...); si ya estaba cargada, saltada=True pero con su order_id. confirmar=True:
    la entrega no es hoy, repetir con permitir_otro_dia=True si el usuario confirma.
    simular=True: hace todas las validaciones (solo GET a ML) y no baja etiqueta ni crea nada."""
    _, query_one, _, cargar_ml_token = _app()

    def salto(msg, order_id=None, confirmar=False):
        return {'ok': False, 'saltada': True, 'msg': msg, 'order_id': order_id, 'confirmar': confirmar}

    venta = query_one("SELECT id, numero_venta, nombre_cliente, telefono_cliente, email_cliente, "
                      "metodo_envio, estado_entrega, COALESCE(cancelada_en_ml,0) AS cancelada_en_ml "
                      "FROM ventas WHERE id=%s", (venta_id,))
    if not venta:
        return salto('venta inexistente')
    if venta['metodo_envio'] == 'Flete Propio':
        return salto('Flete propio todavía no se puede enviar a Atené (están armando la opción para ME1)')
    if not (venta['numero_venta'] or '').startswith('ML-') or venta['metodo_envio'] != 'Flex':
        return salto('solo se pueden enviar a Atené ventas Flex de ML')
    if venta['cancelada_en_ml']:
        return salto('cancelada en ML')
    previa = query_one("SELECT atene_order_id FROM atene_envios WHERE venta_id=%s AND ambiente=%s",
                       (venta_id, ambiente()))
    if previa and previa['atene_order_id']:
        return salto(f"ya estaba cargada en Atené (orden {previa['atene_order_id']})", previa['atene_order_id'])

    tok = cargar_ml_token()
    if not tok:
        return {'ok': False, 'saltada': False, 'msg': 'sin token de ML', 'order_id': None}
    H = {'Authorization': f'Bearer {tok}'}
    o = requests.get(f"{ML}/orders/{venta['numero_venta'][3:]}", headers=H, timeout=20).json()
    if o.get('status') == 'cancelled':
        return salto('orden cancelada en ML')
    sid = (o.get('shipping') or {}).get('id')
    if not sid:
        return salto('la orden de ML no tiene envío')
    sh = requests.get(f'{ML}/shipments/{sid}', headers=H, timeout=20).json()
    if sh.get('logistic_type') != 'self_service':
        return salto(f"el envío de ML no es Flex ({sh.get('logistic_type')})")
    if sh.get('status') in ('shipped', 'delivered', 'not_delivered', 'cancelled'):
        return salto(f"envío ML ya {sh.get('status')}")
    fe = fecha_entrega(sh)
    if fe != hoy_ar() and not permitir_otro_dia:
        return salto(f"la entrega prometida por ML es el {fe:%d/%m}, no hoy" if fe
                     else 'ML no informa la fecha de entrega', confirmar=True)
    ok_zona, motivo = cubre_zona(venta, sh)
    if not ok_zona:
        return salto(f'zona no cubierta por Atené: {motivo}')
    if simular:
        return {'ok': True, 'saltada': False, 'order_id': None,
                'msg': f"SE CARGARÍA (entrega {fe:%d/%m}, ML {sh.get('status')}/{sh.get('substatus')})"}

    b64 = None
    if sh.get('status') == 'ready_to_ship':
        try:
            r = requests.get(f'{ML}/shipment_labels', headers=H, timeout=30,
                             params={'shipment_ids': sid, 'response_type': 'pdf'})
            if r.status_code == 200 and r.headers.get('content-type', '').startswith('application/pdf'):
                b64 = base64.b64encode(r.content).decode()
        except requests.RequestException:
            pass

    base = {'ml_shipment_id': sid, 'fecha_entrega': fe, 'origen': origen, 'usuario': usuario,
            'estado_ml': sh.get('status'), 'con_etiqueta_ml': 1 if b64 else 0}
    try:
        prods = A.bultos_de_venta(venta_id)
        payload = A.armar_orden_flex(venta, sh, prods, A.warehouse_id(), anonimizar=A.es_staging(),
                                     etiqueta_b64=b64)
        r = A.crear_orden(payload)
        d = r.json() if r.headers.get('content-type', '').startswith('application/json') else {}
        orden = d.get('data') or {}
    except Exception as e:
        _guardar(venta, False, **base, error=f'{e}'[:500])
        return {'ok': False, 'saltada': False, 'msg': f'error armando/enviando: {e}', 'order_id': None}
    if r.status_code != 200 or not orden.get('id'):
        err = d.get('message') or d.get('error') or r.text[:300]
        _guardar(venta, False, **base, error=f'{r.status_code} {err}'[:500])
        return {'ok': False, 'saltada': False, 'msg': f'Atené respondió {r.status_code}: {err}', 'order_id': None}
    _guardar(venta, True, **base, atene_order_id=orden['id'], bultos=orden.get('total_pieces'),
             precio=orden.get('total_price'))
    A._cache_flex['t'] = 0   # que el botón 🚚 Atené aparezca ya
    return {'ok': True, 'saltada': False, 'order_id': orden['id'],
            'msg': f"cargada en Atené: orden {orden['id']}, {orden.get('total_pieces')} bulto(s)"
                   f"{'' if b64 else ', sin etiqueta de ML'}"}


def es_propia(venta):
    """Venta de flete propio que NO es de ML (tienda web / manual): la cargamos nosotros con la
    dirección confirmada en pantalla. Las ME1 de ML las importa Atené sola."""
    return (venta.get('metodo_envio') == 'Flete Propio'
            and not (venta.get('numero_venta') or '').startswith('ML-'))


def cargar_venta_propia(venta_id, destino, origen='manual', usuario=None, simular=False):
    """Carga en Atené (servicio A.SERVICIO_PROPIO) una venta de flete propio de la tienda web o
    manual, con la dirección `destino` ya confirmada (campos de A.CAMPOS_DESTINO). Mismo formato de
    respuesta que cargar_venta. simular=True: valida y arma el payload sin crear nada."""
    _, query_one, _, _ = _app()

    def salto(msg, order_id=None):
        return {'ok': False, 'saltada': True, 'msg': msg, 'order_id': order_id, 'confirmar': False}

    venta = query_one("SELECT id, numero_venta, nombre_cliente, telefono_cliente, email_cliente, "
                      "metodo_envio, estado_entrega, COALESCE(cancelada_en_ml,0) AS cancelada_en_ml "
                      "FROM ventas WHERE id=%s", (venta_id,))
    if not venta:
        return salto('venta inexistente')
    if not (es_propia(venta) or ml_sin_envio(venta)):
        return salto('solo ventas de flete propio de la tienda web, manuales o de ML a acordar')
    if venta['cancelada_en_ml']:
        return salto('cancelada en ML')
    previa = query_one("SELECT atene_order_id FROM atene_envios WHERE venta_id=%s AND ambiente=%s",
                       (venta_id, ambiente()))
    if previa and previa['atene_order_id']:
        return salto(f"ya estaba cargada en Atené (orden {previa['atene_order_id']})", previa['atene_order_id'])
    destino = {k: (str(v).strip() if v is not None else '') for k, v in (destino or {}).items()}
    faltan = [k for k in A.CAMPOS_OBLIGATORIOS if not destino.get(k)]
    if faltan:
        return {'ok': False, 'saltada': False, 'order_id': None,
                'msg': 'falta completar: ' + ', '.join(faltan)}

    base = {'origen': origen, 'usuario': usuario, 'servicio': A.SERVICIO_PROPIO}
    try:
        prods = A.bultos_de_venta(venta_id)
        payload = A.armar_orden_propia(venta, destino, prods, A.warehouse_id(), anonimizar=A.es_staging())
        if simular:
            return {'ok': True, 'saltada': False, 'order_id': None, 'payload': payload,
                    'msg': f"SE CARGARÍA como {A.SERVICIO_PROPIO}: "
                           f"{sum(p['quantity'] for p in prods)} bulto(s)"}
        r = A.crear_orden(payload)
        d = r.json() if r.headers.get('content-type', '').startswith('application/json') else {}
        orden = d.get('data') or {}
    except Exception as e:
        if not simular:
            _guardar(venta, False, **base, error=f'{e}'[:500])
        return {'ok': False, 'saltada': False, 'msg': f'error armando/enviando: {e}', 'order_id': None}
    if r.status_code != 200 or not orden.get('id'):
        err = d.get('message') or d.get('error') or d.get('errors') or r.text[:300]
        _guardar(venta, False, **base, error=f'{r.status_code} {err}'[:500])
        return {'ok': False, 'saltada': False, 'msg': f'Atené respondió {r.status_code}: {err}', 'order_id': None}
    _guardar(venta, True, **base, atene_order_id=orden['id'], bultos=orden.get('total_pieces'),
             precio=orden.get('total_price'))
    A.ordenes_cargadas(A.SERVICIO_PROPIO, ttl=0)   # que el botón 🚚 Atené aparezca ya
    return {'ok': True, 'saltada': False, 'order_id': orden['id'],
            'msg': f"cargada en Atené ({A.SERVICIO_PROPIO}): orden {orden['id']}, "
                   f"{orden.get('total_pieces')} bulto(s)"}


def es_me1(venta):
    """Venta de ML con flete propio (ME1). Atené la importa sola de ML; nosotros le corregimos los
    productos con nuestros bultos y así la marcamos para operar. Las de Zippin NUNCA (método Zippin)."""
    return (venta.get('metodo_envio') == 'Flete Propio'
            and (venta.get('numero_venta') or '').startswith('ML-'))


def ml_sin_envio(venta):
    """True si es una venta de ML de flete propio SIN envío de ML (entrega a acordar, editada a
    Flete Propio en el sistema): Atené no la importa, se carga como las de la tienda web (prime,
    con la dirección confirmada). Ante cualquier error de ML devuelve False (se trata como ME1)."""
    if not es_me1(venta):
        return False
    _, _, _, cargar_ml_token = _app()
    try:
        r = requests.get(f"{ML}/orders/{venta['numero_venta'][3:]}", timeout=20,
                         headers={'Authorization': f'Bearer {cargar_ml_token()}'})
        return r.status_code == 200 and not (r.json().get('shipping') or {}).get('id')
    except Exception:
        return False


def orden_me1(sale_number):
    """Orden ME1 de Atené con ese sale_number (= ID de envío de ML), o None."""
    r = A.buscar_por_venta(sale_number)
    r.raise_for_status()
    fil = [o for o in (r.json().get('data') or []) if str(o.get('sale_number')) == str(sale_number)
           and o.get('delivery_service') in (A.servicio_me1_atene(), A.servicio_crear_me1())
           and ((o.get('status') or {}).get('status') if isinstance(o.get('status'), dict)
                else o.get('status')) not in ('canceled', 'cancelled')]
    # la importada de ML (me1) antes que una creada por nosotros
    return max(fil, key=lambda o: (o.get('delivery_service') == A.servicio_me1_atene(), o['id'])) if fil else None


def cargar_venta_me1(venta_id, origen='manual', usuario=None, simular=False, envio_atene=None):
    """ME1 (flete propio de ML): busca la orden que Atené importó de ML (sale_number = ID de envío)
    y le reemplaza los productos por nuestros bultos (PUT order_products/by_sale_number). Si Atené
    no la importó: antes de HORAS_ESPERA_IMPORT desde la venta no se carga; después la crea
    _crear_me1 con los datos del envío de ML. Mismo formato de respuesta que cargar_venta.
    envio_atene: solo para probar en staging (las órdenes ME1 de staging son de mentira)."""
    _, query_one, _, cargar_ml_token = _app()

    def salto(msg, order_id=None):
        return {'ok': False, 'saltada': True, 'msg': msg, 'order_id': order_id, 'confirmar': False}

    venta = query_one("SELECT id, numero_venta, metodo_envio, estado_entrega, ml_despachado_at, "
                      "COALESCE(cancelada_en_ml,0) AS cancelada_en_ml FROM ventas WHERE id=%s", (venta_id,))
    if not venta:
        return salto('venta inexistente')
    if not es_me1(venta):
        return salto('solo ventas de ML con flete propio (ME1)')
    if venta['cancelada_en_ml']:
        return salto('cancelada en ML')
    previa = query_one("SELECT atene_order_id FROM atene_envios WHERE venta_id=%s AND ambiente=%s",
                       (venta_id, ambiente()))
    if previa and previa['atene_order_id']:
        return salto(f"ya estaba cargada en Atené (orden {previa['atene_order_id']})", previa['atene_order_id'])

    tok = cargar_ml_token()
    if not tok:
        return {'ok': False, 'saltada': False, 'msg': 'sin token de ML', 'order_id': None}
    H = {'Authorization': f'Bearer {tok}'}
    o = requests.get(f"{ML}/orders/{venta['numero_venta'][3:]}", headers=H, timeout=20).json()
    if o.get('status') == 'cancelled':
        return salto('orden cancelada en ML')
    sid = (o.get('shipping') or {}).get('id')
    if not sid:
        return salto('la venta de ML no tiene envío de ML (entrega a acordar): Atené no la importa')
    sh = requests.get(f'{ML}/shipments/{sid}', headers=H, timeout=20).json()
    if sh.get('mode') != 'me1':
        return salto(f"el envío de ML no es ME1 ({sh.get('mode')}/{sh.get('logistic_type')})")
    # "shipped" sin substatus puesto por nuestro aviso (al imprimir el papel azul) con la venta todavía
    # pendiente: no salió, se puede mandar igual a Atené
    nuestro_aviso = (sh.get('status') == 'shipped' and not sh.get('substatus')
                     and venta['ml_despachado_at'] and venta['estado_entrega'] == 'pendiente')
    if sh.get('status') in ('shipped', 'delivered', 'not_delivered', 'cancelled') and not nuestro_aviso:
        return salto(f"envío ML ya {sh.get('status')}")

    sn = str(envio_atene or sid)
    orden = orden_me1(sn)
    if not orden:
        try:
            horas = (datetime.now(timezone.utc)
                     - datetime.fromisoformat(o['date_created'])).total_seconds() / 3600
        except Exception:
            horas = 0
        if horas < HORAS_ESPERA_IMPORT:
            return {'ok': False, 'saltada': False, 'order_id': None,
                    'msg': f'Atené todavía no importó esta venta de ML (envío {sn}); probá en un rato '
                           f'(si a las {HORAS_ESPERA_IMPORT} h de la venta sigue sin estar, se crea directo; '
                           f'van {horas:.1f} h)'}
        return _crear_me1(venta_id, sh, sn, origen, usuario, simular, horas)
    if orden.get('delivery_stage') != 'initiated':
        return salto(f"la orden {orden['id']} de Atené ya está {orden.get('delivery_stage')}", orden['id'])
    base = {'origen': origen, 'usuario': usuario, 'servicio': A.SERVICIO_ME1, 'sale_number': sn,
            'ml_shipment_id': sid, 'estado_ml': sh.get('status')}
    try:
        prods = A.bultos_de_venta(venta_id)
        if simular:
            return {'ok': True, 'saltada': False, 'order_id': None, 'productos': prods,
                    'msg': f"SE CORREGIRÍA la orden {orden['id']} (envío {sn}): "
                           f"{sum(p['quantity'] for p in prods)} bulto(s)"}
        r = A.corregir_productos(sn, prods)
        d = r.json() if r.headers.get('content-type', '').startswith('application/json') else {}
        nueva = d.get('data') or {}
    except Exception as e:
        if not simular:
            _guardar(venta, False, **base, error=f'{e}'[:500])
        return {'ok': False, 'saltada': False, 'msg': f'error armando/enviando: {e}', 'order_id': None}
    if r.status_code != 200 or not nueva.get('id'):
        err = d.get('message') or d.get('error') or d.get('errors') or r.text[:300]
        if r.status_code == 403:
            err = f'la orden ya fue retirada ({err})'
        _guardar(venta, False, **base, error=f'{r.status_code} {err}'[:500])
        return {'ok': False, 'saltada': False, 'msg': f'Atené respondió {r.status_code}: {err}', 'order_id': None}
    _guardar(venta, True, **base, atene_order_id=nueva['id'], bultos=nueva.get('total_pieces'),
             precio=nueva.get('total_price'))
    A.ordenes_me1(ttl=0)   # que el botón 🚚 Atené aparezca ya
    return {'ok': True, 'saltada': False, 'order_id': nueva['id'],
            'msg': f"ME1 marcada en Atené: orden {nueva['id']}, {nueva.get('total_pieces')} bulto(s)"}


HORAS_ESPERA_IMPORT = 4   # pasado este tiempo desde la venta de ML sin que Atené la importe, la creamos


def _crear_me1(venta_id, sh, sn, origen, usuario, simular, horas):
    """ME1 que Atené no importó de ML: la creamos nosotros (servicio servicio_me1_atene(), sale_number =
    ID de envío de ML como las importadas, dirección del envío de ML, nuestros bultos). Queda marcada
    servicio='me1' en atene_envios, así el botón de etiqueta la encuentra igual que a las importadas."""
    _, query_one, _, _ = _app()
    venta = query_one("SELECT id, numero_venta, nombre_cliente, telefono_cliente, email_cliente, "
                      "metodo_envio FROM ventas WHERE id=%s", (venta_id,))
    serv = A.servicio_crear_me1()
    base = {'origen': origen, 'usuario': usuario, 'servicio': A.SERVICIO_ME1, 'sale_number': sn,
            'ml_shipment_id': sh.get('id'), 'estado_ml': sh.get('status')}
    try:
        prods = A.bultos_de_venta(venta_id)
        payload = A.armar_orden_flex(venta, sh, prods, A.warehouse_id(), servicio=serv,
                                     anonimizar=A.es_staging())
        payload['order']['sale_number'] = sn
        payload['order']['detail'] = payload['order']['detail'].replace(
            'ML Flex envío', f"Venta {venta['numero_venta']} | ML ME1 envío", 1)[:150]
        if simular:
            return {'ok': True, 'saltada': False, 'order_id': None, 'payload': payload,
                    'msg': f"Atené no la importó ({horas:.1f} h): SE CREARÍA como {serv}, envío {sn}, "
                           f"{sum(p['quantity'] for p in prods)} bulto(s)"}
        r = A.crear_orden(payload)
        d = r.json() if r.headers.get('content-type', '').startswith('application/json') else {}
        orden = d.get('data') or {}
    except Exception as e:
        if not simular:
            _guardar(venta, False, **base, error=f'{e}'[:500])
        return {'ok': False, 'saltada': False, 'msg': f'error armando/enviando: {e}', 'order_id': None}
    if r.status_code != 200 or not orden.get('id'):
        err = d.get('message') or d.get('error') or d.get('errors') or r.text[:300]
        _guardar(venta, False, **base, error=f'{r.status_code} {err}'[:500])
        return {'ok': False, 'saltada': False, 'msg': f'Atené respondió {r.status_code}: {err}', 'order_id': None}
    _guardar(venta, True, **base, atene_order_id=orden['id'], bultos=orden.get('total_pieces'),
             precio=orden.get('total_price'))
    A.ordenes_cargadas(serv, ttl=0)   # que el botón 🚚 Atené aparezca ya
    return {'ok': True, 'saltada': False, 'order_id': orden['id'],
            'msg': f"Atené no la había importado: creada como {serv}, orden {orden['id']}, "
                   f"{orden.get('total_pieces')} bulto(s)"}


def me1_marcadas(venta_ids):
    """{venta_id: sale_number} de las ME1 que marcamos nosotros en Atené (ambiente actual). Solo
    esas muestran etiqueta: Atené importa todas las ME1 de ML (también las de Zippin)."""
    if not venta_ids:
        return {}
    query_db, _, _, _ = _app()
    marcas = ','.join(['%s'] * len(venta_ids))
    return {r['venta_id']: r['sale_number'] for r in query_db(
        f"SELECT venta_id, sale_number FROM atene_envios WHERE ambiente=%s AND servicio=%s "
        f"AND atene_order_id IS NOT NULL AND venta_id IN ({marcas})",
        (ambiente(), A.SERVICIO_ME1, *venta_ids))}


def candidatas():
    """Flex de ML pendientes en Ventas activas sin orden en Atené (para el script de prueba)."""
    query_db, _, _, _ = _app()
    return [r['id'] for r in query_db(
        "SELECT v.id FROM ventas v LEFT JOIN atene_envios a ON a.venta_id=v.id AND a.ambiente=%s "
        "WHERE v.estado_entrega='pendiente' AND v.metodo_envio='Flex' AND v.numero_venta LIKE 'ML-%%' "
        "AND COALESCE(v.cancelada_en_ml,0)=0 AND a.atene_order_id IS NULL ORDER BY v.id", (ambiente(),))]


def sync_estados():
    """Informa a Atené el status actual de ML de las órdenes abiertas (últimos 15 días)."""
    query_db, _, execute_db, cargar_ml_token = _app()
    filas = query_db("SELECT id, venta_id, sale_number, ml_shipment_id, estado_enviado FROM atene_envios "
                     "WHERE ambiente=%s AND servicio='flex_select' "   # ME1: los estados los maneja Atené
                     "AND atene_order_id IS NOT NULL AND ml_shipment_id IS NOT NULL "
                     "AND COALESCE(estado_enviado,'') NOT IN ('delivered','cancelled','not_delivered') "
                     "AND creado >= UTC_TIMESTAMP() - INTERVAL 15 DAY", (ambiente(),))
    if not filas:
        return {'informados': 0, 'sin_cambio': 0, 'errores': 0}
    H = {'Authorization': f'Bearer {cargar_ml_token()}'}
    res = {'informados': 0, 'sin_cambio': 0, 'errores': 0}
    for f in filas:
        try:
            sh = requests.get(f"{ML}/shipments/{f['ml_shipment_id']}", headers=H, timeout=20).json()
            est = sh.get('status')
            if not est or est == f['estado_enviado'] or est not in A.ESTADOS_ML_OK:
                execute_db("UPDATE atene_envios SET estado_ml=%s, ultimo_sync=UTC_TIMESTAMP() WHERE id=%s",
                           (est, f['id']))
                res['sin_cambio'] += 1
                continue
            r = A.estado_por_venta(f['sale_number'], est, sh.get('substatus'))
            if r.status_code == 200:
                st = ((r.json().get('data') or {}).get('status') or {})
                execute_db("UPDATE atene_envios SET estado_ml=%s, estado_enviado=%s, estado_atene=%s, "
                           "error=NULL, ultimo_sync=UTC_TIMESTAMP() WHERE id=%s",
                           (est, est, st.get('status') if isinstance(st, dict) else st, f['id']))
                res['informados'] += 1
            else:
                execute_db("UPDATE atene_envios SET estado_ml=%s, error=%s, ultimo_sync=UTC_TIMESTAMP() "
                           "WHERE id=%s", (est, f'estado {est}: {r.status_code} {r.text[:300]}', f['id']))
                res['errores'] += 1
        except Exception as e:
            print(f"[ATENE] sync estado venta {f['venta_id']}: {e}", flush=True)
            res['errores'] += 1
    return res


# ---------------------------------------------------------------- jobs (APScheduler, 5 workers)
def seguimiento_atene(simular=False):
    """Atené → nosotros: lee el estado de cada orden nuestra en Atené (atene_envios del ambiente, últimos
    30 días, venta no entregada/cancelada) y:
      - en camino (delivery_stage in_progress), venta en proceso → aviso a ML "salió a distribución"
        (ml_avisar_envio_me1: solo ML Flete Propio, idempotente, no repite lo que ML ya tiene);
      - entregada (finished + delivered), venta en proceso → venta Entregada (el stock ya se descontó al
        pasar a proceso) + aviso a ML "entregado";
      - cancelada / terminada sin entregar, o entregada con la venta todavía pendiente → solo alerta en
        el log (solo hacia adelante: nunca deshace nada).
    simular=True: no escribe nada, devuelve lo que haría en 'detalle'."""
    import app as APP
    query_db, _, execute_db, _ = _app()
    filas = query_db("SELECT a.id, a.venta_id, a.atene_order_id, a.estado_atene, v.numero_venta, "
                     "v.estado_entrega, v.clearsale_estado, v.metodo_envio FROM atene_envios a "
                     "JOIN ventas v ON v.id = a.venta_id WHERE a.ambiente=%s AND a.atene_order_id IS NOT NULL "
                     "AND v.estado_entrega IN ('pendiente','en_proceso') "
                     "AND a.creado >= UTC_TIMESTAMP() - INTERVAL 30 DAY", (ambiente(),))
    res = {'en_camino': 0, 'entregadas': 0, 'alertas': 0, 'errores': 0, 'detalle': []}
    for f in filas:
        nv = f['numero_venta']
        try:
            d = A.ver_orden(f['atene_order_id']).json().get('data') or {}
            st = d.get('status') if isinstance(d.get('status'), dict) else {'status': d.get('status')}
            est, stage = st.get('status'), d.get('delivery_stage')
            cambio = est != f['estado_atene']
            accion = None
            if est in ('canceled', 'cancelled') or (stage == 'finished' and est != 'delivered'):
                if cambio:
                    accion = ('alerta', f"Atené: orden {f['atene_order_id']} de {nv} quedó "
                                        f"'{st.get('status_name') or est}': revisar a mano")
            elif est == 'delivered' or (stage == 'finished'):
                if f['estado_entrega'] == 'en_proceso':
                    accion = ('entregada', f"{nv}: Atené la entregó → Entregada")
                elif cambio:
                    accion = ('alerta', f"Atené entregó {nv} (orden {f['atene_order_id']}) pero en el "
                                        f"sistema sigue {f['estado_entrega']}: pasarla a mano")
            elif stage == 'in_progress' and f['estado_entrega'] == 'en_proceso' and cambio:
                accion = ('en_camino', f"{nv}: Atené la tiene en camino → aviso a ML")
            if accion:
                res['detalle'].append(accion[1])
            if simular:
                continue
            if accion and accion[0] == 'alerta':
                APP.log_evento('WARNING', 'atene', 'estado_atene', accion[1], venta_id=f['venta_id'],
                               usuario='Sistema')
                res['alertas'] += 1
            elif accion and accion[0] == 'en_camino':
                APP.ml_avisar_envio_me1(f['venta_id'], 'out_for_delivery')
                res['en_camino'] += 1
            elif accion and accion[0] == 'entregada':
                bloquea, motivo = APP.clearsale_bloquea(f, APP.clearsale_modo_actual())
                if bloquea:
                    APP.log_evento('WARNING', 'atene', 'entrega_bloqueada', f'{nv}: {motivo}',
                                   venta_id=f['venta_id'], usuario='Sistema')
                    res['alertas'] += 1
                else:
                    execute_db("UPDATE ventas SET estado_entrega='entregada', "
                               "fecha_entrega=DATE_SUB(NOW(), INTERVAL 3 HOUR), fecha_modificacion=NOW() "
                               "WHERE id=%s AND estado_entrega='en_proceso'", (f['venta_id'],))
                    APP.log_evento('INFO', 'entrega', 'venta_entregada', f'{nv} entregada por Atené '
                                   f"(orden {f['atene_order_id']})", venta_id=f['venta_id'], usuario='Atené')
                    APP.ml_avisar_envio_me1(f['venta_id'], 'delivered')
                    res['entregadas'] += 1
            execute_db("UPDATE atene_envios SET estado_atene=%s, ultimo_sync=UTC_TIMESTAMP() WHERE id=%s",
                       (est, f['id']))
        except Exception as e:
            print(f"[ATENE] seguimiento venta {f['venta_id']}: {e}", flush=True)
            res['errores'] += 1
    return res


def _sync_todo():
    r = sync_estados()
    s = seguimiento_atene()
    s.pop('detalle', None)
    return {**r, **{f'seg_{k}': v for k, v in s.items()}}


def job_estados():
    from zipnova_bp import _con_lock   # GET_LOCK + intervalo mínimo: corre un solo worker
    res = _con_lock('atene_estados', 20 * 60, _sync_todo)
    if res and any(v for k, v in res.items() if k != 'sin_cambio'):
        print(f'[ATENE] estados: {res}', flush=True)
