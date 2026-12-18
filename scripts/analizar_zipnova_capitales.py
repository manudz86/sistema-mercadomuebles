#!/usr/bin/env python3
"""SOLO LECTURA: cotiza en Zipnova (envío a domicilio, opción más barata) 4 SKUs a las 24 capitales +
4 ciudades del interior de cada provincia, y arma un Excel con los bultos (medidas, peso, volumen, aforo
250 kg/m³) y todas las cotizaciones. Valor declarado = costo + IVA.
Uso: venv/bin/python scripts/analizar_zipnova_capitales.py <salida.xlsx> [SKU ...]
"""
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import requests
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

os.environ['CANNON_SIN_SCHEDULER'] = '1'
sys.path.insert(0, '/home/cannon/app')
import app as APP  # noqa: E402

SKUS = ['CREP140', 'SREP140', 'SEXP200', 'CREP200']
AFORO = 250   # kg/m³
IVA = 1.21

# (provincia, ciudad, CP, es_capital)
DESTINOS = [
    ('CABA', 'CABA - Centro', '1000', 1), ('CABA', 'CABA - Palermo', '1425', 0), ('CABA', 'CABA - Flores', '1406', 0),
    ('CABA', 'CABA - Belgrano', '1428', 0), ('CABA', 'CABA - Pompeya', '1437', 0),
    ('Buenos Aires', 'La Plata', '1900', 1), ('Buenos Aires', 'Mar del Plata', '7600', 0),
    ('Buenos Aires', 'Bahía Blanca', '8000', 0), ('Buenos Aires', 'Junín', '6000', 0), ('Buenos Aires', 'Tandil', '7000', 0),
    ('Catamarca', 'San Fernando del Valle de Catamarca', '4700', 1), ('Catamarca', 'Andalgalá', '4740', 0),
    ('Catamarca', 'Belén', '4750', 0), ('Catamarca', 'Tinogasta', '5340', 0), ('Catamarca', 'Santa María', '4139', 0),
    ('Catamarca', 'Recreo', '5260', 0), ('Catamarca', 'Valle Viejo (San Isidro)', '4707', 0),
    ('Chaco', 'Resistencia', '3500', 1), ('Chaco', 'Presidencia Roque Sáenz Peña', '3700', 0),
    ('Chaco', 'Villa Ángela', '3540', 0), ('Chaco', 'Charata', '3730', 0), ('Chaco', 'Juan José Castelli', '3705', 0),
    ('Chubut', 'Rawson', '9103', 1), ('Chubut', 'Comodoro Rivadavia', '9000', 0), ('Chubut', 'Trelew', '9100', 0),
    ('Chubut', 'Puerto Madryn', '9120', 0), ('Chubut', 'Esquel', '9200', 0),
    ('Córdoba', 'Córdoba', '5000', 1), ('Córdoba', 'Río Cuarto', '5800', 0), ('Córdoba', 'Villa María', '5900', 0),
    ('Córdoba', 'San Francisco', '2400', 0), ('Córdoba', 'Villa Carlos Paz', '5152', 0),
    ('Corrientes', 'Corrientes', '3400', 1), ('Corrientes', 'Goya', '3450', 0), ('Corrientes', 'Paso de los Libres', '3230', 0),
    ('Corrientes', 'Mercedes', '3470', 0), ('Corrientes', 'Curuzú Cuatiá', '3460', 0),
    ('Entre Ríos', 'Paraná', '3100', 1), ('Entre Ríos', 'Concordia', '3200', 0), ('Entre Ríos', 'Gualeguaychú', '2820', 0),
    ('Entre Ríos', 'Concepción del Uruguay', '3260', 0), ('Entre Ríos', 'Villaguay', '3240', 0),
    ('Formosa', 'Formosa', '3600', 1), ('Formosa', 'Clorinda', '3610', 0), ('Formosa', 'Pirané', '3606', 0),
    ('Formosa', 'El Colorado', '3603', 0), ('Formosa', 'Las Lomitas', '3630', 0),
    ('Formosa', 'Ibarreta', '3624', 0), ('Formosa', 'Laguna Blanca', '3613', 0), ('Formosa', 'Ingeniero Juárez', '3636', 0),
    ('Formosa', 'General Belgrano', '3611', 0),
    ('Jujuy', 'San Salvador de Jujuy', '4600', 1), ('Jujuy', 'San Pedro de Jujuy', '4500', 0), ('Jujuy', 'Palpalá', '4612', 0),
    ('Jujuy', 'Libertador General San Martín', '4512', 0), ('Jujuy', 'Humahuaca', '4630', 0),
    ('Jujuy', 'Perico', '4608', 0),
    ('La Pampa', 'Santa Rosa', '6300', 1), ('La Pampa', 'General Pico', '6360', 0), ('La Pampa', 'Toay', '6303', 0),
    ('La Pampa', 'Realicó', '6200', 0), ('La Pampa', 'General Acha', '8200', 0),
    ('La Rioja', 'La Rioja', '5300', 1), ('La Rioja', 'Chilecito', '5360', 0), ('La Rioja', 'Aimogasta', '5310', 0),
    ('La Rioja', 'Chamical', '5380', 0), ('La Rioja', 'Chepes', '5470', 0),
    ('La Rioja', 'Villa Unión', '5350', 0), ('La Rioja', 'Famatina', '5365', 0), ('La Rioja', 'Anillaco', '5301', 0),
    ('Mendoza', 'Mendoza', '5500', 1), ('Mendoza', 'San Rafael', '5600', 0), ('Mendoza', 'Godoy Cruz', '5501', 0),
    ('Mendoza', 'San Martín', '5570', 0), ('Mendoza', 'Malargüe', '5613', 0),
    ('Misiones', 'Posadas', '3300', 1), ('Misiones', 'Oberá', '3360', 0), ('Misiones', 'Eldorado', '3380', 0),
    ('Misiones', 'Puerto Iguazú', '3370', 0), ('Misiones', 'Apóstoles', '3350', 0),
    ('Neuquén', 'Neuquén', '8300', 1), ('Neuquén', 'Cutral Có', '8322', 0), ('Neuquén', 'Zapala', '8340', 0),
    ('Neuquén', 'San Martín de los Andes', '8370', 0), ('Neuquén', 'Centenario', '8309', 0),
    ('Río Negro', 'Viedma', '8500', 1), ('Río Negro', 'San Carlos de Bariloche', '8400', 0),
    ('Río Negro', 'General Roca', '8332', 0), ('Río Negro', 'Cipolletti', '8324', 0), ('Río Negro', 'Villa Regina', '8336', 0),
    ('Salta', 'Salta', '4400', 1), ('Salta', 'San Ramón de la Nueva Orán', '4530', 0), ('Salta', 'Tartagal', '4560', 0),
    ('Salta', 'Metán', '4440', 0), ('Salta', 'Cafayate', '4427', 0),
    ('San Juan', 'San Juan', '5400', 1), ('San Juan', 'Caucete', '5442', 0), ('San Juan', 'San José de Jáchal', '5460', 0),
    ('San Juan', 'Pocito', '5427', 0), ('San Juan', 'Albardón', '5419', 0),
    ('San Luis', 'San Luis', '5700', 1), ('San Luis', 'Villa Mercedes', '5730', 0), ('San Luis', 'Merlo', '5881', 0),
    ('San Luis', 'Justo Daract', '5738', 0), ('San Luis', 'La Punta', '5710', 0),
    ('Santa Cruz', 'Río Gallegos', '9400', 1), ('Santa Cruz', 'Caleta Olivia', '9011', 0), ('Santa Cruz', 'El Calafate', '9405', 0),
    ('Santa Cruz', 'Puerto Deseado', '9050', 0), ('Santa Cruz', 'Pico Truncado', '9015', 0),
    ('Santa Fe', 'Santa Fe', '3000', 1), ('Santa Fe', 'Rosario', '2000', 0), ('Santa Fe', 'Rafaela', '2300', 0),
    ('Santa Fe', 'Venado Tuerto', '2600', 0), ('Santa Fe', 'Reconquista', '3560', 0),
    ('Santiago del Estero', 'Santiago del Estero', '4200', 1), ('Santiago del Estero', 'La Banda', '4300', 0),
    ('Santiago del Estero', 'Termas de Río Hondo', '4220', 0), ('Santiago del Estero', 'Añatuya', '3760', 0),
    ('Santiago del Estero', 'Frías', '4230', 0),
    ('Tierra del Fuego', 'Ushuaia', '9410', 1), ('Tierra del Fuego', 'Río Grande', '9420', 0),
    ('Tierra del Fuego', 'Tolhuin', '9412', 0),
    ('Tucumán', 'San Miguel de Tucumán', '4000', 1), ('Tucumán', 'Yerba Buena', '4107', 0), ('Tucumán', 'Concepción', '4146', 0),
    ('Tucumán', 'Tafí Viejo', '4103', 0), ('Tucumán', 'Monteros', '4142', 0),
]


