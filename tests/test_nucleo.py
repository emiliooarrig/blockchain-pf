"""Núcleo compartido (bloque, transacciones, PoW, validación de cadenas) sobre cadenas de la red Sellalo.

Reemplaza a las pruebas que usaban el simulador del medio término como arnés (test_cadena, test_transacciones,
test_pow): las mismas reglas, ahora sobre cadenas construidas según los contratos (tests/cadena_v2.py) y sobre un
NodoCompleto real (tests/laboratorios.py).
"""
import pytest

from models.bloque import (ErrorValidacion, Estado, aplicar_transacciones, copiar, hash_bloque, nueva_transaccion,
                           preparar_hasher, revisar_transaccion, serializar)
from models.cripto import verificar
from models.errores import ErrorEntrada
from models.merkle import raiz_transacciones
from models.pow import cumple_objetivo
from models.validacion import validar_bloque, validar_cadena
from tests.cadena_v2 import T0, construir_cadena, minar_bloque, transferencia
from tests.laboratorios import crear_laboratorios, nuevo_nodo, rama
from tests.laboratorios import transferencia as tx_lab


@pytest.fixture
def cadena():
    """(cadena génesis + 4 bloques PoW con transferencias y sellos, claves por laboratorio)."""
    c, claves = construir_cadena(1)
    return copiar(c), claves


def _validar(c):
    return validar_cadena(c, c[0]["hash"])


def _remina(bloque, clave):
    calcular = preparar_hasher(bloque)
    bloque["nonce"] = next(i for i in range(1_000_000) if cumple_objetivo(calcular(i), bloque["dificultad"]))
    bloque["hash"] = hash_bloque(bloque)
    bloque["firma_minero"] = clave.firmar(bytes.fromhex(bloque["hash"]))


# ---------------------------------------------------------------- cadena
def test_cadena_valida(cadena):
    c, _ = cadena
    assert _validar(c).altura == 4


def test_hash_alterado(cadena):
    c, _ = cadena
    c[2]["hash"] = "f" * 64
    with pytest.raises(ErrorValidacion, match="bloque #2: el hash no coincide"):
        _validar(c)


def test_hash_anterior_alterado(cadena):
    c, _ = cadena
    c[3]["hash_anterior"] = "0" * 64
    with pytest.raises(ErrorValidacion, match="bloque #3: hash_anterior no coincide"):
        _validar(c)


def test_bloque_intermedio_alterado_rompe_toda_la_cadena(cadena):
    """Se modifica el bloque 2 y se recalcula su hash: falla su PoW/firma, y ni reenlazando el 3 se salva."""
    c, _ = cadena
    c[2]["transacciones"][0]["monto"] += 1
    c[2]["hash"] = hash_bloque(c[2])
    with pytest.raises(ErrorValidacion, match="bloque #2"):
        _validar(c)
    c[3]["hash_anterior"] = c[2]["hash"]
    c[3]["hash"] = hash_bloque(c[3])
    with pytest.raises(ErrorValidacion):
        _validar(c)


def test_bloque_intermedio_reminado_rompe_el_enlace_del_siguiente(cadena):
    """El minero reescribe su propio bloque 2 (válido por sí solo: nueva PoW y nueva firma): el 3 ya no enlaza."""
    c, claves = cadena
    c[2]["timestamp"] += 1
    _remina(c[2], claves[c[2]["proponente"]])
    _validar(c[:3])
    with pytest.raises(ErrorValidacion, match="bloque #3: hash_anterior no coincide"):
        _validar(c)


def test_transaccion_alterada_con_raiz_recalculada_falla_por_la_firma(cadena):
    c, claves = cadena
    c[2]["transacciones"][0]["monto"] += 1
    c[2]["raiz_merkle"] = raiz_transacciones(c[2]["transacciones"])
    _remina(c[2], claves[c[2]["proponente"]])
    with pytest.raises(ErrorValidacion, match="bloque #2: transacción 1: firma inválida"):
        _validar(c)


def test_genesis_alterado(cadena):
    c, _ = cadena
    original = c[0]["hash"]
    c[0]["cuentas"]["LAB-A"]["saldo"] = 10**6
    c[0]["hash"] = hash_bloque(c[0])
    with pytest.raises(ErrorValidacion, match="génesis"):
        validar_cadena(c, original)


def test_bloque_con_campo_extra_o_faltante(cadena):
    c, _ = cadena
    c[1]["extra"] = 1
    with pytest.raises(ErrorValidacion, match="campos desconocidos"):
        _validar(c)
    del c[1]["extra"]
    del c[1]["proponente"]
    with pytest.raises(ErrorValidacion, match="faltan campos"):
        _validar(c)


def test_bloque_sin_transacciones(cadena):
    c, claves = cadena
    b = minar_bloque(c[-1], [], claves, "LAB-B")
    with pytest.raises(ErrorValidacion, match="no contiene transacciones"):
        _validar(c + [b])


def test_recompensa_falsa(cadena):
    c, claves = cadena
    c[4]["recompensa"] = 1000
    _remina(c[4], claves[c[4]["proponente"]])
    with pytest.raises(ErrorValidacion, match="recompensa falsa"):
        _validar(c)


def test_recompensa_madura_tras_las_confirmaciones(cadena):
    c, claves = cadena
    estado = Estado(c[0])
    for b in c[1:]:
        validar_bloque(estado, b)
    assert estado.pendiente_de("LAB-A") == 20 and estado.saldos["LAB-A"] < 100 + 20   # bloques 1 y 4, sin madurar
    for i in range(6):                                                              # 6 confirmaciones más
        b = minar_bloque(c[-1], [transferencia("LAB-B", "LAB-C", 1, T0 + 100 + i, claves)], claves, "LAB-B")
        c.append(b)
        validar_bloque(estado, b)
    assert estado.pendiente_de("LAB-A") == 0                                        # ya maduraron ambas
    assert _validar(c).saldos == estado.saldos


