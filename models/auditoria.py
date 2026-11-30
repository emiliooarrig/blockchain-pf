"""Estado de la auditoría con IA (punto excepcional) para la vista /auditoria.

Lee docs/auditoria/estado.json, que genera scripts/estado_auditoria.py a partir de HALLAZGOS.md, TRIAJE.md y los commits
`fix(AUD-0NN)`. No depende de Flask.
"""
import json
import os

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def leer_auditoria(raiz: str | None = None) -> dict | None:
    """Contenido de docs/auditoria/estado.json o None si no existe o no es JSON válido."""
    raiz = raiz or RAIZ
    try:
        with open(os.path.join(raiz, "docs", "auditoria", "estado.json"), encoding="utf-8") as f:
            datos = json.load(f)
        return datos if isinstance(datos, dict) and isinstance(datos.get("hallazgos"), list) else None
    except (OSError, ValueError, RecursionError):
        return None
