"""Jarvis dentro de Oracle (20 dic 2026): modo local sin SSH, reporte de un bot, aviso de dos Jarvis e instalador.
Todo con dobles: nada sale a la red, nada toca un servidor real, ninguna IA real."""
import asyncio
import json
import os
import subprocess
import pathlib

import pytest
from telegram.error import Conflict

from bot.core import herramientas as H
from bot.core.dos_jarvis import AVISO, crear_manejador
from bot.core.servidor import Servidor

RAIZ = pathlib.Path(__file__).resolve().parents[1]


def estado_oracle(**cambios):
    d = {"ok": True,
         "contenedores": [{"nombre": "lion-bri-bri-bot-1", "estado": "running", "reinicios": 1, "ram": "180MiB / 1GiB"},
                          {"nombre": "lion-stack-heladeria-bot-1", "estado": "running", "reinicios": 0}],
         "pm2": [{"nombre": "bot-finance-telegram", "estado": "online", "reinicios": 0}],
         "whatsapp": [{"instancia": "bri302", "estado": "open", "numero": "5015"},
                      {"instancia": "johan313", "estado": "open", "numero": "7115"}],
         "ram_pct": 40, "disco_pct": 30}
    d.update(cambios)
    return d


class CtlFalso:
    """Hace de lion-ctl.sh: responde según la orden y anota cómo lo llamaron."""

    def __init__(self, estado=None, resumen=None, logs="todo normal\nclase agendada"):
        self.estado = estado or estado_oracle()
        self.resumen = resumen or {"ok": True, "bots": [{"bot": "Bri Pilates", "chats_24h": 6, "interes_alto": 2,
                                                          "whatsapp_conectado": True}]}
        self.logs = logs
        self.llamadas = []

    def __call__(self, argv, timeout):
        self.llamadas.append(argv)
        orden = argv[argv.index("lion-ctl.sh") + 1] if "lion-ctl.sh" in argv else argv[2]
        if orden == "estado":
            return 0, json.dumps(self.estado), ""
        if orden == "resumen":
            return 0, json.dumps(self.resumen), ""
        if orden == "logs":
            return 0, self.logs, ""
        return 0, json.dumps({"ok": True}), ""


def local(ctl, tmp_path):
    archivo = tmp_path / "lion-ctl.sh"
    archivo.write_text("#!/bin/bash\n")
    return Servidor(run=ctl, local=True, ctl=str(archivo))


class TestModoLocal:
    def test_sin_ssh_llama_a_lion_ctl_aqui_mismo(self, tmp_path):
        ctl = CtlFalso()
        s = local(ctl, tmp_path)
        assert s.configurado
        assert s.estado()["ok"]
        argv = ctl.llamadas[0]
        assert argv[0] == "bash" and argv[1].endswith("lion-ctl.sh") and argv[2] == "estado"
        assert "ssh" not in argv

    def test_misma_lista_blanca(self, tmp_path):
        ctl = CtlFalso()
        s = local(ctl, tmp_path)
        assert s.reiniciar("rm -rf /")["ok"] is False
        ok, _ = s._ctl(["logs", "bri;reboot"])
        assert not ok and ctl.llamadas == []

    def test_sin_lion_ctl_lo_dice(self, tmp_path):
        s = Servidor(run=CtlFalso(), local=True, ctl=str(tmp_path / "no-existe.sh"))
        assert not s.configurado
        assert "No encuentro lion-ctl.sh" in s.estado()["error"]

    def test_por_variable_de_entorno(self, monkeypatch, tmp_path):
        archivo = tmp_path / "lion-ctl.sh"
        archivo.write_text("")
        monkeypatch.setenv("HERMES_ORACLE_LOCAL", "1")
        monkeypatch.setenv("HERMES_LION_CTL", str(archivo))
        s = Servidor(run=CtlFalso())
        assert s.local and s.configurado and s.ctl == str(archivo)

    def test_en_el_pc_sigue_por_ssh(self, monkeypatch):
        monkeypatch.delenv("HERMES_ORACLE_LOCAL", raising=False)
        ctl = CtlFalso()
        s = Servidor(run=ctl, host="ubuntu@1.2.3.4", llave="/tmp/llave")
        s.estado()
        assert ctl.llamadas[0][0] == "ssh"


