"""Manos de Jarvis en Oracle (dic 2026): lista blanca, formato para el celular y vigía del servidor. Sin SSH real."""
import json

from bot.core.servidor import SERVICIOS, Servidor, VigiaServidor, formatear_estado


def estado(**cambios):
    d = {
        "ok": True,
        "contenedores": [
            {"nombre": "lion-stack-heladeria-bot-1", "estado": "running", "reinicios": 0, "ram": "200MiB / 1GiB"},
            {"nombre": "lion-bri-bri-bot-1", "estado": "running", "reinicios": 1},
            {"nombre": "lion-evolution", "estado": "running", "reinicios": 0},
        ],
        "pm2": [{"nombre": "bot-finance-telegram", "estado": "online", "reinicios": 2}],
        "whatsapp": [{"instancia": "johan313", "estado": "open", "numero": "7115"},
                     {"instancia": "bri302", "estado": "open", "numero": "5015"}],
        "ram_pct": 40, "disco_pct": 30,
    }
    d.update(cambios)
    return d


class SSHFalso:
    def __init__(self, respuesta=None, code=0):
        self.respuesta = respuesta if respuesta is not None else estado()
        self.code = code
        self.llamadas = []

    def __call__(self, argv, timeout):
        self.llamadas.append(argv)
        out = self.respuesta if isinstance(self.respuesta, str) else json.dumps(self.respuesta)
        return self.code, out, ""


def srv(ssh):
    return Servidor(run=ssh, host="ubuntu@1.2.3.4", llave="/tmp/llave")


def test_solo_ordenes_de_la_lista():
    ssh = SSHFalso({"ok": True})
    s = srv(ssh)
    assert s.reiniciar("rm -rf /")["ok"] is False
    assert s.logs("cualquiera")[0] is False
    assert s.vincular("a;b")["ok"] is False  # caracteres raros no viajan al servidor
    assert ssh.llamadas == []
    s.reiniciar("bri")
    assert ssh.llamadas[-1][-1].endswith("lion-ctl.sh reiniciar bri")
    assert "BatchMode=yes" in ssh.llamadas[-1]


def test_sin_configurar_no_intenta():
    s = Servidor(run=SSHFalso(), host="", llave="")  # "" = sin configurar (None = buscar la config real del PC)
    assert not s.configurado
    assert s.estado()["ok"] is False


def test_logs_limita_lineas():
    ssh = SSHFalso("linea 1\nlinea 2")
    ok, out = srv(ssh).logs("heladeria", 500)
    assert ok and "linea 2" in out
    assert ssh.llamadas[-1][-1].endswith("logs heladeria 80")


def test_vincular_con_numero_pide_codigo():
    ssh = SSHFalso({"ok": True, "codigo": "ABCD1234"})
    r = srv(ssh).vincular("bri302", "3028465015")
    assert r["codigo"] == "ABCD1234"
    assert ssh.llamadas[-1][-1].endswith("vincular bri302 codigo 3028465015")


def test_formato_corto_y_amigable():
    t = formatear_estado(estado())
    assert "Bot Mundo Helados" in t and "Bot Bri Pilates" in t and "Leo Financiero" in t
    assert "johan313 …7115: conectado" in t and "RAM 40%" in t
    assert "No pude leer" in formatear_estado({"ok": False, "error": "x"})


def test_vigia_avisa_una_vez_y_cuando_se_arregla():
    ssh = SSHFalso()
    v = VigiaServidor(srv(ssh))
    assert v.revisar() == []
    ssh.respuesta = estado(whatsapp=[{"instancia": "johan313", "estado": "close"}])
    m = v.revisar()
    assert len(m) == 1 and "johan313 se DESCONECTÓ" in m[0] and "/vincular johan313" in m[0]
    assert v.revisar() == []  # no repite
    ssh.respuesta = estado()
    m = v.revisar()
    assert m == ["✅ El WhatsApp johan313 volvió a conectarse."]


def test_vigia_contenedor_caido_bucle_y_recursos():
    ssh = SSHFalso()
    v = VigiaServidor(srv(ssh), umbral_pct=90, max_reinicios=3)
    v.revisar()
    caido = estado(contenedores=[{"nombre": "lion-bri-bri-bot-1", "estado": "exited", "reinicios": 5}], ram_pct=95)
    ssh.respuesta = caido
    m = v.revisar()
    assert any("Bot Bri Pilates está exited" in x for x in m)
    assert any("se reinició 4 veces" in x for x in m)
    assert any("RAM del servidor al 95%" in x for x in m)


