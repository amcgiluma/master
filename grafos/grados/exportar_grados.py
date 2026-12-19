#!/usr/bin/env python3
"""Exporta el grado sin ponderar de los cuatro grafos del tema 2. Usa los GEXF de ../materiales y los resultados de calcular_metricas_gephi.py en ../metricas."""

import csv
import json
import sys
from collections import Counter
from decimal import Decimal
from hashlib import sha256
from math import isclose
from pathlib import Path

from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib import rc_context
from matplotlib.ticker import FixedLocator, MaxNLocator, ScalarFormatter

SALIDA = Path(__file__).resolve().parent
METRICAS = SALIDA.parent / "metricas"
TEMA = SALIDA.parent

# El lector GEXF común también se usa para contrastar la importación en Gephi.
sys.path.insert(0, str(TEMA))
sys.dont_write_bytecode = True
from preparar_grafos_gephi import GRAFOS_ORDEN, parse_gexf_raw, sha256_file

SERIES = {
    "entrada": ("Grado de entrada", "indegree", "Grado medio de entrada"),
    "salida": ("Grado de salida", "outdegree", "Grado medio de salida"),
    "total": ("Grado total", "degree", "Grado total medio"),
}
FILAS_ESTRUCTURA = {
    "nodos": "Nodos",
    "aristas": "Aristas",
    "dirigidas": "Aristas dirigidas",
    "no_dirigidas": "Aristas no dirigidas",
    "bucles": "Bucles",
}


def comprobar(condicion, detalle):
    if not condicion:
        raise ValueError(detalle)


def leer_tabla():
    filas = [
        [celda.strip() for celda in linea.strip().strip("|").split("|")]
        for linea in (METRICAS / "metricas.md").read_text(encoding="utf-8").splitlines()
        if linea.startswith("|")
    ]
    return {
        nombre: {fila[0]: fila[i] for fila in filas[2:]}
        for i, nombre in enumerate(filas[0][1:], start=1)
    }


def numero(celda):
    return Decimal(celda.replace("\u2009", "").replace(",", "."))


def contar_grados(nodos, aristas):
    entrada, salida, incidencias, bucles = (Counter() for _ in range(4))
    for _, origen, destino, dirigida, _ in aristas:
        if dirigida:
            salida[origen] += 1
            entrada[destino] += 1
        else:
            incidencias[origen] += 1
            incidencias[destino] += 1  # Un bucle tiene los dos extremos en el mismo nodo.
            if origen == destino:
                bucles[origen] += 1

    grados = {}
    if entrada:
        grados["entrada"] = {nodo: entrada[nodo] for nodo in nodos}
        grados["salida"] = {nodo: salida[nodo] for nodo in nodos}
    grados["total"] = {nodo: entrada[nodo] + salida[nodo] + incidencias[nodo] for nodo in nodos}
    if bucles:
        grados["bucles_no_dirigidos"] = {nodo: bucles[nodo] for nodo in nodos}
    return grados


