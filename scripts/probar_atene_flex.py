#!/usr/bin/env python3
"""Prueba de envío Flex → Atené FlexSelect (STAGING). Arma la orden desde una venta Flex real
(items → bultos, dirección desde el shipment de ML). Nombre/teléfono/email van ANONIMIZADOS.
Con ML solo hace GET (orden, shipment y, con --etiqueta-ml, el PDF de la etiqueta).

Uso:
  venv/bin/python scripts/probar_atene_flex.py envios <venta_id> [...]     # estado del envío en ML
  venv/bin/python scripts/probar_atene_flex.py <venta_id>                  # solo muestra el payload
  venv/bin/python scripts/probar_atene_flex.py <venta_id> --crear [--etiqueta-ml] [--servicio priority]
  venv/bin/python scripts/probar_atene_flex.py ver <order_id>
  venv/bin/python scripts/probar_atene_flex.py buscar <sale_number>
  venv/bin/python scripts/probar_atene_flex.py etiqueta <order_id>        # PDF de Atene a $ATENE_SALIDA
  venv/bin/python scripts/probar_atene_flex.py estado <order_id> <estado> [subestado]
  venv/bin/python scripts/probar_atene_flex.py estado-venta <sale_number> <estado> [subestado]
  venv/bin/python scripts/probar_atene_flex.py sync <venta_id>            # estado actual de ML → Atene
  venv/bin/python scripts/probar_atene_flex.py productos <sale_number> <venta_id>   # corrige bultos
  venv/bin/python scripts/probar_atene_flex.py refresh                    # prueba renovar el token
  venv/bin/python scripts/probar_atene_flex.py estados [servicio=flex_select]
"""
import base64
import json
import os
import sys

import requests

sys.path.insert(0, '/home/cannon/app')
sys.path.insert(0, '/home/cannon/app/scripts')
import atene_api as A  # noqa: E402
from _common import ml_token  # noqa: E402

SALIDA = os.environ.get('ATENE_SALIDA', '/tmp')
WAREHOUSE = 396
ML = 'https://api.mercadolibre.com'


def _pj(r):
    try:
        return json.dumps(r.json(), ensure_ascii=False, indent=1)
    except ValueError:
        t = r.text
        if '<html' in t[:200].lower():   # página de excepción de Rails (staging en modo debug)
            import html
            import re
            partes = re.findall(r'<h1>(.*?)</h1>|<div class="exception-message">\s*<div[^>]*>(.*?)</div>',
                                t, re.S)
            msg = ' | '.join(html.unescape(re.sub(r'<[^>]+>', '', x or y)).strip() for x, y in partes)
            return 'HTML de error: ' + (msg or t[:300])[:2000]
        return t[:2000]


def _venta(cur, venta_id):
    cur.execute("SELECT id, numero_venta, nombre_cliente, telefono_cliente, email_cliente, metodo_envio "
                "FROM ventas WHERE id=%s", (venta_id,))
    v = cur.fetchone()
    if not v or not v['numero_venta'].startswith('ML-'):
        sys.exit(f'venta {venta_id} inexistente o no es de ML')
    return v


def _shipment(venta, H):
    o = requests.get(f"{ML}/orders/{venta['numero_venta'][3:]}", headers=H, timeout=20).json()
    sid = (o.get('shipping') or {}).get('id')
    return requests.get(f'{ML}/shipments/{sid}', headers=H, timeout=20).json() if sid else {}


