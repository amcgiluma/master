"""Compara dos profundidades de reranking sobre el mismo ranking RRF."""
import argparse
import csv
import fcntl
import hashlib
import json
import math
from importlib.metadata import version
import subprocess
import sys
from pathlib import Path
from statistics import median
from time import perf_counter

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "T2_recuperacion_semantica.ipynb").is_file())
SCRIPTS = ROOT / "scripts/publicable"
sys.path.insert(0, str(SCRIPTS))
from experimento2 import MODEL, REVISION, digest, read_rows, read_run, save
from reranking import rerank_blocks

EVIDENCE = ROOT / "evidencias"
REF = EVIDENCE / "reranking"
DATA = ROOT.parent / "T1/materiales/AII/2026-2027/Corpus-IR"
RRF, TOP50, TOP25 = "RRF 1:1", "Final top 50", "Final top 25"
PATHS = {label: EVIDENCE / "e5" / f"{name}_top100.csv"
         for label, name in (("BM25", "bm25"), ("E5", "e5"), (RRF, "rrf"))}
PATHS[TOP50] = REF / "ranking_por_etapas.csv"


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def inputs():
    manifest = load(EVIDENCE / "e5/comparacion-rrf.json")
    expected = {DATA / name: value for name, value in manifest["datos_sha256"].items()}
    for label, key in (("BM25", "bm25"), ("E5", "e5"), (RRF, "rrf")):
        expected[PATHS[label]] = manifest["rankings"][key]["sha256"]
    expected[PATHS[TOP50]] = "5e7315ccf9918988878fc580d548cf34d104876e8fda2c38cdb621e4335cfa81"
    subprocess.run(["sha256sum", "-c", str(REF / "modelo.sha256")], cwd=ROOT, check=True)
    for path, sha in expected.items():
        assert digest(path) == sha, path
    queries = {r["query_id"]: r["text"] for r in read_rows(DATA / "queries_dev.jsonl")}
    corpus = {r["doc_id"]: "\n".join(filter(None, (r["title"], r["text"])))
              for r in read_rows(DATA / "corpus.jsonl")}
    with (DATA / "qrels_dev.tsv").open() as source:
        rows = list(csv.DictReader(source, delimiter="\t"))
    gold = {r["query_id"]: r["doc_id"] for r in rows}
    assert len(rows) == len(gold) == len(queries) == 500 and gold.keys() == queries.keys()
    assert all(r["relevance"] == "1" for r in rows)
    return queries, corpus, gold, {label: read_run(path) for label, path in PATHS.items()}


def configure_cpu():
    import torch

    torch.set_num_threads(2)
    torch.set_num_interop_threads(1)


def encoder():
    from sentence_transformers import CrossEncoder

    return CrossEncoder(str(REF / "modelo"), device="cpu", local_files_only=True)


def output_arg(description):
    parser = argparse.ArgumentParser(description=description)
    local = Path(__file__).resolve().parent.parent
    default = local if local.name == "trabajo" else EVIDENCE / "experimento3"
    parser.add_argument("--output", type=Path, default=default)
    return parser.parse_args().output.resolve()


def write_ranking(path, ranking, original_path):
    with original_path.open(newline="") as source:
        original = {(row["query_id"], int(row["rank"])): row["score"] for row in csv.DictReader(source)}
    temporary = path.with_suffix(".tmp")
    with temporary.open("w", newline="") as target:
        writer = csv.writer(target)
        writer.writerow(["query_id", "doc_id", "rank", "score", "etapa"])
        for qid, rows in ranking.items():
            for rank, (doc, score) in enumerate(rows, 1):
                if rank <= 25:
                    writer.writerow([qid, doc, rank, score, "cross-encoder"])
                else:
                    writer.writerow([qid, doc, rank, original[qid, rank], "RRF"])
    temporary.replace(path)


def ranked(rows):
    return sorted(rows, key=lambda row: (-row[1], row[0]))


def artifact_key(path, output_dir):
    if path.is_relative_to(ROOT.parent):
        return path.relative_to(ROOT.parent).as_posix()
    return (Path("salida") / path.relative_to(output_dir)).as_posix()


def read_block(directory, offset, keys, queries, corpus, artifacts, output_dir):
    pairs = [(queries[q].strip(), corpus[d].strip()) for q, d in keys]
    identity = hashlib.sha256(json.dumps(
        [MODEL, REVISION, "torch-fp32-v1", keys, pairs], ensure_ascii=False
    ).encode()).hexdigest()
    path = directory / f"{offset:04d}-{identity}.json"
    artifacts[artifact_key(path, output_dir)] = digest(path)
    entry = load(path)
    assert entry["identity"] == identity and len(entry["scores"]) == len(keys)
    assert all(map(math.isfinite, entry["scores"])) and 0 < entry["seconds"] < math.inf
    return dict(zip(keys, entry["scores"], strict=True)), entry["seconds"]


