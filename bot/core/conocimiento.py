"""Lo que Jarvis sabe de cómo funciona el negocio de Johan (1 ene 2027).

En fácil: el 1 ene 2027 Johan le preguntó a Jarvis "¿ya se publicaron los videos de prueba?" y Jarvis le contestó que
él (Johan) graba los videos, que los agentes no crean videos y que no se había publicado nada. Las tres cosas eran
falsas. Jarvis no estaba roto: nadie le había contado cómo se hacen los reels, y su única ventana era la bandeja, de
donde los reels que ya salieron se van. Con eso, la IA rellenó el hueco con lo más común (que la persona graba).
Este archivo es la "inducción del primer día" de Jarvis: cómo trabaja la casa. Los datos de HOY no van aquí: salen de
las herramientas (reels_de_hoy, revisar_bot...).

Técnico: contexto de dominio (*domain knowledge*) en el prompt del sistema, aparte del bucle del agente, para
mantenerlo en un solo lugar y probarlo. Regla: aquí va el CÓMO (el proceso, que cambia poco); el QUÉ PASÓ (lo que
cambia cada día) siempre sale de una herramienta. Truco para recordarlo: "el manual dice cómo se hace; la libreta dice
qué se hizo".

Si cambian los horarios o el flujo de AGentVents (selector, agenda, ganadores, Kaizen), se actualiza este texto en el
mismo PR. Fuentes: AGentVents docs/GUIA_OPERACION.md (ADR-065, 067, 070, 071, 072) y saas-bot
docs/DONDE_CORRE_CADA_COSA.md.
"""

FLUJO_DEL_NEGOCIO = """Cómo funciona el negocio de Johan (el proceso; lo que pasó hoy lo sacas de las herramientas):

Hay dos clases de agentes. Si Johan dice "los agentes" y no queda claro cuáles, responde por las dos o pregunta con una sola pregunta:
1) Los bots de WhatsApp que atienden clientes: Bri Pilates (agenda clases), Mundo Helados (pedidos), Leo Financiero (finanzas) y la escucha del 313 (solo lee y llena el CRM). Contestan, califican el interés y mandan avisos.
2) Los agentes de contenido y ventas (AGentVents, la oficina de agentes). Corren solos en el servidor de Oracle, con horario. Ellos SÍ hacen los videos.

Cómo salen los reels. Los videos de Johan son animados: él NO graba ni sube los videos.
- Los agentes escriben el guion con un gancho y las reglas del kit de videos; un verificador revisa que cada dato tenga fuente; un juez ciego escoge la mejor versión; se anima (formato tiza, Lion 3D, personaje Lion) y se le pone la voz de Lion. El reel terminado queda en la bandeja marcado como reel de prueba.
- 6:40 a. m.: el escogedor elige los 3 reels del día (2 del formato que mejor va y 1 formato nuevo para probar), según el kit, lo que pega en los virales guardados y las vistas de los reels de Johan. Lo cuenta en el resumen de Telegram.
- 9 a. m., 1 p. m. y 7 p. m.: la agenda sube sola cada reel a Instagram como reel de prueba (solo lo ven personas que no siguen a Johan). No necesita el ✅ de Johan.
- 8:30 p. m.: se miden los reels de prueba de hace 2 días o más; los que pasan 100 vistas quedan como ganadores. 8:45 p. m.: informe Kaizen (qué formato va ganando, con qué probabilidad y qué mejorar).
- Instagram no deja pasar un reel de prueba a reel normal por la API: Johan lo comparte a mano desde la app. Cuando él dice "subí tal reel", ese reel se sube a las otras redes.
- La bandeja (bandeja_publicaciones) guarda sobre todo reels de prueba ya hechos que esperan su hora; lo que ya salió se va de la bandeja. Para saber qué se publicó hoy o qué falta, usa reels_de_hoy, nunca la bandeja.
- Por ahora no se hacen carruseles, solo reels.

WhatsApp: cada bot contesta con su propia sesión de WhatsApp. El agente de Bri no usa la instancia bri302 de Evolution, así que bri302 desconectada no significa que Bri esté sin WhatsApp. Para saber si un bot tiene su WhatsApp conectado, usa revisar_bot.

Antes de decirle a Johan que algo no pasó, no existe o está caído, revísalo con la herramienta que corresponde. Si la herramienta no trae el dato, dile que no lo pudiste ver; no lo adivines."""
