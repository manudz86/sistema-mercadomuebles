#!/usr/bin/env python3
"""SOLO LECTURA: envíos Zippin/Zipnova pendientes o en camino, armados como se le mandarían a Atené
(bultos de atene_api.bultos_de_venta: medidas, peso, valor declarado = costo + IVA), con destino
(ciudad, provincia, CP). Para pedirle a Atené una cotización y comparar con Zipnova.
Uso: venv/bin/python scripts/analizar_envios_zipnova_atene.py [venta_id ...]
"""
import os
import re
import sys

os.environ['CANNON_SIN_SCHEDULER'] = '1'
sys.path.insert(0, '/home/cannon/app')
sys.path.insert(0, '/home/cannon/app/scripts')
import app as APP  # noqa: E402
import atene_api as A  # noqa: E402
from analizar_tarifario_ml import cp_de_venta, fmt  # noqa: E402


def main():
    with APP.app.app_context():
        H = {'Authorization': f'Bearer {APP.cargar_ml_token()}'}
        ids = [int(a) for a in sys.argv[1:]] or [r['id'] for r in APP.query_db(
            "SELECT id FROM ventas WHERE metodo_envio='Zippin' AND estado_entrega IN ('pendiente','en_proceso') "
            "AND COALESCE(cancelada_en_ml,0)=0 ORDER BY id")]
        tot_dec = 0
        for vid in ids:
            v = APP.query_one("SELECT id, numero_venta, nombre_cliente, direccion_entrega, costo_flete, estado_entrega "
                              "FROM ventas WHERE id=%s", (vid,))
            cp, ciudad, prov = cp_de_venta(v, H)
            if not ciudad:
                m = re.search(r',\s*([^,]+),\s*([^,]+)\s+CP', v['direccion_entrega'] or '')
                ciudad, prov = (m.group(1).strip(), m.group(2).strip()) if m else ('', '')
            items = APP.query_db("SELECT sku, cantidad FROM items_venta WHERE venta_id=%s", (vid,))
            print(f"### {v['numero_venta']} | {v['nombre_cliente']} | {v['estado_entrega']} | "
                  f"{ciudad}, {prov} CP {cp} | Zipnova cobrado {fmt(float(v['costo_flete'] or 0))}")
            print('   productos:', ', '.join(f"{i['cantidad']}x {i['sku']}" for i in items))
            try:
                bultos = A.bultos_de_venta(vid)
            except Exception as e:
                print('   ERROR bultos:', e)
                continue
            m3 = kg = dec = 0
            for b in bultos:
                q = b['quantity']
                vol = b['height'] * b['width'] * b['length'] / 1e6
                m3 += vol * q
                kg += b['weight'] * q
                dec += b['price'] * q
                print(f"   BULTO | {q} | {b['name']} | {b['length']}x{b['width']}x{b['height']} cm | "
                      f"{b['weight']} kg | {vol:.3f} m3 | decl c/u {fmt(b['price'])}")
            tot_dec += dec
            print(f"   TOTAL | {sum(b['quantity'] for b in bultos)} bultos | {kg:.1f} kg | {m3:.3f} m3 | declarado {fmt(dec)}")
        print(f'\n{len(ids)} envíos | declarado total {fmt(tot_dec)}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