def main():
    if not A.es_staging():
        sys.exit('ATENE_BASE_URL no es staging: este script es solo para pruebas')
    a = sys.argv[1:]
    if not a:
        sys.exit(__doc__)
    cmd = a[0]
    if cmd == 'ver':
        r = A.ver_orden(a[1]); print(r.status_code); print(_pj(r)[:6000]); return
    if cmd == 'buscar':
        r = A.buscar_por_venta(a[1]); print(r.status_code); print(_pj(r)[:4000]); return
    if cmd == 'estado':
        r = A.cambiar_estado(a[1], a[2], a[3] if len(a) > 3 else None)
        print(r.status_code, _pj(r)[:1500]); return
    if cmd == 'estado-venta':
        r = A.estado_por_venta(a[1], a[2], a[3] if len(a) > 3 else None)
        print(r.status_code, _pj(r)[:1500]); return
    if cmd == 'refresh':
        t1 = A._token(forzar=True); r1 = A._tok['refresh']
        t2 = A._token(forzar=True)
        print('refresh_token recibido:', bool(r1), '| token renovado distinto:', t1 != t2)
        r = A.req('GET', '/clients/v1/delivery_services'); print('GET con token nuevo →', r.status_code)
        return
    if cmd == 'etiqueta':
        r = A.etiqueta_pdf([int(a[1])])
        if r.headers.get('content-type', '').startswith('application/pdf'):
            p = f'{SALIDA}/atene_etiqueta_{a[1]}.pdf'
            open(p, 'wb').write(r.content); print(r.status_code, 'PDF', len(r.content), 'bytes →', p)
        else:
            print(r.status_code, _pj(r)[:1500])
        return
    if cmd == 'cargadas':
        for sn, o in A.ordenes_flex_cargadas(ttl=0).items():
            print(sn, o)
        return
    if cmd == 'solo-atene':   # solo-atene <pdf_entrada> <pdf_salida>
        ent = open(a[1], 'rb').read(); sal = A.solo_paginas_atene(ent)
        open(a[2], 'wb').write(sal)
        from pypdf import PdfReader
        import io
        print('páginas:', len(PdfReader(io.BytesIO(ent)).pages), '→', len(PdfReader(io.BytesIO(sal)).pages))
        return
    if cmd == 'estados':
        srv = a[1] if len(a) > 1 else 'flex_select'
        for s in A.req('GET', '/clients/v1/statuses').json()['data']:
            if s['shipping_method'] == 'normal' and s['delivery_service'] == srv:
                print(f"{s['status']:<24}{s['delivery_stage']:<13}{s['name']:<36}{','.join(s['substatuses'])}")
        return

    cur = A._db().cursor()
    H = {'Authorization': f'Bearer {ml_token()}'}
    if cmd == 'envios':
        for vid in a[1:]:
            v = _venta(cur, int(vid)); sh = _shipment(v, H)
            print(f"{vid} {v['numero_venta']} shipment {sh.get('id')} {sh.get('logistic_type')} "
                  f"{sh.get('status')}/{sh.get('substatus')}")
        return
    if cmd == 'sync':
        v = _venta(cur, int(a[1])); sh = _shipment(v, H)
        est = sh.get('status')
        print(f"ML {v['numero_venta']}: {est}/{sh.get('substatus')}")
        if est not in A.ESTADOS_ML_OK:
            sys.exit(f'estado ML {est!r} no está en la tabla de Atene (doc 5.3)')
        r = A.estado_por_venta(A.sale_number_ml(v['numero_venta']), est, sh.get('substatus'))
        print(r.status_code, _pj(r)[:1500]); return
    if cmd == 'productos':
        prods = A.bultos_de_venta(int(a[2]), cur)
        print('bultos nuevos:', sum(p['quantity'] * p['parts'] for p in prods))
        r = A.corregir_productos(a[1], prods)
        print(r.status_code, _pj(r)[:3000]); return

    venta_id, crear = int(cmd), '--crear' in a
    servicio = a[a.index('--servicio') + 1] if '--servicio' in a else 'flex_select'
    venta = _venta(cur, venta_id)
    sh = _shipment(venta, H)
    sid = sh.get('id')
    print(f"venta {venta_id} {venta['numero_venta']} ({venta['metodo_envio']}) — ML shipment {sid} "
          f"{sh.get('logistic_type')} {sh.get('status')}/{sh.get('substatus')}")
    b64 = None
    if '--etiqueta-ml' in a:
        r = requests.get(f'{ML}/shipment_labels', headers=H, timeout=30,
                         params={'shipment_ids': sid, 'response_type': 'pdf'})
        if r.headers.get('content-type', '').startswith('application/pdf'):
            b64 = base64.b64encode(r.content).decode()
            print(f'etiqueta ML: PDF {len(r.content)} bytes')
        else:
            sys.exit(f'etiqueta ML no disponible: {r.status_code} {r.text[:300]}')
    prods = A.bultos_de_venta(venta_id, cur)
    print('bultos:', sum(p['quantity'] * p['parts'] for p in prods))
    payload = A.armar_orden_flex(venta, sh, prods, WAREHOUSE, servicio=servicio, anonimizar=True,
                                 etiqueta_b64=b64)
    ver = json.loads(json.dumps(payload))
    if b64:
        ver['order']['external_label_base64'] = b64[:40] + f'... ({len(b64)} chars)'
    print(json.dumps(ver, ensure_ascii=False, indent=1))
    if not crear:
        print('\n(sin --crear: no se envió nada)'); return
    r = A.crear_orden(payload)
    print('\nPOST /orders →', r.status_code); print(_pj(r)[:3000])


if __name__ == '__main__':
    main()
