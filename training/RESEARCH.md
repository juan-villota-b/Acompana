# Investigación: detección y clasificación de billetes COP

## Referencia principal: CopReader (Universidad del Valle)

C. Bolaños-Fernández y E. B. Bacca-Cortes, “Mobile Application for Recognizing
Colombian Currency with Audio Feedback for Visually Impaired People”,
*Ingeniería*, vol. 29, no. 2, e21408, 2024.
https://www.redalyc.org/journal/4988/498880092006/html

Aportes relevantes para Acompaña:

- Dataset propio de 8.640 imágenes, 720 por clase, 11 clases (monedas de 50 a
  1.000 y billetes de 2.000 a 100.000), **ambas caras**, con billetes arrugados,
  sucios, escritos, mezclados, incompletos y ocluidos; además una clase “sin
  moneda” para imágenes borrosas o fuera de foco.
- Aumentación: brillo ±10 %, oscurecimiento ±10 %, **rotación de 90°**,
  desenfoque de hasta 2 px y espejo horizontal.
- Compararon YOLOv5 nano (detección) y MobileNetV2 (clasificación). YOLOv5
  obtuvo mAP@0.95 de 0,89 sin aumentación y 0,85 con aumentación; la matriz de
  confusión mostró falsos negativos en el billete de 100.000 y falsos positivos
  de fondo. MobileNetV2 obtuvo ~0,99 de exactitud y se eligió para el teléfono
  por su tamaño (3,4 MB).
- En la prueba con 20 usuarios (10 con discapacidad visual) la versión de foto
  obtuvo precisión 0,92 y recall 0,90; la versión de video, 0,96 y 0,97. Los
  usuarios pidieron **video en vez de foto** y menos gestos.
- Limitación declarada: solo información visual; no detecta falsificaciones.
- Nota metodológica: Roboflow no rotaba las cajas al rotar la imagen, lo que
  explica parte de la caída de mAP. Nosotros rotamos imagen y cajas juntas.

## Decisión de arquitectura: dos etapas

La propuesta del usuario separa responsabilidades:

1. **Detector de una sola clase** (“billete”): solo localiza cajas. No aprende
   denominación, así que no puede confundir 5.000 con 20.000 por sesgo de
   clase; su trabajo es recall y cajas ajustadas, incluidos billetes verticales
   y pequeños.
2. **Clasificador de recortes**: recibe la caja, la normaliza y decide entre
   siete denominaciones. Al ver solo el billete (sin fondo, mano o mesa), la
   textura, el color y los motivos pesan más que la escala o la distancia.

Ventajas frente a un detector de siete clases:

- El detector no compite entre denominaciones parecidas; la confusión se
  traslada a un clasificador entrenado con recortes y aumentación específica.
- El clasificador puede usar las cuatro orientaciones (0°, 90°, 180°, 270°) y
  promediar o elegir la de mayor probabilidad; los billetes verticales dejan de
  ser una clase rara.
- La confianza final se puede calibrar como `P(detección) × P(clase | recorte)`
  y exigir 0,90, que es más conservador que la confianza aislada del detector.
- El recorte permite entrenar con más aumento (rotación, espejo, recorte,
  brillo) sin inventar cajas.

Riesgos y mitigaciones:

- **Doble conteo / cajas duplicadas**: el detector de una clase puede producir
  varias cajas del mismo billete. Se aplica NMS por IoU y se conserva la caja
  de mayor confianza.
- **Caja mal recortada**: padding del 12–18 % alrededor de la caja y validación
  del clasificador con recortes desplazados.
- **Billete vertical**: el detector se entrena con rotaciones exactas de 90° y
  270° con remapeo de cajas; el clasificador recibe las cuatro rotaciones y
  elige la de mayor probabilidad.
- **Billetes pequeños / lejanos**: incluir en validación el subconjunto con área
  < 10 % del frame y reportar recall aparte; no mezclarlo con el promedio.
- **Desbalance**: 1.000 tiene 159 instancias frente a 3.070 de 50.000. Usar
  aumentación específica, muestreo balanceado o pesos de clase, y reportar
  recall por clase, no solo exactitud global.

## Estado de la línea base (detector actual de 7 clases)

Reevaluado sobre el split test (2.376 imágenes, 2.423 instancias):

- mAP50-95 0,9290 · mAP50 0,9948 · precision 0,9811 · recall 0,9803.
- Recall por instancia con IoU 0,5 y confianza 0,25: global 0,7693;
  vertical 0,8067; horizontal 0,7376; pequeño (<10 % del área) 0,6889;
  vertical y pequeño 0,6719.
- Con confianza 0,90 (el umbral de la app): global 0,7156; vertical 0,7527;
  pequeño 0,4778; vertical y pequeño 0,4375.
- Denominación entre cajas localizadas a conf ≥ 0,25: 1.859/1.864 (0,9973).
  La confusión 5.000↔20.000 que se observa en cámara **no se reprodujo** en
  este split: 3 casos 5.000→20.000 y 0 casos 20.000→5.000 de 2.423 instancias.

Consecuencia: el split de test no contiene suficientes casos de distancia,
desenfoque o billetes pequeños para validar la falla reportada. Además de las
métricas estándar, hace falta un **test de estrés** que reduzca la imagen
(downscale/upscale + JPEG) para simular lejanía, y evaluar ahí el detector de
cajas y el clasificador. No se debe declarar una mejora en 5.000/20.000 si el
conjunto de evaluación no reproduce esa condición.

### Test de estrés por distancia (200 imágenes, semilla 0)

Se redujo el frame completo a una región central (0,5×, 0,35×, 0,25×) y se
volvió a rellenar al tamaño original, simulando lejanía. Detector actual de 7
clases, umbral 0,25, IoU 0,5:

