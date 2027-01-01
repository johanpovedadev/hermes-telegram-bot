"""Pruebas de scripts/poner_clave_gemini.py. Nunca hablan con Google: la respuesta HTTP es simulada."""
import io
import json
import os
import sys
import urllib.error

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import poner_clave_gemini as pcg  # noqa: E402

CLAVE_FALSA = "clave-de-prueba-123"


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _abrir_ok(modelos):
    vistos = {}

    def abrir(req, timeout=30):
        vistos["url"] = req.full_url
        vistos["auth"] = req.get_header("Authorization")
        vistos["metodo"] = req.get_method()
        return _Resp(json.dumps({"data": [{"id": f"models/{m}"} for m in modelos]}).encode())

    return abrir, vistos


def _abrir_error(codigo):
    def abrir(req, timeout=30):
        raise urllib.error.HTTPError(req.full_url, codigo, "x", {}, io.BytesIO(b""))

    return abrir


def test_poner_reemplaza_agrega_y_respeta_lo_demas():
    texto = "HERMES_BOT_TOKEN=abc\r\nAI_PROVIDER=none\r\n# DEEPSEEK_MODEL=viejo\r\nOTRA=1\r\n"
    nuevo = pcg.ajustar_env(texto, CLAVE_FALSA, "gemini-3.1-flash-lite")
    lineas = nuevo.splitlines()
    assert "HERMES_BOT_TOKEN=abc" in lineas and "OTRA=1" in lineas
    assert lineas.count("AI_PROVIDER=gemini") == 1 and "AI_PROVIDER=none" not in lineas
    assert f"DEEPSEEK_API_KEY={CLAVE_FALSA}" in lineas
    assert f"DEEPSEEK_BASE_URL={pcg.GEMINI_BASE_URL}" in lineas
    assert "DEEPSEEK_MODEL=gemini-3.1-flash-lite" in lineas and "# DEEPSEEK_MODEL=viejo" not in lineas
    assert "\r" not in nuevo


def test_poner_no_duplica_si_la_clave_aparece_dos_veces():
    nuevo = pcg.poner("DEEPSEEK_API_KEY=a\nDEEPSEEK_API_KEY=b\n", "DEEPSEEK_API_KEY", "c")
    assert nuevo == "DEEPSEEK_API_KEY=c\n"


def test_limpiar_clave_quita_espacios_y_comillas():
    assert pcg.limpiar_clave('  "abc" \n') == "abc"


def test_revisar_clave_ok_sin_gastar_tokens():
    abrir, vistos = _abrir_ok(["gemini-3.1-flash-lite", "gemini-2.5-flash"])
    ok, msg = pcg.revisar_clave(CLAVE_FALSA, "gemini-3.1-flash-lite", abrir=abrir)
    assert ok
    assert vistos["metodo"] == "GET" and vistos["url"].endswith("/v1beta/openai/models")
    assert vistos["auth"] == f"Bearer {CLAVE_FALSA}"
    assert CLAVE_FALSA not in msg


def test_revisar_clave_rechazada():
    ok, msg = pcg.revisar_clave(CLAVE_FALSA, "gemini-3.1-flash-lite", abrir=_abrir_error(401))
    assert not ok and "no aceptó" in msg and CLAVE_FALSA not in msg


def test_revisar_clave_modelo_que_no_existe():
    abrir, _ = _abrir_ok(["gemini-2.5-flash"])
    ok, msg = pcg.revisar_clave(CLAVE_FALSA, "gemini-inventado", abrir=abrir)
    assert not ok and "gemini-2.5-flash" in msg


def _correr(tmp_path, capsys, abrir, clave=CLAVE_FALSA, modelo="", argv=(), copiado=""):
    env = tmp_path / ".env"
    env.write_text("HERMES_BOT_TOKEN=abc\nAI_PROVIDER=none\n", encoding="utf-8")
    codigo = pcg.main(list(argv), entrada=lambda _p: modelo, pedir_secreto=lambda _p: clave, abrir=abrir,
                      env_path=str(env), portapapeles=lambda: copiado)
    return codigo, env.read_text(encoding="utf-8"), capsys.readouterr().out


def test_main_guarda_y_nunca_imprime_la_clave(tmp_path, capsys):
    abrir, _ = _abrir_ok([pcg.MODELO_POR_DEFECTO])
    codigo, texto, salida = _correr(tmp_path, capsys, abrir)
    assert codigo == 0
    assert f"DEEPSEEK_API_KEY={CLAVE_FALSA}" in texto and "AI_PROVIDER=gemini" in texto
    assert f"DEEPSEEK_MODEL={pcg.MODELO_POR_DEFECTO}" in texto and "HERMES_BOT_TOKEN=abc" in texto
    assert CLAVE_FALSA not in salida


def test_main_no_toca_el_env_si_google_rechaza(tmp_path, capsys):
    codigo, texto, salida = _correr(tmp_path, capsys, _abrir_error(403))
    assert codigo == 1 and texto == "HERMES_BOT_TOKEN=abc\nAI_PROVIDER=none\n"
    assert CLAVE_FALSA not in salida


def test_main_sin_clave_no_cambia_nada(tmp_path, capsys):
    abrir, _ = _abrir_ok([pcg.MODELO_POR_DEFECTO])
    codigo, texto, _ = _correr(tmp_path, capsys, abrir, clave="   ")
    assert codigo == 1 and "AI_PROVIDER=none" in texto


def test_main_sin_revisar_no_llama_a_google(tmp_path, capsys):
    def abrir(*a, **k):
        raise AssertionError("no debía llamar a Google")

    codigo, texto, _ = _correr(tmp_path, capsys, abrir, modelo="gemini-2.5-flash", argv=["--sin-revisar"])
    assert codigo == 0 and "DEEPSEEK_MODEL=gemini-2.5-flash" in texto


def test_limpiar_clave_quita_el_ctrl_v_de_la_consola_vieja():
    assert pcg.limpiar_clave("\x16") == ""
    assert pcg.limpiar_clave("\x16abc\x16") == "abc"


def test_main_toma_la_clave_del_portapapeles_si_solo_da_enter(tmp_path, capsys):
    abrir, vistos = _abrir_ok([pcg.MODELO_POR_DEFECTO])
    codigo, texto, salida = _correr(tmp_path, capsys, abrir, clave="", copiado=f"  {CLAVE_FALSA}\r\n")
    assert codigo == 0
    assert f"DEEPSEEK_API_KEY={CLAVE_FALSA}" in texto
    assert vistos["auth"] == f"Bearer {CLAVE_FALSA}"
    assert CLAVE_FALSA not in salida


def test_main_el_ctrl_v_vacio_tambien_usa_el_portapapeles(tmp_path, capsys):
    abrir, _ = _abrir_ok([pcg.MODELO_POR_DEFECTO])
    codigo, texto, _ = _correr(tmp_path, capsys, abrir, clave="\x16", copiado=CLAVE_FALSA)
    assert codigo == 0 and f"DEEPSEEK_API_KEY={CLAVE_FALSA}" in texto


def test_main_sin_clave_ni_portapapeles_no_cambia_nada(tmp_path, capsys):
    abrir, _ = _abrir_ok([pcg.MODELO_POR_DEFECTO])
    codigo, texto, salida = _correr(tmp_path, capsys, abrir, clave="", copiado="")
    assert codigo == 1 and "AI_PROVIDER=none" in texto and "Ctrl+C" in salida


def test_leer_portapapeles_fuera_de_windows_no_hace_nada():
    if os.name != "nt":
        assert pcg.leer_portapapeles() == ""
