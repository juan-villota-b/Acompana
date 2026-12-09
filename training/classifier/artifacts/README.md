# billetes_det_v2

Fusión de `billetes_det_v1` (6 clases, 14.261 imágenes) con el dataset
Roboflow `billetes-y5vbu` v8 (7 clases, 936 imágenes de alta resolución).

- Clases: 0=100000, 1=5000, 2=50000, 3=10000, 4=2000, 5=20000, 6=1000
- Se convirtieron polígonos a cajas YOLO.
- Se excluyó el cuartil más blanco del dataset nuevo (234 imágenes;
  score de borde >= 0.423). El original queda intacto.
- Splits de v1 conservados; las imágenes nuevas se asignaron por grupo de
  captura (minuto) con hash determinista 70/15/15.
- Total: 14963 imágenes,
  15452 instancias.
- El test de v2 incluye imágenes nuevas; no es comparable 1:1 con el test de v1.
- Ver `stats.json`, `manifest_v2.csv`, `excluded_white.csv`.

Generado por `scripts/merge_dataset_v2.py`.
