# Corpus y comparación de etiquetadores léxicos

## Parte I. Estudio de corpus

### Descripción de los corpus

El corpus **Brown** reúne prosa en inglés estadounidense publicada en 1961. Sus 500 muestras, de unas 2000 palabras cada una, proceden de periódicos, revistas, libros y otros impresos repartidos en 15 categorías temáticas. Su versión anotada asigna a cada palabra la categoría gramatical correspondiente (etiquetado léxico o POS) [1].

El corpus **SUSANNE** (versión 5) vuelve a anotar un subconjunto de 64 muestras de Brown, 16 por cada uno de los cuatro géneros elegidos. Además del etiquetado léxico, añade el lema de cada palabra y un análisis sintáctico detallado por constituyentes, funciones gramaticales e índices para rastrear elementos desplazados o elididos [2].

El **Penn Treebank** anotó en su primera fase textos en inglés estadounidense procedentes de prensa financiera, el propio corpus Brown, libros, manuales técnicos y transcripciones de habla. En lugar de etiquetar desde cero, los anotadores humanos revisaban y corregían las salidas de un etiquetador y un analizador sintáctico automáticos; el artículo de referencia de 1993 recoge las cifras acumuladas hasta noviembre de 1992 [3].

### Comparativa concisa

| Aspecto | Brown | SUSANNE (versión 5) | Penn Treebank (descripción de 1993) |
| --- | --- | --- | --- |
| Tipo de etiquetado | Léxico (POS) | Léxico (POS), lemas, constituyentes, funciones e índices sintácticos | Léxico (POS) y análisis sintáctico parcial por constituyentes |
| Tamaño del corpus | 1 014 312 palabras en 500 muestras [1] | Unas 130 000 palabras en 64 muestras [2] | 4 885 798 tokens con POS (2 881 188 con análisis sintáctico esquemático) [3, tabla 4] |
| Tamaño del conjunto de etiquetas | 87 simples; 187 en total con las compuestas [3, §2.1 y nota 2] | 353, sin los códigos de componentes de expresiones fijas [2, §4.4] | 36 POS y 12 de puntuación y moneda [3, tabla 2] |
| Temáticas incluidas | 15 categorías: prensa, ensayo, religión, ciencia, ficción y otras | Prensa, biografía/ensayo, prosa académica y ficción de aventuras | Noticias económicas, ciencia, literatura y consultas sobre vuelos |
| Procedencia de los textos | Periódicos, revistas, libros y documentos publicados en EE. UU. en 1961 | Subconjunto de las mismas publicaciones de Brown | Teletipo Dow Jones, Brown, libros, manuales técnicos y transcripciones de radio |

El recuento de etiquetas de Brown sigue a Marcus et al. [3] e incluye códigos compuestos para contracciones como *I'm*. Algunas de las 353 etiquetas definidas en SUSANNE no aparecen en la muestra, y en la fila de etiquetas léxicas quedan fuera las sintácticas (`N` en SUSANNE y `NP` en Penn) que marcan sintagmas nominales [2, §4.10; 3, tabla 3].

### Elección entre Brown y SUSANNE

Brown es más apropiado que SUSANNE para estimar frecuencias de etiquetas léxicas y de parejas consecutivas. Reúne casi ocho veces más palabras y quince géneros frente a cuatro, con conteos más representativos (aunque de prosa estadounidense de 1961). Su inventario más compacto reduce la dispersión al combinar parejas y marca el fin de oración para no mezclar etiquetas entre frases [1].

## Parte II. Comparativa de etiquetadores estadísticos

### Etiquetadores seleccionados

Se comparan dos etiquetadores estadísticos de inglés con arquitecturas distintas que trabajan sobre variantes del inventario Penn Treebank [3, 8], lo que permite evaluar sus salidas directamente sin tablas de conversión.

**NLTK `PerceptronTagger`** procesa la oración de izquierda a derecha. Antes de recurrir al clasificador, consulta un diccionario interno de palabras consideradas no ambiguas (las que aparecieron al menos 20 veces durante el entrenamiento con la misma etiqueta en al menos el 97 % de los casos) [4]. Para el resto de tokens, un perceptrón promediado puntúa las etiquetas candidatas a partir de rasgos morfológicos de la palabra, el contexto inmediato y las etiquetas ya asignadas. El modelo inglés `averaged_perceptron_tagger_eng` emplea 45 etiquetas; el índice de distribución de NLTK no especifica qué partición exacta de datos se utilizó para entrenarlo [4, 5].

