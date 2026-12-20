"""Jarvis lee tus videos en Lion Platform (el CRM) para decirte qué videos hacer (dic 2026).

En fácil: Lion Platform ya guarda cada video con sus vistas, a quién lo modelaste y su gancho, y le pone nota (bueno,
normal o malo). Jarvis le pregunta al CRM por internet con la llave de tareas automáticas (la misma de las tareas
programadas), así que no tiene que iniciar sesión.

Técnico: cliente HTTP sin dependencias (urllib) contra la API REST, con el encabezado X-Lion-Automation. La llave sale de
LION_AUTOMATION_TOKEN o del archivo de la llave en el PC (empanadas/.oracle/lion_token_tareas.txt). Nunca se imprime.
Para recordarlo: "la llave del portón de servicio abre la bodega (prospectos y contenido), no la casa".

Config (.env, opcional):
  LION_PLATFORM_URL       = https://149-130-188-163.sslip.io  (por defecto)
  LION_AUTOMATION_TOKEN   = la llave (si no, se lee LION_TOKEN_FILE)
  LION_TOKEN_FILE         = ruta del archivo de la llave (por defecto Documents/empanadas/.oracle/lion_token_tareas.txt)
"""
import json
import os
import urllib.error
import urllib.request
from typing import Optional

from bot.core.config import DOCUMENTS_PATH

URL_POR_DEFECTO = "https://149-130-188-163.sslip.io"
HEADER = "X-Lion-Automation"


def _leer_llave() -> str:
    llave = os.environ.get("LION_AUTOMATION_TOKEN", "").strip()
    if llave:
        return llave
    ruta = os.path.expanduser(os.environ.get("LION_TOKEN_FILE", "")
                              or os.path.join(DOCUMENTS_PATH, "empanadas", ".oracle", "lion_token_tareas.txt"))
    try:
        with open(ruta, encoding="utf-8") as f:
            return "".join(f.read().split())
    except OSError:
        return ""


class LionPlatform:
    """Lo que Jarvis puede pedirle al CRM sobre tus videos. Cada método devuelve {"ok": bool, ...}."""

    def __init__(self, base_url: Optional[str] = None, llave: Optional[str] = None, timeout: float = 20.0):
        self.base_url = (base_url or os.environ.get("LION_PLATFORM_URL") or URL_POR_DEFECTO).rstrip("/")
        self._llave = llave if llave is not None else _leer_llave()
        self.timeout = timeout

    def _pedir(self, metodo: str, ruta: str, cuerpo: Optional[dict] = None) -> dict:
        if not self._llave:
            return {"ok": False, "error": "no encontré la llave de tareas del CRM (LION_AUTOMATION_TOKEN o lion_token_tareas.txt)"}
        datos = json.dumps(cuerpo).encode("utf-8") if cuerpo is not None else None
        req = urllib.request.Request(self.base_url + ruta, data=datos, method=metodo,
                                     headers={HEADER: self._llave, "Content-Type": "application/json",
                                              "Accept": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                texto = r.read().decode("utf-8")
                return {"ok": True, "datos": json.loads(texto) if texto else None}
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                return {"ok": False, "error": f"el CRM no aceptó la llave (HTTP {e.code})"}
            if e.code == 404:
                return {"ok": False, "error": "el CRM todavía no tiene esta función (falta actualizar Lion Platform)"}
            return {"ok": False, "error": f"el CRM respondió HTTP {e.code}"}
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            return {"ok": False, "error": f"no pude conectar con el CRM ({type(e).__name__})"}
        except ValueError:
            return {"ok": False, "error": "el CRM respondió algo que no es JSON"}

    def ideas(self) -> dict:
        return self._pedir("GET", "/api/v1/content-posts/ideas")

    def desempeno(self) -> dict:
        return self._pedir("GET", "/api/v1/content-posts/performance")

    def anotar_video(self, post_id: str, modelo: Optional[str], gancho: Optional[str]) -> dict:
        cuerpo = {}
        if modelo is not None:
            cuerpo["modelCreator"] = modelo
        if gancho is not None:
            cuerpo["hookText"] = gancho
        return self._pedir("PATCH", f"/api/v1/content-posts/{post_id}", cuerpo)


_cliente: Optional[LionPlatform] = None


def get_lion() -> LionPlatform:
    global _cliente
    if _cliente is None:
        _cliente = LionPlatform()
    return _cliente


# ---- Textos para el celular -----------------------------------------------------------------------------------------

NOTAS = {"BUENO": "🟢 bueno", "NORMAL": "⚪ normal", "MALO": "🔴 malo", "MUY_PRONTO": "⏳ muy pronto",
         "SIN_BASE": "⚪ sin base aún", "SIN_DATOS": "⚪ sin medir"}


def _veces(r) -> str:
    return f"{float(r):.1f}".replace(".", ",") + "×"


def texto_ideas(r: dict) -> str:
    if not r.get("ok"):
        return f"No pude leer las ideas de video: {r.get('error', '?')}"
    d = r.get("datos") or {}
    lineas = [f"Ideas de video (según {d.get('measuredVideos', 0)} videos medidos en el CRM):"]
    lineas += [f"- {s}" for s in (d.get("suggestions") or [])]
    banco = d.get("validatedHooks") or []
    if banco:
        lineas.append("Ganchos validados de la competencia que aún no usas:")
        for h in banco[:5]:
            quien = f" (@{h['authorHandle']})" if h.get("authorHandle") else ""
            vistas = f", {h['views']} vistas" if h.get("views") is not None else ""
            lineas.append(f"- «{h.get('hookText')}»{quien}{vistas}")
    return "\n".join(lineas)


def texto_desempeno(r: dict, limite: int = 12) -> str:
    if not r.get("ok"):
        return f"No pude leer cómo van los videos: {r.get('error', '?')}"
    videos = r.get("datos") or []
    if not videos:
        return "En el CRM no hay videos publicados todavía."
    orden = {"BUENO": 0, "MALO": 1, "NORMAL": 2, "MUY_PRONTO": 3, "SIN_BASE": 4, "SIN_DATOS": 5}
    videos = sorted(videos, key=lambda v: (orden.get(v.get("verdict"), 9), -(v.get("views") or 0)))
    lineas = [f"{len(videos)} videos publicados. Nota contra lo normal de cada red:"]
    for v in videos[:limite]:
        partes = [f"id {v.get('id')}", str(v.get("platform", "?")).lower(), NOTAS.get(v.get("verdict"), "?")]
        if v.get("views") is not None:
            comparado = f"{_veces(v['ratio'])} lo normal" if v.get("ratio") is not None else "sin comparar aún"
            partes.append(f"{v['views']} vistas ({comparado})")
        if v.get("modelCreator"):
            partes.append(f"modelado de {v['modelCreator']}")
        if v.get("hookText"):
            partes.append(f"gancho «{v['hookText']}»")
        lineas.append(f"- {v.get('topic', '?')}: " + " · ".join(partes))
    if len(videos) > limite:
        lineas.append(f"(y {len(videos) - limite} más en Lion Platform)")
    return "\n".join(lineas)
