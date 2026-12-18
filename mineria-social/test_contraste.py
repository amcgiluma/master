import csv
import hashlib
import io
import unittest

from contraste import FIELDS, compare


class ContrastTest(unittest.TestCase):
    def setUp(self):
        self.reference = [
            dict(id=n, titulo=f"Caso ficticio {n}", texto="Texto,\nde prueba",
                 etiqueta_referencia="incidencia", etiquetas_fuente=["bug"])
            for n in range(1, 51)
        ]
        self.reference[0]["etiquetas_fuente"] = []
        self.reference[1]["etiquetas_fuente"] = ["bug", "support"]
        ordered = sorted(self.reference, key=lambda row: hashlib.sha256(
            f"prueba/{row['id']}".encode()).digest())
        self.rows = [[n, row["titulo"], row["texto"],
                      "ayuda" if row["id"] == 3 else "incidencia", ""]
                     for n, row in enumerate(ordered, 1)]

    def run_compare(self):
        sheet = io.StringIO(newline="")
        writer = csv.writer(sheet)
        writer.writerow(FIELDS)
        writer.writerows(reversed(self.rows))
        sheet.seek(0)
        return compare(self.reference, sheet, "prueba")

    def test_metrics(self):
        count, result = self.run_compare()
        self.assertEqual(count, 50)
        self.assertEqual(result["humana_vs_provisional"]["discrepancias"], 1)
        rule = result["humana_vs_regla"]
        self.assertEqual(rule["cobertura"], 48 / 50)
        self.assertEqual(rule["acuerdo_observado_pareado"], 47 / 48)
        self.assertEqual(rule["kappa_cohen_pareada"], 0)
        self.assertEqual(sorted(rule["abstenciones"].values()), [1, 1])

    def test_pending(self):
        self.rows[0][3] = ""
        self.assertEqual(self.run_compare(), (49, None))

    def test_duplicate(self):
        self.rows[1][0] = 1
        with self.assertRaises(ValueError):
            self.run_compare()

    def test_text_mismatch(self):
        self.rows[0][2] = "Otro texto"
        with self.assertRaises(ValueError):
            self.run_compare()

    def test_invalid_label(self):
        self.rows[0][3] = "inventada"
        with self.assertRaises(ValueError):
            self.run_compare()
