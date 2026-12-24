#!/usr/bin/env python3
"""SOLO LECTURA: renderiza la home de la tienda simulando días (?navidad_dia=) y muestra
qué banner y tema salen. Uso: venv/bin/python scripts/probar_navidad_tienda.py
"""
import os
import sys

os.environ['CANNON_SIN_SCHEDULER'] = '1'
sys.path.insert(0, '/home/cannon/app')
import app as APP  # noqa: E402
import tienda_bp as T  # noqa: E402

for dia in ('2026-12-23', '2026-12-24', '2026-12-26', '2026-12-28', '2026-12-29', '2026-12-30'):
    for p3 in (False, True):
        orig = T.promo_3sin_activa
        T.promo_3sin_activa = (lambda v=p3: v)
        try:
            with APP.app.test_request_context(f'/tienda/?navidad_dia={dia}'):
                html = T.home()
                html = html if isinstance(html, str) else html.get_data(as_text=True)
        finally:
            T.promo_3sin_activa = orig
        print(f"{dia} 3cuotas={'sí' if p3 else 'no'}: navidad_banner={'navidad2026_desktop' in html} "
              f"3cuotas_banner={'Banners-05.jpg' in html} rotación_normal={'Banners-01.jpg' in html} "
              f"tema={'--navy:#17402e' in html} ticker_fiestas={'Felices fiestas' in html} dots={html.count('goToSlide(')}")
