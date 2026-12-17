#!/usr/bin/env python3
"""SOLO LECTURA: entiende el tarifario de contingencia de ML (Excel, hoja 'Tabla': CP inicio/fin, rango
de peso, valor del flete, valor por kg excedente, plazo) y lo compara con lo que cuesta Zipnova para las
ventas con envío Zippin/Zipnova pendientes o en camino (mismos bultos que el cotizador del sistema).
Uso:
  venv/bin/python scripts/analizar_tarifario_ml.py <tarifario.xlsx> resumen          # estructura del tarifario
  venv/bin/python scripts/analizar_tarifario_ml.py <tarifario.xlsx> cp=7600          # tarifa de un CP
  venv/bin/python scripts/analizar_tarifario_ml.py <tarifario.xlsx> [venta_id ...]   # comparar (default: pendientes/en camino)
"""
import os
import re
import sys
from collections import Counter

import requests
from openpyxl import load_workbook

os.environ['CANNON_SIN_SCHEDULER'] = '1'
sys.path.insert(0, '/home/cannon/app')
import app as APP  # noqa: E402

AFORO_ML = 4000   # cm³/kg (= 250 kg/m³): peso volumétrico estándar de ML


def cargar(ruta):
    wb = load_workbook(ruta, read_only=True, data_only=True)
    filas = []
    for r in wb['Tabla'].iter_rows(min_row=4, values_only=True):
        if r[1] is None:
            continue
        filas.append({'cp_ini': int(r[1]), 'cp_fin': int(r[2]), 'pmin': float(r[3]), 'pmax': float(r[4]),
                      'valor': float(r[5] or 0), 'exc': float(r[6] or 0), 'plazo': r[7]})
    return filas


def tarifa(filas, cp, kg):
    """(valor, fila usada) para un CP y un peso. Sobre el último rango: valor + kg excedente × exc."""
    del_cp = [f for f in filas if f['cp_ini'] <= cp <= f['cp_fin']]
    if not del_cp:
        return None, None
    for f in del_cp:
        if f['pmin'] < kg <= f['pmax'] or (kg == 0 and f['pmin'] == 0):
            return f['valor'], f
    ult = max(del_cp, key=lambda f: f['pmax'])
    if kg > ult['pmax']:
        return ult['valor'] + (kg - ult['pmax']) * ult['exc'], ult
    return None, None


def fmt(x):
    return '—' if x is None else f"${x:,.0f}".replace(',', '.')


def cp_de_venta(v, H):
    m = re.search(r'CP\s*(\d{4})', v['direccion_entrega'] or '')
    if m:
        return int(m.group(1)), None, None
    if (v['numero_venta'] or '').startswith('ML-'):
        o = requests.get(f"https://api.mercadolibre.com/orders/{v['numero_venta'][3:]}", headers=H, timeout=20).json()
        sid = (o.get('shipping') or {}).get('id')
        if sid:
            sh = requests.get(f'https://api.mercadolibre.com/shipments/{sid}', headers=H, timeout=20).json()
            a = sh.get('receiver_address') or {}
            return (int(a['zip_code']) if str(a.get('zip_code', '')).isdigit() else None,
                    (a.get('city') or {}).get('name'), (a.get('state') or {}).get('name'))
    return None, None, None


