"""Manos de Jarvis en el servidor de Oracle (dic 2026).

En fácil: Jarvis entra al servidor por SSH (la misma llave que ya usan los .bat del PC) y SOLO puede pedirle a
`lion-ctl.sh` lo que está en su lista: ver el estado, reiniciar un servicio, ver su registro o sacar el QR/código para
vincular un WhatsApp. Nada de comandos libres.

Técnico: SSH + "lista blanca" (allowlist) del lado del servidor (saas-bot/deploy/oracle/lion-ctl.sh). Para recordarlo:
Jarvis tiene el control remoto, pero el control solo trae los botones que el servidor dejó poner.

Config (.env de LionTelegram):
  HERMES_ORACLE_HOST = ubuntu@<ip>          (o se lee ORACLE_IP de lion-platform-api/.env.oracle)
  HERMES_ORACLE_KEY  = ruta de la llave     (por defecto Documents/empanadas/.oracle/oracle_lion)

Jarvis DENTRO de Oracle (20 dic 2026): con HERMES_ORACLE_LOCAL=1 no usa SSH, llama a lion-ctl.sh en la misma máquina
(HERMES_LION_CTL, por defecto ~/lion-stack/saas-bot/deploy/oracle/lion-ctl.sh). Misma lista blanca, mismas órdenes.
En fácil: antes llamaba por teléfono a la casa; ahora vive en la casa y toca la puerta del cuarto.
"""
import json
import os
import shutil
import subprocess
import sys
from typing import Callable, Dict, List, Optional, Tuple

from bot.core.config import DOCUMENTS_PATH

CTL = "bash ~/lion-stack/saas-bot/deploy/oracle/lion-ctl.sh"
CTL_LOCAL_POR_DEFECTO = "~/lion-stack/saas-bot/deploy/oracle/lion-ctl.sh"


def modo_local() -> bool:
    """True cuando Jarvis corre en el mismo servidor de Oracle (lo pone el instalador)."""
    return os.environ.get("HERMES_ORACLE_LOCAL", "0") == "1"


def ctl_local() -> str:
    return os.path.expanduser(os.environ.get("HERMES_LION_CTL", "") or CTL_LOCAL_POR_DEFECTO)
SERVICIOS = ["heladeria", "django", "bri", "escucha-bri", "escucha-313", "evolution", "lion-api", "caddy", "postgres", "leo"]
NOMBRES = {
    "heladeria-bot": "Bot Mundo Helados", "heladeria-django": "Web/pedidos Mundo Helados", "bri-bot": "Bot Bri Pilates",
    "escucha-bri": "Escucha Bri", "escucha-313": "Escucha 313", "lion-evolution": "Evolution (WhatsApp)",
    "lion-api": "Lion Platform", "caddy": "Caddy (HTTPS)", "postgres": "Base de datos",
    "bot-finance-telegram": "Leo Financiero",
}

Runner = Callable[[List[str], float], Tuple[int, str, str]]


def _leer_env(ruta: str) -> Dict[str, str]:
    out = {}
    try:
        with open(ruta, encoding="utf-8") as f:
            for linea in f:
                if "=" in linea and not linea.strip().startswith("#"):
                    k, v = linea.strip().split("=", 1)
                    out[k.strip()] = v.strip()
    except OSError:
        pass
    return out


def destino() -> Optional[str]:
    host = os.environ.get("HERMES_ORACLE_HOST", "").strip()
    if host:
        return host
    ip = _leer_env(os.path.join(DOCUMENTS_PATH, "lion-platform-api", ".env.oracle")).get("ORACLE_IP", "")
    return f"ubuntu@{ip}" if ip else None


