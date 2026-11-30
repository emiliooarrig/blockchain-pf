"""Vista Nodo: 10 secciones numeradas, barra de 5 grupos con rangos y barra lateral «Sellar tu cuaderno» de 9 pasos."""
import json
import os
import re
import shutil
import subprocess

import pytest

from app import create_app_nodo
from tests.laboratorios import crear_laboratorios

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ESTATICOS = os.path.join(RAIZ, "views", "static")
ORDEN = ["identidad", "red", "sellar", "firmas", "minado", "cadena", "consenso", "prioridad", "verificacion", "cuentas"]
PASOS = [("desbloquear", "identidad", 1), ("conectar", "red", 2), ("documento", "sellar", 3), ("autores", "sellar", 3),
         ("proponer", "sellar", 3), ("firmas", "firmas", 4), ("minar", "minado", 5), ("replicar", "cadena", 6),
         ("certificado", "prioridad", 8)]


@pytest.fixture(scope="module")
def html(tmp_path_factory):
    carpeta = tmp_path_factory.mktemp("labs_pasos")
    genesis, rutas, _ = crear_laboratorios(carpeta)
    ruta = carpeta / "genesis.json"
    ruta.write_text(json.dumps(genesis), encoding="utf-8")
    app = create_app_nodo(str(carpeta / "datos"), str(ruta), "LAB-A", puerto_p2p=0, ruta_clave=rutas["LAB-A"], host_p2p="127.0.0.1")
    return app.test_client().get("/").get_data(as_text=True)


def test_las_diez_secciones_en_el_nuevo_orden_con_su_numero(html):
    # 1–9 en la columna principal; la 10 (cuentas y bitácora) es una columna lateral fija junto a «Sellar tu cuaderno».
    assert re.findall(r'<section class="card" id="seccion-(\w+)"', html) == ORDEN[:9]
    assert re.findall(r'<aside class="bitacora-barra" id="seccion-(\w+)"', html) == ORDEN[9:]
    for i, s in enumerate(ORDEN, 1):
        m = re.search(rf'<h2 id="t-{s}"><span class="step" aria-hidden="true">(\d+)</span>', html)
        assert m and int(m.group(1)) == i
        tras_titulo = html[html.index(f'id="t-{s}"'):][:600]   # en la 10 el botón «Cerrar» va entre el título y la ayuda
        assert re.search(r'\n\s*<p class="que-hacer"><strong>Qué hacer aquí:</strong> \S', tras_titulo)


def test_barra_de_grupos_con_rangos_y_select_con_las_diez(html):
    grupos = re.findall(r'href="#(seccion-\w+)" data-grupo="\w+" data-secciones="([^"]+)">([^<]+)<', html)
    assert [g[2] for g in grupos] == ["1–2 Preparar", "3–4 Sellar", "5–7 Minar", "8–9 Comprobar", "10 Cuentas"]
    assert [g[1].split() for g in grupos] == [ORDEN[0:2], ORDEN[2:4], ORDEN[4:7], ORDEN[7:9], ORDEN[9:]]
    opciones = re.findall(r'<option value="(seccion-\w+)">(\d+) · ', html)
    assert [(o[0], int(o[1])) for o in opciones] == [(f"seccion-{s}", i) for i, s in enumerate(ORDEN, 1)]


def test_barra_lateral_con_nueve_pasos_enlazados(html):
    assert 'id="pasos-barra"' in html and "Sellar tu cuaderno" in html
    assert 'role="progressbar"' in html and 'id="pasos-resumen" aria-live="polite"' in html
    ids = re.findall(r'<li class="paso paso-pendiente" id="paso-(\w+)"', html)
    assert ids == [p[0] for p in PASOS]
    for k, sec, n in PASOS:
        bloque = html[html.index(f'id="paso-{k}"'):]
        assert f'<a class="paso-ir small" href="#seccion-{sec}">Ir a §{n}</a>' in bloque.split("</li>")[0]
        assert f'id="seccion-{sec}"' in html
    assert 'id="pasos-otra"' in html


def test_boton_flotante_con_aria_expanded(html):
    m = re.search(r'<button[^>]*id="pasos-flotante"[^>]*>', html)
    assert m and 'aria-expanded="false"' in m.group(0) and 'aria-controls="pasos-barra"' in m.group(0)
    assert "Pasos:" in html and "pasos.js" in html


def test_bitacora_lateral_junto_a_los_pasos(html):
    # Bitácora y créditos viven en la misma columna lateral que «Sellar tu cuaderno», fuera de <main>.
    main = html[html.index('<main id="app">'):html.index("</main>")]
    assert 'id="bitacora"' not in main and 'id="cuentas-cuerpo"' not in main
    laterales = html[html.index('<div class="laterales">'):]
    assert laterales.index('id="pasos-barra"') < laterales.index('id="seccion-cuentas"')
    for ancla in ('id="bitacora"', 'id="filtro-bitacora"', 'id="cuentas-cuerpo"', 'id="bitacora-cerrar"'):
        assert ancla in laterales
    m = re.search(r'<button[^>]*id="bitacora-flotante"[^>]*>', html)
    assert m and 'aria-expanded="false"' in m.group(0) and 'aria-controls="seccion-cuentas"' in m.group(0)


def test_js_valido_y_sin_innerhtml_con_datos():
    for nombre in ("pasos.js", "sellalo.js", "comun.js"):
        ruta = os.path.join(ESTATICOS, nombre)
        codigo = open(ruta, encoding="utf-8").read()
        assert not re.search(r"innerHTML\s*\+?=", codigo)
        assert not re.search(r"\b(alert|confirm|prompt)\(", codigo)
        assert "ataque" not in codigo.lower() or nombre == "comun.js"
        if shutil.which("node"):
            r = subprocess.run(["node", "--check", ruta], capture_output=True, text=True)
            assert r.returncode == 0, r.stderr
