# Hipótesis para comparar variantes de recuperación

Para los tres experimentos se usarán las mismas 500 consultas de desarrollo, el mismo corpus y los mismos qrels. Se medirán nDCG@10, MRR@10 y Recall@50 en las mismas consultas para ambas versiones. Las medidas de coste se tomarán en la misma CPU con dos hilos, separando la preparación y la carga inicial de la latencia de consulta. La referencia final es RRF con $k=60$, entradas top 100 y reranking del top 50 (0,8872 de nDCG@10, 0,8634 de MRR@10 y 0,9780 de Recall@50).

## Acentos en BM25

Aplicar un plegado de acentos vocálicos a consultas y pasajes de BM25 aumentará su nDCG@10 medio en consultas con coincidencias recuperables al quitar el acento.

**Metodología.** Comparar con el BM25 (nDCG@10 de 0,6249). Convertir únicamente `áéíóú` en `aeiou` al tokenizar en minúsculas, preservando `ñ` y el resto de parámetros de BM25. Definir el subconjunto antes de puntuar como las consultas con algún token que solo coincide con el pasaje marcado tras aplicar la conversión. Calcular el delta en ese subconjunto y en todo dev, y medir el efecto final con E5 y las etapas posteriores fijas. Registrar tiempo de construcción e indexación, latencia por consulta de BM25 y del sistema completo, y memoria del índice con la misma medición en ambas versiones. La predicción principal se cumple si el delta de nDCG@10 de BM25 en el subconjunto es positivo.

**Resultado.** En las 101 consultas que recuperan una coincidencia, el nDCG@10 de BM25 pasó de 0,4204 a 0,6375. En el conjunto completo, la mejora se mantuvo tras la fusión y desapareció al reordenar los 50 primeros candidatos. En el top 10 final, el pasaje marcado perdió posiciones en nueve consultas y en ninguna las ganó.

| 500 consultas | nDCG@10 | MRR@10 | Recall@50 |
|---|---:|---:|---:|
| BM25 original | 0,6249 | 0,5895 | 0,7980 |
| BM25 sin tildes vocálicas | 0,6598 | 0,6180 | 0,8420 |
| RRF original | 0,7639 | 0,7202 | 0,9780 |
| RRF con BM25 sin tildes vocálicas | 0,7850 | 0,7440 | 0,9780 |
| Sistema final original | 0,8872 | 0,8634 | 0,9780 |
| Sistema final con BM25 sin tildes vocálicas | 0,8844 | 0,8603 | 0,9780 |

El índice pasó de 72,62 a 69,96 MiB y su construcción de 0,877 a 1,098 s. BM25 tardó de media 25,77 y 24,43 ms por consulta, respectivamente. Para medir el sistema completo se tomó una de cada 25 consultas ordenadas por identificador, empezando por la primera. En esas 20 consultas, con los modelos cargados y alternando el orden de las variantes, las medianas fueron 5506,8 y 5505,0 ms. La mediana de las diferencias por consulta fue de +41 ms. La muestra no permite concluir que el cambio acelere el sistema.

[Comparación de calidad](experimento1.py) y [medición de latencia](medir_experimento1.py). Los scripts se ejecutan desde la carpeta de la práctica con el corpus, los índices, los rankings y los modelos locales. La medición también usa las funciones del cuaderno docente. Estos materiales quedan fuera del repositorio.

## Peso de E5 en RRF

Dar más peso a E5 elevará el nDCG@10 de RRF. Recall@50 medirá si la mejora de orden se consigue a costa de perder candidatos.

**Metodología.** Comparar con la fusión equiponderada (nDCG@10 de 0,7639 y Recall@50 de 0,9780). Duplicar solo el peso de E5 en la suma de recíprocos de puestos (BM25 = 1, E5 = 2). Mantener $k=60$, las dos entradas top 100 y la salida top 100. Comparar el delta de nDCG@10 de la fusión y medir el efecto final manteniendo el mismo reranker y su profundidad. Registrar tiempo de fusión por consulta y tiempo adicional de reranking. La predicción se cumple si el delta de nDCG@10 de RRF es positivo.

**Resultado.** En la fusión, duplicar el peso de E5 elevó nDCG@10 de 0,7639 a 0,8004 (+0,0365) y MRR@10 de 0,7202 a 0,7579 (+0,0376), pero redujo Recall@50 de 0,9780 a 0,9680 (-0,0100; salieron cinco pasajes relevantes del top 50 y no entró ninguno). Tras reordenar los 50 primeros candidatos con el mismo cross-encoder, el efecto se invirtió: nDCG@10 bajó de 0,8872 a 0,8748 (-0,0124) y MRR@10 de 0,8634 a 0,8522 (-0,0112), con 27 retrocesos frente a 5 mejoras en el top 10.

