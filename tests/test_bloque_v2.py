"""R2 · Bloque v2: raíz de Merkle en el encabezado y firma del minero en PoW (cadena construida según los contratos)."""
import json

import pytest

from models import merkle
from models.bloque import EXCLUIDOS_HASH, ErrorValidacion, copiar, hash_bloque, preparar_hasher
from models.cripto import sha256_hex
from models.validacion import validar_cadena
from tests.cadena_v2 import construir_cadena


@pytest.fixture
def cadena_pow():
    """(claves por laboratorio, cadena génesis + 4 bloques PoW firmados con transferencias y sellos)."""
    cadena, claves = construir_cadena(1)
    return claves, copiar(cadena)


def _validar(cadena):
    return validar_cadena(cadena, cadena[0]["hash"])


def _remina(bloque, claves):
    """Recalcula la raíz, busca otro nonce válido y vuelve a firmar (un atacante que reescribe el bloque)."""
    bloque["raiz_merkle"] = merkle.raiz_transacciones(bloque["transacciones"])
    calcular = preparar_hasher(bloque)
    nonce = 0
    while not calcular(nonce).startswith("0" * bloque["dificultad"]):
        nonce += 1
    bloque["nonce"] = nonce
    bloque["hash"] = hash_bloque(bloque)
    bloque["firma_minero"] = claves.firmar(bytes.fromhex(bloque["hash"]))


def test_el_hash_excluye_transacciones_firma_y_hash(cadena_pow):
    _, cadena = cadena_pow
    b = cadena[1]
    assert EXCLUIDOS_HASH == ("hash", "transacciones", "firma_minero")
    encabezado = {k: v for k, v in b.items() if k != "transacciones"}
    assert hash_bloque(encabezado) == b["hash"] == hash_bloque(b)
    esperado = sha256_hex(json.dumps({k: v for k, v in b.items() if k not in EXCLUIDOS_HASH}, sort_keys=True))
    assert esperado == b["hash"]


def test_preparar_hasher_coincide_con_hash_bloque(cadena_pow):
    _, cadena = cadena_pow
    b = cadena[1]
    assert preparar_hasher(b)(b["nonce"]) == b["hash"]
    assert preparar_hasher(cadena[0])(cadena[0]["nonce"]) == cadena[0]["hash"]


def test_todos_los_bloques_llevan_raiz_de_merkle(cadena_pow):
    _, cadena = cadena_pow
    assert cadena[0]["raiz_merkle"] == merkle.RAIZ_VACIA
    for b in cadena[1:]:
        assert b["raiz_merkle"] == merkle.raiz_transacciones(b["transacciones"])
        assert b["firma_minero"] and len(b["firma_minero"]) == 128
    _validar(cadena)


def test_alterar_una_transaccion_rompe_la_raiz_de_merkle(cadena_pow):
    _, cadena = cadena_pow
    cadena[1]["transacciones"][0]["monto"] += 1
    with pytest.raises(ErrorValidacion, match="raíz de Merkle no coincide"):
        _validar(cadena)


def test_quitar_o_agregar_transacciones_rompe_la_raiz(cadena_pow):
    _, cadena = cadena_pow
    extra = copiar(cadena[1]["transacciones"][0])
    cadena[1]["transacciones"].append(extra)
    with pytest.raises(ErrorValidacion, match="raíz de Merkle"):
        _validar(cadena)


def test_raiz_alterada_con_hash_recalculado_rompe_la_firma(cadena_pow):
    red, cadena = cadena_pow
    b = cadena[1]
    b["raiz_merkle"] = sha256_hex("otra raíz")
    b["hash"] = hash_bloque(b)
    with pytest.raises(ErrorValidacion, match="raíz de Merkle no coincide"):
        _validar(cadena)


def test_raiz_con_formato_invalido(cadena_pow):
    _, cadena = cadena_pow
    cadena[1]["raiz_merkle"] = "xyz"
    with pytest.raises(ErrorValidacion, match="raiz_merkle"):
        _validar(cadena)


def test_el_genesis_tambien_compromete_la_raiz(cadena_pow):
    _, cadena = cadena_pow
    cadena[0]["raiz_merkle"] = sha256_hex("falsa")
    with pytest.raises(ErrorValidacion):
        validar_cadena(cadena, cadena[0]["hash"])


def test_firma_minero_alterada(cadena_pow):
    _, cadena = cadena_pow
    f = cadena[1]["firma_minero"]
    cadena[1]["firma_minero"] = f[:-1] + ("0" if f[-1] != "0" else "1")
    with pytest.raises(ErrorValidacion, match="firma_minero inválida"):
        _validar(cadena)


def test_firma_minero_de_otro_nodo(cadena_pow):
    claves, cadena = cadena_pow
    b = cadena[1]
    otro = next(nid for nid in claves if nid != b["proponente"])
    b["firma_minero"] = claves[otro].firmar(bytes.fromhex(b["hash"]))
    with pytest.raises(ErrorValidacion, match="firma_minero inválida"):
        _validar(cadena)


def test_firma_minero_sobre_otro_hash(cadena_pow):
    red, cadena = cadena_pow
    cadena[2]["firma_minero"] = cadena[1]["firma_minero"]
    with pytest.raises(ErrorValidacion, match="firma_minero inválida"):
        _validar(cadena)


def test_pow_sin_firma_minero(cadena_pow):
    _, cadena = cadena_pow
    del cadena[1]["firma_minero"]
    with pytest.raises(ErrorValidacion, match="faltan campos obligatorios: firma_minero"):
        _validar(cadena)


@pytest.mark.parametrize("valor", ["", "00", None, 5])
def test_firma_minero_con_formato_invalido(cadena_pow, valor):
    _, cadena = cadena_pow
    cadena[1]["firma_minero"] = valor
    with pytest.raises(ErrorValidacion, match="firma_minero inválida"):
        _validar(cadena)


def test_robar_el_bloque_cambiando_el_proponente_exige_su_clave(cadena_pow):
    claves, cadena = cadena_pow
    b = cadena[1]
    original = b["proponente"]
    ladron = next(nid for nid in claves if nid != original)
    b["proponente"] = ladron
    _remina(b, claves[original])
    with pytest.raises(ErrorValidacion, match="firma_minero inválida"):    # la firma es del minero original
        _validar(cadena[:2])
    _remina(b, claves[ladron])
    _validar(cadena[:2])                                       # el ladrón sí puede firmar su propio bloque...
    with pytest.raises(ErrorValidacion, match="hash_anterior no coincide"):
        _validar(cadena)                                       # ...pero el bloque siguiente ya no enlaza
