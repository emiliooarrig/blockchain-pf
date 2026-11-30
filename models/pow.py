"""Reglas de Proof of Work de la red Sellalo (sin estado).

Un bloque es válido si su hash empieza con `dificultad` ceros hexadecimales, la dificultad es la vigente de la red
(la del génesis o la de un ajuste co-firmado ya aplicado, ver C9) y el proponente firmó el hash con su clave Ed25519.
El minado en sí lo hace cada nodo (`models/nodo_completo.py`).
"""
from models.bloque import ErrorValidacion, es_entero
from models.cripto import LARGO_FIRMA_HEX, es_hex, verificar

DIF_MIN, DIF_MAX = 1, 6


def cumple_objetivo(h: str, dificultad: int) -> bool:
    return h.startswith("0" * dificultad)


def verificar_pow(estado, bloque: dict) -> None:
    d = bloque["dificultad"]
    if not es_entero(d) or not DIF_MIN <= d <= DIF_MAX:
        raise ErrorValidacion(f"dificultad fuera de rango ({d!r}); debe estar entre {DIF_MIN} y {DIF_MAX}")
    # AUD-004 / C9: si el génesis fija la dificultad, el minero no la elige: rige la vigente (la del génesis o la
    # que acordó la mayoría con un ajuste co-firmado ya aplicado).
    fija = estado.dificultad_vigente
    if fija is not None and d != fija:
        raise ErrorValidacion(f"dificultad {d} distinta de la dificultad vigente de la red ({fija}); la fija el "
                              f"génesis o un ajuste co-firmado")
    if not cumple_objetivo(bloque["hash"], d):
        raise ErrorValidacion(f"el hash no cumple la prueba de trabajo (requiere {d} ceros iniciales)")
    firma = bloque["firma_minero"]
    clave = estado.claves.get(bloque["proponente"])
    if clave is None or not es_hex(firma, LARGO_FIRMA_HEX) or not verificar(clave, bytes.fromhex(bloque["hash"]), firma):
        raise ErrorValidacion(f"firma_minero inválida: el hash no está firmado por el proponente {bloque['proponente']}")