def contrastar(nombre, bruto, tabla, informe):
    comprobar(bruto["sha256"] == informe["gexf_sha256"], f"{nombre}: huella GEXF")
    nodos = bruto["_node_ids_set"]
    aristas = bruto["_edge_records"]
    estructura = {
        "nodos": len(nodos),
        "aristas": len(aristas),
        "dirigidas": bruto["directed_edges_count"],
        "no_dirigidas": bruto["undirected_edges_count"],
        "bucles": bruto["self_loops_count"],
    }
    for clave, fila in FILAS_ESTRUCTURA.items():
        comprobar(estructura[clave] == informe["gexf"][clave] == numero(tabla[fila]),
                  f"{nombre}: recuento de {clave}")

    sumas_esperadas = {
        "entrada": estructura["dirigidas"],
        "salida": estructura["dirigidas"],
        "total": 2 * estructura["aristas"],
    }
    if nombre == "RetGraph":
        comprobar((estructura["dirigidas"], estructura["no_dirigidas"]) == (6703, 5),
                  "RetGraph: se esperaban 6703 arcos y cinco aristas no dirigidas")
        comprobar(all(origen == destino for _, origen, destino, dirigida, _ in aristas
                      if not dirigida), "RetGraph: las cinco aristas no dirigidas deben ser bucles")
        sumas_esperadas["bucles_no_dirigidos"] = 5

    grados = contar_grados(nodos, aristas)
    if nombre == "RetGraph":
        comprobar(all(grados["total"][nodo] == grados["entrada"][nodo]
                      + grados["salida"][nodo] + 2 * grados["bucles_no_dirigidos"][nodo]
                      for nodo in nodos), "RetGraph: incidencias de los bucles por nodo")

    frecuencias = {}
    resumen = []
    for serie, valores in grados.items():
        histograma = Counter(valores.values())
        n = sum(histograma.values())
        total = sum(k * f for k, f in histograma.items())
        comprobar(n == len(nodos), f"{nombre}/{serie}: frecuencia total")
        comprobar(total == sum(valores.values()) == sumas_esperadas[serie],
                  f"{nombre}/{serie}: suma de grados")
        media = Decimal(total) / n
        if serie in SERIES:
            contrastar_serie(nombre, serie, valores, histograma, media, tabla, informe)
        frecuencias[serie] = histograma
        resumen.append((serie, n, histograma[0], total, media, max(histograma)))
    return frecuencias, resumen


def contrastar_serie(nombre, serie, valores, histograma, media, tabla, informe):
    _, columna, fila = SERIES[serie]
    registro = informe["gephi"]["grado_total" if serie == "total" else columna]
    comprobar(isclose(float(media), registro, rel_tol=0, abs_tol=1e-12),
              f"{nombre}/{serie}: media del informe Gephi")

    filas = [fila]
    # Gephi muestra E/N en grafos dirigidos y el grado total en los demás.
    serie_gephi = "entrada" if tabla["Tipo"] == "Dirigido" else "total"
    if serie == serie_gephi:
        filas.append("Grado medio de Gephi")
    for fila in filas:
        publicada = numero(tabla[fila])
        comprobar(media.quantize(Decimal(1).scaleb(publicada.as_tuple().exponent)) == publicada,
                  f"{nombre}/{serie}: media de la fila «{fila}»")

    # RetGraph solo tiene columna de grado total en Gephi.
    if columna in informe["columnas"]:
        nativa = informe["columnas"][columna]
        serializados = {nodo: str(grado) for nodo, grado in valores.items()}
        huella = sha256(json.dumps(serializados, sort_keys=True).encode()).hexdigest()
        comprobar(huella == nativa["sha256"] and len(valores) == nativa["valores"]
                  and len(histograma) == nativa["distintos"],
                  f"{nombre}/{serie}: valores por nodo de la columna Gephi")


def exportar_csv(distribuciones):
    with (SALIDA / "distribuciones_grado.csv").open("w", encoding="utf-8", newline="") as archivo:
        escritor = csv.writer(archivo, lineterminator="\n")
        escritor.writerow(("grafo", "serie", "grado", "frecuencia", "proporcion"))
        for nombre, series in distribuciones.items():
            for serie, histograma in series.items():
                n = sum(histograma.values())
                for k in range(max(histograma) + 1):
                    frecuencia = histograma[k]
                    escritor.writerow((nombre, serie, k, frecuencia, f"{frecuencia / n:.12f}"))