| 500 consultas | nDCG@10 | MRR@10 | Recall@50 |
|---|---:|---:|---:|
| BM25 original | 0,6249 | 0,5895 | 0,7980 |
| E5-base original | 0,8528 | 0,8242 | 0,9580 |
| RRF 1:1 (referencia) | 0,7639 | 0,7202 | 0,9780 |
| RRF 1:2 (BM25 = 1, E5 = 2) | 0,8004 | 0,7579 | 0,9680 |
| Sistema final 1:1 (referencia) | 0,8872 | 0,8634 | 0,9780 |
| Sistema final 1:2 | 0,8748 | 0,8522 | 0,9680 |

En diez rondas alternadas sobre las 500 consultas, la fusión tardó de media 0,094 ms por consulta en 1:1 y 0,091 ms en 1:2 (mediana de diferencia pareada -0,003 ms). En el reranking, 15.688 pares coincidieron con la referencia y los 9.312 nuevos tardaron 591,33 s en 50 bloques con dos hilos de CPU (tras 1,45 s de carga del modelo). En la medición directa y pareada sobre 20 consultas prefijadas (`0, 25, …, 475`), con el modelo cargado y sin caché, la reordenación de los 50 candidatos tuvo una mediana de 3,245 s en 1:1 (media 3,186 s; 6.300 tokens de media) y de 3,217 s en 1:2 (media 3,302 s; 6.351 tokens), con una diferencia pareada mediana de +0,066 s por consulta.

El análisis de ocho consultas explica este comportamiento: duplicar el peso de E5 mejora el orden en RRF cuando el pasaje relevante ya era primero en E5 (`0005` de 12 a 6; `0386` de 2 a 1 en RRF y de 4 a 3 en final) o elimina un competidor del top 50 (`0105` sube de 2 a 1 en final), pero expulsa del top 50 cinco pasajes relevantes que solo aportaba BM25 (`0226` cae de 7 a 64 y pierde el primer puesto final; `0341` pasa de 37 a fuera del top 100) e introduce competidores semánticos que desplazan al relevante en la reordenación (`0209` cae de 9 a 14 en final; `0208` pasa de 9 a 11; `0082` queda fuera en ambas variantes). Por mayor cobertura y mejor calidad final, se conserva RRF 1:1 como referencia para el experimento 3.

[Comparación de calidad y tiempos](experimento2.py) y [medición pareada de latencia](medir_experimento2.py). Los scripts se ejecutan desde la carpeta de la práctica con el corpus, los rankings de referencia y el modelo local, que quedan fuera del repositorio.

## Profundidad del reranking

Reordenar 25 candidatos reducirá el tiempo de reranking y perderá como máximo 0,01 de nDCG@10 medio respecto al top 50.

**Metodología.** Mantuvimos RRF 1:1, el mismo cross-encoder, el truncado a 512 tokens y el tamaño de lote de 32 pares. En la variante top 25 solo reordenamos los primeros 25 candidatos y conservamos el orden y las puntuaciones de RRF desde el puesto 26. Medimos el tiempo de tokenización y puntuación con dos hilos de CPU. También medimos las dos profundidades en 20 consultas prefijadas, alternando el orden, con el modelo ya cargado y sin reutilizar puntuaciones.

**Resultado.** El top 25 cumplió el umbral de 0,8772, calculado a partir del nDCG@10 de referencia sin redondear. El nDCG@10 subió 0,0011 y el MRR@10 subió 0,0018. Las tres variantes conservaron el mismo conjunto de candidatos del top 50 para cada consulta. De los 489 pasajes relevantes recuperados en ese conjunto, 484 ya estaban en el top 25 de RRF y los otros cinco conservaron su puesto entre el 26 y el 50.

| 500 consultas | nDCG@10 | MRR@10 | Recall@50 |
|---|---:|---:|---:|
| RRF 1:1 | 0,7639 | 0,7202 | 0,9780 |
| Final top 50 | 0,8872 | 0,8634 | 0,9780 |
| Final top 25 | 0,8883 | 0,8652 | 0,9780 |

El número de pares puntuados se redujo a la mitad, de 25.000 a 12.500. En ejecuciones separadas por bloques de diez consultas, el tiempo total pasó de 1.076,94 a 633,04 s. La muestra pareada cronometró consultas individuales alternando el orden de las variantes en la misma sesión. La mediana por variante pasó de 5,4139 a 2,4545 s. La mediana de la diferencia por consulta fue de −2,4739 s y la del ahorro porcentual fue del 48,88 %.

[Comparación de calidad y tiempos](experimento3.py) y [medición pareada de latencia](medir_experimento3.py). Los scripts usan el corpus, los rankings de referencia y el modelo local.

En las 500 consultas, el top 25 deja 403 relevantes en el primer puesto frente a 402 con top 50. En el top 10 entran tres y salen cuatro. Cinco pasajes relevantes conservan sus puestos entre el 26 y el 50 de RRF, aunque con top 50 subían a los primeros 25. Los casos del Beşiktaş y del árabe marroquí ilustran los dos efectos de reducir la profundidad. Con la calidad media y la cobertura observadas, se adopta top 25 sobre RRF 1:1.