def test_un_tropiezo_de_red_no_es_caida_ni_inventa_recuperaciones():
    ssh = SSHFalso(estado(whatsapp=[{"instancia": "bri302", "estado": "close"}]))
    v = VigiaServidor(srv(ssh))
    assert len(v.revisar()) == 1
    ssh.respuesta, ssh.code = "", 255
    assert v.revisar() == []  # primer fallo: silencio, y no dice "✅ bri302 volvió"
    m = v.revisar()
    assert len(m) == 1 and "No logro entrar al servidor" in m[0]


def test_servicios_coinciden_con_lion_ctl():
    assert {"heladeria", "bri", "evolution", "escucha-313", "leo"} <= set(SERVICIOS)


def test_tareas_con_horario_no_son_caidas():
    con_cron = estado(pm2=[
        {"nombre": "bot-finance-telegram", "estado": "online"},
        {"nombre": "agentvents-ventas", "estado": "stopped", "horario": "10 8 * * 1", "salida": 0},
    ])
    ssh = SSHFalso(con_cron)
    v = VigiaServidor(srv(ssh))
    assert v.revisar() == []  # stopped entre corridas: normal
    assert "⏰ AgentVents ventas (programada 10 8 * * 1)" in formatear_estado(con_cron)
    ssh.respuesta = estado(pm2=[{"nombre": "agentvents-redes-mensajes", "estado": "stopped", "horario": "43 */2 * * *", "salida": 1}])
    m = v.revisar()
    assert len(m) == 1 and "falló en su última corrida" in m[0]


# --- Parte diario y /desplegar (dic 2026) ---------------------------------------------------------------------------
import asyncio
import datetime

from bot.core.servidor import bucle_parte, formatear_parte, segundos_hasta

RESUMEN = {"ok": True, "bots": [{"bot": "Bri Pilates (agente)", "chats_24h": 4, "interes_alto": 1, "total": 30},
                                {"bot": "Mundo Helados Bot", "error": "no respondió"}],
           "frenos_bot_contra_bot": 0, "estados_publicados": 3}


def test_parte_todo_bien():
    t = formatear_parte(estado(version={"saas_bot": "abc1234", "esperando_pedido": False}), RESUMEN)
    assert "Bri Pilates (agente): 4 chats en 24 h · 1 con interés alto" in t
    assert "Mundo Helados Bot: no respondió" in t
    assert "sin incidentes" in t and "Estados publicados: 3" in t
    assert "✅ Servidor: todo funcionando" in t and "abc1234" in t


def test_parte_con_problemas():
    malo = estado(whatsapp=[{"instancia": "johan313", "estado": "close"}],
                  pm2=[{"nombre": "agentvents-redes-mensajes", "estado": "stopped", "horario": "43 */2 * * *", "salida": 1}])
    t = formatear_parte(malo, dict(RESUMEN, frenos_bot_contra_bot=2))
    assert "/vincular johan313" in t and "AgentVents redes mensajes falló" in t and "2 chat(s) silenciados" in t
    assert "todo funcionando" not in t
    assert "No pude entrar al servidor" in formatear_parte({"ok": False, "error": "x"}, {"ok": False, "error": "x"})


def test_hora_del_parte():
    ahora = datetime.datetime(2026, 12, 6, 6, 30)
    assert segundos_hasta("07:00", ahora) == 30 * 60
    assert segundos_hasta("06:00", ahora) == 23.5 * 3600  # ya pasó: mañana


def test_bucle_parte_manda_un_mensaje():
    ssh = SSHFalso()
    enviados, esperas = [], []

    async def notify(t):
        enviados.append(t)

    async def dormir(s):
        esperas.append(s)

    class S(Servidor):
        def resumen(self):
            return RESUMEN

    asyncio.run(bucle_parte(S(run=ssh, host="h", llave="k"), notify, hora="07:00", veces=1, dormir=dormir))
    assert len(enviados) == 1 and enviados[0].startswith("☀️ Parte del día") and esperas


def test_desplegar_llama_al_actualizador():
    ssh = SSHFalso("✅ Bots actualizados")
    ok, out = srv(ssh).actualizar()
    assert ok and "actualizados" in out and ssh.llamadas[-1][-1].endswith("lion-ctl.sh actualizar")