def _llave() -> Optional[str]:
    """En Windows, ssh rechaza la llave si otros usuarios la pueden leer: se copia a ~/.jarvis con permisos propios
    (igual que hacen los .bat con icacls)."""
    origen = os.path.expanduser(os.environ.get("HERMES_ORACLE_KEY", "") or os.path.join(DOCUMENTS_PATH, "empanadas", ".oracle", "oracle_lion"))
    if not os.path.exists(origen):
        return None
    if sys.platform != "win32":
        return origen
    dest = os.path.join(os.path.expanduser(os.environ.get("HERMES_DATA_DIR", "~/.jarvis")), "oracle_key")
    try:
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        if not os.path.exists(dest):
            shutil.copyfile(origen, dest)
            usuario = os.environ.get("USERNAME", "")
            subprocess.run(["icacls", dest, "/inheritance:r", "/grant:r", f"{usuario}:R"], capture_output=True, timeout=15)
        return dest
    except Exception:
        return origen


def ssh_runner(argv: List[str], timeout: float) -> Tuple[int, str, str]:
    r = subprocess.run(argv, capture_output=True, text=True, timeout=timeout, encoding="utf-8", errors="replace")
    return r.returncode, r.stdout, r.stderr


class Servidor:
    def __init__(self, run: Runner = ssh_runner, host: Optional[str] = None, llave: Optional[str] = None,
                 local: Optional[bool] = None, ctl: Optional[str] = None):
        self.run = run
        self.local = modo_local() if local is None else local
        self.ctl = ctl if ctl is not None else ctl_local()
        if self.local:  # en el servidor no hay SSH ni llave: se llama a lion-ctl.sh directo
            self.host, self.llave = host or "", llave or ""
        else:
            self.host = host if host is not None else destino()
            self.llave = llave if llave is not None else _llave()

    @property
    def configurado(self) -> bool:
        if self.local:
            return os.path.isfile(self.ctl)
        return bool(self.host and self.llave)

    def _ctl(self, args: List[str], timeout: float = 60) -> Tuple[bool, str]:
        if not self.configurado:
            if self.local:
                return False, f"No encuentro lion-ctl.sh en {self.ctl} (HERMES_LION_CTL)."
            return False, "Falta configurar el servidor (HERMES_ORACLE_HOST / llave de Oracle)."
        for a in args:  # nada raro viaja al servidor: letras, números, guiones, punto y coma (sin "..")
            if not a or ".." in a or not all(c.isalnum() or c in "-_.," for c in a):
                return False, "Orden con caracteres no permitidos."
        if self.local:
            cmd = ["bash", self.ctl, *args]
        else:
            cmd = ["ssh", "-i", self.llave, "-o", "BatchMode=yes", "-o", "ConnectTimeout=20",
                   "-o", "StrictHostKeyChecking=accept-new", self.host, " ".join([CTL, *args])]
        try:
            code, out, err = self.run(cmd, timeout)
        except subprocess.TimeoutExpired:
            return False, "El servidor no respondió a tiempo."
        except FileNotFoundError:
            return False, "No encontré bash en este equipo." if self.local else "No encontré ssh en este equipo."
        if code != 0 and not out.strip():
            return False, f"El servidor respondió con error: {(err or '').strip()[:200]}"
        return True, out

    def _json(self, args: List[str], timeout: float = 60) -> Dict:
        ok, out = self._ctl(args, timeout)
        if not ok:
            return {"ok": False, "error": out}
        try:
            return json.loads(out.strip().splitlines()[-1])
        except (ValueError, IndexError):
            return {"ok": False, "error": "Respuesta del servidor no entendible."}

    def estado(self) -> Dict:
        return self._json(["estado"], 90)

    def reiniciar(self, servicio: str) -> Dict:
        if servicio not in SERVICIOS:
            return {"ok": False, "error": f"No conozco «{servicio}». Puedo: {', '.join(SERVICIOS)}"}
        return self._json(["reiniciar", servicio], 120)

    def logs(self, servicio: str, lineas: int = 30) -> Tuple[bool, str]:
        if servicio not in SERVICIOS:
            return False, f"No conozco «{servicio}». Puedo: {', '.join(SERVICIOS)}"
        return self._ctl(["logs", servicio, str(max(5, min(80, lineas)))], 60)

    def resumen(self) -> Dict:
        return self._json(["resumen"], 120)

    def turno_parte(self) -> Dict:
        """¿Le toca a ESTE Jarvis mandar el parte de hoy? (20 dic 2026: llegó dos veces, había dos Jarvis prendidos)."""
        return self._json(["turno-parte"], 30)

    def actualizar(self) -> Tuple[bool, str]:
        return self._ctl(["actualizar"], 300)

    def reels(self) -> Dict:
        """Reels de prueba de hoy según la agenda de AgentVents (lion-ctl.sh reels, 1 ene 2027). Solo lectura."""
        return self._json(["reels"], 60)

    def publicaciones(self) -> Dict:
        return self._json(["publicaciones", "lista"], 60)

    def publicar(self, archivo: str, redes: Optional[str] = None) -> Dict:
        return self._json(["publicaciones", "publicar", archivo] + ([redes] if redes else []), 600)

    def descartar(self, archivo: str) -> Dict:
        return self._json(["publicaciones", "descartar", archivo], 60)

    def competencia(self) -> Dict:
        return self._json(["competencia"], 330)

    def vincular(self, instancia: str, numero: Optional[str] = None) -> Dict:
        args = ["vincular", instancia, "codigo", numero] if numero else ["vincular", instancia, "qr"]
        return self._json(args, 60)


