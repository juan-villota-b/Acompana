# Servicios de usuario (PC de desarrollo)

Estas unidades mantienen Acompaña y `llama-server` vivos aunque se cierre la
terminal. Están pensadas para `systemctl --user`, no para el sistema completo.

```bash
mkdir -p ~/.config/systemd/user
cp deploy/systemd-user/*.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now acompania-llama.service
systemctl --user enable --now acompania-app.service
```

Comprobar:

```bash
systemctl --user status acompania-app acompania-llama
curl -s http://127.0.0.1:8010/api/health
curl -s http://127.0.0.1:8080/health
journalctl --user -u acompania-app -f
```

`Restart=on-failure` reinicia el servicio si se cae. Para que arranquen al
encender el equipo sin iniciar sesión gráfica, el usuario necesita
`loginctl enable-linger "$USER"`.

Si el proyecto está en otra ruta, editá `WorkingDirectory` y los `ExecStart`.
