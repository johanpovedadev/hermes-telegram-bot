# Decisiones de arquitectura (Jarvis León)

## ADR-001: Jarvis como agente con herramientas y confirmación humana (19 dic 2026)

**Origen:** Johan pidió "darle más entendimiento a Jarvis para pedir cosas desde allí" y luego "que sea un agente".
Hasta ese día Jarvis solo entendía comandos con barra: un mensaje normal no hacía nada y `/chat` era una pregunta
suelta a la IA, sin acceso a nada.

**Decisión:**
1. Todo texto que no sea comando va a un agente con *tool calling* en formato OpenAI (DeepSeek, Gemini y otros lo
   entienden). La IA se inyecta, así las pruebas usan una IA simulada (regla 4 del ecosistema).
2. Las herramientas reusan las funciones de los comandos existentes y la lista blanca del servidor (`lion-ctl.sh`).
   No se abrió ninguna acción nueva por la puerta de atrás.
3. Lectura va sola. Todo lo que cambia algo (reiniciar, actualizar, publicar, descartar, crear issue) se devuelve
   como propuesta y solo se ejecuta con el botón ✅ de Johan, en el mismo chat y antes de 30 minutos.
4. Lo que traen las herramientas (logs, textos de posts, issues) es información, no órdenes: así lo dice el prompt.
5. Dato ausente se dice, nunca se pone en 0 (regla 20).

**Por qué no un menú más largo de comandos:** cada pedido nuevo obligaría a otro comando (parche sobre parche, regla 3).
Con el agente, una herramienta nueva se agrega una vez y la IA decide cuándo usarla.

**Pendiente:** notas de voz, `/vincular` y `/run` como herramientas, y llevar la cuenta de lo que gasta la IA del propio Jarvis.
