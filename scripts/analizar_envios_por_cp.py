#!/usr/bin/env python3
"""SOLO LECTURA: ranking de envíos por provincia y por código postal en un rango de fechas: cantidad de
envíos, m³ (bultos del cotizador) y lo abonado. Destino real de envío: para ML sale del shipment
(receiver_address); para el resto, del "CP nnnn" de direccion_entrega o, si no, de los datos de facturación.
Excluye canceladas y ventas sin método de envío (retiro). Cachea los shipments en <cache.json>.
Uso: venv/bin/python scripts/analizar_envios_por_cp.py <desde YYYY-MM-DD> <hasta YYYY-MM-DD> <salida.xlsx> <cache.json> [metodo_envio]
"""
import json
import os
import re
import sys
import unicodedata
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor

import requests
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

os.environ['CANNON_SIN_SCHEDULER'] = '1'
sys.path.insert(0, '/home/cannon/app')
import app as APP  # noqa: E402

ML = 'https://api.mercadolibre.com'
PROV_NORM = {'capital federal': 'CABA', 'ciudad autonoma de buenos aires': 'CABA', 'caba': 'CABA',
             'ciudad de buenos aires': 'CABA', 'buenos aires': 'Buenos Aires', 'tierra del fuego': 'Tierra del Fuego'}


def _sin_acentos(s):
    return ''.join(c for c in unicodedata.normalize('NFD', s or '') if unicodedata.category(c) != 'Mn')


PROVINCIAS = ['Buenos Aires', 'Catamarca', 'Chaco', 'Chubut', 'Córdoba', 'Corrientes', 'Entre Ríos', 'Formosa', 'Jujuy',
              'La Pampa', 'La Rioja', 'Mendoza', 'Misiones', 'Neuquén', 'Río Negro', 'Salta', 'San Juan', 'San Luis',
              'Santa Cruz', 'Santa Fe', 'Santiago del Estero', 'Tierra del Fuego', 'Tucumán']


def norm_prov(p):
    k = _sin_acentos(p).strip().lower()
    for clave, v in PROV_NORM.items():
        if k.startswith(clave):
            return v
    for v in PROVINCIAS:
        if k == _sin_acentos(v).lower():
            return v
    return (p or '').strip() or 'Sin dato'


