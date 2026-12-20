import json
import urllib.request
import urllib.error

from bot.core.config import AI_PROVIDER, DEEPSEEK_API_KEY, DEEPSEEK_BASE_URL, DEEPSEEK_MODEL

SYSTEM_PROMPT = (
    "Eres Jarvis León, asistente personal. Responde en español, "
    "claro y breve, con emoticonos de estado cuando aplique."
)


def _llamar_openai_compat(mensaje: str, system: str = SYSTEM_PROMPT, max_tokens: int = 2000) -> str:
    payload = {
        "model": DEEPSEEK_MODEL,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": mensaje},
        ],
        "max_tokens": max_tokens,
        "stream": False,
    }
    req = urllib.request.Request(
        f"{DEEPSEEK_BASE_URL}/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {DEEPSEEK_API_KEY}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=90) as res:
        data = json.loads(res.read().decode("utf-8"))
    return data["choices"][0]["message"]["content"]


def _revisar_config() -> None:
    if AI_PROVIDER == "none":
        raise RuntimeError("IA no configurada: agrega AI_PROVIDER=deepseek y DEEPSEEK_API_KEY en .env")
    if not DEEPSEEK_API_KEY:
        raise RuntimeError("IA no configurada: falta DEEPSEEK_API_KEY en .env")
    if not DEEPSEEK_MODEL:
        raise RuntimeError("IA no configurada: falta DEEPSEEK_MODEL en .env (el id exacto del modelo en tu proveedor)")


def preguntar_a_ia(mensaje: str) -> str:
    _revisar_config()
    return _llamar_openai_compat(mensaje)


def llamar_con_herramientas(mensajes: list, herramientas: list, max_tokens: int = 1200) -> dict:
    """Una vuelta del agente: manda la conversación y las herramientas; devuelve el mensaje del modelo
    (con `content` y, si quiere usar herramientas, `tool_calls`). Formato OpenAI: sirve con DeepSeek (NVIDIA NIM),
    Gemini (su endpoint compatible con OpenAI) y otros. Las pruebas nunca llegan aquí: usan una IA simulada."""
    _revisar_config()
    payload = {
        "model": DEEPSEEK_MODEL,
        "messages": mensajes,
        "tools": herramientas,
        "tool_choice": "auto",
        "temperature": 0.2,
        "max_tokens": max_tokens,
        "stream": False,
    }
    req = urllib.request.Request(
        f"{DEEPSEEK_BASE_URL}/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Authorization": f"Bearer {DEEPSEEK_API_KEY}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=90) as res:
            data = json.loads(res.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        cuerpo = ""
        try:
            cuerpo = e.read().decode("utf-8", "replace")[:300]
        except Exception:
            pass
        if e.code in (400, 422) and "tool" in cuerpo.lower():
            raise RuntimeError(f"El modelo {DEEPSEEK_MODEL} no acepta herramientas (tool calling). "
                               "Pon en DEEPSEEK_MODEL uno que sí las acepte.") from e
        raise RuntimeError(f"La IA respondió con error {e.code}: {cuerpo or e.reason}") from e
    try:
        return data["choices"][0]["message"]
    except (KeyError, IndexError, TypeError) as e:
        raise RuntimeError("La IA devolvió una respuesta que no entiendo.") from e