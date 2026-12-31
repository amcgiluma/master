# Corpus de intención en Meta Stack Exchange

## Guía de anotación

La unidad es la publicación inicial en inglés. Se clasifica la intención principal del título y el cuerpo. Para anotar, se ocultan las etiquetas del sitio, el autor, la puntuación y las respuestas.

| Clase | Criterio | Ejemplo inventado |
| --- | --- | --- |
| Incidencia | Señala un comportamiento o resultado incorrecto de una función existente. | «Al guardar dos veces el borrador se pierde el título». |
| Mejora | Pide añadir una opción o cambiar deliberadamente el funcionamiento actual. | «Añadid un botón para exportar los borradores». |
| Ayuda | Pregunta cómo funciona una opción o cómo resolver un caso concreto. | «¿Dónde puedo recuperar un borrador?». |
| Debate | Solicita opiniones sobre una norma o práctica abierta a varias soluciones. | «¿En qué casos debería la comunidad conservar borradores antiguos?». |

En una publicación mixta manda la acción que se pide. Un fallo que motiva un debate sobre una norma queda en debate. Si la petición principal es recuperar el funcionamiento esperado de una opción, queda en incidencia. Una duda sobre lo que hace hoy la opción queda en ayuda. En mensajes irónicos se usa el sentido que puede justificarse con el texto. Una errata de la interfaz cuenta como incidencia si se pide corregir el texto publicado. Si la pregunta busca saber qué regla se aplica en un caso concreto, es ayuda. Si pide acordar un criterio cuando hay margen de decisión, es debate. Si dos intenciones tienen el mismo peso o falta contexto, se registra la duda y se revisa antes de admitir la publicación como referencia. Se excluyen anuncios sin petición, spam, duplicados, textos fuera de tema y publicaciones cuyo sentido depende de material externo.

## Validación de la regla

La regla asigna una clase si hay exactamente una etiqueta de intención entre `bug`, `feature-request`, `support` y `discussion`. En la referencia cubrió 45 de 50 publicaciones (90 %). Coincidió en 41 de los 45 casos pareados (91,11 %) y obtuvo una kappa de Cohen de 0,8805. Las cinco abstenciones se debieron a conflictos. La [matriz y los recuentos](acuerdo.json) incluyen tres preguntas de ayuda que el sitio etiquetó como debate.

El [programa](evaluar_regla.py) recibe, en un JSONL local, `id`, `etiqueta_referencia` y `etiquetas_fuente`. Para reproducir la evaluación, pasa el archivo y el SHA-256 fijado al congelarlo.

```sh
checksum=30a100c49700a846ba8c1bdadfc0e7bfa3e189953ad4a1df9febadf1a9a0fa57
python3 evaluar_regla.py referencia.jsonl --sha256 "$checksum"
```
