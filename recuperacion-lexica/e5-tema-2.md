# Recuperación densa reproducible en CPU

El código procesa consultas y pasajes por separado con E5-base. El encoder recibe
`query: ` para las consultas y `passage: ` para los pasajes. Tras promediar
los tokens válidos, normaliza los vectores para calcular el coseno con un
producto escalar.

El programa ordena las entradas por longitud para reducir el relleno en cada lote.
Cada lote se guarda completo con sus identificadores y puede reutilizarse
tras una interrupción. La clave de caché depende de los textos, su orden y
la configuración de codificación. Al reunir los lotes restaura el orden
original y comprueba la correspondencia entre vectores e identificadores.

La búsqueda calcula la similitud con todos los pasajes y desempata por
identificador. Para comparar E5 con BM25 se necesitan las mismas consultas,
el mismo corpus y los mismos juicios de relevancia.
