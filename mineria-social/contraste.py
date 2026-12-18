"""Actualiza el informe privado tras recibir las 50 decisiones humanas."""
import argparse
import csv
import hashlib
import io
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from evaluar_regla import CLASSES, TAG_TO_CLASS, evaluate

FIELDS = ["Caso", "Título", "Texto", "Clase humana", "Justificación"]
TOTAL = 50


def compare(reference, sheet, salt):
    if len(reference) != TOTAL:
        raise ValueError("La referencia debe tener 50 filas.")
    baseline, _ = evaluate(reference)
    ordered = sorted(reference, key=lambda row: hashlib.sha256(
        f"{salt}/{row['id']}".encode()).digest())
    reader = csv.DictReader(sheet, strict=True)
    if reader.fieldnames != FIELDS:
        raise ValueError("Cabecera incorrecta.")
    cases = {}
    for row in reader:
        key = row["Caso"]
        if None in row or None in row.values() or key in cases:
            raise ValueError("Fila inválida o caso duplicado.")
        cases[key] = row
    if cases.keys() != {str(n) for n in range(1, TOTAL + 1)}:
        raise ValueError("Se requieren los casos del 1 al 50.")

    labels = []
    for n, source in enumerate(ordered, 1):
        row = cases[str(n)]
        for field, key in (("Título", "titulo"), ("Texto", "texto")):
            if row[field].replace("\r\n", "\n") != source[key].replace("\r\n", "\n"):
                raise ValueError(f"Título o texto modificado en caso {n}.")
        label = row["Clase humana"].strip().casefold()
        if label and label not in CLASSES:
            raise ValueError(f"Clase humana desconocida en caso {n}.")
        labels.append(label)
    completed = sum(bool(label) for label in labels)
    if completed < TOTAL:
        return completed, None

    humans = [dict(row, etiqueta_referencia=label)
              for row, label in zip(ordered, labels)]
    rule_stats, rule_detail = evaluate(humans)
    # Representa cada clase provisional con su etiqueta equivalente para
    # calcular la matriz y κ con el mismo evaluador.
    tags = {label: tag for tag, label in TAG_TO_CLASS.items()}
    paired = [dict(row, etiquetas_fuente=[tags[old["etiqueta_referencia"]]])
              for row, old in zip(humans, ordered)]
    paired_stats, _ = evaluate(paired)
    details = []
    for n, (old, label, rule) in enumerate(zip(ordered, labels, rule_detail), 1):
        details.append(dict(caso=n, humana=label, provisional=old["etiqueta_referencia"],
                            regla=rule["regla"], resultado_regla=rule["resultado"],
                            discrepa_de_provisional=label != old["etiqueta_referencia"]))
    return completed, {
        "provisional_vs_regla": baseline,
        "humana_vs_regla": rule_stats,
        "humana_vs_provisional": {
            out: paired_stats[key] for out, key in (
                ("casos_pareados", "casos_pareados"),
                ("coincidencias", "coincidencias"),
                ("discrepancias", "discrepancias"),
                ("acuerdo_observado", "acuerdo_observado_pareado"),
                ("acuerdo_esperado", "acuerdo_esperado_pareado"),
                ("kappa_cohen", "kappa_cohen_pareada"),
                ("matriz_humana_filas_provisional_columnas", "matriz_referencia_filas_regla_columnas"),
            )
        },
        "casos": details,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("referencia", type=Path)
    parser.add_argument("decisiones", type=Path)
    parser.add_argument("--semilla-orden", required=True)
    parser.add_argument("--sha256", required=True)
    args = parser.parse_args()
    output = Path(__file__).resolve().with_name("discrepancias-privado.json")
    try:
        if any(p.resolve() == output.resolve() for p in (args.referencia, args.decisiones)):
            raise ValueError("La salida debe ser distinta de las entradas.")
        source = args.referencia.read_bytes()
        if hashlib.sha256(source).hexdigest() != args.sha256.lower():
            raise ValueError("Huella de referencia incorrecta.")
        reference = [json.loads(line) for line in source.decode().splitlines()]
        decisions = args.decisiones.read_bytes()
        with io.StringIO(decisions.decode("utf-8-sig"), newline="") as sheet:
            count, report = compare(reference, sheet, args.semilla_orden)
        print(f"Decisiones humanas válidas: {count}/{TOTAL}")
        if report is None:
            return
        report["sha256_referencia"] = args.sha256.lower()
        report["sha256_decisiones"] = hashlib.sha256(decisions).hexdigest()
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=output.parent,
                                delete=False) as staged:
            temp = Path(staged.name)
            try:
                json.dump(report, staged, indent=2, ensure_ascii=False)
                staged.close()
                os.replace(temp, output)
            finally:
                temp.unlink(missing_ok=True)
    except (OSError, ValueError, TypeError, KeyError, csv.Error):
        parser.exit(2, "Entradas o salida inválidas. Comprueba rutas, huella y formato.\n")


if __name__ == "__main__":
    main()
