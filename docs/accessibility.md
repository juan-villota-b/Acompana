# Accesibilidad: una consola de voz antes que una página

Acompaña está diseñada para una persona con baja visión o sin visión que usa el
producto de pie, con una mano y sin querer explorar menús. La interfaz visual es
necesaria para acompañantes, evaluación y recuperación, pero el camino principal
es **oir y hablar**.

## Regla de oro

> Si la persona no puede completar una tarea sin ver la pantalla, la tarea está
> mal diseñada.

Por eso cada estado importante tiene una salida de voz o una región viva, cada
acción destructiva pide confirmación, y cada vista se puede abrir por voz.

## Primera vez

Al abrir la página por primera vez aparece una guía de 6 pasos con un diálogo
modal accesible:

1. Bienvenida y promesa del producto.
2. Cómo funciona Manos libres.
3. Cómo se muestra un billete.
4. Órdenes que se pueden decir.
5. Prueba de micrófono, voz y cámara.
6. Cierre y invitación a empezar.

La guía se puede oír con **Escuchar**, repetir con **Anterior/Siguiente** y
omitir. Se guarda en `localStorage` (`acompania.onboarding.v1`) y se puede
reabrir desde **Guía rápida**, **Ajustes** o **Ayuda**.

La primera pantalla no depende de un tutorial visual: el botón grande dice
**Manos libres**, el estado del micrófono está en una región viva y la entrada de
texto tiene etiqueta. Si la persona usa lector de pantalla, el diálogo se anuncia
con su título y el foco queda en la guía.

## Manos libres

- El botón grande es el control principal. Tiene `aria-pressed`, etiqueta
  dinámica (“Manos libres” / “Escuchando”) y una descripción con instrucciones.
- Al activarlo se abre el micrófono y se anuncia: “Manos libres activo. Habla
  directamente o di Acompaña”.
- La palabra de activación es **Acompaña**; también se acepta **la compañía**
  cuando Vosk la confunde.
- Cada orden empieza con **“Acompaña”**. El micrófono queda siempre escuchando; al detectar silencio se procesa la orden, el asistente habla y queda a la espera de la próxima “Acompaña”. La cámara sigue en vivo mientras hablás, para que “¿qué billetes hay?” use un frame actual y no una imagen congelada.
- El cierre es por VAD: ~0,9 s de silencio, 6 s máximo de orden o el botón/`Espacio`. El VAD usa un percentil móvil de ruido y un filtro pasa-altos de 120 Hz para separar voz de ruido; la interfaz muestra “Voz”/“Ruido” y el nivel.
- Si no hay voz durante 7 s, se limpia el reconocedor para no seguir traduciendo ruido. Si decís “termina de escuchar”, se procesa la orden pendiente.
- Si se pulsa el botón para terminar, se procesa el último parcial; si se
  desactiva por visibilidad, se descarta.
- Los errores de micrófono se explican en voz y en pantalla: permiso bloqueado,
  contexto inseguro, micrófono ocupado, timeout, etc.

## Semántica y foco

- `header`, `nav`, `main`, `section`, `footer` y `role="tablist"` con cinco
  pestañas (`Ahora`, `Chats`, `Métricas`, `Ajustes`, `Ayuda`).
- Cada pestaña tiene `aria-selected`, `aria-controls` y `tabindex` roving; las
  flechas, `Home` y `End` cambian de vista.
- Al cambiar de vista se hace `scrollTo(0,0)` y se enfoca el `h1` de la vista,
  para que el lector de pantalla anuncie el contexto.
- El foco visible es un contorno cian de 3 px con offset, independiente del
  color del botón.
- Los diálogos usan `<dialog>` nativo, `showModal()`, `aria-labelledby` y
  `aria-describedby`; el foco vuelve a Manos libres o al título de la vista.
- Las regiones `aria-live` se usan con moderación:
  - `polite` para estado de cámara, micrófono, voz, modelos y resultados.
  - `assertive` para la guía, errores y confirmaciones importantes.
- El historial de la última llamada es `role="log"` con `aria-live="polite"`.
- Los iconos son `aria-hidden`; todos los botones tienen texto visible o
  `aria-label`.

## Teclado

| Tecla | Acción |
|---|---|
| `Espacio` | Hablar / terminar de hablar. |
| `H` | Activar o desactivar Manos libres. |
| `L` | Leer por voz la vista actual. |
| `R` | Repetir la última respuesta. |
| `S` | Detener el audio. |
| `C` | Encender o apagar la cámara. |
| `B` | Activar o terminar el modo contar billetes. |
| `Enter` | En modo contar, sumar el billete que está delante aunque sea del mismo valor. |
| `1`–`5` | Ir a Ahora, Chats, Métricas, Ajustes o Ayuda. |
| `?` | Abrir Ayuda. |
| `Tab` | Recorrer controles en orden lógico. |
| `Esc` | Cerrar el diálogo o volver del detalle de un chat. |

