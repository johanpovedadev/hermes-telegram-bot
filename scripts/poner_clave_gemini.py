"""Le pone a Jarvis la clave de Gemini sin que nadie la vea (23 dic 2026).

En fácil: te pide la clave en la ventana negra (no se ve mientras la escribes), revisa con Google que sí sirve y la
guarda en el .env de Jarvis. Así Jarvis piensa con Gemini. La clave nunca sale en pantalla, en el chat ni en git.

Técnico: Gemini tiene un endpoint compatible con OpenAI (/v1beta/openai), y Jarvis ya habla ese formato
(bot/core/ai.py). Por eso no hay variables nuevas: se reusan AI_PROVIDER, DEEPSEEK_API_KEY, DEEPSEEK_BASE_URL y
DEEPSEEK_MODEL. La revisión usa GET /models (lista de modelos): no gasta tokens (REGLAS_ECOSISTEMA regla 4).

Uso (lo normal es el doble clic en scripts\\poner_clave_gemini.bat, que además lo sube a Oracle):
    python scripts/poner_clave_gemini.py            -> pregunta la clave y el modelo
    python scripts/poner_clave_gemini.py --sin-revisar   -> la guarda sin preguntarle a Google
"""
import getpass
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request

GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai"
# El mismo modelo que usan los bots de citas en saas-bot: barato y acepta herramientas (tool calling).
MODELO_POR_DEFECTO = "gemini-3.1-flash-lite"
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def poner(texto: str, clave: str, valor: str) -> str:
    """Pone CLAVE=VALOR en el texto de un .env: reemplaza la línea si existe (también comentada con '# CLAVE='),
    si no la agrega al final. Las demás líneas quedan igual."""
    lineas = texto.splitlines()
    nueva = f"{clave}={valor}"
    hecho = False
    salida = []
    for linea in lineas:
        limpia = linea.strip()
        if limpia.startswith(f"{clave}=") or limpia.replace(" ", "").startswith(f"#{clave}="):
            if not hecho:
                salida.append(nueva)
                hecho = True
            continue
        salida.append(linea)
    if not hecho:
        salida.append(nueva)
    return "\n".join(salida) + "\n"


def ajustar_env(texto: str, clave_api: str, modelo: str) -> str:
    """Deja el .env listo para Gemini."""
    for k, v in (
        ("AI_PROVIDER", "gemini"),
        ("DEEPSEEK_API_KEY", clave_api),
        ("DEEPSEEK_BASE_URL", GEMINI_BASE_URL),
        ("DEEPSEEK_MODEL", modelo),
    ):
        texto = poner(texto, k, v)
    return texto


def limpiar_clave(clave: str) -> str:
    """Quita espacios, comillas, saltos y caracteres de control que se cuelan al pegar (por ejemplo el ^V que deja
    Ctrl+V en la consola vieja de Windows)."""
    clave = "".join(c for c in clave if c.isprintable())
    return clave.strip().strip('"').strip("'").strip()


def leer_portapapeles() -> str:
    """Lee lo copiado (Ctrl+C) sin mostrarlo. En Windows usa PowerShell Get-Clipboard; si no se puede, devuelve ''.
    En fácil: en vez de pegar en la ventana, el script toma la clave directo de lo que copiaste."""
    if os.name != "nt":
        return ""
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command", "Get-Clipboard"],
                           capture_output=True, text=True, timeout=15)
        return r.stdout if r.returncode == 0 else ""
    except Exception:
        return ""


def revisar_clave(clave_api: str, modelo: str, abrir=urllib.request.urlopen) -> tuple:
    """Pregunta a Google la lista de modelos con la clave. Devuelve (ok, mensaje). Nunca devuelve la clave.
    No gasta tokens: listar modelos es gratis."""
    req = urllib.request.Request(
        f"{GEMINI_BASE_URL}/models", headers={"Authorization": f"Bearer {clave_api}"}, method="GET"
    )
    try:
        with abrir(req, timeout=30) as res:
            datos = json.loads(res.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code in (400, 401, 403):
            return False, f"Google no aceptó la clave (error {e.code}). Revisa que la copiaste completa de AI Studio."
        return False, f"Google respondió con error {e.code}. Intenta otra vez en un rato."
    except Exception as e:  # sin internet, DNS, etc.
        return False, f"No pude hablar con Google ({type(e).__name__}). Revisa el internet."
    ids = {str(m.get("id", "")).split("/")[-1] for m in datos.get("data", []) if isinstance(m, dict)}
    if ids and modelo not in ids:
        parecidos = sorted(i for i in ids if "flash" in i)[:6]
        return False, f"La clave sirve, pero no veo el modelo {modelo}. Algunos que sí hay: {', '.join(parecidos)}"
    return True, f"La clave sirve y el modelo {modelo} está disponible."


def main(argv=None, entrada=input, pedir_secreto=getpass.getpass, abrir=urllib.request.urlopen,
         env_path=None, portapapeles=leer_portapapeles) -> int:
    argv = sys.argv[1:] if argv is None else argv
    env_path = env_path or os.path.join(RAIZ, ".env")
    if not os.path.exists(env_path):
        print(f"❌ No encontré el .env de Jarvis en {env_path}")
        return 1

    print("🔑 Copia tu clave de Gemini (de AI Studio) con Ctrl+C y aquí solo presiona Enter: la tomo de lo copiado.")
    print("   (Si prefieres pegarla, clic derecho y Enter. No se ve mientras la pegas, es normal.)")
    clave_api = limpiar_clave(pedir_secreto("Clave: "))
    if not clave_api:
        clave_api = limpiar_clave(portapapeles())
        if clave_api:
            print("📋 Tomé la clave de lo que copiaste (no la muestro).")
    if not clave_api:
        print("❌ No llegó ninguna clave (ni pegada ni copiada). Copia la clave con Ctrl+C y vuelve a abrir el script.")
        return 1
    modelo = entrada(f"Modelo (Enter = {MODELO_POR_DEFECTO}): ").strip() or MODELO_POR_DEFECTO

    if "--sin-revisar" not in argv:
        ok, mensaje = revisar_clave(clave_api, modelo, abrir=abrir)
        print(("✅ " if ok else "❌ ") + mensaje)
        if not ok:
            print("No cambié el .env.")
            return 1

    with open(env_path, encoding="utf-8") as f:
        texto = f.read()
    with open(env_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(ajustar_env(texto, clave_api, modelo))
    print(f"✅ Guardé la clave en el .env de Jarvis (AI_PROVIDER=gemini, modelo {modelo}). La clave no se muestra.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
