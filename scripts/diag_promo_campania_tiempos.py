#!/usr/bin/env python3
"""SOLO LECTURA (GET a ML): mide cuánto tarda traer los ítems de una campaña como lo hace
/promociones-ml/campania (paginado por searchAfter) y cuántas páginas / ítems / repetidos trae.
Uso: venv/bin/python scripts/diag_promo_campania_tiempos.py P-MLA18325002 [max_paginas]
"""
import os
import sys
import time

os.environ['CANNON_SIN_SCHEDULER'] = '1'
sys.path.insert(0, '/home/cannon/app')
import app as APP  # noqa: E402

camp_id = sys.argv[1]
max_pag = int(sys.argv[2]) if len(sys.argv) > 2 else 40
tok = APP.cargar_ml_token()
camps = APP._promo_campanias(tok)
camp = next((c for c in camps if c.get('id') == camp_id), None)
if not camp:
    sys.exit(f'campaña {camp_id} no encontrada')
ctype = camp.get('type')
print(camp_id, ctype, camp.get('name'))
t0 = time.time(); ids = []; sa = None; pag = 0
while pag < max_pag:
    p = {'promotion_type': ctype, 'app_version': 'v2', 'limit': 50}
    if sa:
        p['search_after'] = sa
    t = time.time()
    r = APP.ml_request('get', f'https://api.mercadolibre.com/seller-promotions/promotions/{camp_id}/items', tok, params=p)
    pag += 1
    if r.status_code != 200:
        print('HTTP', r.status_code, r.text[:200]); break
    d = r.json(); res = d.get('results') or []
    ids += [x.get('id') for x in res]
    sa = (d.get('paging') or {}).get('searchAfter')
    if pag <= 3 or pag % 10 == 0:
        print(f'  pág {pag}: {len(res)} ítems, {time.time() - t:.1f}s, total paging={d.get("paging", {}).get("total")}, únicos={len(set(ids))}')
    if not res or not sa:
        break
print(f'páginas {pag} | ítems {len(ids)} | únicos {len(set(ids))} | {time.time() - t0:.1f}s | ¿quedaban más? {bool(sa) and pag >= max_pag}')
mapa = {r['mla_id'] for r in APP.query_db("SELECT mla_id FROM sku_mla_mapeo WHERE activo = TRUE")}
mios = [i for i in set(ids) if i in mapa]
print('mapeados a mis SKUs:', len(mios))
t = time.time()
APP._cuotas_reales_map(tok, mios[:40])
print(f'cuotas de {min(40, len(mios))} publis: {time.time() - t:.1f}s')