def changes(before, after, ids, cutoff):
    bounds = [(q, min(before[q], cutoff + 1), min(after[q], cutoff + 1)) for q in ids]
    groups = {
        "ganan": [q for q, a, b in bounds if b < a],
        "pierden": [q for q, a, b in bounds if b > a],
        "empatan": [q for q, a, b in bounds if b == a],
        "entran": [q for q, a, b in bounds if b <= cutoff < a],
        "salen": [q for q, a, b in bounds if a <= cutoff < b],
    }
    return {"recuentos": {key: len(value) for key, value in groups.items()}, "consultas": groups}


def analyze(out):
    out = out.resolve()
    queries, corpus, gold, runs = inputs()
    ids = sorted(gold)
    final_path = out / "final_top25.csv"
    runs[TOP25] = read_run(final_path)
    with PATHS[RRF].open(newline="") as source:
        original = {(r["query_id"], r["rank"]): r["score"] for r in csv.DictReader(source)}
    with final_path.open(newline="") as source:
        for row in csv.DictReader(source):
            assert row["etapa"] == ("cross-encoder" if int(row["rank"]) <= 25 else "RRF")
            if int(row["rank"]) > 25:
                assert row["score"] == original[row["query_id"], row["rank"]]

    model_files = [ROOT / line.split(maxsplit=1)[1]
                   for line in (REF / "modelo.sha256").read_text().splitlines()]
    sources = [*PATHS.values(), DATA / "corpus.jsonl", DATA / "queries_dev.jsonl",
               DATA / "qrels_dev.tsv", PATHS[RRF].parent / "comparacion-rrf.json",
               REF / "modelo.sha256", REF / "tiempos.json", *model_files,
               ROOT / "scripts/publicable/reranking.py", ROOT / "scripts/publicable/experimento2.py"]
    artifacts = {str(path.relative_to(ROOT.parent)): digest(path) for path in sources}
    calculation = load(out / "calculo.json")
    reference = load(REF / "tiempos.json")
    errors, ties, different_orders, sample, timings = [], {}, [], [], []
    for offset in range(0, 500, 10):
        block = ids[offset:offset + 10]
        keys = [(q, d) for q in block for d, _ in runs[RRF][q][:50]]
        subset = [(q, d) for q in block for d, _ in runs[RRF][q][:25]]
        ref, seconds50 = read_block(REF / "lotes", offset, keys, queries, corpus, artifacts, out)
        new, seconds25 = read_block(out / "lotes", offset, subset, queries, corpus, artifacts, out)
        assert reference["lotes"][offset // 10] == {"start": offset, "pairs": 500, "seconds": seconds50}
        timings.append({"start": offset, "pairs": 250, "seconds": seconds25})
        errors.extend(abs(new[key] - ref[key]) for key in subset)
        if offset % 50 == 0:
            sample.extend((key, new[key]) for key in subset[::125])
        for q in block:
            base, old, final = (runs[label][q] for label in (RRF, TOP50, TOP25))
            assert final[25:] == base[25:]
            assert {d for d, _ in final[:25]} == {d for d, _ in base[:25]}
            assert {d for d, _ in final[:50]} == {d for d, _ in base[:50]} == {d for d, _ in old[:50]}
            assert old[:50] == ranked((d, ref[q, d]) for d, _ in base[:50])
            assert final[:25] == ranked((d, new[q, d]) for d, _ in base[:25])
            expected = ranked((d, ref[q, d]) for d, _ in base[:25])
            if [d for d, _ in expected] != [d for d, _ in final[:25]]:
                different_orders.append(q)
            for label, top in (("referencia", expected), ("top25", final[:25])):
                duplicates = sorted({s for _, s in top if sum(v == s for _, v in top) > 1})
                if duplicates:
                    ties.setdefault(q, {})[label] = duplicates
    assert len(list((out / "lotes").glob("*.json"))) == len(timings) == 50
    assert calculation["lotes"] == timings and 0 < calculation["carga_s"] < math.inf
    assert len(errors) == 12500 and max(errors) <= 1e-4

    positions = {label: {qid: next((i for i, (doc, _) in enumerate(run[qid], 1)
                                   if doc == gold[qid]), 101) for qid in ids}
                 for label, run in runs.items()}
    quality, counts = {}, {}
    for label in (RRF, TOP50, TOP25):
        ranks = list(positions[label].values())
        quality[label] = {
            "ndcg_at_10": math.fsum(1 / math.log2(rank + 1) if rank <= 10 else 0 for rank in ranks) / 500,
            "mrr_at_10": math.fsum(1 / rank if rank <= 10 else 0 for rank in ranks) / 500,
            "recall_at_50": sum(rank <= 50 for rank in ranks) / 500,
        }
        counts[label] = {f"top{k}": sum(r <= k for r in ranks) for k in (1, 10, 25, 50, 100)}
        counts[label]["fuera_top100"] = 500 - counts[label]["top100"]
        assert quality[label]["recall_at_50"] == 0.978
    deltas = {key: value - quality[TOP50][key] for key, value in quality[TOP25].items()}
    ndcg_ref = quality[TOP50]["ndcg_at_10"]
    ndcg_top25 = quality[TOP25]["ndcg_at_10"]
    threshold = ndcg_ref - 0.01
    frozen = [qid for qid in ids if 26 <= positions[RRF][qid] <= 50]
    assert all(positions[TOP25][qid] == positions[RRF][qid] for qid in frozen)
    comparisons = {label: {f"top{k}": changes(positions[label], positions[TOP25], ids, k)
                           for k in (10, 25, 100)} for label in (RRF, TOP50)}
    total = sum(row["seconds"] for row in timings)
    total50 = reference["reranking_s"]
    assert sum(row["seconds"] for row in reference["lotes"]) == total50
    results = {
        "configuracion": {
            "modelo": MODEL, "revision": REVISION, "precision": "FP32", "dispositivo": "cpu",
            "hilos_torch": 2, "hilos_interop": 1, "batch_size": 32, "max_length": 512,
            "consultas_por_lote": 10, "torch": version("torch"),
            "transformers": version("transformers"),
            "sentence_transformers": version("sentence-transformers"),
        },
        "calidad": quality, "recuentos": counts, "deltas": deltas,
        "umbral": {"ndcg_ref": ndcg_ref, "umbral_exacto": threshold, "ndcg_top25": ndcg_top25,
                   "delta_ndcg": deltas["ndcg_at_10"], "margen_sobre_umbral": ndcg_top25 - threshold,
                   "cumple_umbral_perdida_max_0_01": ndcg_top25 >= threshold},
        "relevantes_rrf_top50": {"1_25": counts[RRF]["top25"], "26_50": len(frozen),
                                "consultas_con_puesto_congelado": frozen},
        "cambios_puesto": {label: {k: v["recuentos"] for k, v in group.items()}
                           for label, group in comparisons.items()},
        "invariantes": {"top25": 500, "puestos_26_100": 500, "conjuntos_top50": 500,
                        "recall_at_50": 0.978, "delta_recall_at_50": 0.0},
        "logits": {"pares": len(errors), "error_max_abs_fp32": max(errors),
                   "orden_top25_coincide": not different_orders,
                   "consultas_con_orden_distinto": different_orders, "empates": ties},
        "reranking": {"pares_top25": 12500, "pares_top50": 25000, "reduccion_pares_pct": 50,
                      "carga_s": calculation["carga_s"], "carga_ref_s": reference["carga_esta_ejecucion_s"],
                      "reranking_s": total, "reranking_ref_s": total50,
                      "media_s_por_consulta": total / 500,
                      "mediana_s_por_consulta_estimada_por_lote": median(r["seconds"] / 10 for r in timings),
                      "media_ref_s_por_consulta": total50 / 500,
                      "mediana_ref_s_por_consulta_estimada_por_lote": median(r["seconds"] / 10 for r in reference["lotes"]),
                      "lotes": [dict(row, media_s_por_consulta=row["seconds"] / 10) for row in timings]},
    }
    # Recalcula desde los rankings y comprueba cualquier resultado ya escrito.
    for name, payload in (("resultados.json", results), ("puestos.json", dict(positions, cambios=comparisons))):
        path = out / name
        if path.exists():
            assert load(path) == payload, path
        else:
            save(path, payload)

    return results, artifacts, sample, queries, corpus, runs, ids


def main():
    out = output_arg(__doc__)
    out.mkdir(parents=True, exist_ok=True)
    queries, corpus, gold, runs = inputs()
    configure_cpu()
    with (out / "calculo.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        from sentence_transformers import CrossEncoder

        load_path = out / "carga.json"

        def load_model():
            start = perf_counter()
            model = CrossEncoder(str(REF / "modelo"), device="cpu", local_files_only=True)
            save(load_path, {"carga_s": perf_counter() - start})
            return model

        ranking, timings, load_s = rerank_blocks(
            runs[RRF], queries, corpus, out / "lotes", MODEL, REVISION, load_model, depth=25
        )
        if load_s == 0:
            load_s = load(load_path if load_path.exists() else out / "calculo.json")["carga_s"]
        save(out / "calculo.json", {"carga_s": load_s, "lotes": timings})
        write_ranking(out / "final_top25.csv", ranking, PATHS[RRF])
        analyze(out)


if __name__ == "__main__":
    main()
