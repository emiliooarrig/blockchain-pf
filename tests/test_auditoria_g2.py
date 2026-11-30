"""Auditoría con IA · pruebas de regresión del grupo G2 (API e interfaz)."""
import pytest

from app import create_app_nodo
from tests.test_sellalo_api import app_nodo, desbloqueado, labs, nodo, estado  # noqa: F401  (fixtures)

# Desde que se eliminó el simulador (2026-11-29) estas regresiones corren contra el nodo Sellalo: la defensa
# (app.proteger_escrituras y cabeceras_de_seguridad) es la misma para toda escritura bajo /api/.
ESCRITURA = "/api/sellalo/bloquear"      # idempotente: sirve para probar la defensa sin efectos


# ---------------------------------------------------------------- AUD-003
def test_aud_003_origin_ajeno_rechazado(nodo):
    r = nodo.post(ESCRITURA, json={}, headers={"Origin": "http://evil.example"})
    assert r.status_code == 403 and r.get_json()["ok"] is False
    r = nodo.post(ESCRITURA, json={}, headers={"Origin": "null"})
    assert r.status_code == 403


@pytest.mark.parametrize("valor", ["cross-site", "same-site"])
def test_aud_003_sec_fetch_site_ajeno_rechazado(nodo, valor):
    r = nodo.post(ESCRITURA, json={}, headers={"Sec-Fetch-Site": valor})
    assert r.status_code == 403 and r.get_json()["ok"] is False


@pytest.mark.parametrize("host", ["evil.example", "evil.example:5000", "127.0.0.1.evil.example"])
def test_aud_003_host_ajeno_rechazado(nodo, host):
    r = nodo.post(ESCRITURA, json={}, headers={"Host": host})
    assert r.status_code in (400, 403) and r.get_json()["ok"] is False


def test_aud_003_interfaz_propia_y_clientes_sin_origin_funcionan(nodo):
    for host in ("127.0.0.1:5000", "localhost:5000", "[::1]:5000", "localhost"):
        r = nodo.post(ESCRITURA, json={}, headers={"Host": host, "Origin": f"http://{host}", "Sec-Fetch-Site": "same-origin"})
        assert r.status_code == 200, (host, r.get_json())
    assert nodo.post(ESCRITURA, json={}).status_code == 200                     # curl: sin Origin
    # las lecturas no se ven afectadas
    assert nodo.get("/api/sellalo/estado", headers={"Origin": "http://evil.example"}).status_code == 200


def test_aud_003_host_configurado_permitido(labs, tmp_path):
    _, genesis, rutas = labs
    app = create_app_nodo(str(tmp_path / "d"), genesis, "LAB-A", puerto_p2p=0, ruta_clave=rutas["LAB-A"],
                          host_p2p="127.0.0.1", host_http="nodo.lab.local")
    app.config["TESTING"] = True
    r = app.test_client().post(ESCRITURA, json={}, headers={"Host": "nodo.lab.local:5000"})
    assert r.status_code == 200


# ---------------------------------------------------------------- AUD-017
def test_aud_017_laboratorio_de_ataques_desactivado_por_defecto(labs, tmp_path):
    from app import create_app_nodo
    from tests.laboratorios import CONTRASENA
    _, genesis, rutas = labs
    app = create_app_nodo(str(tmp_path / "d"), genesis, "LAB-A", puerto_p2p=0, ruta_clave=rutas["LAB-A"],
                          host_p2p="127.0.0.1")
    desbloqueado = app.test_client()
    assert desbloqueado.post("/api/sellalo/desbloquear", json={"contrasena": CONTRASENA}).status_code == 200
    r = desbloqueado.post("/api/sellalo/ataques", json={"tipo": "firma_falsa", "destino": "local"})
    assert r.status_code == 409 and "--laboratorio-ataques" in r.get_json()["error"]
    assert estado(desbloqueado)["laboratorio_ataques"] is False
    app.config["CONTEXTO_NODO"].bloquear()


def test_aud_017_laboratorio_activado_con_la_opcion(labs, tmp_path):
    from app import create_app_nodo
    from tests.laboratorios import CONTRASENA
    _, genesis, rutas = labs
    app = create_app_nodo(str(tmp_path / "d"), genesis, "LAB-A", puerto_p2p=0, ruta_clave=rutas["LAB-A"],
                          host_p2p="127.0.0.1", laboratorio_ataques=True)
    c = app.test_client()
    try:
        assert c.post("/api/sellalo/desbloquear", json={"contrasena": CONTRASENA}).status_code == 200
        assert estado(c)["laboratorio_ataques"] is True
        r = c.post("/api/sellalo/ataques", json={"tipo": "merkle_falsa", "destino": "red"})
        assert r.status_code == 200 and r.get_json()["rechazado"]
    finally:
        app.config["CONTEXTO_NODO"].bloquear()


# ---------------------------------------------------------------- AUD-032
def test_aud_032_pares_resuelve_nombres_de_host(desbloqueado, app_nodo):
    servidor = app_nodo.config["CONTEXTO_NODO"].servidor
    llamadas = []
    servidor.conectar = lambda ip, puerto: llamadas.append((ip, puerto)) or "LAB-B"
    r = desbloqueado.post("/api/sellalo/pares", json={"ip": "localhost", "puerto": 6002})
    assert r.status_code == 200 and llamadas == [("127.0.0.1", 6002)]
    r = desbloqueado.post("/api/sellalo/pares", json={"ip": "no-existe.invalid", "puerto": 6002})
    assert r.status_code == 400 and r.get_json()["ok"] is False and len(llamadas) == 1


