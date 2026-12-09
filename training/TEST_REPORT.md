# Pruebas de integración — detector + clasificador

Fecha: 2026-12-08. Todo ejecutado en este PC, CPU, sin nube en inferencia.

## 1. Contratos ONNX

| Artefacto | Entrada | Salida | Verificación |
|---|---|---|---|
| `models/vision/billetes_detector.onnx` | `[1,3,640,640]` | `[1,300,6]` | `onnx.checker` OK; `names={0:'billete'}` |
| `models/vision/billetes_classifier.onnx` | `[1,3,224,224]` | `[1,7]` softmax | `onnx.checker` OK; orden 100k,5k,50k,10k,2k,20k,1k |

Preprocesado del clasificador: cuadrado 256 con relleno 114, resize bilineal
224, RGB/255, **sin media/desviación ImageNet**. La media ImageNet de la primera
verificación era incorrecta y se corrigió.

## 2. Comandos

| Comando | Resultado |
|---|---|
| `make test` | **87 passed**, 1 warning |
| `VOSK_MODEL=… make smoke` | **87 passed**; Piper→Vosk conserva “billete de veinte mil pesos” |
| `PYTHONPATH=. .venv/bin/python training/classifier/verify_onnx.py` | exit 0; 20.000 real/90/270 |
| `PYTHONPATH=. .venv/bin/python training/verify_two_stage.py` | 20.000 y 5.000/100.000 correctos |
| `curl /api/health` | `5 de 5` modelos listos; `YOLO26n 1 clase + clasificador` |
| `curl /api/vision` 20.000 | 1 caja, 20.000, confianza 0,9846 |
| `curl /api/vision` dos billetes | 5.000 (0,9105) y 100.000 (0,9029), estado `multiple` |
| Latencia `/api/vision` | 79–88 ms por frame |

## 3. End-to-end sobre 500 imágenes de test

Emparejamiento IoU 0,5; detector a 0,25; clasificador con 4 rotaciones;
confianza final `P(caja) × P(clase)`.

| Pipeline | Cajas localizadas | Exactitud de clase | ≥0,90 | Precisión ≥0,90 |
|---|---:|---:|---:|---:|
| Detector 7 clases | 507/508 | 1,000 | 457 | 1,000 |
| Detector 1 clase + clasificador | 507/508 | 1,000 | **486** | 1,000 |

Vertical: 228/228 correctas. La ventaja del pipeline nuevo está en que más
cajas superan el umbral de 0,90; la exactitud de clase ya era alta en este test.

## 4. Estrés por distancia (100 imágenes)

Se reduce el frame completo a una región central y se rellena al tamaño
original.

| Escala | Recall de caja | Exactitud de clase | ≥0,90 | Precisión ≥0,90 |
|---:|---:|---:|---:|---:|
| 1,00 | 1,000 | 1,000 | 100/104 | 1,000 |
| 0,50 | 1,000 | 1,000 | 100/104 | 1,000 |
| 0,35 | 0,981 | 1,000 | 86/104 | 1,000 |
| 0,25 | 0,875 | 1,000 | 62/104 | 1,000 |

A 0,25× el sistema no adivina: o pide acercarse o anuncia una caja con
confianza ≥0,90, y en esta muestra todas las anunciadas fueron correctas.

## 5. Manos libres

- WebSocket continuo: el backend emite un `final` tras ~1 s de texto parcial
  estable, sin depender del endpoint de Vosk.
- Prueba con voz sintética: “Acompaña, ¿qué hora es?” → final y respuesta.
- Si se pulsa el botón para terminar, procesa el último parcial en vez de
  descartarlo.
- El agente local tiene un vigilante que lo reinicia si el puerto 8080 deja de
  responder; se comprobó matando el proceso y viendo la recuperación.

## 6. Limitaciones registradas

- El test estándar de v2 **no reproduce** la confusión 5.000↔20.000 observada
  en cámara: solo 3 casos 5.000→20.000 de 2.423. El estrés por distancia sí
  muestra el problema y el clasificador lo resuelve en las cajas localizadas.
- A 0,25× se pierde localización (recall 0,875); el sistema lo trata como
  “acércate”, no como una denominación inventada.
- La prueba de manos libres con micrófono real depende del permiso del
  navegador; el canal y el cierre se validaron con audio sintético.

## 7. Umbral 0,85 (histórico)

En la prueba histórica, la app usó **0,85** (`VISION_CONFIDENCE=0.85`); ahora volvió a 0,90 (sección 10).
Repetición de las mismas pruebas:

| Prueba | ≥0,85 | Precisión ≥0,85 |
|---|---:|---:|
| 500 imágenes de test | 500/507 cajas | 1,000 |
| Distancia 0,25× (100 imágenes) | 71/104 cajas | 1,000 |
| Distancia 0,35× | 88/104 cajas | 1,000 |
| Vertical (500 imágenes) | 228/228 correctas | — |

El umbral más bajo aumenta la cobertura sin introducir denominaciones erróneas
en estas muestras; las cajas que quedan por debajo siguen produciendo el aviso
de “acércate”, no una denominación.

## 8. Guardia para 5.000/10.000/20.000 a distancia

Se añadieron dos guardias en `app/two_stage.py`:

- Si la caja mide menos de **120 px** en el frame, no se anuncia la
  denominación; pasa a candidato y la app pide acercarse.
- Si el clasificador predice **5.000** y la segunda opción es 10.000 o 20.000
  con margen menor que 0,60, tampoco se anuncia.

Prueba con un recorte real de 20.000 reducido y pegado en un frame 640×640:

| Tamaño del billete | Resultado |
|---:|---|
| 72 px | candidato `small`; no dice 5.000 |
| 96 px | candidato `small`; pide acercarse |
| 128 px | 20.000, confianza 0,926 |
| 160 px | 20.000, confianza 0,960 |

Así se evita el falso “cinco mil” cuando el billete está demasiado lejos; a
partir de ~128 px la denominación se anuncia correctamente en esta muestra.

## 9. Captura real de 10.000 que salía como 5.000

La captura mostraba `5.000 COP · 86 %` sobre un billete que es de **10.000**.
Al recortar el billete de la propia captura y clasificarlo con el modelo actual:

- Recorte real: **10.000**, probabilidad **0,992**.
- Recorte con 10 % de margen: 5.000 (0,904), lo que explica el fallo: el
  contexto de la cara/fondo empujaba la predicción.
- Frame reconstruido con el recorte y el pipeline actual: **10.000**, confianza
  final **0,914**.

Se cambió el recorte del pipeline: cajas grandes (≥160 px) se clasifican sin
margen; cajas pequeñas usan 5 %. No hizo falta reentrenar para este caso.

## 10. Umbral actual 0,90

La app volvió a exigir **0,90** de confianza combinada. Con ese umbral:

| Prueba | ≥0,90 | Precisión |
|---|---:|---:|
| 500 imágenes de test | 486/507 cajas | 1,000 |
| Distancia 0,25× (100 imágenes) | 62/104 cajas | 1,000 |
| 20.000 close-up | 0,985 | — |
| 10.000 de la captura real | 0,914 | — |

Las cajas que no llegan a 0,90 se muestran como “acércate”, no como una
denominación.