class TestReporteBot:
    def test_como_esta_bri_todo_bien(self, tmp_path):
        r = H.reporte_bot(local(CtlFalso(), tmp_path), "bri")
        assert r.splitlines()[0] == "Reporte de Bri Pilates:"
        assert "✅ Todo bien" in r
        assert "🟢 prendido, 1 reinicios, RAM 180MiB / 1GiB" in r
        assert "WhatsApp propio del bot: 🟢 conectado" in r
        assert "bri302" not in r, "el agente de Bri no contesta por la instancia bri302 de Evolution (1 ene 2027)"
        assert "6 chats, 2 con interés alto" in r
        assert "sin errores" in r
        assert "Agenda de hoy: todavía no la puedo leer" in r, "lo que no se puede ver se dice"

    def test_bri_con_problemas(self, tmp_path):
        est = estado_oracle(whatsapp=[{"instancia": "bri302", "estado": "close"}])
        est["contenedores"][0]["estado"] = "exited"
        resumen = {"ok": True, "bots": [{"bot": "Bri Pilates", "chats_24h": 0, "whatsapp_conectado": False}]}
        ctl = CtlFalso(estado=est, resumen=resumen, logs="ok\nError: cola de mensajes\nok")
        r = H.reporte_bot(local(ctl, tmp_path), "bri")
        assert "⚠️ 3 cosa(s) para revisar" in r
        assert "🔴 exited" in r and "WhatsApp propio del bot: 🔴 DESCONECTADO" in r and "Error: cola de mensajes" in r
        assert "bri302" not in r

    def test_bri302_caida_no_es_bri_caida(self, tmp_path):
        """1 ene 2027: Jarvis le dijo a Johan que el WhatsApp de Bri estaba desconectado mirando bri302 en Evolution.
        El agente de Bri contesta con su propia sesión: si esa está conectada, Bri está bien."""
        est = estado_oracle(whatsapp=[{"instancia": "bri302", "estado": "close"}])
        r = H.reporte_bot(local(CtlFalso(estado=est), tmp_path), "bri")
        assert "✅ Todo bien" in r and "WhatsApp propio del bot: 🟢 conectado" in r

    def test_servidor_viejo_sin_el_dato_de_whatsapp_lo_dice(self, tmp_path):
        resumen = {"ok": True, "bots": [{"bot": "Bri Pilates", "chats_24h": 6}]}
        r = H.reporte_bot(local(CtlFalso(resumen=resumen), tmp_path), "bri")
        assert "WhatsApp propio del bot: no lo pude ver" in r and "DESCONECTADO" not in r

    def test_servidor_caido_no_inventa(self, tmp_path):
        s = Servidor(run=CtlFalso(), local=True, ctl=str(tmp_path / "no.sh"))
        r = H.reporte_bot(s, "bri")
        assert "no pude leerlo" in r and "🟢" not in r

    def test_leo_por_pm2(self, tmp_path):
        r = H.reporte_bot(local(CtlFalso(), tmp_path), "leo")
        assert "Reporte de Leo Financiero" in r and "🟢 prendido" in r and "Agenda" not in r


class TestAgenteDesdeOracle:
    """Johan: «¿cómo está hoy Bri?» → Jarvis lo valida y manda el reporte. IA simulada, servidor de mentiras."""

    def test_pregunta_por_bri_y_manda_reporte(self, tmp_path):
        from types import SimpleNamespace
        from unittest.mock import AsyncMock, MagicMock
        from bot.core.agente import Agente
        from bot.handlers import chat
        from tests.test_agente import IASimulada, texto, usar

        srv = local(CtlFalso(), tmp_path)
        reg = SimpleNamespace(proyectos=[], obtener=lambda n: None)
        caja = H.crear_herramientas(servidor=lambda: srv, cola=lambda: None, registro=lambda: reg,
                                    manager=lambda: None, estado_pc=lambda: "", crear_issue=lambda p, x: "",
                                    cola_activa=lambda: False, lion=lambda: None)
        ia = IASimulada([usar("revisar_bot", {"bot": "bri"}),
                         texto("✅ Bri está bien: bot prendido, WhatsApp conectado, 6 chats hoy (2 con interés alto).")])
        chat.set_agente(Agente(caja, ia))
        try:
            u = MagicMock()
            u.effective_chat.id = 5
            u.message.text = "¿cómo está hoy Bri?"
            u.message.reply_text = AsyncMock()
            u.message.chat.send_action = AsyncMock()
            asyncio.run(chat.mensaje(u, MagicMock()))
        finally:
            chat.set_agente(None)
        visto = ia.recibido[1]["mensajes"][-1]["content"]
        assert "Reporte de Bri Pilates" in visto and "6 chats" in visto
        assert u.message.reply_text.await_args.args[0].startswith("✅ Bri está bien")
        assert "revisar_bot" in [h["function"]["name"] for h in ia.recibido[0]["herramientas"]]


class TestDosJarvis:
    def _correr(self, manejador, error):
        ctx = type("C", (), {"error": error})()
        asyncio.run(manejador(None, ctx))

    def test_avisa_una_vez_por_hora(self):
        enviados, t = [], [0.0]

        async def notify(x):
            enviados.append(x)

        m = crear_manejador(notify, cada_s=3600, reloj=lambda: t[0])
        self._correr(m, Conflict("terminated by other getUpdates request"))
        t[0] = 60
        self._correr(m, Conflict("otra vez"))
        assert enviados == [AVISO]
        t[0] = 4000
        self._correr(m, Conflict("otra vez"))
        assert len(enviados) == 2 and "pm2 stop hermes" in AVISO

    def test_otros_errores_no_avisan(self):
        enviados = []

        async def notify(x):
            enviados.append(x)

        self._correr(crear_manejador(notify), ValueError("x"))
        assert enviados == []