def _amigable(nombre: str) -> str:
    if nombre.startswith("agentvents-"):
        return "AgentVents " + nombre[len("agentvents-"):].replace("-", " ")
    for clave, texto in NOMBRES.items():
        if clave in nombre:
            return texto
    return nombre


def formatear_estado(d: Dict) -> str:
    """Texto corto para el celular (texto plano)."""
    if not d.get("ok"):
        return f"🔴 No pude leer el servidor: {d.get('error', '?')}"
    lineas = ["🖥️ Servidor Oracle"]
    for c in d.get("contenedores", []):
        icono = "🟢" if c.get("estado") == "running" else "🔴"
        extra = f" · {c['ram']}" if c.get("ram") else ""
        rein = f" · {c['reinicios']} reinicios" if c.get("reinicios") else ""
        lineas.append(f"{icono} {_amigable(c.get('nombre', '?'))}{extra}{rein}")
    for p in d.get("pm2", []):
        if p.get("horario"):
            icono = "⏰" if p.get("salida") in (0, None) else "⚠️"
            lineas.append(f"{icono} {_amigable(p.get('nombre', '?'))} (programada {p['horario']})")
            continue
        icono = {"online": "🟢", "errored": "🔴"}.get(p.get("estado"), "⏸️")
        lineas.append(f"{icono} {_amigable(p.get('nombre', '?'))} (PM2{'' if p.get('estado') == 'online' else ', ' + str(p.get('estado'))})")
    if d.get("whatsapp"):
        lineas.append("📱 WhatsApp (Evolution)")
        for w in d["whatsapp"]:
            icono = "🟢" if w.get("estado") == "open" else "🔴"
            num = f" …{w['numero']}" if w.get("numero") else ""
            lineas.append(f"{icono} {w.get('instancia')}{num}: {'conectado' if w.get('estado') == 'open' else 'DESCONECTADO'}")
    lineas.append(f"💾 RAM {d.get('ram_pct', '?')}% · Disco {d.get('disco_pct', '?')}%")
    return "\n".join(lineas)


