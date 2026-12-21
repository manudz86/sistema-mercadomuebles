#!/usr/bin/env python3
"""SOLO LECTURA: prueba endpoints GET de Zipnova para encontrar el tarifario de Flete Propio (tariff 1288).
Uso: venv/bin/python scripts/diag_zipnova_tarifas.py [path ...]
"""
import os
import sys

import requests

os.environ['CANNON_SIN_SCHEDULER'] = '1'
sys.path.insert(0, '/home/cannon/app')
import app as APP  # noqa: E402

acc = APP.ZIPNOVA_ACCOUNT_ID_ADM
paths = sys.argv[1:] or ['/tariffs', '/tariffs/1288', '/tariffs/1288/locations', f'/accounts/{acc}/tariffs',
                         '/carriers', f'/accounts/{acc}/carriers', '/rates', '/tariff-locations', '/tariffs/1288/rates',
                         f'/accounts/{acc}', '/logistic_types', '/own_fleet', '/carriers/own']
print('base', APP.ZIPNOVA_BASE_URL_ADM)
for p in paths:
    try:
        r = requests.get(f'{APP.ZIPNOVA_BASE_URL_ADM}{p}', auth=APP._zipnova_auth_adm(), timeout=30,
                         params={'account_id': acc})
        print(f'{r.status_code} {p} | {r.headers.get("content-type", "")[:30]} | {r.text[:400]!r}')
    except Exception as e:
        print('ERR', p, e)
