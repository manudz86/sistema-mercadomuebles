#!/usr/bin/env python3
"""SOLO LECTURA: consulta en Payway/Decidir (prod) info de medios de pago por id
(p.ej. 1 Visa, 31 Visa Débito, 104 Mastercard, 105 Mastercard Débito). No mueve plata.
Uso: venv/bin/python scripts/diag_payway_medios.py [ids=1,31,104,105] [bin]
"""
import json
import sys

import requests
from dotenv import dotenv_values

e = dotenv_values('/home/cannon/app/config/.env')
url = (e.get('PAYWAY_API_URL') or 'https://live.decidir.com/api/v2').rstrip('/')
ids = (sys.argv[1] if len(sys.argv) > 1 else '1,31,104,105').split(',')
bin_ = sys.argv[2] if len(sys.argv) > 2 else None
for key_name in ('PAYWAY_PUBLIC_KEY', 'PAYWAY_PRIVATE_KEY'):
    k = e.get(key_name)
    if not k:
        continue
    for pid in ids:
        for path in (f'/payment-methods/{pid}', f'/payment-methods/{pid}/installments'):
            params = {'bin': bin_} if bin_ else {}
            if path.endswith('installments'):
                params.update({'amount': 100000, 'payment_method_id': pid})
            r = requests.get(url + path, headers={'apikey': k}, params=params, timeout=20)
            try:
                d = r.json()
            except ValueError:
                d = r.text
            if isinstance(d, list) and d and isinstance(d[0], dict) and 'idmediopago' in d[0]:
                print(f'{key_name[8:]:<8} GET {path} → {r.status_code} catálogo ({len(d)} medios):')
                for m in d:
                    print(f"    {m.get('idmediopago'):>4}  {m.get('tarjeta')!s:<28} {m.get('descripcion')!s:<30} {m.get('moneda')}")
            else:
                print(f'{key_name[8:]:<8} GET {path} → {r.status_code} {json.dumps(d, ensure_ascii=False)[:300]}')