class VigiaServidor:
    """Revisa el servidor cada rato y avisa UNA vez cada problema (y ✅ cuando se arregla), como el vigía de PM2."""

    def __init__(self, servidor: Servidor, umbral_pct: int = None, max_reinicios: int = None):
        self.servidor = servidor
        self.umbral = umbral_pct or int(os.environ.get("HERMES_VIGIA_SERVIDOR_UMBRAL", 90))
        self.max_reinicios = max_reinicios or int(os.environ.get("HERMES_VIGIA_SERVIDOR_REINICIOS", 3))
        self._problemas: Dict[str, Tuple[str, str]] = {}
        self._reinicios: Dict[str, int] = {}
        self._fallos_lectura = 0

    def revisar(self) -> List[str]:
        d = self.servidor.estado()
        actuales: Dict[str, Tuple[str, str]] = {}  # clave -> (aviso, texto cuando se arregla)
        if not d.get("ok"):
            self._fallos_lectura += 1
            if self._fallos_lectura >= 2:  # un tropiezo de red no es una caída
                actuales["servidor"] = (f"🔴 No logro entrar al servidor de Oracle: {d.get('error', '?')}",
                                        "✅ Volví a entrar al servidor de Oracle.")
            for k, v in self._problemas.items():  # sin datos, no se inventan recuperaciones
                if k != "servidor":
                    actuales[k] = v
        else:
            self._fallos_lectura = 0
            for c in d.get("contenedores", []):
                n = c.get("nombre", "?")
                a = _amigable(n)
                if c.get("estado") != "running":
                    actuales[f"caido:{n}"] = (f"🔴 {a} está {c.get('estado')}. Revísalo con /logs o /reiniciar.",
                                              f"✅ {a} volvió a funcionar.")
                antes = self._reinicios.get(n)
                ahora = int(c.get("reinicios") or 0)
                self._reinicios[n] = ahora
                if antes is not None and ahora - antes >= self.max_reinicios:
                    actuales[f"bucle:{n}"] = (f"🔁 {a} se reinició {ahora - antes} veces desde la última revisión.", "")
            for p in d.get("pm2", []):
                a = _amigable(p.get("nombre", "?"))
                if p.get("horario"):
                    # Tarea con horario (AgentVents): "stopped" entre corridas es normal; solo importa si la última falló.
                    if p.get("salida") not in (0, None):
                        actuales[f"falla:{p.get('nombre')}"] = (f"⚠️ {a} falló en su última corrida (código {p.get('salida')}). Mira /logs.",
                                                                f"✅ {a} volvió a correr bien.")
                    continue
                # En PM2, "stopped" es apagado a propósito o tarea que terminó su corrida; la caída real es "errored"
                # (se cayó y PM2 se rindió de reiniciarlo). Así un servidor con lion-ctl viejo (sin horario) tampoco
                # da falsas alarmas (6 dic 2026: 3 tandas de "AgentVents está stopped").
                if p.get("estado") == "errored":
                    actuales[f"caido:{p.get('nombre')}"] = (f"🔴 {a} se cayó y PM2 dejó de reiniciarlo. Mira /logs.",
                                                            f"✅ {a} volvió a funcionar.")
            for w in d.get("whatsapp", []):
                i = w.get("instancia")
                if w.get("estado") != "open":
                    actuales[f"wa:{i}"] = (f"📵 El WhatsApp {i} se DESCONECTÓ de Evolution. Para vincularlo de nuevo: /vincular {i}",
                                           f"✅ El WhatsApp {i} volvió a conectarse.")
            for clave, nombre in (("ram_pct", "RAM"), ("disco_pct", "Disco")):
                if int(d.get(clave) or 0) >= self.umbral:
                    actuales[f"rec:{clave}"] = (f"⚠️ {nombre} del servidor al {d.get(clave)}%.", f"✅ {nombre} del servidor bajó de {self.umbral}%.")
        mensajes = [aviso for k, (aviso, _) in actuales.items() if k not in self._problemas]
        mensajes += [ok for k, (_, ok) in self._problemas.items() if k not in actuales and ok]
        self._problemas = actuales
        return mensajes


