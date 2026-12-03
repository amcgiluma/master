# Recolector de Meta Stack Exchange

Usa Python 3 y el módulo `evaluar_regla.py`. Cada ejecución recorre las cuatro etiquetas en un tramo UTC. La fecha inicial se incluye y la final se excluye.

```bash
python3 mineria-social/recolectar.py \
  --desde 2025-07-01 --hasta 2025-10-01 \
  --referencia ruta/referencia.jsonl --sha256 HASH_DE_LA_REFERENCIA \
  --salida ruta/2025-T3
```

El recolector exige el SHA-256 de las 50 filas congeladas y crea un directorio nuevo por tramo. `muestra.jsonl` conserva el HTML original y el texto derivado de los candidatos. `descartes.jsonl` registra los motivos de descarte. `recuento.json` guarda consultas, cuotas, paginación, esperas y exclusiones de referencia de forma agregada.

Si el listado omite la licencia, consulta los IDs en lotes y acepta la licencia devuelta cuando coinciden el título, el cuerpo y las fechas de creación y última edición. Cada candidato conserva autor, enlace, historial de revisiones, licencia y cambios aplicados. La muestra procede de Meta Stack Exchange, en la red Stack Exchange. [API de preguntas](https://api.stackexchange.com/docs/questions) · [Cuotas y espera](https://api.stackexchange.com/docs/throttle) · [Licencia de las revisiones](https://stackoverflow.com/help/licensing) · [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).

Si el proceso devuelve código 2, consulta `interrupcion` y `estado_por_etiqueta`. El resumen conserva las páginas leídas. Cuando una consulta alcance su límite con `has_more`, divide el tramo en intervalos más cortos. Cuando la API indique una espera, respétala también antes de relanzar el recolector. Los candidatos necesitan revisión de idioma, pertinencia, dependencia de enlaces, datos personales, material de terceros y duplicados cercanos.
