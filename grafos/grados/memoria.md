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

## Distribuciones de grado

Cada arista aporta una incidencia en cada extremo. Para los arcos, el origen suma al grado de salida y el destino al de entrada. En RetGraph los 6 703 arcos aportan 6 703 incidencias por sentido. Sus cinco bucles no dirigidos, repartidos entre cinco nodos, añaden diez incidencias al grado total. En LesMiserables cada nodo tiene un solo grado, porque todas sus aristas son no dirigidas.

La suma de frecuencias de cada serie coincide con el número de nodos de su red. Al multiplicar cada grado por su frecuencia y sumar se obtienen las incidencias de la tabla siguiente. Al dividir esas sumas por el número de nodos se recuperan las medias de la tabla de métricas, con el mismo redondeo. La reapertura en Gephi permitió comprobar las columnas de grado por nodo y contrastar entrada y salida de RetGraph con los arcos de su espacio de trabajo.

| Red | Suma de entrada | Suma de salida | Suma total | Nodos de grado cero (entrada / salida / total) |
| --- | ---: | ---: | ---: | ---: |
| EuroSiSGenerale | 7 524 | 7 524 | 15 048 | 127 / 332 / 0 |
| RetGraph | 6 703 | 6 703 | 13 416 | 6 / 7 / 0 |
| LesMiserables | — | — | 508 | — / — / 0 |
| BoundaryCountries | 1 290 | 1 290 | 2 580 | 129 / 17 / 0 |

Las figuras muestran el número de nodos para cada grado sin ponderar. El eje vertical de EuroSiSGenerale y BoundaryCountries usa una escala logarítmica a partir de una observación y conserva el cero en el origen. Los grados con frecuencia cero quedan sin marca y figuran en el CSV desde cero hasta el máximo observado de cada serie. En la serie adicional de bucles de RetGraph, la columna `grado` indica el número de bucles por nodo. [Distribuciones en CSV](distribuciones_grado.csv)

La clasificación sigue los criterios de L. Araujo y J. Martínez-Romo en *Tema 2. Redes y grafos, definiciones y conceptos* (UNED, diapositivas 24, 38 y 52–54). Un grafo bipartito se reconoce por los extremos de sus aristas. Para valorar un modelo de mundo pequeño se comparan las distancias y el clustering con los de una red aleatoria de referencia.

### EuroSiSGenerale

La red de relaciones entre organizaciones científicas tiene grados muy desiguales. Al menos la mitad de los nodos tiene un grado total de 6 o menos. Belgian Science Policy alcanza 125. Las medianas de entrada y salida son 3 y 2, respectivamente, aunque ambas medias son 5,86. Dos nodos distintos alcanzan los máximos de 83 entradas y 98 salidas.

La cola de la distribución sugiere estudiar el modelo de red libre de escala. Para sostener esa hipótesis habría que ajustar una ley de potencias a la cola y comparar su ajuste con el de otras distribuciones. El clustering medio es 0,213 y la distancia media es 4,94 saltos entre pares alcanzables. Para valorar si hay propiedades de mundo pequeño habría que comparar ambas métricas con una referencia que respete la dirección y el criterio de alcanzabilidad. El 41,8 % de los pares ordenados es inalcanzable.

![EuroSiSGenerale. Grados de entrada, salida y total, con frecuencias altas en grados bajos y pocos nodos en la cola.](EuroSiSGenerale.png)

### RetGraph

En la red de coocurrencia de palabras, tanto la entrada como la salida tienen mediana 5 y máximo 15. El grado total se concentra alrededor de 10 y alcanza un máximo de 25. Es la distribución más concentrada en torno a su media de las cuatro redes.

La varianza de entrada (5,06) y la de salida (5,36) están cerca de su media común (5,16). El clustering sin bucles (0,004064) también está cerca de la densidad de los arcos (0,003969). Un modelo aleatorio dirigido de igual tamaño y densidad serviría como referencia para este perfil relativamente homogéneo. Para evaluar el ajuste habría que comparar las distribuciones completas y la alcanzabilidad, que en la red observada es del 99,0 % de los pares ordenados.

![RetGraph. Los grados de entrada y salida se concentran alrededor de 5 y el total, alrededor de 10.](RetGraph.png)

### LesMiserables

Diecisiete personajes aparecen junto a un único personaje y la mediana es 6. Solo dos superan el grado 20, entre ellos Valjean, que alcanza 36. En esta red de coaparición, el grado cuenta con cuántos personajes aparece cada uno. La frecuencia de las coapariciones de cada pareja se refleja en los pesos.

Es una red conexa compatible con un perfil de mundo pequeño. Su distancia media es de 2,64 saltos y el clustering medio sobre todos los nodos es 0,573, frente a una densidad de 0,087. Para confirmar esa clasificación habría que comparar el clustering y las distancias con los de redes de referencia conexas de tamaño y densidad comparables.

![LesMiserables. El grado 1 es el más frecuente y Valjean alcanza el máximo de 36.](LesMiserables.png)

### BoundaryCountries

Los 129 nodos emisores tienen exactamente diez salidas y ninguna entrada. Los 17 receptores, etiquetados como distritos, tienen entre 72 y 81 entradas y ninguna salida. Al comprobar los extremos de los arcos se obtiene un **grafo bipartito dirigido**, con todos los arcos orientados desde el primer conjunto al segundo.

Los receptores carecen de salidas, por lo que todos los pares alcanzables están a un salto. La estructura bipartita impide los triángulos y explica el clustering nulo. La clasificación describe la estructura observada. Para explicar por qué cada emisor tiene diez salidas habría que consultar la regla de asignación del proyecto.

![BoundaryCountries. Entrada y salida separan a los 129 emisores de los 17 receptores.](BoundaryCountries.png)