def test_pm2_stopped_sin_horario_no_es_alarma():
    """Servidor con lion-ctl viejo (sin horario): AgentVents sale "stopped" y NO debe alarmar; "errored" sí."""
    ssh = SSHFalso(estado(pm2=[{"nombre": f"agentvents-{n}", "estado": "stopped"} for n in ("ventas", "marketing")]))
    v = VigiaServidor(srv(ssh))
    assert v.revisar() == []
    ssh.respuesta = estado(pm2=[{"nombre": "bot-finance-telegram", "estado": "errored"}])
    m = v.revisar()
    assert len(m) == 1 and "Leo Financiero se cayó" in m[0]


def test_parte_trae_costo_de_ia():
    r = dict(RESUMEN, ia=[{"negocio": "heladeria", "ayer_usd": 0.21, "ayer_llamadas": 120, "mes_usd": 1.5},
                          {"negocio": "pilates_clientas", "ayer_usd": 0.05, "ayer_llamadas": 30, "mes_usd": 0.4}])
    t = formatear_parte(estado(), r)
    assert "💵 IA ayer: US$0.26 (heladeria US$0.21 · pilates_clientas US$0.05) · en el mes: US$1.90" in t


def test_bandeja_y_competencia_por_lion_ctl():
    ssh = SSHFalso({"ok": True, "pendientes": []})
    s = srv(ssh)
    s.publicaciones()
    assert ssh.llamadas[-1][-1].endswith("lion-ctl.sh publicaciones lista")
    s.publicar("01_caso_bri.jpg", "instagram,linkedin")
    assert ssh.llamadas[-1][-1].endswith("publicaciones publicar 01_caso_bri.jpg instagram,linkedin")
    s.descartar("02.mp4")
    assert ssh.llamadas[-1][-1].endswith("publicaciones descartar 02.mp4")
    s.competencia()
    assert ssh.llamadas[-1][-1].endswith("lion-ctl.sh competencia")
    n = len(ssh.llamadas)
    assert s.publicar("../../.env")["ok"] is False and s.publicar("a;rm")["ok"] is False
    assert len(ssh.llamadas) == n  # lo raro ni sale hacia el servidor


# --- Parte del día una sola vez y bots apagados (20 dic 2026) --------------------------------------------------------


def test_parte_bot_apagado_a_proposito_no_es_alarma():
    r = dict(RESUMEN, bots=RESUMEN["bots"] + [{"bot": "Pescadería Bot", "apagado": True}])
    t = formatear_parte(estado(), r)
    assert "⏸️ Pescadería Bot: apagado a propósito" in t
    assert "⚠️ Pescadería" not in t


def test_parte_dice_el_codigo_de_la_tarea_que_fallo():
    malo = estado(pm2=[{"nombre": "agentvents-referentes", "estado": "stopped", "horario": "0 8 * * 0", "salida": 1}])
    assert "⚠️ AgentVents referentes falló en su última corrida (código 1)" in formatear_parte(malo, RESUMEN)


class _SConTurno(Servidor):
    def __init__(self, turnos, **kw):
        super().__init__(**kw)
        self.turnos = list(turnos)

    def turno_parte(self):
        return self.turnos.pop(0)

    def resumen(self):
        return RESUMEN


def _correr_bucle(srv_, veces):
    enviados = []

    async def notify(t):
        enviados.append(t)

    async def dormir(s):
        pass

    asyncio.run(bucle_parte(srv_, notify, hora="07:00", veces=veces, dormir=dormir))
    return enviados


def test_dos_jarvis_mandan_un_solo_parte():
    """El primero toma el turno del día; el segundo ve que ya no hay turno y no lo manda."""
    primero = _SConTurno([{"ok": True, "turno": True}], run=SSHFalso(), host="h", llave="k")
    segundo = _SConTurno([{"ok": True, "turno": False}], run=SSHFalso(), host="h", llave="k")
    assert len(_correr_bucle(primero, 1)) == 1
    assert _correr_bucle(segundo, 1) == []


def test_servidor_sin_turnos_igual_manda_el_parte():
    """lion-ctl viejo ("orden no permitida") o sin conexión: se manda igual, mejor doble que ninguno."""
    s = _SConTurno([{"ok": False, "error": "orden no permitida"}], run=SSHFalso(), host="h", llave="k")
    assert len(_correr_bucle(s, 1)) == 1


def test_turno_parte_va_por_lion_ctl():
    ssh = SSHFalso({"ok": True, "turno": True, "dia": "2026-12-20"})
    assert srv(ssh).turno_parte()["turno"] is True
    assert ssh.llamadas[-1][-1].endswith("lion-ctl.sh turno-parte")
