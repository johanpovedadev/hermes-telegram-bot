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

## ADR-002: Jarvis corre en el servidor de Oracle, sin SSH (20 dic 2026)

**Origen:** Johan pidió "sube todo lo de Jarvis" a Oracle, para que le conteste con el PC apagado y le diga "¿cómo está
hoy Bri?" con un reporte validado. Hasta ese día Jarvis corría en el PC y entraba al servidor por SSH.

**Decisión:**
1. Mismo código en los dos lados. `HERMES_ORACLE_LOCAL=1` cambia solo el transporte: `bash lion-ctl.sh <orden>` en vez
   de `ssh ... lion-ctl.sh <orden>`. La lista blanca y la validación de caracteres no cambian.
2. Instalación como Leo: un `.bat` de doble clic en el PC que sube las llaves, prepara el servidor, apaga el del PC y
   prende el de Oracle, con vuelta atrás si falla. PM2 con el mismo `ecosystem.config.js` (intérprete del venv por
   `HERMES_PYTHON`).
3. Telegram no deja dos lectores con la misma llave: el instalador apaga el del PC antes de prender el de Oracle, y si
   aun así hay dos, Jarvis avisa (error `Conflict`) una vez por hora con cómo apagar el del PC.
4. La cola de desarrollo se queda en el PC (necesita los repos y el agente que programa).

**Pendiente:** la agenda del día de Bri (falta una orden en `lion-ctl.sh`), `gh` con sesión en el servidor para
`pedir_cambio`, y que `auto_actualizar.sh` también actualice a Jarvis.

## ADR-003: Jarvis anota cada pedido en la Oficina de agentes (21 dic 2026)

**Origen:** Johan dijo sí (21 dic 2026) a que Jarvis anote cada pedido, para ver en la Oficina de Lion Platform a
Jarviz llevándole el recado a Lion.

**Decisión:**
1. Misma puerta que Leo Financiero: `/api/v1/office-reports` con la llave `X-Lion-Office`, agente `jarviz`. Sin base de
   datos ni dependencias nuevas (urllib).
2. Cada mensaje: "empecé" en paralelo mientras la IA piensa, y "listo"/"falló" después de responder. El ✅ a una
   propuesta se anota aparte.
3. La frase la arma Jarvis con plantillas por herramienta y valores de listas cerradas (bot, servicio, proyecto).
   Nunca copia el texto del pedido: puede traer datos personales y la oficina la ven más ojos.
4. Anotar nunca frena ni tumba la respuesta: sin llave no se anota; con Lion caído se sigue sin anotar.
5. En Oracle el instalador toma la llave de `~/lion-stack/.env` (la crea `instalar_stack.sh`) sin mostrarla.
