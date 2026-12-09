"""Ventas Flex de ML → Atené Logistic (servicio FlexSelect). Carga automática y manual + estados.

Reglas de carga (automática a las 7:00 y cada hora hasta las 20:00 AR, y botón manual):
  - venta de ML, método Flex, pendiente en Ventas activas, no cancelada;
  - el envío de ML es Flex (self_service), no despachado/cancelado, y la fecha de entrega que
    prometió ML (estimated_delivery_time) es HOY (hora AR). Las de otro día se cargan su día;
  - zona cubierta por Atené (cubre_zona: por ahora todas, el filtro se define después);
  - no cargada ya (tabla atene_envios). Si el alta falla queda la fila con error y se reintenta
    en la próxima pasada (hasta MAX_INTENTOS).
La etiqueta de ML se adjunta si ML ya la entrega (ready_to_ship); si no, la orden va sin ella
(es opcional para Atené). Estados: cada 30 min se informa a Atené el status de ML de las órdenes
abiertas (repetidos/viejos Atené los ignora).
Mientras ATENE_BASE_URL sea staging, nombre/teléfono/email van anonimizados.
"""
import base64
from datetime import date, datetime, timedelta, timezone

import requests

import atene_api as A

TZ_AR = timezone(timedelta(hours=-3))
ML = 'https://api.mercadolibre.com'
WAREHOUSE = 396
MAX_INTENTOS = 5
HORA_DESDE, HORA_HASTA = 7, 20
ESTADOS_FINALES = {'delivered', 'cancelled', 'not_delivered'}


def _app():
    from app import query_db, query_one, execute_db, cargar_ml_token
    return query_db, query_one, execute_db, cargar_ml_token


def ambiente():
    return 'staging' if A.es_staging() else 'prod'


def hoy_ar():
    return datetime.now(TZ_AR).date()


def auto_activo():
    """configuracion['atene_flex_auto']: '0' apaga la carga automática. Sin la clave = prendida."""
    _, query_one, _, _ = _app()
    try:
        r = query_one("SELECT valor FROM configuracion WHERE clave='atene_flex_auto'")
        return not (r and r['valor'] == '0')
    except Exception:
        return False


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


def cargar_venta(venta_id, origen='manual', usuario=None, simular=False):
    """Carga una venta Flex en Atené. Devuelve {'ok': bool, 'msg': str, 'saltada': bool, 'order_id'}.
    saltada=True: no correspondía cargarla (otro día, ya cargada, no es Flex...): no es un error.
    simular=True: hace todas las validaciones (solo GET a ML) y no baja etiqueta ni crea nada."""
    _, query_one, _, cargar_ml_token = _app()

    def salto(msg):
        return {'ok': False, 'saltada': True, 'msg': msg, 'order_id': None}

    venta = query_one("SELECT id, numero_venta, nombre_cliente, telefono_cliente, email_cliente, "
                      "metodo_envio, estado_entrega, COALESCE(cancelada_en_ml,0) AS cancelada_en_ml "
                      "FROM ventas WHERE id=%s", (venta_id,))
    if not venta:
        return salto('venta inexistente')
    if not (venta['numero_venta'] or '').startswith('ML-') or venta['metodo_envio'] != 'Flex':
        return salto('no es una venta Flex de ML')
    if venta['cancelada_en_ml']:
        return salto('cancelada en ML')
    previa = query_one("SELECT atene_order_id FROM atene_envios WHERE venta_id=%s AND ambiente=%s",
                       (venta_id, ambiente()))
    if previa and previa['atene_order_id']:
        return salto(f"ya cargada en Atené (orden {previa['atene_order_id']})")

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
    if fe != hoy_ar():
        return salto(f"entrega {fe:%d/%m}, no es hoy" if fe else 'ML no informa fecha de entrega')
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
        payload = A.armar_orden_flex(venta, sh, prods, WAREHOUSE, anonimizar=A.es_staging(),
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


def candidatas():
    query_db, _, _, _ = _app()
    return [r['id'] for r in query_db(
        "SELECT v.id FROM ventas v LEFT JOIN atene_envios a ON a.venta_id=v.id AND a.ambiente=%s "
        "WHERE v.estado_entrega='pendiente' AND v.metodo_envio='Flex' AND v.numero_venta LIKE 'ML-%%' "
        "AND COALESCE(v.cancelada_en_ml,0)=0 "
        "AND (a.id IS NULL OR (a.atene_order_id IS NULL AND a.intentos < %s)) ORDER BY v.id",
        (ambiente(), MAX_INTENTOS))]


def cargar_pendientes(origen='auto'):
    res = {'cargadas': [], 'errores': [], 'saltadas': 0}
    for vid in candidatas():
        try:
            r = cargar_venta(vid, origen=origen)
        except Exception as e:
            r = {'ok': False, 'saltada': False, 'msg': str(e)}
        if r['ok']:
            res['cargadas'].append(f"{vid}→{r['order_id']}")
        elif r['saltada']:
            res['saltadas'] += 1
        else:
            res['errores'].append(f"{vid}: {r['msg']}"[:150])
    return res


def sync_estados():
    """Informa a Atené el status actual de ML de las órdenes abiertas (últimos 15 días)."""
    query_db, _, execute_db, cargar_ml_token = _app()
    filas = query_db("SELECT id, venta_id, sale_number, ml_shipment_id, estado_enviado FROM atene_envios "
                     "WHERE ambiente=%s AND atene_order_id IS NOT NULL AND ml_shipment_id IS NOT NULL "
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
def job_carga():
    h = datetime.now(TZ_AR).hour
    if not (HORA_DESDE <= h <= HORA_HASTA) or not auto_activo():
        return
    from zipnova_bp import _con_lock   # GET_LOCK + intervalo mínimo: corre un solo worker
    res = _con_lock('atene_carga', 40 * 60, lambda: cargar_pendientes('auto'))
    if res:
        print(f"[ATENE] carga auto: {len(res['cargadas'])} cargadas {res['cargadas']}, "
              f"{res['saltadas']} saltadas, errores {res['errores']}", flush=True)


def job_estados():
    from zipnova_bp import _con_lock
    res = _con_lock('atene_estados', 20 * 60, sync_estados)
    if res and (res['informados'] or res['errores']):
        print(f'[ATENE] estados: {res}', flush=True)
