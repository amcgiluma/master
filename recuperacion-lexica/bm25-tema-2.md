# Referencia BM25 para recuperación semántica

Se indexaron 16 120 pasajes de Corpus-IR, con el título y el cuerpo de cada pasaje. BM25Okapi de `rank-bm25` 0.2.2 usa `k1 = 1,5`, `b = 0,75` y `epsilon = 0,25`. La tokenización pasa a minúsculas, conserva las tildes y toma secuencias de dos o más caracteres de palabra. Cada búsqueda devuelve los 100 primeros pasajes por puntuación descendente, con desempate por identificador ascendente.

| Métrica de desarrollo | Valor |
| --- | ---: |
| nDCG@10 | 0,6249 |
| MRR@10 | 0,5895 |
| Recall@50 | 0,7980 |

Cada una de las 500 consultas tiene un pasaje juzgado relevante. BM25 lo sitúa primero en 253 consultas y entre los 50 primeros en 399. Si un reranker trabaja solo con los 50 primeros candidatos de BM25, el pasaje relevante queda fuera de su alcance en 101 consultas.
