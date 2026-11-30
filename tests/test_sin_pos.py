"""Proof of Stake se eliminó del sistema (2026-11-27): el único consenso es Proof of Work.
Estas pruebas fijan que nada de PoS sigue aceptándose ni respondiendo."""
import pytest

from models.bloque import ErrorValidacion, copiar
from models.validacion import validar_bloque, validar_cadena
from tests.cadena_v2 import Claves, construir_cadena, crear_genesis, hash_bloque


# ---------------------------------------------------------------- núcleo: génesis y bloques
def test_genesis_con_consenso_pos_se_rechaza():
    claves = {n: Claves() for n in ("LAB-A", "LAB-B")}
    g = crear_genesis(claves)
    g["parametros"]["consenso"] = "pos"
    g["hash"] = hash_bloque(g)
    with pytest.raises(ErrorValidacion, match="parámetros inválidos"):
        validar_cadena([g], g["hash"])


def test_bloque_con_campos_pos_se_rechaza_por_campos_desconocidos():
    cadena, _ = construir_cadena(1)
    bloque = copiar(cadena[1])
    bloque.update({"validadores": [], "intento": 0, "excluidos": [], "castigos": [], "firma_proponente": "", "votos": []})
    bloque["hash"] = hash_bloque(bloque)
    with pytest.raises(ErrorValidacion, match="campos desconocidos: .*validadores"):
        validar_bloque(_estado_previo(cadena[:2]), bloque)


def test_cadena_con_un_bloque_pos_se_rechaza():
    cadena, _ = construir_cadena(1)
    cadena = copiar(cadena)
    cadena[2]["votos"] = []
    with pytest.raises(ErrorValidacion, match="campos desconocidos: votos"):
        validar_cadena(cadena, cadena[0]["hash"])


def test_bloque_pow_sin_firma_minero_ni_dificultad_no_se_acepta_como_pos():
    cadena, _ = construir_cadena(1)
    bloque = copiar(cadena[1])
    for campo in ("dificultad", "firma_minero"):
        del bloque[campo]
    with pytest.raises(ErrorValidacion, match="faltan campos obligatorios"):
        validar_bloque(_estado_previo(cadena[:2]), bloque)


def _estado_previo(cadena):
    """Estado de cuentas justo antes del último bloque de la cadena."""
    from models.bloque import Estado
    estado = Estado(cadena[0])
    for b in cadena[1:-1]:
        validar_bloque(estado, b)
    return estado
