#!/usr/bin/env python3
"""Recuenta nodos, aristas, direcciones y pesos de grafos GEXF estáticos."""

import argparse
from collections import Counter
from decimal import Decimal
import hashlib
import io
import json
from pathlib import Path
import xml.etree.ElementTree as ET


def inspeccionar(archivo):
    contenido = archivo.read_bytes()
    xml = ET.parse(io.BytesIO(contenido)).getroot()
    grafo = xml.find("{*}graph")
    if xml.tag.rsplit("}", 1)[-1] != "gexf" or grafo is None:
        raise ValueError(f"{archivo.name}: falta el grafo GEXF")
    if grafo.get("mode", "static") != "static":
        raise ValueError(f"{archivo.name}: se requiere un grafo estático")

    nodos = grafo.findall("{*}nodes/{*}node")
    ids = {nodo.attrib["id"] for nodo in nodos}
    if len(ids) != len(nodos):
        raise ValueError(f"{archivo.name}: hay identificadores de nodo repetidos")

    aristas = grafo.findall("{*}edges/{*}edge")
    ids_aristas = [arista.attrib["id"] for arista in aristas if "id" in arista.attrib]
    if len(set(ids_aristas)) != len(ids_aristas):
        raise ValueError(f"{archivo.name}: hay identificadores de arista repetidos")

    direccion_predeterminada = grafo.get("defaultedgetype")
    direcciones = Counter()
    pares = Counter()
    pesos = set()
    conteo_pesos_explicitos = 0
    bucles = 0
    for arista in aristas:
        origen, destino = arista.attrib["source"], arista.attrib["target"]
        if origen not in ids or destino not in ids:
            raise ValueError(f"{archivo.name}: arista con un nodo ausente")
        direccion = arista.get("type", direccion_predeterminada or "undirected")
        if direccion not in {"directed", "undirected", "mutual"}:
            raise ValueError(f"{archivo.name}: dirección desconocida ({direccion})")
        if direccion in {"undirected", "mutual"}:
            origen, destino = sorted((origen, destino))
        peso = Decimal(arista.get("weight", "1"))
        if not peso.is_finite():
            raise ValueError(f"{archivo.name}: peso no finito")
        pesos.add(peso)
        conteo_pesos_explicitos += "weight" in arista.attrib
        direcciones[direccion] += 1
        pares[origen, destino, direccion] += 1
        bucles += origen == destino

    return {
        "archivo": archivo.name,
        "sha256": hashlib.sha256(contenido).hexdigest(),
        "version_gexf": xml.get("version"),
        "nodos": len(nodos),
        "aristas": len(aristas),
        "direccion_predeterminada": direccion_predeterminada,
        "aristas_por_direccion": dict(direcciones),
        "pesos_explicitos": conteo_pesos_explicitos,
        "pesos_distintos": len(pesos),
        "bucles": bucles,
        "pares_con_aristas_paralelas": sum(n > 1 for n in pares.values()),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archivos", metavar="grafo.gexf", nargs="+", type=Path)
    args = parser.parse_args()
    try:
        resultado = [inspeccionar(archivo) for archivo in args.archivos]
    except (OSError, ET.ParseError, KeyError, ArithmeticError, ValueError) as error:
        parser.exit(1, f"{error}\n")
    print(json.dumps(resultado, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
