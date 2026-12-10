# Despliegue en quiosco

Estos archivos son una plantilla para una Orange Pi 5 / Raspberry Pi 5 con
Ubuntu 24.04 ARM64. Ajustar usuario, rutas, hilos y dispositivo de audio antes
de copiarlos.

```bash
sudo cp deploy/*.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now acompania.service
# Ollama se instala y se habilita aparte:
# sudo systemctl enable --now ollama
sudo systemctl enable --now acompania-kiosk.service
```

Comprobaciones:

```bash
curl -s http://127.0.0.1:8010/api/health | python3 -m json.tool
curl -s http://127.0.0.1:8010/api/self-test | python3 -m json.tool
journalctl -u acompania -f
systemctl status acompania-kiosk
```

Reglas:

- Abrir siempre `http://127.0.0.1:8010` en el quiosco. La IP LAN no es un
  contexto seguro y el navegador bloqueará cámara y micrófono.
- El usuario `acompania` necesita acceso a cámara (`video`), audio (`audio`) y
  al directorio `data/`.
- El micrófono y el altavoz deben ser el dispositivo por defecto del sistema.
- Ollama se reinicia solo si el puerto 11434 deja de responder; el
  servicio de systemd es la segunda red de seguridad.
- Para una caja de 4 GB, usar Vosk small y el modelo de Ollama; para 8 GB, el
  large y LFM 1.2B.

La guía completa, con medidas, HTTPS y lista de aceptación, está en
`docs/embedded.md`.
