"""Páginas: la interfaz del nodo trae sus 10 secciones, sólo existen las vistas Nodo, Ataques y Auditoría, y el JS no
inserta HTML sin escapar."""
import json
import os
import re

import pytest

from app import create_app_nodo
from tests.laboratorios import crear_laboratorios

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SECCIONES = ["identidad", "red", "sellar", "firmas", "minado", "cadena", "consenso", "prioridad", "verificacion", "cuentas"]


@pytest.fixture(scope="module")
def cliente_nodo(tmp_path_factory):
    carpeta = tmp_path_factory.mktemp("labs_vistas")
    genesis, rutas, _ = crear_laboratorios(carpeta)
    ruta = carpeta / "genesis.json"
    ruta.write_text(json.dumps(genesis), encoding="utf-8")
    app = create_app_nodo(str(carpeta / "datos"), str(ruta), "LAB-A", puerto_p2p=0, ruta_clave=rutas["LAB-A"],
                          host_p2p="127.0.0.1")
    return app.test_client()


def test_nodo_pagina_principal_tiene_las_diez_secciones(cliente_nodo):
    r = cliente_nodo.get("/")
    assert r.status_code == 200
    html = r.get_data(as_text=True)
    for s in SECCIONES:
        assert f'id="seccion-{s}"' in html
    assert 'id="seccion-ataques"' not in html
    assert 'type="password"' in html and 'autocomplete="current-password"' in html
    assert "sellalo.js" in html and "comun.js" in html and "styles.css" in html


def test_nodo_sirve_sus_estaticos(cliente_nodo):
    for js in ("sellalo.js", "comun.js", "pasos.js", "auditoria.js", "ataques.js"):
        assert cliente_nodo.get(f"/static/{js}").status_code == 200
    assert cliente_nodo.get("/static/styles.css").status_code == 200


@pytest.mark.parametrize("ruta", ["/simulador", "/rubrica", "/static/app.js", "/static/rubrica.js", "/api/pow/estado",
                                  "/api/sellalo/rubrica", "/api/sellalo/entrega"])
def test_simulador_y_rubrica_ya_no_existen(cliente_nodo, ruta):
    assert cliente_nodo.get(ruta).status_code == 404


def test_sellalo_js_no_inserta_html_sin_escapar():
    js = ""
    for nombre in ("comun.js", "pasos.js", "sellalo.js", "auditoria.js", "ataques.js"):
        with open(os.path.join(RAIZ, "views", "static", nombre), encoding="utf-8") as f:
            js += f.read() + "\n"
    codigo = "\n".join(l for l in js.splitlines() if not l.lstrip().startswith("//"))
    for m in re.finditer(r"innerHTML\s*\+?=([^;\n]*)", codigo):
        asignacion = m.group(1)
        assert not re.search(r"[+`$]", asignacion) or "esc(" in asignacion, asignacion
    assert "alert(" not in codigo and "confirm(" not in codigo and "prompt(" not in codigo
    assert "localStorage" not in codigo