def formatear_parte(estado: Dict, resumen: Dict) -> str:
    """Parte diario (dic 2026): un solo mensaje con lo que pasó en las últimas 24 h y cómo está el servidor."""
    lineas = ["☀️ Parte del día"]
    if resumen.get("ok"):
        for b in resumen.get("bots", []):
            if b.get("apagado"):  # en bots_apagados.txt del servidor: no es alarma (20 dic 2026, Pescadería)
                lineas.append(f"⏸️ {b['bot']}: apagado a propósito")
            elif b.get("error"):
                lineas.append(f"⚠️ {b['bot']}: {b['error']}")
            else:
                alto = f" · {b['interes_alto']} con interés alto 🔥" if b.get("interes_alto") else ""
                lineas.append(f"💬 {b['bot']}: {b.get('chats_24h', 0)} chats en 24 h{alto}")
        frenos = resumen.get("frenos_bot_contra_bot", 0)
        lineas.append(f"🛑 Freno bot contra bot: {frenos} chat(s) silenciados" if frenos else "🛑 Freno bot contra bot: sin incidentes")
        lineas.append(f"📸 Estados publicados: {resumen.get('estados_publicados', 0)}")
        ia = resumen.get("ia") or []
        if ia:
            ayer = sum(float(x.get("ayer_usd") or 0) for x in ia)
            mes = sum(float(x.get("mes_usd") or 0) for x in ia)
            detalle = " · ".join(f"{x['negocio']} US${float(x.get('ayer_usd') or 0):.2f}" for x in ia if x.get("ayer_usd"))
            lineas.append(f"💵 IA ayer: US${ayer:.2f}" + (f" ({detalle})" if detalle else "") + f" · en el mes: US${mes:.2f}")
    else:
        lineas.append(f"⚠️ No pude armar el resumen de chats: {resumen.get('error', '?')}")
    if estado.get("ok"):
        caidos = [c for c in estado.get("contenedores", []) if c.get("estado") != "running"]
        wa_off = [w for w in estado.get("whatsapp", []) if w.get("estado") != "open"]
        fallas = [p for p in estado.get("pm2", []) if p.get("horario") and p.get("salida") not in (0, None)]
        if not (caidos or wa_off or fallas):
            lineas.append("✅ Servidor: todo funcionando")
        for c in caidos:
            lineas.append(f"🔴 {_amigable(c.get('nombre', '?'))} está {c.get('estado')}")
        for w in wa_off:
            lineas.append(f"📵 WhatsApp {w.get('instancia')} desconectado: /vincular {w.get('instancia')}")
        for p in fallas:
            lineas.append(f"⚠️ {_amigable(p.get('nombre', '?'))} falló en su última corrida (código {p.get('salida')})")
        v = estado.get("version") or {}
        if v.get("saas_bot"):
            lineas.append(f"🧩 Versión de los bots: {v['saas_bot']}" + (" (esperando que un cliente termine su pedido para actualizar)" if v.get("esperando_pedido") else ""))
        lineas.append(f"💾 RAM {estado.get('ram_pct', '?')}% · Disco {estado.get('disco_pct', '?')}%")
    else:
        lineas.append(f"🔴 No pude entrar al servidor: {estado.get('error', '?')}")
    return "\n".join(lineas)


def segundos_hasta(hora: str, ahora=None) -> float:
    """Segundos hasta la próxima hora "HH:MM" local (hoy o mañana)."""
    import datetime as _dt
    ahora = ahora or _dt.datetime.now()
    h, m = (int(x) for x in hora.split(":"))
    objetivo = ahora.replace(hour=h, minute=m, second=0, microsecond=0)
    if objetivo <= ahora:
        objetivo += _dt.timedelta(days=1)
    return (objetivo - ahora).total_seconds()


async def bucle_parte(servidor: "Servidor", notify, hora: Optional[str] = None, veces: Optional[int] = None, dormir=None):
    """Manda el parte diario a la hora fija (HERMES_PARTE_HORA, 07:00 por defecto). `veces`/`dormir` para pruebas."""
    import asyncio
    hora = hora or os.environ.get("HERMES_PARTE_HORA", "07:00")
    dormir = dormir or asyncio.sleep
    n = 0
    while veces is None or n < veces:
        await dormir(segundos_hasta(hora))
        try:
            # Un solo parte al día aunque haya dos Jarvis prendidos (PC y Oracle): el servidor le da el turno al primero.
            # Si el servidor no sabe dar turnos (lion-ctl viejo) o no responde, se manda igual: mejor doble que ninguno.
            turno = await asyncio.to_thread(servidor.turno_parte)
            if turno.get("ok") and turno.get("turno") is False:
                n += 1
                continue
            estado = await asyncio.to_thread(servidor.estado)
            resumen = await asyncio.to_thread(servidor.resumen)
            await notify(formatear_parte(estado, resumen))
        except Exception:
            pass  # el parte nunca tumba a Jarvis
        n += 1