def main():
    if len(sys.argv) not in (5, 6):
        print(__doc__)
        return 1
    desde, hasta, salida, cache_path = sys.argv[1:5]
    metodo = sys.argv[5] if len(sys.argv) == 6 else None   # p. ej. Zippin
    cache = {}
    if os.path.exists(cache_path):
        with open(cache_path) as f:
            cache = json.load(f)
    with APP.app.app_context():
        H = {'Authorization': f'Bearer {APP.cargar_ml_token()}'}
        ventas = APP.query_db(
            "SELECT id, numero_venta, metodo_envio, direccion_entrega, factura_state, factura_zip_code, factura_city, "
            "importe_total, importe_abonado, costo_flete FROM ventas WHERE fecha_venta>=%s AND fecha_venta<%s + INTERVAL 1 DAY "
            "AND estado_entrega<>'cancelada' AND COALESCE(cancelada_en_ml,0)=0 AND COALESCE(metodo_envio,'')<>''"
            + (" AND metodo_envio=%s" if metodo else ''),
            (desde, hasta, metodo) if metodo else (desde, hasta))
        print(len(ventas), 'ventas con envío')

        # 1) ML: order → shipment → receiver_address (con cache)
        s = requests.Session()

        def destino_ml(oid):
            if oid in cache:
                return
            try:
                o = s.get(f'{ML}/orders/{oid}', headers=H, timeout=20).json()
                sid = (o.get('shipping') or {}).get('id')
                if not sid:
                    cache[oid] = {'err': 'sin shipping'}
                    return
                sh = s.get(f'{ML}/shipments/{sid}', headers=H, timeout=20).json()
                a = sh.get('receiver_address') or {}
                cache[oid] = {'cp': str(a.get('zip_code') or ''), 'prov': (a.get('state') or {}).get('name'),
                              'ciudad': (a.get('city') or {}).get('name')}
            except Exception as e:
                cache[oid] = {'err': str(e)[:80]}

        oids = [v['numero_venta'][3:] for v in ventas if (v['numero_venta'] or '').startswith('ML-')]
        pend = [o for o in oids if o not in cache or 'err' in cache[o]]
        for o in pend:
            cache.pop(o, None)
        print(f'{len(oids)} de ML, {len(pend)} a consultar...', flush=True)
        for i in range(0, len(pend), 400):
            with ThreadPoolExecutor(8) as ex:
                list(ex.map(destino_ml, pend[i:i + 400]))
            with open(cache_path, 'w') as f:
                json.dump(cache, f)
            print(f'  {min(i + 400, len(pend))}/{len(pend)}', flush=True)

        # 2) m³ por SKU (bultos del cotizador), cacheado
        vol_sku = {}

        def m3(sku):
            if sku not in vol_sku:
                try:
                    b = APP._armar_bultos_cotizador([{'sku': sku, 'cantidad': 1}])
                    vol_sku[sku] = sum(x['height'] * x['width'] * x['length'] for x in b) / 1e6
                except Exception:
                    vol_sku[sku] = 0
            return vol_sku[sku]

        items = defaultdict(list)
        ids = [v['id'] for v in ventas]
        for i in range(0, len(ids), 1000):
            ph = ','.join(['%s'] * len(ids[i:i + 1000]))
            for it in APP.query_db(f"SELECT venta_id, sku, cantidad FROM items_venta WHERE venta_id IN ({ph})", ids[i:i + 1000]):
                items[it['venta_id']].append(it)

        prov_agg = defaultdict(lambda: [0, 0.0, 0.0, 0.0])
        cp_agg = defaultdict(lambda: [0, 0.0, 0.0, 0.0])
        cp_info = {}
        metodos = defaultdict(lambda: defaultdict(int))
        sin_cp = 0
        for v in ventas:
            nv = v['numero_venta'] or ''
            cp = prov = ciudad = None
            if nv.startswith('ML-'):
                d = cache.get(nv[3:]) or {}
                cp, prov, ciudad = d.get('cp'), d.get('prov'), d.get('ciudad')
            if not cp:
                m = re.search(r'CP\s*(\d{4})', v['direccion_entrega'] or '')
                cp = m.group(1) if m else (re.sub(r'\D', '', v['factura_zip_code'] or '')[:4] or None)
                mp = re.search(r',\s*([^,]+?)\s*,\s*([^,]+?)\s+CP\s*\d{4}', v['direccion_entrega'] or '')
                if mp:
                    ciudad, prov = ciudad or mp.group(1), prov or mp.group(2)
                prov = prov or v['factura_state']
                ciudad = ciudad or v['factura_city']
            if not cp:
                sin_cp += 1
                cp = 'sin CP'
            if norm_prov(prov) == 'Sin dato' or (nv.startswith('ML-') and not (cache.get(nv[3:]) or {}).get('prov')):
                print('  sin provincia ML:', nv, cache.get(nv[3:]), '| factura:', v['factura_state'], v['factura_zip_code'])
            prov = norm_prov(prov or v['factura_state'])
            vol = sum(m3(it['sku'].strip().upper()) * int(it['cantidad']) for it in items[v['id']])
            ab = float(v['importe_abonado'] or 0) or float(v['importe_total'] or 0)
            fl = float(v['costo_flete'] or 0)
            for agg, k in ((prov_agg, prov), (cp_agg, (prov, cp))):
                agg[k][0] += 1
                agg[k][1] += vol
                agg[k][2] += ab
                agg[k][3] += fl
            cp_info.setdefault((prov, cp), defaultdict(int))[ciudad or ''] += 1
            metodos[prov][v['metodo_envio']] += 1
        print('sin CP:', sin_cp)

    todos_met = sorted({m for d in metodos.values() for m in d}, key=lambda m: -sum(metodos[p][m] for p in metodos))
    wb = Workbook()
    neg, head = Font(bold=True), PatternFill('solid', fgColor='DDEBF7')
    money = '"$"#,##0'
    tot = [sum(x[i] for x in prov_agg.values()) for i in range(4)]

    ws = wb.active
    ws.title = 'Por provincia'
    ws.append(['#', 'Provincia', 'Envíos', '% envíos', 'm³', 'Abonado', 'Ticket promedio', 'Costo flete registrado']
              + [f'Envíos {m}' for m in todos_met])
    for i, (p, a) in enumerate(sorted(prov_agg.items(), key=lambda x: -x[1][0]), 1):
        ws.append([i, p, a[0], a[0] / tot[0], round(a[1], 2), round(a[2]), round(a[2] / a[0]), round(a[3])]
                  + [metodos[p].get(m, 0) for m in todos_met])
    ws.append(['', 'TOTAL', tot[0], 1, round(tot[1], 2), round(tot[2]), round(tot[2] / tot[0]), round(tot[3])])
    for c in ws[ws.max_row]:
        c.font = neg

    ws2 = wb.create_sheet('Por CP')
    ws2.append(['#', 'Provincia', 'CP', 'Ciudad (más frecuente)', 'Envíos', 'm³', 'Abonado', 'Ticket promedio',
                'Costo flete registrado'])
    for i, ((p, cp), a) in enumerate(sorted(cp_agg.items(), key=lambda x: (-x[1][0], -x[1][2])), 1):
        ciudad = max(cp_info[(p, cp)].items(), key=lambda x: x[1])[0]
        ws2.append([i, p, cp, ciudad, a[0], round(a[1], 2), round(a[2]), round(a[2] / a[0]), round(a[3])])

    for w, cols in ((ws, (5, 6, 7)), (ws2, (6, 7, 8))):
        for c in w[1]:
            c.font, c.fill = neg, head
        w.freeze_panes = 'A2'
        w.auto_filter.ref = w.dimensions
        for row in w.iter_rows(min_row=2):
            for idx in cols:
                row[idx].number_format = money
        for col in w.columns:
            w.column_dimensions[get_column_letter(col[0].column)].width = min(max(8, max(len(str(c.value or '')) for c in col) + 2), 32)
    for row in ws.iter_rows(min_row=2):
        row[3].number_format = '0.0%'
        row[4].number_format = '#,##0.00'
    for row in ws2.iter_rows(min_row=2):
        row[5].number_format = '#,##0.00'
    wb.save(salida)

    print(f"\nTOTAL {tot[0]} envíos | {tot[1]:.1f} m³ | abonado ${tot[2]:,.0f}")
    print(f"{'#':>3} {'Provincia':<22}{'envíos':>7}{'%':>6}{'m³':>9}{'abonado':>15}")
    for i, (p, a) in enumerate(sorted(prov_agg.items(), key=lambda x: -x[1][0]), 1):
        print(f"{i:>3} {p:<22}{a[0]:>7}{a[0] / tot[0] * 100:>5.1f}%{a[1]:>9.1f}{a[2]:>15,.0f}")
    print('\nTOP 30 CP')
    for i, ((p, cp), a) in enumerate(sorted(cp_agg.items(), key=lambda x: (-x[1][0], -x[1][2]))[:30], 1):
        ciudad = max(cp_info[(p, cp)].items(), key=lambda x: x[1])[0]
        print(f"{i:>3} {cp:<7}{(ciudad or '')[:24]:<25}{p[:18]:<19}{a[0]:>5}{a[1]:>8.1f}{a[2]:>14,.0f}")
    print('guardado', salida)
    return 0


if __name__ == '__main__':
    sys.exit(main())