**spaCy `en_core_web_sm` (3.8.0)** calcula primero una representación contextual de cada token mediante `tok2vec`, combinando rasgos léxicos (forma, prefijos y sufijos) con un codificador convolucional (`MaxoutWindowEncoder`) que incorpora el contexto vecino [7]. Sobre esas representaciones, el componente `tagger` elige entre 50 etiquetas detalladas, con OntoNotes 5 entre las fuentes declaradas del modelo [6]. Para comparar el etiquetador estadístico en igualdad de condiciones y con la misma granularidad que NLTK, se tomó la etiqueta detallada `tag_` y se desactivó `attribute_ruler`.

### Texto de prueba

El texto consta de 16 oraciones en inglés, una por línea (146 tokens en total, 129 si se descarta la puntuación). Incluye ocho palabras ambiguas que aparecen dos veces cada una cambiando de categoría gramatical: *watch* (VBP/NN), *can* (MD/NN), *book* (VBP/NN), *saw* (VBD/NN), *light* (NN/VBP), *flies* (NNS/VBZ), *like* (VBP/IN) y *close* (VBP/JJ).

```text
At dawn, I watch the birds by the river.
The old watch on my desk has stopped.
I can hear their wings through the open window.
A metal can lies beside the garden gate.
We book a room near the station every spring.
This book describes the history of the town.
I saw a duck under the wooden bridge.
The carpenter left a saw on the bench.
The light above the door is bright.
They light the small lamp before dinner.
Fruit flies gather around the apples in the kitchen.
A small bird flies over the roof.
The children like the music from the radio.
Their paper boats look like tiny ships.
We close the gate when the sky grows dark.
Our close friends stay for a quiet meal.
```

### Referencia manual

La referencia se anotó manualmente antes de ejecutar los modelos siguiendo las directrices de Penn Treebank [8]. Según esa convención, los sustantivos que modifican a otro sustantivo (*metal*, *garden*, *paper* y *Fruit* en inicio de oración) mantienen la etiqueta `NN`, los signos de puntuación se cuentan como tokens propios y los verbos distinguen forma base (`VB`), presente en tercera persona (`VBZ`), resto de presentes (`VBP`), pasado (`VBD`) y participio (`VBN`).

```text
At/IN dawn/NN ,/, I/PRP watch/VBP the/DT birds/NNS by/IN the/DT river/NN ./.
The/DT old/JJ watch/NN on/IN my/PRP$ desk/NN has/VBZ stopped/VBN ./.
I/PRP can/MD hear/VB their/PRP$ wings/NNS through/IN the/DT open/JJ window/NN ./.
A/DT metal/NN can/NN lies/VBZ beside/IN the/DT garden/NN gate/NN ./.
We/PRP book/VBP a/DT room/NN near/IN the/DT station/NN every/DT spring/NN ./.
This/DT book/NN describes/VBZ the/DT history/NN of/IN the/DT town/NN ./.
I/PRP saw/VBD a/DT duck/NN under/IN the/DT wooden/JJ bridge/NN ./.
The/DT carpenter/NN left/VBD a/DT saw/NN on/IN the/DT bench/NN ./.
The/DT light/NN above/IN the/DT door/NN is/VBZ bright/JJ ./.
They/PRP light/VBP the/DT small/JJ lamp/NN before/IN dinner/NN ./.
Fruit/NN flies/NNS gather/VBP around/IN the/DT apples/NNS in/IN the/DT kitchen/NN ./.
A/DT small/JJ bird/NN flies/VBZ over/IN the/DT roof/NN ./.
The/DT children/NNS like/VBP the/DT music/NN from/IN the/DT radio/NN ./.
Their/PRP$ paper/NN boats/NNS look/VBP like/IN tiny/JJ ships/NNS ./.
We/PRP close/VBP the/DT gate/NN when/WRB the/DT sky/NN grows/VBZ dark/JJ ./.
Our/PRP$ close/JJ friends/NNS stay/VBP for/IN a/DT quiet/JJ meal/NN ./.
```

### Resultados del etiquetado

Ambos etiquetadores recibieron exactamente los mismos 146 tokens y procesaron cada línea como una oración independiente. Cada token aparece seguido de `/` y la etiqueta asignada.

#### NLTK `PerceptronTagger`