def figura(nombre, frecuencias):
    burdeos, carbon, piedra = "#5c1d24", "#1f1c1a", "#685f59"
    estilo = {
        "font.family": "sans-serif",
        "font.sans-serif": ["Liberation Sans", "DejaVu Sans"],
        "text.color": carbon, "axes.labelcolor": carbon,
        "xtick.color": piedra, "ytick.color": piedra,
        "axes.edgecolor": "#b8a69e", "grid.color": "#e6ddd8",
    }
    series = [serie for serie in frecuencias if serie in SERIES]
    k_max = max(max(frecuencias[serie]) for serie in series)
    f_max = max(max(frecuencias[serie].values()) for serie in series)
    logaritmica = nombre in {"EuroSiSGenerale", "BoundaryCountries"}
    with rc_context(estilo):
        grafico = Figure(figsize=(7.1, 2.85 if len(series) == 1 else 6.4), facecolor="#faf7f5")
        FigureCanvasAgg(grafico)
        paneles = grafico.subplots(len(series), 1, sharex=True, sharey=True, squeeze=False)[:, 0]
        grafico.subplots_adjust(left=.133, right=.965, top=.755 if len(series) == 1 else .882,
                                bottom=.214 if len(series) == 1 else .088, hspace=.48)
        grafico.text(.133, .95 if len(series) == 1 else .958, nombre,
                     fontsize=19, weight="bold", color=burdeos, va="top")
        grafico.supylabel("Número de nodos", x=.032, y=.51, fontsize=11)
        for eje, serie in zip(paneles, series):
            histograma = frecuencias[serie]
            puntos = sorted(histograma.items())
            grados, recuentos = zip(*puntos)
            eje.set_facecolor("#faf7f5")
            eje.set_title(SERIES[serie][0],
                          loc="left", fontsize=11, weight="bold", color=burdeos, pad=5)
            eje.spines[["top", "right", "left"]].set_visible(False)
            eje.set_axisbelow(True)
            eje.grid(axis="y", linewidth=.7)
            eje.vlines(grados, 0, recuentos, color="#a87b80", linewidth=1)
            eje.scatter(grados, recuentos, color=burdeos, s=12, linewidths=0, zorder=3, clip_on=False)
            eje.tick_params(axis="both", labelsize=10, length=3)
            eje.xaxis.set_major_locator(MaxNLocator(nbins=8, integer=True))
            if logaritmica:
                eje.set_yscale("symlog", linthresh=1, linscale=.65)
                eje.yaxis.set_major_locator(FixedLocator([0, 1, 10, 100]))
                eje.yaxis.set_major_formatter(ScalarFormatter())
            else:
                eje.yaxis.set_major_locator(MaxNLocator(nbins=4, integer=True))
            eje.set_ylim(0, f_max * (1.45 if logaritmica else 1.12))
            eje.set_xlim(-max(.6, k_max * .025), k_max + max(.6, k_max * .025))
        paneles[-1].set_xlabel("Grado", fontsize=11)
        grafico.savefig(SALIDA / f"{nombre}.png", dpi=210)


def main():
    tabla = leer_tabla()
    informe = json.loads((METRICAS / "verificacion_metricas.json").read_text(encoding="utf-8"))
    comprobar(informe["reapertura_correcta"] and informe["metricas_contrastadas"],
              "Faltan comprobaciones de Gephi en el informe")
    comprobar(sha256_file(METRICAS / "grafos_t2_metricas.gephi") == informe["sha256_resultado"],
              "El proyecto Gephi no coincide con el verificado")

    distribuciones = {}
    print("Grafo / serie | Nodos | Con grado 0 | Suma | Media | Máximo")
    for nombre, archivo in GRAFOS_ORDEN:
        bruto = parse_gexf_raw(TEMA / "materiales" / archivo)
        frecuencias, resumen = contrastar(nombre, bruto, tabla[nombre], informe["grafos"][nombre])
        distribuciones[nombre] = frecuencias
        for serie, n, ceros, total, media, maximo in resumen:
            print(f"{nombre} / {serie} | {n} | {ceros} | {total} | {media:.6f} | {maximo}")

    exportar_csv(distribuciones)
    for nombre, frecuencias in distribuciones.items():
        figura(nombre, frecuencias)
    print("CSV y cuatro figuras generados. Contrastes correctos.")


if __name__ == "__main__":
    main()
