#!/usr/bin/env python3
"""ESCRIBE en Atené y en atene_envios (por eso sin prefijo preautorizado).
Vuelve a crear en Atené una ME1 (flete propio de ML) cuyas órdenes de Atené quedaron TODAS canceladas,
para que vuelva a figurar pendiente. Usa _crear_me1 (misma lógica que el botón "Enviar a Atené"
cuando Atené no la importó): dirección del envío de ML, nuestros bultos con valor declarado = costo+IVA,
sale_number = ID de envío. La fila de atene_envios se pisa con la orden nueva.
Sin --ok solo simula (muestra lo que crearía).
Uso: venv/bin/python scripts/recrear_atene_me1.py <venta_id> [--ok]
"""
import os
import sys

import requests

os.environ['CANNON_SIN_SCHEDULER'] = '1'
sys.path.insert(0, '/home/cannon/app')
import app as APP  # noqa: E402
import atene_api as A  # noqa: E402
import atene_flex as F  # noqa: E402

ML = 'https://api.mercadolibre.com'


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    ok = '--ok' in sys.argv
    if len(args) != 1:
        print(__doc__)
        return 1
    vid = int(args[0])
    with APP.app.app_context():
        v = APP.query_one("SELECT id, numero_venta, estado_entrega, COALESCE(cancelada_en_ml,0) c "
                          "FROM ventas WHERE id=%s", (vid,))
        if not v or not F.es_me1(APP.query_one("SELECT * FROM ventas WHERE id=%s", (vid,))):
            print('venta inexistente o no es ME1')
            return 1
        if v['c']:
            print('cancelada en ML: no se recrea')
            return 1
        H = {'Authorization': f'Bearer {APP.cargar_ml_token()}'}
        o = requests.get(f"{ML}/orders/{v['numero_venta'][3:]}", headers=H, timeout=20).json()
        if o.get('status') == 'cancelled':
            print('orden cancelada en ML: no se recrea')
            return 1
        sid = str((o.get('shipping') or {}).get('id') or '')
        sh = requests.get(f'{ML}/shipments/{sid}', headers=H, timeout=20).json()
        print(f"venta {vid} {v['numero_venta']} ({v['estado_entrega']}) | envío ML {sid}: "
              f"{sh.get('status')}/{sh.get('substatus')} mode={sh.get('mode')}")
        if sh.get('mode') != 'me1' or sh.get('status') in ('delivered', 'cancelled', 'not_delivered'):
            print('el envío de ML no es ME1 o ya terminó: no se recrea')
            return 1
        todas = [o2 for o2 in list(A.ordenes_me1(ttl=0).values()) if str(o2.get('sale_number')) == sid]
        activa = F.orden_me1(sid)
        if activa:
            print(f"ya hay una orden activa en Atené: {activa['id']} ({activa.get('delivery_stage')}); nada que hacer")
            return 1
        print(f"órdenes previas en Atené (todas canceladas): {[o2['id'] for o2 in todas] or 'no visibles en el listado'}")
        r = F._crear_me1(vid, sh, sid, 'manual', 'claude', not ok, 0)
        print(r['msg'])
        if not ok:
            for p in A.bultos_de_venta(vid):
                print(f"   {p['quantity']}× {p['description']:38} declarado ${p['price']:>10,.0f}")
            print('\n(simulación: correr con --ok para crearla)')
    return 0


if __name__ == '__main__':
    sys.exit(main())
