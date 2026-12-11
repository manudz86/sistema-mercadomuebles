#!/usr/bin/env python3
"""Prueba en STAGING el flujo ME1 de Atené sobre una orden que ya importaron (por ID de envío de ML):
  1) corregir productos con los bultos reales de una venta nuestra (PUT order_products/by_sale_number)
  2) bajar la etiqueta (POST normal_order_labels) → código ME1, pasa a "Lista para retirar".
No toca nuestra base ni ML. Se niega si ATENE_BASE_URL no es staging.
Uso: venv/bin/python scripts/probar_atene_me1.py <shipping_id> <venta_id_para_bultos> [--escribir] [--etiqueta salida.pdf]
     sin --escribir: muestra la orden actual y el payload que se mandaría.
"""
import io
import json
import sys

sys.path.insert(0, '/home/cannon/app')
import atene_api as A  # noqa: E402

if not A.es_staging():
    sys.exit('ATENE_BASE_URL no es staging: no corro esto.')
args = [a for a in sys.argv[1:] if not a.startswith('--')]
envio, venta_id = args[0], int(args[1])
escribir = '--escribir' in sys.argv
salida = sys.argv[sys.argv.index('--etiqueta') + 1] if '--etiqueta' in sys.argv else None


def orden():
    r = A.req('GET', '/clients/v1/orders', params={'by_sale_number_like': envio})
    fil = [o for o in (r.json().get('data') or []) if o.get('sale_number') == envio]
    if not fil:
        sys.exit(f'No hay orden con sale_number {envio} ({r.status_code})')
    d = A.ver_orden(fil[0]['id']).json()['data']
    print(f"orden {d['id']} | {d['delivery_service']} | {d['status']['status_name']} | "
          f"bultos {d['total_pieces']} | real {d['real_weight']} kg | aforo {d['gauging_weight']} | "
          f"${d['total_price']} | etiquetas impresas {d['printed_label_counter']}")
    for p in d['products']:
        print(f"   - {p['name']} x{p['quantity']} | {p['weight']} kg | {p['height']}x{p['width']}x{p['length']} m | ${p['price']}")
    return d


print('== antes'); d = orden()
prods = A.bultos_de_venta(venta_id)
print(f'\n== bultos de la venta {venta_id}:'); print(json.dumps(prods, ensure_ascii=False, indent=1))
if escribir:
    r = A.corregir_productos(envio, prods)
    print(f'\nPUT order_products → {r.status_code} {r.text[:500]}')
    print('\n== después'); d = orden()
if salida:
    r = A.etiqueta_pdf([d['id']])
    print(f"\nPOST normal_order_labels → {r.status_code} {r.headers.get('Content-Type')}")
    if r.headers.get('Content-Type', '').startswith('application/pdf'):
        open(salida, 'wb').write(r.content)
        from pypdf import PdfReader
        rd = PdfReader(io.BytesIO(r.content))
        print('páginas:', len(rd.pages), '→', salida)
        for i, p in enumerate(rd.pages):
            print(f'--- pág {i + 1}:', ' | '.join((p.extract_text() or '').split('\n'))[:400])
    else:
        print(r.text[:800])
    print('\n== tras la etiqueta'); orden()
