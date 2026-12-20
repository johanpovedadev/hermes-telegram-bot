// Hermes en PM2 (REGLAS_ECOSISTEMA regla 7: nada corre a mano en PM2).
// Arrancar desde esta carpeta:  pm2 start ecosystem.config.js && pm2 save
// Hermes no escucha en ningún puerto (usa polling de Telegram), así que no necesita registro en ports.json.
module.exports = {
  apps: [
    {
      name: 'hermes',
      script: 'bot.py',
      // En Oracle el instalador pone HERMES_PYTHON con el Python del entorno virtual (~/hermes-telegram-bot/.venv).
      interpreter: process.env.HERMES_PYTHON || (process.platform === 'win32' ? 'python' : 'python3'),
      cwd: __dirname,
      autorestart: true,
      min_uptime: '30s',
      max_restarts: 10,
      restart_delay: 5000,
      stop_exit_codes: [78], // falta configuración: no reiniciar en bucle
      max_memory_restart: '400M',
      time: true,
      // En Windows, PM2 le da a Python una consola cp1252: los emojis de print() lo tumbaban (23 oct 2026).
      env: { PYTHONUTF8: '1', PYTHONIOENCODING: 'utf-8', TZ: 'America/Bogota' },
    },
  ],
};
