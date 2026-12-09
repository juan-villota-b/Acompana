# Recall por subconjunto del detector (ONNX, CPU)

Recall a nivel de instancia con emparejamiento greedy IoU 0,5. `n_gt` cuenta
las instancias de verdad de terreno del subconjunto; `R@0.25` es el punto de
operación estándar.

| Conjunto | Subconjunto | n GT | R@0.25 | R@0.50 | R@0.90 | IC 95 % (R@0.25) |
|---|---|---:|---:|---:|---:|---|
| val | all | 2316 | 0.9741 | 0.9724 | 0.9123 | [0.9668, 0.9798] |
| val | vertical | 993 | 0.9728 | 0.9698 | 0.8973 | [0.9607, 0.9812] |
| val | horizontal | 1323 | 0.9751 | 0.9743 | 0.9237 | [0.9652, 0.9822] |
| val | small | 82 | 0.8415 | 0.8415 | 0.5976 | [0.7474, 0.9049] |
| val | medium | 370 | 0.9703 | 0.9676 | 0.7973 | [0.9476, 0.9833] |
| val | large | 1864 | 0.9807 | 0.9791 | 0.9490 | [0.9734, 0.9860] |
| val | vertical_small | 31 | 0.8387 | 0.8387 | 0.5484 | [0.6737, 0.9291] |
| val | horizontal_small | 51 | 0.8431 | 0.8431 | 0.6275 | [0.7199, 0.9183] |
| test | all | 2423 | 0.9831 | 0.9806 | 0.9373 | [0.9771, 0.9875] |
| test | vertical | 1112 | 0.9829 | 0.9820 | 0.9272 | [0.9735, 0.9890] |
| test | horizontal | 1311 | 0.9832 | 0.9794 | 0.9458 | [0.9747, 0.9889] |
| test | small | 90 | 0.8556 | 0.8556 | 0.6556 | [0.7684, 0.9136] |
| test | medium | 346 | 0.9855 | 0.9827 | 0.8642 | [0.9666, 0.9938] |
| test | large | 1987 | 0.9884 | 0.9859 | 0.9628 | [0.9827, 0.9923] |
| test | vertical_small | 64 | 0.8594 | 0.8594 | 0.6250 | [0.7538, 0.9242] |
| test | horizontal_small | 26 | 0.8462 | 0.8462 | 0.7308 | [0.6647, 0.9385] |
| test_rot090 | all | 2423 | 0.9773 | 0.9728 | 0.9315 | [0.9706, 0.9825] |
| test_rot090 | vertical | 1297 | 0.9854 | 0.9807 | 0.9460 | [0.9772, 0.9906] |
| test_rot090 | horizontal | 1126 | 0.9680 | 0.9636 | 0.9147 | [0.9561, 0.9768] |
| test_rot090 | small | 90 | 0.8333 | 0.7889 | 0.6111 | [0.7431, 0.8963] |
| test_rot090 | medium | 346 | 0.9827 | 0.9827 | 0.8728 | [0.9627, 0.9920] |
| test_rot090 | large | 1987 | 0.9829 | 0.9794 | 0.9562 | [0.9762, 0.9877] |
| test_rot090 | vertical_small | 26 | 0.8846 | 0.8077 | 0.6923 | [0.7102, 0.9600] |
| test_rot090 | horizontal_small | 64 | 0.8125 | 0.7812 | 0.5781 | [0.7003, 0.8894] |
| test_rot270 | all | 2423 | 0.9839 | 0.9765 | 0.9327 | [0.9781, 0.9882] |
| test_rot270 | vertical | 1297 | 0.9877 | 0.9807 | 0.9468 | [0.9801, 0.9924] |
| test_rot270 | horizontal | 1126 | 0.9796 | 0.9716 | 0.9165 | [0.9695, 0.9864] |
| test_rot270 | small | 90 | 0.8889 | 0.8444 | 0.6222 | [0.8074, 0.9385] |
| test_rot270 | medium | 346 | 0.9740 | 0.9624 | 0.8555 | [0.9513, 0.9863] |
| test_rot270 | large | 1987 | 0.9899 | 0.9849 | 0.9602 | [0.9845, 0.9935] |
| test_rot270 | vertical_small | 26 | 0.9231 | 0.8462 | 0.7308 | [0.7586, 0.9786] |
| test_rot270 | horizontal_small | 64 | 0.8750 | 0.8438 | 0.5781 | [0.7723, 0.9353] |

| Conjunto | conf | TP | FP | FN | Precisión | Recall |
|---|---:|---:|---:|---:|---:|---:|
| val | 0.25 | 2256 | 85 | 60 | 0.9637 | 0.9741 |
| val | 0.50 | 2252 | 67 | 64 | 0.9711 | 0.9724 |
| val | 0.90 | 2113 | 35 | 203 | 0.9837 | 0.9123 |
| test | 0.25 | 2382 | 65 | 41 | 0.9734 | 0.9831 |
| test | 0.50 | 2376 | 42 | 47 | 0.9826 | 0.9806 |
| test | 0.90 | 2271 | 10 | 152 | 0.9956 | 0.9373 |
| test_rot090 | 0.25 | 2368 | 83 | 55 | 0.9661 | 0.9773 |
| test_rot090 | 0.50 | 2357 | 64 | 66 | 0.9736 | 0.9728 |
| test_rot090 | 0.90 | 2257 | 27 | 166 | 0.9882 | 0.9315 |
| test_rot270 | 0.25 | 2384 | 77 | 39 | 0.9687 | 0.9839 |
| test_rot270 | 0.50 | 2366 | 54 | 57 | 0.9777 | 0.9765 |
| test_rot270 | 0.90 | 2260 | 20 | 163 | 0.9912 | 0.9327 |

| Conjunto | Subconjunto | imágenes con GT | imágenes con todo el GT detectado @0.25 |
|---|---|---:|---:|
| val | all | 2265 | 2210 |
| val | vertical | 987 | 960 |
| val | horizontal | 1287 | 1258 |
| val | small | 57 | 49 |
| val | medium | 349 | 338 |
| val | large | 1863 | 1827 |
| val | vertical_small | 31 | 26 |
| val | horizontal_small | 27 | 23 |
| test | all | 2376 | 2340 |
| test | vertical | 1075 | 1060 |
| test | horizontal | 1303 | 1282 |
| test | small | 74 | 64 |
| test | medium | 330 | 325 |
| test | large | 1980 | 1957 |
| test | vertical_small | 51 | 44 |
| test | horizontal_small | 23 | 20 |
| test_rot090 | all | 2376 | 2328 |
| test_rot090 | vertical | 1289 | 1271 |
| test_rot090 | horizontal | 1089 | 1059 |
| test_rot090 | small | 74 | 63 |
| test_rot090 | medium | 330 | 326 |
| test_rot090 | large | 1980 | 1946 |
| test_rot090 | vertical_small | 23 | 21 |
| test_rot090 | horizontal_small | 51 | 42 |
| test_rot270 | all | 2376 | 2342 |
| test_rot270 | vertical | 1289 | 1273 |
| test_rot270 | horizontal | 1089 | 1071 |
| test_rot270 | small | 74 | 64 |
| test_rot270 | medium | 330 | 324 |
| test_rot270 | large | 1980 | 1960 |
| test_rot270 | vertical_small | 23 | 21 |
| test_rot270 | horizontal_small | 51 | 43 |