def cot_zipnova(bultos, declarado, cp, ciudad, prov):
    payload = {'account_id': APP.ZIPNOVA_ACCOUNT_ID_ADM, 'origin_id': APP.ZIPNOVA_ORIGIN_ID_ADM,
               'declared_value': declarado, 'destination': {'zipcode': str(cp), 'city': ciudad or '', 'state': prov or ''},
               'items': [{k: b[k] for k in ('sku', 'description', 'weight', 'height', 'width', 'length')} for b in bultos]}
    r = requests.post(f'{APP.ZIPNOVA_BASE_URL_ADM}/shipments/quote', json=payload, auth=APP._zipnova_auth_adm(), timeout=20)
    if r.status_code != 200:
        return None
    ops = []
    for o in r.json().get('all_results') or r.json().get('results') or []:
        st = o.get('service_type') or {}
        code = st.get('code', '') if isinstance(st, dict) else str(st)
        if 'pickup' in code.lower():
            continue
        a = o.get('amounts') or {}
        p = a.get('price_incl_tax') or a.get('price')
        if p:
            ops.append(float(p))
    return min(ops) if ops else None


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 1
    filas = cargar(sys.argv[1])
    args = sys.argv[2:]
    if args and args[0] == 'resumen':
        cps = {(f['cp_ini'], f['cp_fin']) for f in filas}
        print(f"{len(filas)} filas | {len(cps)} rangos de CP | CP {min(f['cp_ini'] for f in filas)}–{max(f['cp_fin'] for f in filas)}")
        print('rangos de peso:', sorted(Counter((f['pmin'], f['pmax']) for f in filas).items())[:20])
        print('con kg excedente:', sum(1 for f in filas if f['exc']), '| plazos:', Counter(f['plazo'] for f in filas).most_common(8))
        vals = sorted(f['valor'] for f in filas)
        print(f"valor flete: min {fmt(vals[0])} mediana {fmt(vals[len(vals)//2])} max {fmt(vals[-1])}")
        return 0
    if args and args[0].startswith('cp='):
        cp = int(args[0][3:])
        for f in [f for f in filas if f['cp_ini'] <= cp <= f['cp_fin']]:
            print(f"CP {f['cp_ini']}-{f['cp_fin']} | {f['pmin']}-{f['pmax']} kg | {fmt(f['valor'])} | exc {fmt(f['exc'])}/kg | {f['plazo']} días")
        return 0
    with APP.app.app_context():
        H = {'Authorization': f'Bearer {APP.cargar_ml_token()}'}
        if args:
            ids = [int(a) for a in args]
        else:
            ids = [r['id'] for r in APP.query_db(
                "SELECT id FROM ventas WHERE metodo_envio='Zippin' AND estado_entrega IN ('pendiente','en_proceso') "
                "AND COALESCE(cancelada_en_ml,0)=0 ORDER BY id")]
        import atene_api as A
        print(f"{'venta':<21}{'CP':>5} {'kg real':>8} {'kg vol':>7}  {'ML real':>10} {'ML vol':>10} {'Zipnova':>10} {'cobrado':>10}  plazo")
        for vid in ids:
            v = APP.query_one("SELECT id, numero_venta, direccion_entrega, costo_flete FROM ventas WHERE id=%s", (vid,))
            items = APP.query_db("SELECT sku, cantidad FROM items_venta WHERE venta_id=%s", (vid,))
            bultos = APP._armar_bultos_cotizador([{'sku': i['sku'], 'cantidad': i['cantidad']} for i in items])
            kg = sum(b['weight'] for b in bultos) / 1000
            kgv = sum(b['height'] * b['width'] * b['length'] for b in bultos) / AFORO_ML
            cp, ciudad, prov = cp_de_venta(v, H)
            if not cp:
                print(f"{v['numero_venta']:<21} sin CP")
                continue
            t_real, f = tarifa(filas, cp, kg)
            t_vol, _ = tarifa(filas, cp, max(kg, kgv))
            try:
                declarado = sum(p['price'] * p['quantity'] for p in A.bultos_de_venta(vid))
            except Exception:
                declarado = 0
            if not ciudad:
                m = re.search(r',\s*([^,]+),\s*([^,]+)\s+CP', v['direccion_entrega'] or '')
                ciudad, prov = (m.group(1), m.group(2)) if m else ('', '')
            z = cot_zipnova(bultos, declarado, cp, ciudad, prov)
            print(f"{v['numero_venta']:<21}{cp:>5} {kg:>8.1f} {kgv:>7.1f}  {fmt(t_real):>10} {fmt(t_vol):>10} "
                  f"{fmt(z):>10} {fmt(float(v['costo_flete'] or 0)):>10}  {f['plazo'] if f else '—'}")
    return 0


if __name__ == '__main__':
    sys.exit(main())