```text
At/IN dawn/NN ,/, I/PRP watch/VBP the/DT birds/NNS by/IN the/DT river/NN ./.
The/DT old/JJ watch/NN on/IN my/PRP$ desk/NN has/VBZ stopped/VBN ./.
I/PRP can/MD hear/VB their/PRP$ wings/NNS through/IN the/DT open/JJ window/NN ./.
A/DT metal/NN can/MD lies/VB beside/IN the/DT garden/NN gate/NN ./.
We/PRP book/NN a/DT room/NN near/IN the/DT station/NN every/DT spring/NN ./.
This/DT book/NN describes/VBZ the/DT history/NN of/IN the/DT town/NN ./.
I/PRP saw/VBD a/DT duck/NN under/IN the/DT wooden/JJ bridge/NN ./.
The/DT carpenter/NN left/VBD a/DT saw/NN on/IN the/DT bench/NN ./.
The/DT light/JJ above/IN the/DT door/NN is/VBZ bright/VBN ./.
They/PRP light/VBD the/DT small/JJ lamp/NN before/IN dinner/NN ./.
Fruit/NNP flies/VBZ gather/VBP around/IN the/DT apples/NNS in/IN the/DT kitchen/NN ./.
A/DT small/JJ bird/NN flies/NNS over/IN the/DT roof/NN ./.
The/DT children/NNS like/IN the/DT music/NN from/IN the/DT radio/NN ./.
Their/PRP$ paper/NN boats/NNS look/VBP like/IN tiny/JJ ships/NNS ./.
We/PRP close/VBP the/DT gate/NN when/WRB the/DT sky/NN grows/VBZ dark/NN ./.
Our/PRP$ close/JJ friends/NNS stay/VBP for/IN a/DT quiet/JJ meal/NN ./.
```

#### spaCy `en_core_web_sm`

```text
At/IN dawn/NN ,/, I/PRP watch/VBP the/DT birds/NNS by/IN the/DT river/NN ./.
The/DT old/JJ watch/NN on/IN my/PRP$ desk/NN has/VBZ stopped/VBN ./.
I/PRP can/MD hear/VB their/PRP$ wings/NNS through/IN the/DT open/JJ window/NN ./.
A/DT metal/NN can/MD lies/VBZ beside/IN the/DT garden/NN gate/NN ./.
We/PRP book/VBP a/DT room/NN near/IN the/DT station/NN every/DT spring/NN ./.
This/DT book/NN describes/VBZ the/DT history/NN of/IN the/DT town/NN ./.
I/PRP saw/VBD a/DT duck/NN under/IN the/DT wooden/JJ bridge/NN ./.
The/DT carpenter/NN left/VBD a/DT saw/NN on/IN the/DT bench/NN ./.
The/DT light/NN above/IN the/DT door/NN is/VBZ bright/JJ ./.
They/PRP light/VBP the/DT small/JJ lamp/NN before/IN dinner/NN ./.
Fruit/NN flies/NNS gather/VBP around/IN the/DT apples/NNS in/IN the/DT kitchen/NN ./.
A/DT small/JJ bird/NN flies/NNS over/IN the/DT roof/NN ./.
The/DT children/NNS like/IN the/DT music/NN from/IN the/DT radio/NN ./.
Their/PRP$ paper/NN boats/NNS look/VBP like/IN tiny/JJ ships/NNS ./.
We/PRP close/VBP the/DT gate/NN when/WRB the/DT sky/NN grows/VBZ dark/JJ ./.
Our/PRP$ close/JJ friends/NNS stay/VBP for/IN a/DT quiet/JJ meal/NN ./.
```

### Observaciones sobre la comparativa y conclusiones

Aunque la exactitud global supera el 92 % en ambos sistemas, la brecha real aparece al aislar los 16 casos de palabras ambiguas, donde spaCy acierta 13 frente a 9 de NLTK.

| Subconjunto evaluado | NLTK | spaCy |
| --- | --- | --- |
| Todos los tokens (146) | 135/146 (92,47 %) | 143/146 (97,95 %) |
| Sin signos de puntuación (129) | 118/129 (91,47 %) | 126/129 (97,67 %) |
| Palabras ambiguas de contraste (16) | 9/16 (56,25 %) | 13/16 (81,25 %) |

#### Efecto del conjunto de etiquetas

Ambos modelos usan variantes del esquema Penn y cubren todas las categorías presentes en la referencia. Las etiquetas adicionales de spaCy (50 frente a 45, como `HYPH` para guiones) no aparecen en este texto, así que la diferencia entre inventarios no altera la comparación. Lo que sí pesa es la granularidad propia de Penn: al separar flexiones verbales y tipos de sustantivo, saca a la luz fallos que un esquema más grueso (como Universal POS) ocultaría. De los 11 errores de NLTK, dos afectan solo a la flexión verbal (`lies` etiquetado como `VB` en lugar de `VBZ` y `light` como pasado `VBD` en vez de `VBP`) y uno confunde nombre común con propio (`Fruit` como `NNP`); los otros ocho, al igual que los tres errores de spaCy, son confusiones entre categorías gramaticales distintas.

#### Análisis de errores

La tabla siguiente agrupa los 11 tokens en los que falló al menos uno de los dos sistemas.

