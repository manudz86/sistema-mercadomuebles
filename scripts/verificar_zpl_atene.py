#!/usr/bin/env python3
"""Verifica atene_api.pdf_a_zpl: decodifica el ^GFA comprimido con un decodificador independiente,
lo compara bit a bit con el rasterizado de Ghostscript y guarda un PNG de cada etiqueta decodificada.
Uso: venv/bin/python scripts/verificar_zpl_atene.py <etiqueta.pdf> <dir_salida>
"""
import glob
import re
import subprocess
import sys
import tempfile

sys.path.insert(0, '/home/cannon/app')
import atene_api as A  # noqa: E402
from PIL import Image  # noqa: E402


def decodificar(datos, bpr, total):
    filas, fila, ant, i = [], '', None, 0
    n_hex = bpr * 2

    def cerrar(f):
        nonlocal ant
        filas.append(f); ant = f

    while i < len(datos):
        c = datos[i]
        if c == ':':
            cerrar(ant); i += 1; continue
        if c == ',':
            cerrar(fila.ljust(n_hex, '0')); fila = ''; i += 1; continue
        if c == '!':
            cerrar(fila.ljust(n_hex, 'F')); fila = ''; i += 1; continue
        rep = 0
        while 'G' <= datos[i] <= 'Y' or 'g' <= datos[i] <= 'z':
            d = datos[i]
            rep += (ord(d) - ord('G') + 1) if d <= 'Y' else (ord(d) - ord('g') + 1) * 20
            i += 1
        fila += datos[i] * (rep or 1); i += 1
        if len(fila) == n_hex:
            cerrar(fila); fila = ''
        elif len(fila) > n_hex:
            raise ValueError('fila desbordada')
    assert len(filas) * bpr == total, (len(filas), bpr, total)
    return bytes.fromhex(''.join(filas))


pdf, salida = sys.argv[1], sys.argv[2]
data = open(pdf, 'rb').read()
zpl = A.pdf_a_zpl(data)
print(f'ZPL: {len(zpl):,} bytes, {zpl.count("^XA")} etiqueta(s)')
with tempfile.TemporaryDirectory() as td:
    subprocess.run(['gs', '-q', '-dSAFER', '-dBATCH', '-dNOPAUSE', '-sDEVICE=pnggray', '-r203',
                    '-dTextAlphaBits=1', '-dGraphicsAlphaBits=1', f'-sOutputFile={td}/p%03d.png', pdf],
                   check=True)
    pngs = sorted(glob.glob(f'{td}/p*.png'))
    for k, (m, png) in enumerate(zip(re.finditer(r'\^GFA,(\d+),(\d+),(\d+),(.*?)\^FS', zpl), pngs), 1):
        total, bpr, datos = int(m.group(1)), int(m.group(3)), m.group(4)
        bits = decodificar(datos, bpr, total)
        h = total // bpr
        im = Image.open(png).convert('L').point(lambda v: 0 if v < 128 else 255, '1')
        w = im.size[0]
        ref = bytearray(b ^ 0xFF for b in im.tobytes())
        mask = (0xFF << (8 - w % 8)) & 0xFF if w % 8 else 0xFF
        for y in range(h):
            ref[y * bpr + bpr - 1] &= mask
        print(f'etiqueta {k}: {w}x{h} dots, comprimido {len(datos):,} chars vs {total * 2:,} sin comprimir '
              f'— idéntica al original: {bytes(ref) == bits}')
        Image.frombytes('1', (bpr * 8, h), bytes(b ^ 0xFF for b in bits)).save(f'{salida}/zpl_dec_{k}.png')
open(f'{salida}/etiqueta.zpl', 'w').write(zpl)
print('→', salida)
