# Archivo histórico

Aquí se guarda la documentación de las etapas de investigación que ya
terminaron. **No es documentación vigente del producto.** Sirve para entender
por qué se tomaron ciertas decisiones y para reproducir mediciones antiguas.

| Documento | Qué contiene |
|---|---|
| [`orange-pi-4a-hardware.md`](orange-pi-4a-hardware.md) | Inventario observado de la Orange Pi 4A. |
| [`orange-pi-4a-runbook.md`](orange-pi-4a-runbook.md) | Acceso SSH, servicios y estado de esa placa. |
| [`llm-candidates.md`](llm-candidates.md) | Comparativa de modelos candidatos para 4 GB de RAM. |
| [`legacy-yolo26n-v2.md`](legacy-yolo26n-v2.md) | Ficha del detector de siete clases retirado de la app. |
| [`optimization/README.md`](optimization/README.md) | Índice de la optimización de llama.cpp en la Orange Pi 4A. |

## Por qué está separado

- La app actual corre en un PC x86_64. Las mediciones de la placa no son
  benchmarks del PC ni del hardware final.
- El hardware objetivo de `docs/embedded.md` es una Orange Pi 5 / Raspberry Pi
  5 de 8 GB, no la Orange Pi 4A de 4 GB que se usó en la optimización.
- Los scripts de `scripts/optimization/` se conservan como referencia, pero no
  forman parte del arranque normal (`make run`).

Si necesitás una medición nueva, hacela en el equipo final y registrala en
`docs/qa-results/`, no en este archivo.
