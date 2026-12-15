# Métricas de los cuatro grafos

| Métrica | EuroSiSGenerale | RetGraph | LesMiserables | BoundaryCountries |
| --- | ---: | ---: | ---: | ---: |
| Tipo | Dirigido | Mixto | No dirigido | Dirigido |
| Pesos | Variables | Variables | Variables | Unitarios |
| Nodos | 1 285 | 1 300 | 77 | 146 |
| Aristas | 7 524 | 6 708 | 254 | 1 290 |
| Aristas dirigidas | 7 524 | 6 703 | 0 | 1 290 |
| Aristas no dirigidas | 0 | 5 | 254 | 0 |
| Bucles | 0 | 5 | 0 | 0 |
| Aristas con peso explícito | 62 | 6 708 | 157 | 0 |
| Peso mínimo | 1 | 7,885454e-06 | 1 | 1 |
| Peso máximo | 2 | 0,099993 | 31 | 1 |
| Suma de pesos | 7586 | 338,104994 | 820 | 1290 |
| Longitud media de caminos | 4,942991 | 4,543683 | 2,641148 | 1 |
| Diámetro finito | 14 | 10 | 5 | 1 |
| Pares ordenados alcanzables | 960 293 | 1 671 855 | 5 852 | 1 290 |
| Pares ordenados inalcanzables | 689 647 | 16 845 | 0 | 19 880 |
| Clustering medio de Gephi | 0,213465 | 0,004377 | 0,735525 | 0 |
| Clustering sin bucles, media de todos los nodos | 0,213465 | 0,004064 | 0,573137 | 0 |
| Grado medio de Gephi | 5,855253 | 10,32 | 6,597403 | 8,835616 |
| Grado ponderado medio de Gephi | 5,903502 | 0,520162 | 21,298701 | 8,835616 |
| Grado total medio | 11,710506 | 10,32 | 6,597403 | 17,671233 |
| Grado ponderado total medio | 11,807004 | 0,520162 | 21,298701 | 17,671233 |
| Grado medio de entrada | 5,855253 | 5,156154 | — | 8,835616 |
| Grado medio de salida | 5,855253 | 5,156154 | — | 8,835616 |
| Grado ponderado medio de entrada | 5,903502 | 0,259845 | — | 8,835616 |
| Grado ponderado medio de salida | 5,903502 | 0,259845 | — | 8,835616 |
| Componentes conexas o débilmente conexas | 6 | 1 | 1 | 1 |
| Componentes fuertemente conexas | 511 | 14 | — | 146 |

La longitud de los caminos se mide en saltos. Los pesos intervienen en el grado ponderado. El peso implícito vale 1. En BoundaryCountries el grado ponderado coincide con el grado sin pesos, por lo que aporta la misma información.

La media y el diámetro finito se calculan sobre pares distintos alcanzables, respetando la orientación. En LesMiserables cada par aparece en ambos sentidos. Cuando hay pares inalcanzables, la media global y el diámetro global son infinitos si se asigna distancia infinita a esos pares. En BoundaryCountries todos los caminos mínimos alcanzables tienen un solo salto, pero predominan los pares inalcanzables.

El clustering dirigido de Gephi calcula la proporción de arcos entre vecinos distintos respecto de los posibles y promedia sobre todos los nodos. En RetGraph los cinco bucles no dirigidos hacen que Gephi incluya al propio nodo entre sus vecinos y elevan el clustering de 0,004064 a 0,004377. Los bucles no acortan caminos ni conectan nodos distintos. En LesMiserables Gephi promedia sobre los 60 nodos con al menos dos vecinos. Con los otros 17 a cero, la media baja a 0,573137.

En los grafos puramente dirigidos el grado medio de Gephi equivale al grado de entrada o de salida medio. El grado total suma ambos. Gephi informa del grado total para RetGraph y LesMiserables. En RetGraph cada bucle suma dos incidencias al grado total, también al ponderarlo. Gephi solo genera las columnas de grado total en el grafo mixto. Las medias de entrada y salida de RetGraph en la tabla se calcularon sobre los 6 703 arcos dirigidos del espacio Gephi. Si se asignara una incidencia de cada bucle a cada sentido, ambas medias serían 5,16 y ambas medias ponderadas, 0,260081.

En LesMiserables se informa de componentes conexas. La distinción entre conexidad fuerte y débil, y los grados de entrada y salida, se reservan para grafos con dirección. Para las componentes débiles se ignora la orientación. Para las fuertes se exige alcanzabilidad mutua.

Gephi 0.11.4 recalculó las columnas de estas cinco estadísticas en la copia, sustituyendo las columnas del mismo identificador que traían RetGraph y BoundaryCountries. El informe JSON recoge el contraste con los GEXF y comprueba la estructura y los valores de las columnas después de reabrir el proyecto.
