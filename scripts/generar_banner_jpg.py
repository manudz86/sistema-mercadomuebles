#!/usr/bin/env python3
"""Convierte una imagen (PNG) a JPG liviano para los banners de la tienda.
Uso: venv/bin/python scripts/generar_banner_jpg.py <entrada> <salida.jpg> [ancho_max=2167] [calidad=84]
"""
import os
import sys

from PIL import Image

src, dst = sys.argv[1], sys.argv[2]
ancho_max = int(sys.argv[3]) if len(sys.argv) > 3 else 2167
calidad = int(sys.argv[4]) if len(sys.argv) > 4 else 84
if os.path.exists(dst):
    sys.exit(f'ya existe {dst} — no lo piso')
im = Image.open(src).convert('RGB')
if im.width > ancho_max:
    im = im.resize((ancho_max, round(im.height * ancho_max / im.width)), Image.LANCZOS)
im.save(dst, 'JPEG', quality=calidad, optimize=True, progressive=True)
print(f'{dst}: {im.width}x{im.height}, {os.path.getsize(dst) // 1024} KB')
