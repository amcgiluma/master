#!/usr/bin/env python3
"""Aplica las exclusiones de la auditoría y divide el corpus por clase."""

import argparse
from collections import Counter
import csv
import json
from pathlib import Path
import random
from tempfile import TemporaryDirectory

from evaluar_regla import CLASSES
from recolectar import reference_ids, write_jsonl


def read_exclusions(path):
    with path.open(encoding="utf-8", newline="") as file:
        entries = list(csv.DictReader(file))
    ids = {int(row["id"]) for row in entries}
    if len(ids) != len(entries) or any(not row["motivo"].strip() for row in entries):
        raise ValueError("Cada exclusión debe aportar un ID único y un motivo.")
    return ids


def split(rows, seed):
    groups = {label: [] for label in CLASSES}
    for row in sorted(rows, key=lambda row: row["id"]):
        groups[row["etiqueta_regla"]].append(row)

    # Asigna el 20 % redondeado al entero más cercano por restos mayores.
    quotas = {label: divmod(len(group), 5) for label, group in groups.items()}
    remaining = (len(rows) + 2) // 5 - sum(base for base, _ in quotas.values())
    priority = sorted(CLASSES, key=lambda label: -quotas[label][1])
    extra = set(priority[:remaining])
    rng = random.Random(seed)
    train, test = [], []
    for label, group in groups.items():
        count = quotas[label][0] + (label in extra)
        if not 0 < count < len(group):
            raise ValueError(f"La clase {label} no puede estar presente en ambas particiones.")
        rng.shuffle(group)
        test.extend(group[:count])
        train.extend(group[count:])
    rng.shuffle(train)
    rng.shuffle(test)
    return train, test


def write_counts(path, field, groups, rows, train, test):
    train_counts = Counter(row[field] for row in train)
    test_counts = Counter(row[field] for row in test)
    source_counts = Counter(row[field] for row in rows)
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow([field, "antes_auditoria", "excluidas", "total", "entrenamiento", "evaluacion"])
        for group in groups:
            total = train_counts[group] + test_counts[group]
            writer.writerow([group, source_counts[group], source_counts[group] - total,
                             total, train_counts[group], test_counts[group]])
        writer.writerow(["total", len(rows), len(rows) - len(train) - len(test),
                         len(train) + len(test), len(train), len(test)])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--filtrado", required=True, type=Path)
    parser.add_argument("--referencia", required=True, type=Path)
    parser.add_argument("--sha256", required=True, help="SHA-256 de la referencia congelada.")
    parser.add_argument("--exclusiones", required=True, type=Path, help="CSV con columnas id y motivo.")
    parser.add_argument("--semilla", required=True, type=int)
    parser.add_argument("--salida", required=True, type=Path)
    args = parser.parse_args()
    if args.salida.exists():
        parser.error("El directorio de salida ya existe.")

    ref = reference_ids(args.referencia, args.sha256)
    excluded = read_exclusions(args.exclusiones)
    with args.filtrado.open(encoding="utf-8") as file:
        rows = [json.loads(line) for line in file]
    ids = {row["id"] for row in rows}
    if len(ids) != len(rows) or any(type(pid) is not int or pid <= 0 for pid in ids) or ids & ref:
        raise ValueError("El corpus contiene IDs no válidos, duplicados o presentes en la referencia.")
    if not excluded <= ids:
        raise ValueError("Hay exclusiones que no corresponden al corpus de entrada.")
    if {row["etiqueta_regla"] for row in rows} != set(CLASSES):
        raise ValueError("El corpus debe contener las cuatro clases previstas.")
    audited = [row for row in rows if row["id"] not in excluded]
    if len(audited) < 1000:
        raise ValueError("El corpus auditado no alcanza el mínimo de 1.000 publicaciones.")
    train, test = split(audited, args.semilla)
    train_ids = {row["id"] for row in train}
    test_ids = {row["id"] for row in test}
    if train_ids & test_ids or (train_ids | test_ids) != ids - excluded:
        raise ValueError("La partición no cubre exactamente el corpus auditado.")

    args.salida.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=args.salida.parent) as temp:
        stage = Path(temp)
        write_jsonl(stage / "filtrado-auditado.jsonl", audited)
        write_jsonl(stage / "entrenamiento.jsonl", train)
        write_jsonl(stage / "evaluacion.jsonl", test)
        write_counts(stage / "recuento-clases.csv", "etiqueta_regla", CLASSES, rows, train, test)
        windows = sorted({row["ventana"] for row in rows})
        write_counts(stage / "recuento-ventanas.csv", "ventana", windows, rows, train, test)
        stage.rename(args.salida)


if __name__ == "__main__":
    main()
