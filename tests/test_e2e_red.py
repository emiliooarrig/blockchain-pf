"""Extremo a extremo: red de 3 PROCESOS reales (`app.py --modo nodo`) recorriendo el guion §3.7 completo.

El guion vive en scripts/demo_e2e.py (es también la demo automática del plan B); aquí se ejecuta en silencio, se
afirman las evidencias principales y se revisan los archivos y logs que dejaron los procesos.
Límite total: 90 s (un guardián mata los procesos si algo se cuelga).
"""
import json
import os
import time

import pytest

from models.keystore import CONTRASENA_MIN
from models.validacion import validar_cadena
from scripts.demo_e2e import Guion, RedLocal

CONTRASENA = "contrasena-e2e-no-secreta-987"
LIMITE_TOTAL = 90.0

pytestmark = pytest.mark.e2e


def test_guion_completo_con_tres_procesos(tmp_path):
    assert len(CONTRASENA) >= CONTRASENA_MIN
    t0 = time.monotonic()
    red = RedLocal(str(tmp_path / "red"), CONTRASENA, limite_total=LIMITE_TOTAL - 5, dificultad=2)
    lineas: list[str] = []
    try:
        red.lanzar_todos()
        guion = Guion(red, CONTRASENA, str(tmp_path / "evidencia"), salida=lineas.append)
        ev = guion.ejecutar()

        # --- evidencias del guion
        assert "CERTIFICADO VÁLIDO" in ev["verificador_valido"]
        assert "el documento no coincide con el hash sellado" in ev["verificador_invalido"]
        assert set(ev["ataques"]) == {"merkle_falsa", "sello_alterado"}
        assert ev["rechazos_bitacora"] is True
        assert any("Paso 9" in l for l in lineas) and any("intactas" in l for l in lineas)

        # --- los 3 nodos terminan con la misma cadena, válida, también en disco
        resumenes = {n.id: n.resumen() for n in guion.todos}
        assert len(set(resumenes.values())) == 1
        assert resumenes["LAB-A"][0] == ev["altura_final"]
        # --- ningún secreto en la API, la bitácora ni los logs de los procesos
        for n in guion.todos:
            assert CONTRASENA not in json.dumps(n.estado())
            assert n.estado()["nodo"]["desbloqueado"] is True
        assert CONTRASENA not in red.logs()
        assert CONTRASENA not in "\n".join(lineas)
    finally:
        red.cerrar()

    # procesos cerrados y cadenas en disco revalidables de forma independiente
    assert all(n.proceso.poll() is not None for n in red.nodos.values())
    with open(red.ruta_genesis, encoding="utf-8") as f:
        genesis = json.load(f)
    puntas = set()
    for nid, n in red.nodos.items():
        with open(os.path.join(n.datos, "cadena.json"), encoding="utf-8") as f:
            cadena = json.load(f)
        validar_cadena(cadena, genesis["hash"])
        puntas.add(cadena[-1]["hash"])
        assert not [x for x in os.listdir(n.datos) if x.startswith("cadena.json.corrupto")]
    assert len(puntas) == 1
    assert time.monotonic() - t0 < LIMITE_TOTAL, "el e2e tardó más de 90 s"


def test_preparar_deja_la_red_lista_con_la_cadena_vacia(tmp_path):
    """`demo_e2e.py --dejar-abiertos`: nodos desbloqueados y en malla, pero sin bloques ni pendientes (sólo génesis)."""
    red = RedLocal(str(tmp_path / "red"), CONTRASENA, limite_total=40, dificultad=2)
    lineas: list[str] = []
    try:
        red.lanzar_todos()
        guion = Guion(red, CONTRASENA, str(tmp_path / "evidencia"), salida=lineas.append)
        guion.preparar()
        for n in guion.todos:
            e = n.estado()
            assert e["nodo"]["desbloqueado"] is True and e["nodo"]["altura"] == 0
            assert len(n.pares()) == 2 and n.pendientes() == []
        assert len({n.nodo()["punta"] for n in guion.todos}) == 1          # la punta común es el génesis
        assert any("sólo tiene el génesis" in l for l in lineas) and not any("Paso 2" in l for l in lineas)
    finally:
        red.cerrar()
    for n in red.nodos.values():                     # sin bloques no hay nada que persistir más allá del génesis
        ruta = os.path.join(n.datos, "cadena.json")
        if os.path.exists(ruta):
            with open(ruta, encoding="utf-8") as f:
                assert len(json.load(f)) == 1