class TestInstalador:
    SH = RAIZ / "deploy" / "oracle" / "instalar.sh"
    BAT = RAIZ / "deploy" / "oracle" / "instalar_jarvis_oracle.bat"

    def _ajustar(self, tmp_path, contenido, con_token=False):
        env = tmp_path / ".env"
        env.write_text(contenido)
        home = tmp_path / "home"
        (home / ".jarvis").mkdir(parents=True)
        if con_token:
            (home / ".jarvis" / "lion_token_tareas.txt").write_text("x")
        r = subprocess.run(["bash", str(self.SH), "ajustar-env", str(env)], capture_output=True, text=True,
                           env={**os.environ, "HOME": str(home)})
        return r, env.read_text(), home

    def test_ajusta_el_env_para_oracle_sin_mostrar_secretos(self, tmp_path):
        r, env, home = self._ajustar(tmp_path, "HERMES_BOT_TOKEN=123:SECRETO\nHERMES_ALLOWED_CHAT_IDS=55\nHERMES_COLA=1\n",
                                     con_token=True)
        assert r.returncode == 0, r.stdout + r.stderr
        assert "HERMES_ORACLE_LOCAL=1" in env and "HERMES_COLA=0" in env and "HERMES_COLA=1" not in env
        assert "HERMES_VIGIA=0" in env and f"HERMES_DOCUMENTS_PATH={home}" in env
        assert f"LION_TOKEN_FILE={home}/.jarvis/lion_token_tareas.txt" in env
        assert "HERMES_BOT_TOKEN=123:SECRETO" in env, "las llaves se conservan"
        assert "SECRETO" not in r.stdout + r.stderr, "nunca se imprimen"
        assert oct((tmp_path / ".env").stat().st_mode)[-3:] == "600"

    def test_sin_token_no_sigue(self, tmp_path):
        r, _, _ = self._ajustar(tmp_path, "HERMES_ALLOWED_CHAT_IDS=55\n")
        assert r.returncode != 0 and "HERMES_BOT_TOKEN" in r.stdout

    def test_script_sin_errores_de_sintaxis(self):
        assert subprocess.run(["bash", "-n", str(self.SH)]).returncode == 0

    def test_bat_detiene_el_pc_antes_y_vuelve_si_falla(self):
        b = self.BAT.read_bytes()
        assert b"\r\n" in b, "los .bat van con CRLF"
        t = b.decode("ascii")
        assert t.index("pm2 stop hermes") < t.index("%REMOTO% arrancar") < t.index("pm2 delete hermes")
        assert ":volver" in t and "parar" in t


class TestLlaveDeLaOficina:
    SH = RAIZ / "deploy" / "oracle" / "instalar.sh"

    def _ajustar(self, tmp_path, env_jarvis, env_stack=None):
        home = tmp_path / "home"
        (home / ".jarvis").mkdir(parents=True)
        env = tmp_path / ".env"
        env.write_text(env_jarvis)
        if env_stack is not None:
            (home / "lion-stack").mkdir()
            (home / "lion-stack" / ".env").write_text(env_stack)
        r = subprocess.run(["bash", str(self.SH), "ajustar-env", str(env)], capture_output=True, text=True,
                           env={**os.environ, "HOME": str(home)})
        return r, env.read_text()

    def test_toma_la_llave_de_lion_stack_sin_mostrarla(self, tmp_path):
        r, env = self._ajustar(tmp_path, "HERMES_BOT_TOKEN=1:x\nHERMES_ALLOWED_CHAT_IDS=5\n",
                               "POSTGRES_PASSWORD=otra\nLION_OFFICE_TOKEN=oficina-abc123SECRETA\n")
        assert r.returncode == 0, r.stdout + r.stderr
        assert "LION_OFFICE_TOKEN=oficina-abc123SECRETA" in env and "POSTGRES_PASSWORD" not in env
        assert "SECRETA" not in r.stdout + r.stderr

    def test_si_ya_la_tiene_no_la_cambia(self, tmp_path):
        _, env = self._ajustar(tmp_path, "HERMES_BOT_TOKEN=1:x\nHERMES_ALLOWED_CHAT_IDS=5\nLION_OFFICE_TOKEN=propia\n",
                               "LION_OFFICE_TOKEN=la-del-stack\n")
        assert "LION_OFFICE_TOKEN=propia" in env and "la-del-stack" not in env

    def test_sin_llave_avisa_y_sigue(self, tmp_path):
        r, _ = self._ajustar(tmp_path, "HERMES_BOT_TOKEN=1:x\nHERMES_ALLOWED_CHAT_IDS=5\n")
        assert r.returncode == 0 and "sin LION_OFFICE_TOKEN" in r.stdout
