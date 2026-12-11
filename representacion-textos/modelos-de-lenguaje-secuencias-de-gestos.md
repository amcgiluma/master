# Modelos de lenguaje para secuencias de gestos

## Modelo completo (secuencias de hasta nueve gestos)

### Secuencias distintas de uno a nueve gestos

Cada posición admite 20 gestos. Cuentan el orden y las repeticiones, y se usa un solo repertorio con independencia de quién haga el gesto. Hay 20<sup>L</sup> secuencias de longitud L. De uno a nueve gestos, las cantidades son 20, 400, 8.000, 160.000, 3.200.000, 64.000.000, 1.280.000.000, 25.600.000.000 y 512.000.000.000. En total, ∑<sub>L=1…9</sub> 20<sup>L</sup> = 538.947.368.420.

### Probabilidades individuales y condicionadas

Hay 20 probabilidades de primer gesto P(w<sub>1</sub>). Para una longitud k de 1 a 8, hay 20<sup>k</sup> historias posibles y 20 continuaciones por historia. Se necesitan **538.947.368.400 probabilidades condicionadas** (∑<sub>k=1…8</sub> 20<sup>k+1</sup>). Son entradas de las tablas. En cada fila basta estimar 19 valores libres, porque las 20 probabilidades suman uno.

El recuento usa solo los gestos del repertorio. La probabilidad de un prefijo de longitud L incluye las conversaciones que empiezan así y continúan. Para modelar el fin exacto de una conversación se necesita una probabilidad de cierre adicional (Jurafsky y Martin, 2026, §3.1.2).

### Papel de la regla de la cadena

La regla de la cadena descompone la probabilidad conjunta en predicciones sucesivas (Jurafsky y Martin, 2026, §3.1). Para tres gestos sería P(w<sub>1</sub>, w<sub>2</sub>, w<sub>3</sub>) = P(w<sub>1</sub>) × P(w<sub>2</sub> | w<sub>1</sub>) × P(w<sub>3</sub> | w<sub>1</sub>, w<sub>2</sub>). Se repite el paso hasta el último gesto de interés. La igualdad es exacta y conserva todo el historial, por lo que el noveno gesto todavía tiene 20<sup>8</sup> contextos posibles.

## Dependencia limitada a tres gestos anteriores

### Probabilidades condicionadas y contraste numérico

Desde el cuarto gesto se usa la misma tabla. Tiene 20<sup>3</sup> = 8.000 contextos de tres gestos y 20 salidas en cada uno, es decir, **160.000 probabilidades**. Al inicio se añaden 400 condicionadas para el segundo gesto y 8.000 para el tercero, cuando el contexto disponible es más corto. En total son **168.400 condicionadas** y 20 probabilidades iniciales. Con tres marcas de inicio, las 20 iniciales se escriben también como condicionadas (Jurafsky y Martin, 2026, §3.1).

### *Markov assumption*, *Maximum Likelihood estimation* y *n-gram*

El supuesto de Markov permite usar los últimos tres gestos en lugar de la historia completa. Un *n-grama* es una secuencia contigua de n elementos. Aquí el modelo es de 4-gramas porque cada transición contiene los tres gestos del contexto y el que se predice (Jurafsky y Martin, 2026, §3.1).

La estimación por máxima verosimilitud asigna a cada gesto su frecuencia relativa tras ese contexto. Si C(h, w) cuenta las veces que w sigue a h y C(h) cuenta las apariciones de h con una continuación, P<sub>MLE</sub>(w | h) = C(h, w) / C(h). Se cuentan las transiciones dentro de cada conversación por separado (Jurafsky y Martin, 2026, §3.1.2).

## Comparar el ajuste entre dos grupos

### *Training*, *development* y *test set*

Las grabaciones del grupo de referencia destinadas a entrenamiento (*training set*) proporcionan los recuentos. Se reserva otro conjunto del grupo de referencia para elegir el suavizado (*development set*). Las dos muestras de 100 conversaciones se mantienen reservadas como pruebas (*test sets*). Se aplican a ambas el mismo modelo, la misma codificación de gestos y el mismo criterio para marcar el inicio de una conversación (Jurafsky y Martin, 2026, §3.2).

### Evaluación extrínseca e intrínseca

La perplejidad ofrece una evaluación intrínseca. Mide cuánto ajuste consigue el modelo en las grabaciones reservadas. Para una evaluación extrínseca se puede añadir el modelo a un transcriptor automático de vídeo y medir si comete menos errores al identificar gestos que el mismo transcriptor sin el modelo, tomando como referencia una anotación humana (Jurafsky y Martin, 2026, §3.2).

### *Perplexity*

Se calcula una perplejidad por muestra y se puntúan solo los gestos. Si M es el total de gestos evaluados en sus 100 conversaciones, PP = exp[−∑<sub>i=1…M</sub> ln P(w<sub>i</sub> | h<sub>i</sub>)/M]. El historial h<sub>i</sub> se reinicia al principio de cada conversación y tiene hasta tres gestos. Una perplejidad menor indica que el modelo asigna, en promedio geométrico, mayor probabilidad a los gestos observados (Jurafsky y Martin, 2026, §3.3).

La hipótesis cultural predice menor perplejidad en el grupo de referencia. La diferencia sería compatible con un uso local de los gestos, aunque también podría deberse a las situaciones grabadas, a la composición de los grupos o al criterio de anotación. Si las transiciones fueran las mismas en ambos grupos y las muestras fueran comparables, cabría esperar valores próximos.

### *Smoothing*

Si un contexto aparece en entrenamiento, la estimación directa da cero a los gestos que nunca lo siguieron. Si falta el contexto, el cociente queda sin definir. Un solo cero hace infinita la perplejidad de la muestra. Con suavizado aditivo, P<sub>α</sub>(w | h) = [C(h, w) + α] / [C(h) + 20α], donde α &gt; 0 se elige con el conjunto de desarrollo. Un contexto que nunca aparece recibe una distribución uniforme sobre los 20 gestos. Después se aplica el mismo suavizado en las dos pruebas (Jurafsky y Martin, 2026, §3.6.1–3.6.2).

## Referencia

Jurafsky, D. y Martin, J. H. (2026). *Speech and Language Processing* (3.ª ed., borrador de 19 de agosto de 2026), cap. 3: *N-gram Language Models* (§§3.1–3.3 y 3.6). [Capítulo 3](https://web.stanford.edu/~jurafsky/slp3/3.pdf)