# ---------------------------------------------------------------- transacciones
def test_firma_valida_y_serializacion_canonica(cadena):
    _, claves = cadena
    tx = transferencia("LAB-A", "LAB-B", 10, T0 + 50, claves)
    assert serializar(tx) == b'{"emisor":"LAB-A","monto":10,"receptor":"LAB-B","timestamp":%s}' % repr(tx["timestamp"]).encode()
    assert verificar(claves["LAB-A"].publica, serializar(tx), tx["firma"])


def test_firma_alterada_o_de_otra_clave(cadena):
    c, claves = cadena
    estado = _validar(c)
    tx = transferencia("LAB-A", "LAB-B", 10, T0 + 50, claves)
    tx["firma"] = tx["firma"][:-1] + ("0" if tx["firma"][-1] != "0" else "1")
    with pytest.raises(ErrorValidacion, match="firma inválida"):
        revisar_transaccion(estado, tx)
    ajena = transferencia("LAB-A", "LAB-B", 10, T0 + 51, {"LAB-A": claves["LAB-C"]})
    with pytest.raises(ErrorValidacion, match="no corresponde a la clave pública de LAB-A"):
        revisar_transaccion(estado, ajena)
    alterada = transferencia("LAB-A", "LAB-B", 10, T0 + 52, claves)
    alterada["monto"] = 99                                      # contenido cambiado después de firmar
    with pytest.raises(ErrorValidacion, match="firma inválida"):
        revisar_transaccion(estado, alterada)


def test_saldo_insuficiente(cadena):
    c, claves = cadena
    estado = _validar(c)
    with pytest.raises(ErrorValidacion, match="saldo insuficiente"):
        aplicar_transacciones(estado, [transferencia("LAB-A", "LAB-B", estado.saldos["LAB-A"] + 1, T0 + 50, claves)])


def test_doble_gasto_en_el_mismo_bloque(cadena):
    c, claves = cadena
    estado = _validar(c)
    mitad = estado.saldos["LAB-A"] // 2 + 1
    txs = [transferencia("LAB-A", "LAB-B", mitad, T0 + 50, claves), transferencia("LAB-A", "LAB-C", mitad, T0 + 51, claves)]
    with pytest.raises(ErrorValidacion, match="doble gasto dentro del bloque"):
        aplicar_transacciones(estado.copia(), txs)
    b = minar_bloque(c[-1], txs, claves, "LAB-B")
    with pytest.raises(ErrorValidacion, match="bloque #5: transacción 2: doble gasto dentro del bloque"):
        _validar(c + [b])


def test_misma_transaccion_dos_veces_en_un_bloque(cadena):
    c, claves = cadena
    tx = transferencia("LAB-A", "LAB-B", 5, T0 + 50, claves)
    with pytest.raises(ErrorValidacion, match="aparece dos veces"):
        aplicar_transacciones(_validar(c), [tx, dict(tx)])


def test_doble_gasto_entre_bloques(cadena):
    c, claves = cadena
    repetida = copiar(c[1]["transacciones"][0])                # ya incluida en el bloque 1
    with pytest.raises(ErrorValidacion, match="doble gasto entre bloques"):
        revisar_transaccion(_validar(c), repetida)
    b = minar_bloque(c[-1], [repetida], claves, "LAB-B")
    with pytest.raises(ErrorValidacion, match="bloque #5"):
        _validar(c + [b])


# ---------------------------------------------------------------- el nodo aplica las mismas reglas
@pytest.fixture(scope="module")
def labs(tmp_path_factory):
    return crear_laboratorios(tmp_path_factory.mktemp("labs_nucleo"))


@pytest.fixture
def nodo(tmp_path, labs):
    n = nuevo_nodo(tmp_path / "datos", labs)
    yield n
    n.detener_minado()


def test_el_nodo_rechaza_transacciones_alteradas_o_sin_saldo(nodo, labs):
    tx = tx_lab(labs, "LAB-A", "LAB-B", 10, nodo.estado.ultimo_ts + 1)
    tx["monto"] = 11
    with pytest.raises(ErrorEntrada, match="firma inválida"):
        nodo.agregar_transaccion(tx)
    with pytest.raises(ErrorEntrada):
        nodo.agregar_transaccion(tx_lab(labs, "LAB-A", "LAB-B", 10**6, nodo.estado.ultimo_ts + 2))
    assert nodo.pendientes == []


def test_el_nodo_rechaza_cadenas_alteradas_o_de_otra_red_sin_cambiar(nodo, labs, tmp_path):
    ts = labs[0]["timestamp"]
    buena = rama(labs, [[tx_lab(labs, "LAB-A", "LAB-B", 1, ts + 1)], [tx_lab(labs, "LAB-B", "LAB-C", 1, ts + 2)]])
    alterada = copiar(buena)
    alterada[1]["transacciones"][0]["monto"] = 2
    ok, motivo = nodo.recibir_cadena(alterada)
    assert not ok and "bloque #1" in motivo and nodo.altura == 0
    otra = crear_laboratorios(tmp_path / "otra")
    ajena = rama(otra, [[tx_lab(otra, "LAB-A", "LAB-B", 1, otra[0]["timestamp"] + 1)]])
    ok, motivo = nodo.recibir_cadena(ajena)
    assert not ok and "génesis" in motivo and nodo.altura == 0
    assert nodo.recibir_cadena(buena)[0] and nodo.altura == 2
    ok, _ = nodo.recibir_cadena(buena[:2])                     # más corta (menos trabajo): no reemplaza
    assert not ok and nodo.altura == 2