| Escala | GT | Recall | Precision | Exactitud de clase | Confusiones |
|---:|---:|---:|---:|---:|---|
| 1,00 | 203 | 0,9901 | 0,9901 | 0,9950 | 1× 5.000→20.000 |
| 0,50 | 203 | 0,9901 | 0,9757 | 0,9950 | 1× 5.000→20.000 |
| 0,35 | 203 | 0,9606 | 0,9653 | 0,9795 | 20.000→100.000, 5.000→1.000, 5.000→20.000 |
| 0,25 | 203 | 0,8177 | 0,9022 | 0,9458 | 3× 20.000→10.000, 5.000→20.000, 5.000→2.000 |

A 0,25× aparece la confusión 20.000→10.000 y 5.000→20.000, además de una caída
de recall. La app exige 0,90 de confianza, así que estos casos lejanos se
descartan; de ahí la necesidad de un aviso de “acércalo” y de un test de estrés
en la comparación de modelos.

## Clasificador integrado (etapa 2)

El clasificador `billetes_classifier.onnx` (224×224, 7 clases, cuatro
rotaciones) quedó activo en `models/vision/`. En test real obtuvo exactitud
0,99587 (2.423 recortes) y en vertical 0,99752 (4.846); 20.000→5.000: 0/374.
La app combina `P(caja) × P(clase)` y solo anuncia si supera 0,90.

En el test de estrés por distancia, usando las cajas del detector actual, la
clase fue correcta en **123/123** cajas localizadas a 0,25× (frente a 117/123
del detector de 7 clases); el límite a esa escala es la localización (recall
0,794), no la denominación.

### Prueba end-to-end del pipeline integrado (500 imágenes de test)

| Etapa | Cajas localizadas | Exactitud de clase | Confianza ≥0,90 | Precisión ≥0,90 |
|---|---:|---:|---:|---:|
| Detector 7 clases | 507/508 | 1,000 | 457 | 1,000 |
| Detector 1 clase + clasificador | 507/508 | 1,000 | **486** | 1,000 |

Subconjunto vertical: 228/228 correctas con el clasificador. El detector nuevo
no falló ninguna caja en esta muestra; la diferencia está en que más cajas
superan el umbral de 0,90.

### Distancia (100 imágenes, detector 1 clase + clasificador)

| Escala | Recall de caja | Exactitud de clase | ≥0,90 | Precisión ≥0,90 |
|---:|---:|---:|---:|---:|
| 1,00 | 1,000 | 1,000 | 100/104 | 1,000 |
| 0,50 | 1,000 | 1,000 | 100/104 | 1,000 |
| 0,35 | 0,981 | 1,000 | 86/104 | 1,000 |
| 0,25 | 0,875 | 1,000 | 62/104 | 1,000 |

A 0,25× el sistema prefiere callar o pedir acercarse antes que anunciar una
denominación; las cajas que sí superan 0,90 son correctas. El detector antiguo,
en la misma prueba, localizaba 79,4 % y acertaba 95,1 % de la clase.

## Detector de una clase integrado

`billetes_detector.onnx` (640×640, salida `[1,300,6]`) quedó activo. En test:
mAP50-95 0,9552, mAP50 0,9900, precision 0,9992, recall 0,9932; recall@0,90
0,9373 global, 0,9272 vertical y 0,6556 en cajas pequeñas. Frente al detector de
7 clases (recall@0,90 0,7156 global), la mejora de localización es clara. Se
añade un borde del 3 % antes de la inferencia para los primeros planos que
llenan el cuadro: sin borde el ONNX bajaba a 0,5377 en `20000.jpg`; con borde
sube a 0,9846.

## Protocolo de evaluación

- Detector: mAP50, mAP50-95, precision, recall; recall en cajas verticales y
  pequeñas; latencia ONNX en CPU.
- Clasificador: exactitud global y balanceada, recall por clase, matriz de
  confusión; filas explícitas 5.000↔20.000; exactitud en recortes rotados
  90°/270°.
- Extremo a extremo: precisión/recall por denominación sobre las muestras y
  videos; porcentaje de frames con confianza combinada ≥ 0,90; tiempo hasta el
  anuncio.
- Comparación obligatoria contra el detector actual de 7 clases, en el mismo
  conjunto de test, para no sustituir un modelo por una impresión.

## Plan de entrenamiento en Kaggle

- Dataset base: `juandavid03/billetes-det-v2-payload` (14.963 imágenes,
  15.452 instancias, splits train/val/test).
- Detector: etiquetas colapsadas a clase 0; rotaciones 90/180/270 offline con
  remapeo de cajas; YOLO26n (o YOLO11n si la versión instalada no lo soporta);
  export ONNX `[1,3,640,640]`.
- Clasificador: recortes con padding desde las etiquetas; cuatro rotaciones en
  train; validación en orientación real y rotada; export ONNX `[1,3,N,N]`.
- La integración en `app/vision.py` solo se hace cuando ambos ONNX existan y
  pasen la verificación local; hasta entonces se conserva el detector actual.

## Fuentes consultadas

- CopReader, Universidad del Valle (Redalyc, 2024): artículo citado arriba.
- Vosk models: https://alphacephei.com/vosk/models (modelo grande español
  0.42, 1,4 GB, WER ~7,5 % frente a ~16 % del pequeño).
- Documentación de Ultralytics para detección/clasificación y exportación ONNX.

Con el umbral de anuncio actual **0,90**, las mismas pruebas dan 486/507 cajas
anunciadas en el test de 500 imágenes y 62/104 a 0,25×, con precisión 1,000 en
ambos casos.