| Línea | Token | Referencia | NLTK | spaCy |
| --- | --- | --- | --- | --- |
| 4 | can | NN | **MD** | **MD** |
| 4 | lies | VBZ | **VB** | VBZ |
| 5 | book | VBP | **NN** | VBP |
| 9 | light | NN | **JJ** | NN |
| 9 | bright | JJ | **VBN** | JJ |
| 10 | light | VBP | **VBD** | VBP |
| 11 | Fruit | NN | **NNP** | NN |
| 11 | flies | NNS | **VBZ** | NNS |
| 12 | flies | VBZ | **NNS** | **NNS** |
| 13 | like | VBP | **IN** | **IN** |
| 15 | dark | JJ | **NN** | JJ |

Los dos etiquetadores coinciden en tres fallos, todos ellos sobre usos menos frecuentes de palabras muy sesgadas hacia otra categoría. En *A metal can lies*, ambos toman *can* por verbo modal (`MD`) pese al artículo y al modificador previos; en *A small bird flies*, etiquetan *flies* como sustantivo plural (`NNS`) en vez de verbo en tercera persona (`VBZ`), probablemente atraídos por el sintagma nominal *bird flies*; y en *The children like the music*, prefieren la lectura preposicional (`IN`) de *like* sobre la verbal (`VBP`).

Los otros ocho errores corresponden únicamente a NLTK y reflejan dos limitaciones claras de su diseño. La primera es el diccionario fijo: *can* figura bloqueado como `MD` y *book* como `NN`, de modo que el perceptrón ni siquiera evalúa el contexto en *A metal can* ni en *We book a room*. En la línea 4, asignar `MD` a *can* favorece además la etiqueta `VB` en *lies*, siguiendo la secuencia habitual de modal más infinitivo, aunque desde la salida no puede aislarse del todo cuánto pesó esa etiqueta previa frente al resto de rasgos. La segunda limitación es una mayor fragilidad contextual: NLTK falla en los dos usos de *light* (adjetivo `JJ` donde significa «luz» y pasado `VBD` donde significa «encienden»), interpreta *Fruit flies* como nombre propio más verbo (`NNP` + `VBZ`) guiado por la mayúscula inicial, y etiqueta mal los adjetivos predicativos en *is bright* (`VBN`) y *grows dark* (`NN`). spaCy resuelve los ocho casos correctamente.

#### Conclusiones

Sobre este texto, spaCy `en_core_web_sm` ofrece un desempeño claramente superior al de NLTK `PerceptronTagger`, sobre todo en la desambiguación dependiente del contexto (+25 puntos porcentuales en las 16 apariciones de contraste). El atajo del diccionario léxico de NLTK resulta rápido, pero penaliza palabras frecuentes que cambian de categoría con facilidad en inglés. Con todo, la ventaja observada responde a una muestra breve creada a propósito para concentrar ambigüedades, y en ella influyen a la vez la arquitectura neuronal y el corpus de entrenamiento de cada modelo.

## Referencias

[1] Francis, W. N. y Kučera, H. (1979). *Manual of Information to Accompany a Standard Corpus of Present-Day Edited American English* (ed. rev.). Brown University. [Manual de Brown](https://icame.info/icame_static/manuals/BROWN/INDEX.HTM), §§1 y 4.

[2] Sampson, G. (2000). *The SUSANNE Corpus: Documentation* (Release 5). [Documentación](https://www.grsampson.net/SueDoc.html), §§2 y 4.4; [índice de recursos](https://www.grsampson.net/Resources.html).

[3] Marcus, M. P., Santorini, B. y Marcinkiewicz, M. A. (1993). Building a Large Annotated Corpus of English: The Penn Treebank. *Computational Linguistics*, 19(2), 313–330. [Artículo original](https://aclanthology.org/J93-2004/), §§1, 2 y 5, tablas 2 y 4.

[4] NLTK Project. `nltk.tag.perceptron`. [Implementación de PerceptronTagger](https://www.nltk.org/_modules/nltk/tag/perceptron.html).

[5] NLTK Data. [Índice del paquete `averaged_perceptron_tagger_eng`](https://github.com/nltk/nltk_data/blob/gh-pages/index.xml).

[6] Explosion. [Metadatos de `en_core_web_sm` 3.8.0](https://raw.githubusercontent.com/explosion/spacy-models/master/meta/en_core_web_sm-3.8.0.json).

[7] Explosion. [Arquitecturas de spaCy (`Tagger`, `MultiHashEmbed`, `MaxoutWindowEncoder`)](https://spacy.io/api/architectures).

[8] Santorini, B. (1990/1995). *Part-of-Speech Tagging Guidelines for the Penn Treebank Project* (3.ª rev.). University of Pennsylvania. [Guía de etiquetado (Treebank-3)](https://catalog.ldc.upenn.edu/docs/LDC99T42/tagguid1.pdf).
