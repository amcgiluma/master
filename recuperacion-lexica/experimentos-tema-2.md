# Hipótesis para comparar variantes de recuperación

Para los tres experimentos se usarán las mismas 500 consultas de desarrollo, el mismo corpus y los mismos qrels. Se medirán nDCG@10, MRR@10 y Recall@50 en las mismas consultas para ambas versiones. Las medidas de coste se tomarán en la misma CPU con dos hilos, separando la preparación y la carga inicial de la latencia de consulta. La referencia final es RRF con $k=60$, entradas top 100 y reranking del top 50 (0,8872 de nDCG@10, 0,8634 de MRR@10 y 0,9780 de Recall@50).

## Acentos en BM25

Aplicar un plegado de acentos vocálicos a consultas y pasajes de BM25 aumentará su nDCG@10 medio en consultas con coincidencias recuperables al quitar el acento.

**Metodología.** Comparar con el BM25 (nDCG@10 de 0,6249). Convertir únicamente `áéíóú` en `aeiou` al tokenizar en minúsculas, preservando `ñ` y el resto de parámetros de BM25. Definir el subconjunto antes de puntuar como las consultas con algún token que solo coincide con el pasaje marcado tras aplicar la conversión. Calcular el delta en ese subconjunto y en todo dev, y medir el efecto final con E5 y las etapas posteriores fijas. Registrar tiempo de construcción e indexación, latencia por consulta de BM25 y del sistema completo, y memoria del índice con la misma medición en ambas versiones. La predicción principal se cumple si el delta de nDCG@10 de BM25 en el subconjunto es positivo.

## Peso de E5 en RRF

Dar más peso a E5 elevará el nDCG@10 de RRF. Recall@50 medirá si la mejora de orden se consigue a costa de perder candidatos.

**Metodología.** Comparar con la fusión equiponderada (nDCG@10 de 0,7639 y Recall@50 de 0,9780). Duplicar solo el peso de E5 en la suma de recíprocos de puestos (BM25 = 1, E5 = 2). Mantener $k=60$, las dos entradas top 100 y la salida top 100. Comparar el delta de nDCG@10 de la fusión y medir el efecto final manteniendo el mismo reranker y su profundidad. Registrar tiempo de fusión por consulta y tiempo adicional de reranking. La predicción se cumple si el delta de nDCG@10 de RRF es positivo.

## Profundidad del reranking

Reordenar 25 candidatos reducirá el tiempo de reranking y perderá como máximo 0,01 de nDCG@10 medio respecto al top 50.

**Metodología.** Comparar con el reranking de referencia (top 50, 25.000 pares, 1076,94 s de reranking en esta ejecución). Fijar RRF, el cross-encoder, la longitud máxima y el tamaño de lote. Reordenar solo los primeros 25 y conservar el orden RRF a partir del 26.º. Medir los pares puntuados, el tiempo total de tokenización y puntuación y la latencia adicional por consulta tras cargar el modelo. Comprobar si baja el tiempo y si el nDCG@10 queda al menos en 0,8772 (calcular el umbral con la referencia sin redondear). Recall@50 debe conservarse porque las dos versiones mantienen el mismo conjunto de candidatos del top 50.
