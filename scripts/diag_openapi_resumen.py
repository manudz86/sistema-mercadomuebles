#!/usr/bin/env python3
"""SOLO LECTURA: resume un spec OpenAPI/Swagger (JSON): endpoints y, opcionalmente, el
detalle (parámetros, body y respuestas) de los paths que contengan un texto.
Uso: venv/bin/python scripts/diag_openapi_resumen.py <spec.json> [filtro_path] [largo=6000]
"""
import json
import sys

spec = json.load(open(sys.argv[1]))
filtro = sys.argv[2] if len(sys.argv) > 2 else None
largo = int(sys.argv[3]) if len(sys.argv) > 3 else 6000
print('servers:', spec.get('servers') or spec.get('host'))
for p, ops in spec.get('paths', {}).items():
    for m, op in ops.items():
        if not isinstance(op, dict):
            continue
        print(f"{m.upper():<7}{p}  — {op.get('summary') or op.get('operationId') or ''}")
        if filtro and filtro in p:
            print(json.dumps(op, ensure_ascii=False, indent=1)[:largo])
comp = spec.get('components', {}).get('schemas') or spec.get('definitions') or {}
print('\nschemas:', ', '.join(comp))
if filtro and filtro.startswith('#'):
    print(json.dumps(comp.get(filtro[1:]), ensure_ascii=False, indent=1)[:largo])