Los atajos no se activan mientras se escribe en un campo ni con un diálogo
abierto.

## Órdenes de voz para navegar y configurar

| Orden | Resultado |
|---|---|
| “Abre los chats” | Va a Chats. |
| “Abre las métricas” | Va a Métricas. |
| “Abre los ajustes” | Va a Ajustes. |
| “Abre la ayuda” | Va a Ayuda. |
| “Abre la guía” | Abre la guía hablada. |
| “Vuelve al inicio” | Va a Ahora. |
| “Lee la pantalla” | Resume la vista actual por voz. |
| “Estado del sistema” | Dice modelos, RAM, temperatura y disco. |
| “Autodiagnóstico” | Ejecuta la prueba cerrada y abre Métricas. |
| “Sube el umbral” / “Baja el umbral” | ±5 puntos. |
| “Pon el umbral en 95” | Ajusta el umbral. |
| “Activa/desactiva los anuncios” | Controla el anuncio automático de billetes. |
| “Activa/desactiva la voz de la interfaz” | Controla los avisos hablados. |
| “Modo bajo consumo” | Baja la cámara a 2 fps. |
| “Recuerda el contexto” / “Olvida el contexto” | Controla el contexto entre llamadas. |
| “Aumenta el texto” / “Texto normal” | Escala el texto al 130 % o al 100 %. |
| “Tema claro” / “Modo oscuro” | Cambia el tema de la interfaz. |

## Contraste, tamaño y movimiento

- Tema oscuro por defecto (fondo `#0b0e11`, texto `#f7f1e4`, acento ámbar
  `#ffb000`) y tema claro alternativo.
- Texto base de 17 px, escalable a 118 % y 132 % desde Ajustes.
- Botones de al menos 48 px de alto; el botón principal es de 210–250 px.
- No se usa color como única señal: los estados tienen texto (“Listo”,
  “No disponible”, “Correcto”, “Error”).
- `prefers-reduced-motion` desactiva animaciones; `prefers-contrast: more`
  refuerza bordes y textos.
- Diseño responsive: rail lateral en escritorio, barra inferior en móvil/tableta.
- El escenario de cámara no es imprescindible para usar la app; todo se puede
  hacer por voz y por texto.

## Manejo de errores

- Cámara: permisos, contexto inseguro, cámara ocupada, timeout y error de
  reproducción se explican con una acción concreta.
- Micrófono: permisos, contexto inseguro, micrófono ocupado, timeout, WebSocket
  caído y worklet no disponible.
- Asistente: timeout, HTTP, respuesta ilegible y fallback del asistente. El error se
  guarda como chat con estado `error`, se anuncia y no se inventa una respuesta.
- Visión: si no hay confianza, se pide acercar o mejorar la luz; no se adivina.
- Datos: exportar, reiniciar y borrar siempre piden confirmación.

## Cómo verificar

1. **Brave con permisos**: abrir `http://127.0.0.1:8010`, candado → permitir
   cámara y micrófono. El micrófono solo funciona en `localhost` o HTTPS.
2. **Guía**: borrar `localStorage` o pulsar “Repetir guía”; recorrer los 6 pasos
   con `Tab`, `Enter`, `Esc` y “Escuchar”.
3. **Teclado**: probar `H`, `L`, `R`, `S`, `C`, `B`, `Enter`, `1`–`5`, `?`, `Espacio`.
4. **Lector de pantalla**: con Orca (Linux) o VoiceOver, comprobar que el título
   de la vista se anuncia al cambiar de pestaña y que la última respuesta se
   lee en la región `role="log"`.
5. **Manos libres real**: decir “Acompaña, ¿qué hora es?” y verificar que se crea
   un chat con fuente `Manos libres`, acción `Hora` y estado OK.
6. **Lighthouse**: ejecutar la auditoría de accesibilidad; no debe haber
   violaciones críticas.
7. **Autodiagnóstico**: en Métricas, comprobar visión 20.000/10.000/dos
   billetes, TTS, Vosk, asistente, chats, métricas, ajustes y recursos.

## Límites conocidos

- El micrófono exige `localhost`, `127.0.0.1` o HTTPS. Abrir `http://IP-LAN:8010`
  bloquea `getUserMedia`.
- Vosk puede confundir la palabra de activación en ambientes ruidosos; por eso
  existe una ventana corta de 8 s después de decir “Acompaña” a secas.
- El modelo de visión no verifica autenticidad ni cuenta pilas; cuenta un
  billete por presentación.
- La interfaz está en español colombiano y el TTS es `es_MX`; no se ha evaluado
  con otras variedades.