def costo_iva(cmap, sku):
    s = sku.upper()
    return float(cmap.get(s) or cmap.get(s.replace('_DEP', '')) or 0) * IVA


def cotizar(bultos, declarado, prov, ciudad, cp):
    payload = {'account_id': APP.ZIPNOVA_ACCOUNT_ID_ADM, 'origin_id': APP.ZIPNOVA_ORIGIN_ID_ADM,
               'declared_value': declarado,
               'destination': {'zipcode': cp, 'city': ciudad.replace('CABA - ', ''),
                               'state': 'Capital Federal' if prov == 'CABA' else prov},
               'items': [{k: b[k] for k in ('sku', 'description', 'weight', 'height', 'width', 'length')} for b in bultos]}
    for intento in range(3):
        try:
            r = requests.post(f'{APP.ZIPNOVA_BASE_URL_ADM}/shipments/quote', json=payload,
                              auth=APP._zipnova_auth_adm(), timeout=40)
        except requests.RequestException as e:
            err = str(e)[:80]
            time.sleep(2)
            continue
        if r.status_code == 429 or r.status_code >= 500:
            err = f'HTTP {r.status_code}'
            time.sleep(3)
            continue
        if r.status_code != 200:
            return None, '', '', f'HTTP {r.status_code}: {r.text[:120]}'
        d = r.json()
        mejor, suc = None, None
        for o in d.get('all_results') or d.get('results') or []:
            st = o.get('service_type') or {}
            code = (st.get('code', '') if isinstance(st, dict) else str(st)) or ''
            a = o.get('amounts') or {}
            p = a.get('price_incl_tax') or a.get('price')
            if not p:
                continue
            car = o.get('carrier') or {}
            car = car.get('name') if isinstance(car, dict) else str(car)
            dias = o.get('delivery_time') or {}
            dias = (f"{dias.get('min', '')}-{dias.get('max', '')}" if isinstance(dias, dict) else str(dias))
            if 'pickup' in code.lower():
                if suc is None or float(p) < suc[0]:
                    suc = (float(p), (car or '') + ' (RETIRO EN SUCURSAL)', dias, 'sin envío a domicilio: precio de retiro en sucursal')
                continue
            if mejor is None or float(p) < mejor[0]:
                mejor = (float(p), car or '', dias, '')
        return mejor or suc or (None, '', '', 'sin cotización (ni domicilio ni sucursal)')
    return None, '', '', err


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 1
    salida = sys.argv[1]
    skus = [s.upper() for s in sys.argv[2:]] or SKUS
    with APP.app.app_context():
        cmap = APP._build_precio_compra_map() or {}
        nombres = {r['sku']: r['nombre'] for r in APP.query_db(
            "SELECT sku, nombre FROM productos_compuestos UNION SELECT sku, nombre FROM productos_base")}
        info = {}
        for sku in skus:
            bultos = APP._armar_bultos_cotizador([{'sku': sku, 'cantidad': 1}])
            kg = sum(b['weight'] for b in bultos) / 1000
            m3 = sum(b['height'] * b['width'] * b['length'] for b in bultos) / 1e6
            # declarado: costo + IVA del SKU (sommier = suma de sus componentes)
            comps = APP.query_db("SELECT pb.sku, c.cantidad_necesaria cant FROM productos_compuestos pc "
                                 "JOIN componentes c ON c.producto_compuesto_id=pc.id "
                                 "JOIN productos_base pb ON pb.id=c.producto_base_id WHERE pc.sku=%s", (sku,))
            decl = (sum(costo_iva(cmap, c['sku']) * float(c['cant']) for c in comps) if comps else 0) or costo_iva(cmap, sku)
            info[sku] = {'bultos': bultos, 'kg': kg, 'm3': m3, 'aforado': m3 * AFORO, 'decl': round(decl),
                         'nombre': nombres.get(sku, sku)}
            print(f"{sku}: {len(bultos)} bultos | {kg:.1f} kg | {m3:.3f} m³ | aforado {m3 * AFORO:.1f} kg | decl ${decl:,.0f}")

    tareas = [(d, s) for d in DESTINOS for s in skus]
    print(f'{len(tareas)} cotizaciones...')
    t0 = time.time()
    with ThreadPoolExecutor(4) as ex:
        res = list(ex.map(lambda t: cotizar(info[t[1]]['bultos'], info[t[1]]['decl'], t[0][0], t[0][1], t[0][2]), tareas))
    cot = {(t[0][2], t[0][1], t[1]): r for t, r in zip(tareas, res)}
    errores = sum(1 for r in res if r[0] is None)
    print(f'listo en {time.time() - t0:.0f} s | sin precio: {errores}')

    wb = Workbook()
    neg = Font(bold=True)
    head = PatternFill('solid', fgColor='DDEBF7')
    capf = PatternFill('solid', fgColor='FFF2CC')
    money = '"$"#,##0'

    ws = wb.active
    ws.title = 'Matriz'
    cab = ['Provincia', 'Ciudad', 'CP', 'Capital'] + [f'{s}\n{info[s]["nombre"]}' for s in skus]
    ws.append(cab)
    for d in DESTINOS:
        fila = [d[0], d[1], d[2], 'Sí' if d[3] else ''] + [cot[(d[2], d[1], s)][0] for s in skus]
        ws.append(fila)
        if d[3]:
            for c in ws[ws.max_row]:
                c.fill = capf
        for j, s in enumerate(skus):
            if 'SUCURSAL' in cot[(d[2], d[1], s)][1]:
                ws.cell(ws.max_row, 5 + j).fill = PatternFill('solid', fgColor='F8CBAD')
            elif cot[(d[2], d[1], s)][0] is None:
                ws.cell(ws.max_row, 5 + j).value = 'Zipnova no llega'
    ws.append([])
    ws.append(['Amarillo = capital. Naranja = sin envío a domicilio, precio de RETIRO EN SUCURSAL. '
               'CABA cotiza con el "Flete Propio" cargado en Zipnova.'])
    # promedios por provincia
    ws.append([])
    ws.append(['PROMEDIO POR PROVINCIA'])
    ws[ws.max_row][0].font = neg
    for prov in dict.fromkeys(d[0] for d in DESTINOS):
        fila = [prov, '', '', '']
        for s in skus:
            vals = [cot[(d[2], d[1], s)][0] for d in DESTINOS if d[0] == prov and cot[(d[2], d[1], s)][0]]
            fila.append(round(sum(vals) / len(vals)) if vals else None)
        ws.append(fila)

    ws2 = wb.create_sheet('Detalle')
    ws2.append(['Provincia', 'Ciudad', 'CP', 'Capital', 'SKU', 'Producto', 'Bultos', 'Peso real kg', 'Volumen m³',
                'Peso aforado kg (250)', 'Peso facturable kg', 'Valor declarado', 'Precio Zipnova', 'Transporte',
                'Días', '$ por kg facturable', 'Error'])
    for d in DESTINOS:
        for s in skus:
            p, car, dias, err = cot[(d[2], d[1], s)]
            i = info[s]
            fact = max(i['kg'], i['aforado'])
            ws2.append([d[0], d[1], d[2], 'Sí' if d[3] else '', s, i['nombre'], len(i['bultos']), round(i['kg'], 1),
                        round(i['m3'], 3), round(i['aforado'], 1), round(fact, 1), i['decl'], p, car, dias,
                        round(p / fact) if p else None, err])

    ws3 = wb.create_sheet('Productos')
    ws3.append(['SKU', 'Producto', 'Bulto', 'Largo cm', 'Ancho cm', 'Alto cm', 'Peso kg', 'Volumen m³',
                'Aforado kg (250)', 'Valor declarado (costo+IVA)'])
    for s in skus:
        i = info[s]
        for b in i['bultos']:
            v = b['height'] * b['width'] * b['length'] / 1e6
            ws3.append([s, i['nombre'], b.get('description') or b['sku'], b['length'], b['width'], b['height'],
                        round(b['weight'] / 1000, 1), round(v, 3), round(v * AFORO, 1), None])
        ws3.append([s, 'TOTAL', f"{len(i['bultos'])} bultos", '', '', '', round(i['kg'], 1), round(i['m3'], 3),
                    round(i['aforado'], 1), i['decl']])
        for c in ws3[ws3.max_row]:
            c.font = neg
        ws3.append([])

    for w in (ws, ws2, ws3):
        for c in w[1]:
            c.font = neg
            c.fill = head
            c.alignment = Alignment(wrap_text=True, vertical='center')
        w.freeze_panes = 'A2'
        for col in w.columns:
            largo = max(len(str(c.value or '').split('\n')[0]) for c in col)
            w.column_dimensions[get_column_letter(col[0].column)].width = min(max(10, largo + 2), 40)
    for row in ws.iter_rows(min_row=2, min_col=5):
        for c in row:
            c.number_format = money
    for row in ws2.iter_rows(min_row=2):
        for idx in (11, 12, 15):
            row[idx].number_format = money
    for row in ws3.iter_rows(min_row=2):
        row[9].number_format = money
    ws.auto_filter.ref = f'A1:{get_column_letter(len(cab))}{len(DESTINOS) + 1}'
    ws2.auto_filter.ref = ws2.dimensions
    wb.save(salida)
    print('guardado', salida)
    return 0


if __name__ == '__main__':
    sys.exit(main())
