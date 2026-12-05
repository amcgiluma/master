# Recolector de Meta Stack Exchange

Usa Python 3 y el módulo `evaluar_regla.py`. Cada ejecución recorre las cuatro etiquetas en un tramo UTC. La fecha inicial se incluye y la final se excluye.

```bash
PYTHONPATH=mineria-social/T2/acuerdo python3 mineria-social/T2/api/recolectar.py \
  --desde 2025-07-01 --hasta 2025-10-01 \
  --referencia ruta/referencia.jsonl --sha256 HASH_DE_LA_REFERENCIA \
  --salida ruta/2025-T3
```

En el repositorio público, ejecuta `python3 mineria-social/recolectar.py` con los mismos argumentos. El recolector exige el SHA-256 de las 50 filas congeladas y crea un directorio nuevo por tramo. `muestra.jsonl` conserva el HTML original y el texto derivado de los candidatos. `descartes.jsonl` registra los motivos de descarte. `recuento.json` guarda consultas, cuotas, paginación, esperas y exclusiones de referencia de forma agregada. `--guardar-original` añade las filas de la API con su consulta y hora, antes de completar la licencia y después de excluir los IDs de referencia. Mantén ese archivo en un directorio privado, ya que puede contener datos personales o material ajeno.

Si el listado omite la licencia, consulta los IDs en lotes y acepta la licencia devuelta cuando coinciden el título, el cuerpo y las fechas de creación y última edición. Cada candidato conserva autor, enlace, historial de revisiones, licencia y cambios aplicados. La muestra procede de Meta Stack Exchange, en la red Stack Exchange. [API de preguntas](https://api.stackexchange.com/docs/questions) · [Cuotas y espera](https://api.stackexchange.com/docs/throttle) · [Licencia de las revisiones](https://stackoverflow.com/help/licensing) · [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).

Si el proceso devuelve código 2, consulta `interrupcion` y `estado_por_etiqueta`. El resumen conserva las páginas leídas. Cuando una consulta alcance su límite con `has_more`, divide el tramo en intervalos más cortos. Cuando la API indique una espera, respétala también antes de relanzar el recolector. Los candidatos necesitan revisión de idioma, pertinencia, dependencia de enlaces, datos personales, material de terceros y duplicados cercanos.

## Filtrar y conciliar ventanas

```bash
PYTHONPATH=mineria-social/T2/acuerdo uv run --no-project \
  --with langdetect==1.0.9 --with rapidfuzz==3.14.3 \
  python mineria-social/T2/api/filtrar.py \
  --referencia ruta/referencia.jsonl --sha256 HASH_DE_LA_REFERENCIA \
  --salida ruta/corpus ruta/tramo1 ruta/tramo2
```

En el repositorio público, usa `python mineria-social/filtrar.py` en el mismo comando sin `PYTHONPATH`. Cada tramo contiene `muestra.jsonl`, `descartes.jsonl` y `recuento.json`. Si se guardaron las filas de la API, el filtro también las coteja con las decisiones. La salida contiene los candidatos con su HTML, las filas filtradas con texto y atribución, los motivos de exclusión y los recuentos por clase y ventana.

El filtro exige al menos 18 palabras de prosa, excluye citas de 25 palabras o más cuya procedencia requiere revisión y comprueba señales de contexto insuficiente, pertinencia, publicidad y datos personales. Detecta inglés con `langdetect` y semilla fija. Compara los cuerpos normalizados con la referencia y con las filas ya admitidas y excluye similitudes del 93 % o más según Indel normalizado. La etiqueta de intención procede de la regla del piloto. La auditoría por muestra revisa errores de los filtros de contenido antes de crear las particiones.

## Preparar el corpus final

```bash
python3 mineria-social/particionar.py --filtrado ruta/filtrado.jsonl \
  --referencia ruta/referencia.jsonl --sha256 HASH_DE_LA_REFERENCIA \
  --exclusiones ruta/exclusiones.csv --semilla 20261205 --salida ruta/particiones
```

El CSV de auditoría contiene las columnas `id` y `motivo`. El script guarda el filtrado auditado, las dos particiones y sus recuentos por clase y ventana. El 20 % de evaluación se redondea al entero más cercano y se reparte por clase con el método de restos mayores. La semilla fija el orden aleatorio dentro de las clases y de cada partición.
