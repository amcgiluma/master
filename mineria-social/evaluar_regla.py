#!/usr/bin/env python3
"""Compara una regla de metadatos con una referencia JSONL congelada."""

import argparse
import csv
import hashlib
import json
from pathlib import Path


TAG_TO_CLASS = {
    "bug": "incidencia",
    "feature-request": "mejora",
    "support": "ayuda",
    "discussion": "debate",
}
CLASSES = tuple(TAG_TO_CLASS.values())
NO_TAG = "sin_etiqueta_de_intencion"
CONFLICT = "etiquetas_de_intencion_en_conflicto"
ABSTENTIONS = (NO_TAG, CONFLICT)


def evaluate(rows):
    matrix = {reference: dict.fromkeys(CLASSES, 0) for reference in CLASSES}
    abstentions = {reference: dict.fromkeys(ABSTENTIONS, 0) for reference in CLASSES}
    detail = []
    seen = set()

    for row in rows:
        post_id = row["id"]
        reference = row["etiqueta_referencia"]
        site_tags = row["etiquetas_fuente"]
        if type(post_id) is not int or post_id <= 0 or post_id in seen:
            raise ValueError(f"ID de publicación inválido o duplicado: {post_id!r}")
        if reference not in CLASSES:
            raise ValueError(f"Clase de referencia desconocida en {post_id}: {reference!r}")
        if not isinstance(site_tags, list) or not all(isinstance(t, str) for t in site_tags):
            raise ValueError(f"etiquetas_fuente debe ser una lista de texto en {post_id}")

        seen.add(post_id)
        matched = sorted(TAG_TO_CLASS.keys() & set(site_tags))
        predicted = None
        if len(matched) == 1:
            predicted = TAG_TO_CLASS[matched[0]]
            matrix[reference][predicted] += 1
            outcome = "coincidencia" if reference == predicted else "discrepancia"
        else:
            outcome = CONFLICT if matched else NO_TAG
            abstentions[reference][outcome] += 1

        detail.append({
            "id": post_id,
            "referencia": reference,
            "regla": predicted,
            "etiquetas_de_intencion": "|".join(matched),
            "resultado": outcome,
        })

    row_totals = {label: sum(matrix[label].values()) for label in CLASSES}
    column_totals = {
        label: sum(row[label] for row in matrix.values()) for label in CLASSES
    }
    paired = sum(row_totals.values())
    agreement = sum(matrix[label][label] for label in CLASSES)
    expected_numerator = sum(row_totals[label] * column_totals[label] for label in CLASSES)
    kappa_denominator = paired**2 - expected_numerator
    abstention_counts = {
        reason: sum(row[reason] for row in abstentions.values()) for reason in ABSTENTIONS
    }
    reference_counts = {
        label: row_totals[label] + sum(abstentions[label].values()) for label in CLASSES
    }
    return {
        "total": len(rows),
        "clases": CLASSES,
        "regla": TAG_TO_CLASS,
        "recuento_referencia": reference_counts,
        "casos_pareados": paired,
        "cobertura": paired / len(rows) if rows else None,
        "coincidencias": agreement,
        "discrepancias": paired - agreement,
        "acuerdo_observado_pareado": agreement / paired if paired else None,
        "acuerdo_esperado_pareado": expected_numerator / paired**2 if paired else None,
        "kappa_cohen_pareada": (
            (agreement * paired - expected_numerator) / kappa_denominator
            if kappa_denominator else None
        ),
        "matriz_referencia_filas_regla_columnas": matrix,
        "abstenciones": abstention_counts,
        "abstenciones_por_clase_de_referencia": abstentions,
    }, detail


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("referencia", type=Path)
    parser.add_argument("--sha256", required=True, help="SHA-256 fijado al congelar el JSONL")
    parser.add_argument("--filas", type=int, default=50, help="Número de filas esperado")
    parser.add_argument("--detalle", type=Path, help="Ruta opcional para el CSV por publicación")
    args = parser.parse_args()

    try:
        source = args.referencia.read_bytes()
        checksum = hashlib.sha256(source).hexdigest()
        if checksum != args.sha256.lower():
            raise ValueError(f"El SHA-256 de la referencia no coincide: {checksum}")
        rows = [json.loads(line) for line in source.decode("utf-8").splitlines()]
        if args.filas < 1 or len(rows) != args.filas:
            raise ValueError(f"Se esperaban {args.filas} filas y se encontraron {len(rows)}")
        if args.detalle and args.detalle.resolve() == args.referencia.resolve():
            raise ValueError("El CSV debe tener una ruta distinta de la referencia")
        summary, detail = evaluate(rows)
        if args.detalle:
            with args.detalle.open("w", encoding="utf-8", newline="") as output:
                writer = csv.DictWriter(output, fieldnames=detail[0], lineterminator="\n")
                writer.writeheader()
                writer.writerows(detail)
    except (OSError, KeyError, TypeError, ValueError) as error:
        parser.exit(2, f"{error}\n")

    summary["referencia_sha256"] = checksum
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