def test_aud_032_argumento_pares_resuelve_nombres():
    from app import parsear_pares
    from models.errores import ErrorEntrada
    assert parsear_pares("localhost:6002,10.0.0.5:6003") == [("127.0.0.1", 6002), ("10.0.0.5", 6003)]
    with pytest.raises(ErrorEntrada):
        parsear_pares("no-existe.invalid:6002")


# ---------------------------------------------------------------- AUD-033
@pytest.mark.parametrize("ruta", ["/", "/api/sellalo/estado", "/static/sellalo.js", "/no-existe"])
def test_aud_033_cabeceras_de_seguridad(nodo, ruta):
    h = nodo.get(ruta).headers
    csp = h["Content-Security-Policy"]
    assert "default-src 'self'" in csp and "frame-ancestors 'none'" in csp and "script-src 'self'" in csp
    assert "fonts.googleapis.com" in csp and "fonts.gstatic.com" in csp
    assert h["X-Content-Type-Options"] == "nosniff" and h["X-Frame-Options"] == "DENY"
    assert h["Referrer-Policy"] == "no-referrer"


def test_aud_033_cabeceras_en_modo_nodo(nodo):
    assert "frame-ancestors 'none'" in nodo.get("/").headers["Content-Security-Policy"]
    assert nodo.post("/api/sellalo/bloquear", json={}).headers["X-Frame-Options"] == "DENY"


# ---------------------------------------------------------------- AUD-034
def _verificar(c, contenido: bytes, nombre="certificado"):
    import io
    return c.post("/api/sellalo/certificado/verificar", data={nombre: (io.BytesIO(contenido), "c.json")},
                  content_type="multipart/form-data")


def test_aud_034_rutas_sin_subida_tienen_limite_pequeno(nodo):
    r = nodo.post("/api/sellalo/minar", data=b"x" * (2 * 1024 * 1024), content_type="text/plain")
    assert r.status_code == 413 and r.get_json()["ok"] is False


def test_aud_034_certificado_con_demasiados_encabezados(nodo, monkeypatch):
    import json
    import controllers.sellalo as modulo

    def no_debe_llamarse(*a, **k):
        raise AssertionError("no se debe verificar un certificado con encabezados de más")
    monkeypatch.setattr(modulo, "verificar", no_debe_llamarse)
    cert = {"genesis": {}, "encabezados": [{}] * (modulo.MAX_ENCABEZADOS + 1), "sello": {}}
    r = _verificar(nodo, json.dumps(cert).encode())
    assert r.status_code == 400 and "encabezados" in r.get_json()["error"]


def test_aud_034_certificado_demasiado_grande(nodo):
    r = _verificar(nodo, b" " * (17 * 1024 * 1024))
    assert r.status_code in (400, 413) and "grande" in r.get_json()["error"]


# ---------------------------------------------------------------- AUD-035
def test_aud_035_direcciones_locales_en_cache(nodo, monkeypatch):
    import socket
    import controllers.sellalo as modulo
    modulo._CACHE_DIRECCIONES.update(t=0.0, valor=None)
    llamadas = []
    original = socket.gethostbyname_ex
    monkeypatch.setattr(socket, "gethostbyname_ex", lambda n: llamadas.append(n) or original(n))
    for _ in range(5):
        assert nodo.get("/api/sellalo/estado").status_code == 200
    assert len(llamadas) <= 1


# ---------------------------------------------------------------- AUD-036
# Era del simulador (POST /api/pow/transacciones/aleatoria): resuelto por eliminación junto con el simulador.


# ---------------------------------------------------------------- AUD-037
def test_aud_037_json_con_cuerpo_vacio_en_rutas_sin_parametros(nodo):
    r = nodo.post(ESCRITURA, data=b"", content_type="application/json")
    assert r.status_code != 400, r.get_json()


def test_aud_037_cuerpo_vacio_con_json_en_ruta_con_parametros_sigue_siendo_error_claro(desbloqueado):
    r = desbloqueado.post("/api/sellalo/transferencias", data=b"", content_type="application/json")
    assert r.status_code == 400 and r.get_json()["ok"] is False and r.get_json()["error"]


# ---------------------------------------------------------------- coordinación con AUD-004 (parte G2)
def test_aud_004_g2_minar_sin_dificultad_la_pasa_como_none(desbloqueado, app_nodo, monkeypatch):
    llamadas = []
    monkeypatch.setattr(app_nodo.config["CONTEXTO_NODO"].nodo, "iniciar_minado",
                        lambda dificultad, continuo=False: llamadas.append((dificultad, continuo)) or "ok")
    assert desbloqueado.post("/api/sellalo/minar", json={}).status_code == 200
    assert desbloqueado.post("/api/sellalo/minar", json={"dificultad": 3, "continuo": True}).status_code == 200
    assert llamadas == [(None, False), (3, True)]
    assert desbloqueado.post("/api/sellalo/minar", json={"dificultad": 99}).status_code == 400
