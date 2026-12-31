"""Mide la latencia pareada del reranking, con el modelo ya cargado."""
from statistics import mean, median
from time import perf_counter

from experimento3 import REF, RRF, configure_cpu, inputs, output_arg, save


def summarize(rows):
    fields = rows[0]["top50"].keys()
    branches = {
        label: {field: {
            "media": mean(row[label][field] for row in rows),
            "mediana": median(row[label][field] for row in rows),
            "total": sum(row[label][field] for row in rows),
        } for field in fields}
        for label in ("top50", "top25")
    }
    for label, key in (("delta_pareado_s", "delta_s"),
                       ("ratio_pareado_top25_top50", "ratio_top25_top50"),
                       ("ahorro_pareado_pct", "ahorro_pct")):
        branches[label] = {
            "media": mean(row[key] for row in rows),
            "mediana": median(row[key] for row in rows),
        }
    return branches


def main():
    out = output_arg(__doc__)
    out.mkdir(parents=True, exist_ok=True)
    queries, corpus, _, runs = inputs()
    configure_cpu()
    from sentence_transformers import CrossEncoder

    start = perf_counter()
    model = CrossEncoder(str(REF / "modelo"), device="cpu", local_files_only=True)
    load_s = perf_counter() - start
    ids = sorted(queries)

    def measure(qid, depth):
        pairs = [(queries[qid].strip(), corpus[doc].strip()) for doc, _ in runs[RRF][qid][:depth]]
        start = perf_counter()
        model.predict(pairs, batch_size=32, show_progress_bar=False)
        seconds = perf_counter() - start
        # El recuento adicional se hace fuera del intervalo cronometrado.
        ids = model.tokenizer(
            [q for q, _ in pairs], [d for _, d in pairs],
            truncation=True, max_length=model.max_length,
        )["input_ids"]
        return {"total_s": seconds, "tokens_total": sum(map(len, ids))}

    warmup = ids[1]
    for depth in (50, 25):
        measure(warmup, depth)
    rows = []
    with (out / "latencia.log").open("w") as log:
        for index in range(0, 500, 25):
            qid = ids[index]
            order = (50, 25) if index // 25 % 2 == 0 else (25, 50)
            row = {"indice": index, "query_id": qid, "orden": list(order)}
            for depth in order:
                row[f"top{depth}"] = measure(qid, depth)
            t50, t25 = (row[label]["total_s"] for label in ("top50", "top25"))
            row.update(delta_s=t25 - t50, ratio_top25_top50=t25 / t50,
                       ahorro_pct=100 * (1 - t25 / t50))
            print(qid, f"top 50 {t50:.4f} s | top 25 {t25:.4f} s", file=log, flush=True)
            rows.append(row)
    save(out / "latencia.json", {
        "muestra": rows, "resumen": summarize(rows), "calentamiento_query_id": warmup,
        "carga_s": load_s, "configuracion": {
            "hilos_torch": 2, "hilos_interop": 1, "batch_size": 32, "max_length": model.max_length,
            "precision": "FP32", "dispositivo": "cpu",
        },
    })


if __name__ == "__main__":
    main()
