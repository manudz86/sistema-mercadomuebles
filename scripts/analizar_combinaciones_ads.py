#!/usr/bin/env python3
"""SOLO LECTURA: ¿hay combinaciones de ventas de la tienda web que den lo que Meta y Google
se adjudican (cantidad y $)? ¿Pueden ser disjuntas o tienen que compartir ventas?
Uso: venv/bin/python scripts/analizar_combinaciones_ads.py <desde> <hasta_inclusive> [tolerancia_pesos=0] [con_canceladas]
Toma compras y valor de ads_metricas_diarias (meta / google) del mismo rango.
"""
import itertools
import sys

import pymysql
from dotenv import dotenv_values

desde, hasta = sys.argv[1], sys.argv[2]
TOL = int(sys.argv[3]) if len(sys.argv) > 3 else 0
CON_CANC = len(sys.argv) > 4
env = dotenv_values('/home/cannon/app/config/.env')
db = pymysql.connect(host=env.get('DB_HOST', 'localhost'), user=env.get('DB_RO_USER'),
                     password=env.get('DB_RO_PASSWORD', ''), port=int(env.get('DB_PORT') or 3306),
                     database=env.get('DB_NAME', 'inventario_cannon'),
                     cursorclass=pymysql.cursors.DictCursor)
cur = db.cursor()
cur.execute("SELECT plataforma, SUM(compras) n, SUM(valor_compras) v FROM ads_metricas_diarias "
            "WHERE fecha BETWEEN %s AND %s GROUP BY 1", (desde, hasta))
PLAT = {r['plataforma']: (int(round(float(r['n']))), int(round(float(r['v'])))) for r in cur.fetchall()}
# El valor que manda el pixel/tag = importe_total + costo_flete (verificado 29/11/2026).
cur.execute("SELECT numero_venta, fecha_venta, importe_total + IFNULL(costo_flete,0) AS importe_total, estado "
            "FROM ventas WHERE canal='tienda_web' "
            "AND fecha_venta >= %s AND fecha_venta < DATE_ADD(%s, INTERVAL 1 DAY)"
            + ("" if CON_CANC else " AND IFNULL(estado,'')<>'CANCELADA'") + " ORDER BY fecha_venta",
            (desde, hasta))
V = cur.fetchall()
A = [int(round(float(v['importe_total']))) for v in V]
N = len(A)
print(f'Ventas tienda web {desde}..{hasta}: {N} por ${sum(A):,}' + (' (incluye canceladas)' if CON_CANC else ''))
for p, (n, v) in PLAT.items():
    print(f'  {p}: se adjudica {n} compras por ${v:,}')
print(f'Tolerancia: ±${TOL:,}\n')


def dp_tabla(items, kmax):
    """bits[k] = entero-bitset de sumas alcanzables con exactamente k ítems."""
    bits = [0] * (kmax + 1)
    bits[0] = 1
    for a in items:
        for k in range(kmax, 0, -1):
            bits[k] |= bits[k - 1] << a
    return bits


def sumas_cerca(bitset, objetivo, tol):
    lo = max(0, objetivo - tol)
    ventana = (bitset >> lo) & ((1 << (2 * tol + 1)) - 1)
    return [lo + i for i in range(2 * tol + 1) if ventana >> i & 1]


def cercana(bitset, objetivo):
    """La suma alcanzable más cercana al objetivo (para reportar si no hay match)."""
    d = 0
    while True:
        for s in (objetivo - d, objetivo + d):
            if s >= 0 and bitset >> s & 1:
                return s
        d += 1
        if d > 5_000_000:
            return None


def reconstruir(idx, k, objetivo):
    """Un subconjunto de idx (índices de A) con k elementos y suma == objetivo, o None."""
    elegido, resto = [], list(idx)
    while k > 0:
        for j, i in enumerate(resto):
            quedan = resto[j + 1:]
            t = objetivo - A[i]
            if t < 0:
                continue
            b = dp_tabla([A[x] for x in quedan], k - 1)
            if b[k - 1] >> t & 1:
                elegido.append(i)
                objetivo, k, resto = t, k - 1, quedan
                break
        else:
            return None
    return elegido if objetivo == 0 else None


todos = list(range(N))
sol = {}
for p, (n, v) in PLAT.items():
    if n > N:
        print(f'{p}: imposible, se adjudica más compras ({n}) que ventas ({N})')
        continue
    b = dp_tabla(A, n)[n]
    hits = sumas_cerca(b, v, TOL)
    if hits:
        s = min(hits, key=lambda x: abs(x - v))
        comb = reconstruir(todos, n, s)
        sol[p] = (n, s)
        print(f'{p}: SÍ hay combinaciones de {n} ventas que suman ${s:,} (dif ${s - v:+,}). Un ejemplo:')
        for i in comb:
            print(f"    {V[i]['fecha_venta']}  {V[i]['numero_venta']:<16} ${A[i]:>12,}")
    else:
        c = cercana(b, v)
        print(f'{p}: NO hay {n} ventas que sumen ${v:,} ±{TOL:,}. Lo más cercano: ${c:,} (dif ${c - v:+,})')
    print()

if len(sol) == 2 and 'meta' in PLAT and 'google' in PLAT:
    (nm, vm), (ng, vg) = PLAT['meta'], PLAT['google']
    libres = N - nm - ng
    print(f'¿Pueden ser DISJUNTAS? Meta {nm} + Google {ng} = {nm + ng} ventas por ${vm + vg:,}; '
          f'quedan {libres} ventas fuera, que tendrían que sumar ${sum(A) - vm - vg:,} (±{2 * TOL:,}).')
    if libres < 0:
        print('  NO: se adjudican más compras que ventas totales → por fuerza comparten.')
    else:
        objetivo_fuera = sum(A) - vm - vg
        n_ok, ejemplo = 0, None
        for fuera in itertools.combinations(todos, libres):
            sf = sum(A[i] for i in fuera)
            if abs(sf - objetivo_fuera) > 2 * TOL:
                continue
            resto = [i for i in todos if i not in fuera]
            bg = dp_tabla([A[i] for i in resto], ng)[ng]
            for sg in sumas_cerca(bg, vg, TOL):
                sm = sum(A[i] for i in resto) - sg
                if abs(sm - vm) <= TOL:
                    n_ok += 1
                    if not ejemplo:
                        ejemplo = (fuera, reconstruir(resto, ng, sg))
                    break
        if n_ok:
            print(f'  SÍ: {n_ok} formas de elegir las {libres} ventas que no se adjudica nadie. Ejemplo:')
            fuera, g = ejemplo
            print('   ninguna:', ', '.join(f"{V[i]['numero_venta']} ${A[i]:,}" for i in fuera))
            print('   google :', ', '.join(f"{V[i]['numero_venta']} ${A[i]:,}" for i in g))
        else:
            print('  NO: con estos importes no hay forma de repartirlas sin que compartan ventas.')
