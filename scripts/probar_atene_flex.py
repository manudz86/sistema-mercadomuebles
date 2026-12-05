#!/usr/bin/env python3
"""Prueba de envío Flex → Atené (STAGING). Arma la orden desde una venta Flex real
(items → bultos, dirección desde el shipment de ML). Nombre/teléfono/email van ANONIMIZADOS.

Uso:
  venv/bin/python scripts/probar_atene_flex.py <venta_id>                 # solo muestra el payload
  venv/bin/python scripts/probar_atene_flex.py <venta_id> --crear         # crea la orden en staging
  venv/bin/python scripts/probar_atene_flex.py ver <order_id>
  venv/bin/python scripts/probar_atene_flex.py etiqueta <order_id>        # PDF de Atene al scratchpad
  venv/bin/python scripts/probar_atene_flex.py estado <order_id> <estado> [subestado]
  venv/bin/python scripts/probar_atene_flex.py estados [servicio=priority]  # catálogo para normal
"""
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


def _pj(r):
    try:
        return json.dumps(r.json(), ensure_ascii=False, indent=1)
    except ValueError:
        return r.text[:2000]


def main():
    if not A.es_staging():
        sys.exit('ATENE_BASE_URL no es staging: este script es solo para pruebas')
    a = sys.argv[1:]
    if not a:
        sys.exit(__doc__)
    if a[0] == 'ver':
        r = A.ver_orden(a[1]); print(r.status_code); print(_pj(r)[:6000]); return
    if a[0] == 'estado':
        r = A.cambiar_estado(a[1], a[2], a[3] if len(a) > 3 else None)
        print(r.status_code, _pj(r)[:1500]); return
    if a[0] == 'etiqueta':
        r = A.etiqueta_pdf([int(a[1])])
        if r.headers.get('content-type', '').startswith('application/pdf'):
            p = f'{SALIDA}/atene_etiqueta_{a[1]}.pdf'
            open(p, 'wb').write(r.content); print(r.status_code, 'PDF', len(r.content), 'bytes →', p)
        else:
            print(r.status_code, _pj(r)[:1500])
        return
    if a[0] == 'estados':
        srv = a[1] if len(a) > 1 else 'priority'
        for s in A.req('GET', '/clients/v1/statuses').json()['data']:
            if s['shipping_method'] == 'normal' and s['delivery_service'] == srv:
                print(f"{s['status']:<24}{s['delivery_stage']:<13}{s['name']:<36}{','.join(s['substatuses'])}")
        return

    venta_id, crear = int(a[0]), '--crear' in a
    cur = A._db().cursor()
    cur.execute("SELECT id, numero_venta, nombre_cliente, telefono_cliente, email_cliente, metodo_envio "
                "FROM ventas WHERE id=%s", (venta_id,))
    venta = cur.fetchone()
    if not venta or not venta['numero_venta'].startswith('ML-'):
        sys.exit('venta inexistente o no es de ML')
    tok = ml_token()
    H = {'Authorization': f'Bearer {tok}'}
    o = requests.get(f"https://api.mercadolibre.com/orders/{venta['numero_venta'][3:]}", headers=H, timeout=20).json()
    sid = (o.get('shipping') or {}).get('id')
    sh = requests.get(f'https://api.mercadolibre.com/shipments/{sid}', headers=H, timeout=20).json()
    print(f"venta {venta_id} {venta['numero_venta']} ({venta['metodo_envio']}) — ML shipment {sid} "
          f"{sh.get('logistic_type')} {sh.get('status')}/{sh.get('substatus')}")
    prods = A.bultos_de_venta(venta_id, cur)
    print('bultos:', sum(p['quantity'] * p['parts'] for p in prods))
    payload = A.armar_orden_flex(venta, sh, prods, WAREHOUSE, anonimizar=True)
    print(json.dumps(payload, ensure_ascii=False, indent=1))
    if not crear:
        print('\n(sin --crear: no se envió nada)'); return
    r = A.crear_orden(payload)
    print('\nPOST /orders →', r.status_code); print(_pj(r)[:3000])


if __name__ == '__main__':
    main()
