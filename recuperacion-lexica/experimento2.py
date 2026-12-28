"""Contraste pareado de RRF 1:1 y 1:2 (peso doble para E5) con reranking top 50."""
import csv
import hashlib
import json
import math
import platform
from importlib.metadata import version
from pathlib import Path
from statistics import mean, median
from time import perf_counter

MODEL = "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1"
REVISION = "1427fd652930e4ba29e8149678df786c240d8825"
RRF_K = 60
TOP_K = 100
RERANK_DEPTH = 50
WEIGHTS_BASE = (1.0, 1.0)
WEIGHTS_VARIANT = (1.0, 2.0)


def digest(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def read_rows(path):
    with path.open(encoding="utf-8") as source:
        return [json.loads(line) for line in source if line.strip()]


def read_run(path):
    run = {}
    with path.open(newline="", encoding="utf-8") as source:
        for row in csv.DictReader(source):
            entries = run.setdefault(row["query_id"], [])
            rank, score = int(row["rank"]), float(row["score"])
            assert rank == len(entries) + 1 and math.isfinite(score)
            entries.append((row["doc_id"], score))
    assert len(run) == 500
    assert all(len({doc for doc, _ in rows}) == len(rows) == TOP_K for rows in run.values())
    return run


def save(path, data):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def write_run(path, run, final=False):
    temporary = path.with_suffix(".tmp")
    with temporary.open("w", newline="", encoding="utf-8") as out:
        writer = csv.writer(out)
        writer.writerow(["query_id", "doc_id", "rank", "score"] + (["etapa"] if final else []))
        for qid in sorted(run):
            for rank, (doc, score) in enumerate(run[qid], 1):
                stage = ["cross-encoder" if rank <= RERANK_DEPTH else "RRF"] if final else []
                writer.writerow([qid, doc, rank, score] + stage)
    temporary.replace(path)


def rrf_weighted_fuse(rankings, weights, *, rrf_k=RRF_K, top_k=TOP_K):
    """Fusiona listas de IDs o pares (ID, score) ponderando cada lista.

    Cada lista aporta weight / (rrf_k + rank) usando el rango 1-indexado de
    la primera aparición de cada documento. Desempate por doc_id ascendente.
    """
    assert len(rankings) == len(weights)
    totals = {}
    for ranking, weight in zip(rankings, weights, strict=True):
        first_rank = {}
        for rank, item in enumerate(ranking, start=1):
            doc_id = item if isinstance(item, str) else str(item[0])
            first_rank.setdefault(doc_id, rank)
        for doc_id, rank in first_rank.items():
            totals[doc_id] = totals.get(doc_id, 0.0) + weight / (rrf_k + rank)
    return sorted(totals.items(), key=lambda result: (-result[1], result[0]))[:top_k]


def measure_fusion(bm25, dense, qids, *, rounds=10):
    """Mide el tiempo de fusión RRF 1:1 y 1:2 alternando el orden por ronda."""
    # Calentamiento sobre las 500 consultas en ambas variantes.
    for qid in qids:
        rrf_weighted_fuse([bm25[qid], dense[qid]], WEIGHTS_BASE)
        rrf_weighted_fuse([bm25[qid], dense[qid]], WEIGHTS_VARIANT)

    variants = [("rrf_1_1", WEIGHTS_BASE), ("rrf_1_2", WEIGHTS_VARIANT)]
    runs = {}
    round_totals = {"rrf_1_1": [], "rrf_1_2": []}
    per_query_rounds = {"rrf_1_1": {qid: [] for qid in qids},
                        "rrf_1_2": {qid: [] for qid in qids}}

    for idx in range(rounds):
        order = variants if idx % 2 == 0 else list(reversed(variants))
        for name, weights in order:
            t_round = perf_counter()
            merged = {}
            for qid in qids:
                t0 = perf_counter()
                merged[qid] = rrf_weighted_fuse([bm25[qid], dense[qid]], weights)
                per_query_rounds[name][qid].append(perf_counter() - t0)
            round_totals[name].append(perf_counter() - t_round)
            if name not in runs:
                runs[name] = merged
            else:
                assert runs[name] == merged

    def summarize(name):
        totals = round_totals[name]
        per_q_medians = [median(per_query_rounds[name][qid]) for qid in qids]
        return {
            "rondas": rounds,
            "rondas_total_s": totals,
            "total_500_mediana_s": median(totals),
            "total_500_media_s": mean(totals),
            "por_consulta_media_ms": (mean(totals) / len(qids)) * 1000.0,
            "por_consulta_mediana_rondas_ms": (median(totals) / len(qids)) * 1000.0,
            "por_consulta_mediana_directa_ms": median(per_q_medians) * 1000.0,
        }

    paired_deltas_ms = [
        (r2 - r1) / len(qids) * 1000.0
        for r1, r2 in zip(round_totals["rrf_1_1"], round_totals["rrf_1_2"], strict=True)
    ]
    timing = {
        "rrf_1_1": summarize("rrf_1_1"),
        "rrf_1_2": summarize("rrf_1_2"),
        "delta_por_consulta_mediana_ms": median(paired_deltas_ms),
    }
    return runs["rrf_1_1"], runs["rrf_1_2"], timing


def identity(keys, pairs):
    return hashlib.sha256(json.dumps(
        [MODEL, REVISION, "torch-fp32-v1", keys, pairs], ensure_ascii=False
    ).encode()).hexdigest()


def rerank_variant(old, new, queries, corpus, reference, blocks):
    def texts(keys):
        return [(queries[qid].strip(), corpus[doc].strip()) for qid, doc in keys]

    qids = sorted(queries)
    logits = {}
    original_seconds = 0.0
    t0 = perf_counter()
    for offset in range(0, len(qids), 10):
        keys = [(qid, doc) for qid in qids[offset:offset + 10] for doc, _ in old[qid][:RERANK_DEPTH]]
        signature = identity(keys, texts(keys))
        entry = json.loads((reference / "lotes" / f"{offset:04d}-{signature}.json").read_text(encoding="utf-8"))
        assert entry["identity"] == signature
        assert len(entry["scores"]) == len(keys)
        assert all(math.isfinite(x) for x in entry["scores"])
        logits.update(zip(keys, entry["scores"], strict=True))
        original_seconds += entry["seconds"]
    cache_seconds = perf_counter() - t0

    missing = {}
    for qid in qids:
        keys = [(qid, doc) for doc, _ in new[qid][:RERANK_DEPTH] if (qid, doc) not in logits]
        if keys:
            missing[qid] = keys
    count = sum(map(len, missing.values()))
    reused = len(qids) * RERANK_DEPTH - count
    print(f"Pares nuevos: {count}; pares reutilizados: {reused}", flush=True)

    import torch
    from sentence_transformers import CrossEncoder

    torch.set_num_threads(2)
    encoder = None
    load_seconds = 0.0
    measured, cached = {}, {}
    spot_check_error = None
    blocks.mkdir(parents=True, exist_ok=True)

    for offset in range(0, len(qids), 10):
        block = qids[offset:offset + 10]
        keys = [key for qid in block for key in missing.get(qid, [])]
        if not keys:
            continue
        pairs = texts(keys)
        signature = identity(keys, pairs)
        path = blocks / f"{offset:04d}-{signature}.json"
        if path.exists():
            entry = json.loads(path.read_text(encoding="utf-8"))
            assert entry["identity"] == signature
            assert len(entry["scores"]) == len(keys)
            cached[offset] = entry["seconds"]
        else:
            if encoder is None:
                t_load = perf_counter()
                encoder = CrossEncoder(str(reference / "modelo"), device="cpu",
                                       local_files_only=True)
                load_seconds = perf_counter() - t_load
            t_inf = perf_counter()
            tokenizer = encoder.tokenizer
            encoded = tokenizer([q for q, _ in pairs], [d for _, d in pairs],
                                truncation=True, max_length=encoder.max_length)
            order = sorted(range(len(keys)), key=lambda i: len(encoded["input_ids"][i]))
            scores = [None] * len(keys)
            with torch.inference_mode():
                for index in range(0, len(order), 32):
                    batch = order[index:index + 32]
                    features = [{name: values[i] for name, values in encoded.items()} for i in batch]
                    inputs = tokenizer.pad(features, return_tensors="pt").to(encoder.device)
                    values = encoder.model(**inputs).logits.flatten().tolist()
                    for i, value in zip(batch, values, strict=True):
                        scores[i] = value
            elapsed = perf_counter() - t_inf
            assert all(math.isfinite(x) for x in scores)
            if spot_check_error is None:
                sample = order[::max(1, len(order) // 12)][:12]
                ref_vals = encoder.predict(
                    [pairs[i] for i in sample],
                    activation_fn=torch.nn.Identity(),
                    show_progress_bar=False,
                )
                spot_check_error = max(
                    abs(float(v) - scores[i]) for i, v in zip(sample, ref_vals, strict=True)
                )
                assert spot_check_error <= 1e-4, f"Error FP32: {spot_check_error}"
                print(f"Prueba FP32 ({len(sample)} pares), diferencia máxima {spot_check_error:.3g}", flush=True)
            entry = {"identity": signature, "scores": scores, "seconds": elapsed}
            save(path, entry)
            measured[offset] = elapsed
        assert all(math.isfinite(x) for x in entry["scores"])
        logits.update(zip(keys, entry["scores"], strict=True))
        if offset in measured:
            print(f"Bloque {offset:03d}: {len(keys)} logits en {measured[offset]:.2f} s", flush=True)

    def apply(run):
        return {
            qid: sorted(((doc, logits[qid, doc]) for doc, _ in rows[:RERANK_DEPTH]),
                        key=lambda item: (-item[1], item[0])) + rows[RERANK_DEPTH:]
            for qid, rows in run.items()
        }

    baseline = apply(old)
    t_sort = perf_counter()
    variant = apply(new)
    sort_seconds = perf_counter() - t_sort

    return baseline, variant, {
        "pares_totales": len(qids) * RERANK_DEPTH,
        "pares_nuevos": count,
        "pares_reutilizados": reused,
        "consultas_con_pares_nuevos": len(missing),
        "bloques_nuevos": len(measured) + len(cached),
        "lectura_cache_base_s": cache_seconds,
        "carga_ce_s": load_seconds,
        "inferencia_nueva_esta_ejecucion_s": sum(measured.values()),
        "inferencia_nueva_historica_s": sum(cached.values()),
        "inferencia_base_historica_s": original_seconds,
        "inferencia_base_por_consulta_s": original_seconds / len(qids),
        "ordenacion_ce_variante_s": sort_seconds,
        "error_max_fp32_muestra": spot_check_error,
        "hilos_torch": torch.get_num_threads(),
    }


def rank_of(rows, doc):
    return next((rank for rank, (candidate, _) in enumerate(rows, 1) if candidate == doc), TOP_K + 1)


def metrics(ranks):
    return {
        "ndcg_at_10": math.fsum(1.0 / math.log2(r + 1) for r in ranks if r <= 10) / len(ranks),
        "mrr_at_10": math.fsum(1.0 / r for r in ranks if r <= 10) / len(ranks),
        "recall_at_50": sum(r <= 50 for r in ranks) / len(ranks),
    }


def rank_counts(ranks):
    return {
        "top1": sum(r == 1 for r in ranks),
        "top10": sum(r <= 10 for r in ranks),
        "top50": sum(r <= 50 for r in ranks),
        "top100": sum(r <= 100 for r in ranks),
        "fuera_top100": sum(r > 100 for r in ranks),
    }


def compare_ranks(base_ranks, var_ranks, qids):
    return {
        "mejoras_puesto": sum(var_ranks[q] < base_ranks[q] for q in qids),
        "empates_puesto": sum(var_ranks[q] == base_ranks[q] for q in qids),
        "retrocesos_puesto": sum(var_ranks[q] > base_ranks[q] for q in qids),
        "mejoras_top10": sum(
            (var_ranks[q] <= 10 and (base_ranks[q] > 10 or var_ranks[q] < base_ranks[q]))
            for q in qids
        ),
        "retrocesos_top10": sum(
            (base_ranks[q] <= 10 and (var_ranks[q] > 10 or var_ranks[q] > base_ranks[q]))
            for q in qids
        ),
        "entran_top50": sorted(q for q in qids if base_ranks[q] > 50 and var_ranks[q] <= 50),
        "salen_top50": sorted(q for q in qids if base_ranks[q] <= 50 and var_ranks[q] > 50),
    }


def experiment(root, *, output=None, checkpoints=None):
    data = root.parent / "T1/materiales/AII/2026-2027/Corpus-IR"
    evidence = root / "evidencias"
    output = Path(output) if output is not None else evidence / "experimento2"
    checkpoints = Path(checkpoints) if checkpoints is not None else output / "lotes"
    output.mkdir(parents=True, exist_ok=True)
    dense_dir, reference = evidence / "e5", evidence / "reranking"

    manifest = json.loads((dense_dir / "comparacion-rrf.json").read_text(encoding="utf-8"))
    for name, expected in manifest["datos_sha256"].items():
        assert digest(data / name) == expected, f"SHA-256 distinto en {name}"
    for key, fname in (("bm25", "bm25_top100.csv"), ("e5", "e5_top100.csv"), ("rrf", "rrf_top100.csv")):
        assert digest(dense_dir / fname) == manifest["rankings"][key]["sha256"], f"SHA-256 distinto en {fname}"

    queries = {r["query_id"]: r["text"] for r in read_rows(data / "queries_dev.jsonl")}
    docs = read_rows(data / "corpus.jsonl")
    corpus = {r["doc_id"]: "\n".join(filter(None, (r["title"], r["text"]))) for r in docs}
    with (data / "qrels_dev.tsv").open(newline="", encoding="utf-8") as source:
        rows = list(csv.DictReader(source, delimiter="\t"))
    gold = {row["query_id"]: row["doc_id"] for row in rows}
    qids = sorted(queries)
    assert len(rows) == len(gold) == len(qids) == 500 and set(gold) == set(qids)
    assert all(row["relevance"] == "1" for row in rows)

    bm25 = read_run(dense_dir / "bm25_top100.csv")
    dense = read_run(dense_dir / "e5_top100.csv")
    ref_rrf = read_run(dense_dir / "rrf_top100.csv")
    ref_final = read_run(reference / "ranking_por_etapas.csv")

    rrf_1_1, rrf_1_2, fusion_cost = measure_fusion(bm25, dense, qids, rounds=10)
    assert rrf_1_1 == ref_rrf, "RRF 1:1 no coincide con la referencia"

    rrf_out = output / "rrf_peso_e5.csv"
    write_run(rrf_out, rrf_1_2)

    final_1_1, final_1_2, ce_cost = rerank_variant(
        rrf_1_1, rrf_1_2, queries, corpus, reference, checkpoints
    )
    assert final_1_1 == ref_final, "Final 1:1 no coincide con la referencia"

    final_out = output / "final_peso_e5.csv"
    write_run(final_out, final_1_2, final=True)

    runs = {
        "BM25 fijo": bm25,
        "E5 fijo": dense,
        "RRF 1:1": rrf_1_1,
        "RRF 1:2": rrf_1_2,
        "Final 1:1": final_1_1,
        "Final 1:2": final_1_2,
    }
    positions = {
        label: {qid: rank_of(run[qid], gold[qid]) for qid in qids}
        for label, run in runs.items()
    }
    quality = {
        label: metrics([positions[label][qid] for qid in qids])
        for label in runs
    }
    counts = {
        label: rank_counts([positions[label][qid] for qid in qids])
        for label in runs
    }
    deltas = {
        "RRF (1:2 - 1:1)": {
            m: quality["RRF 1:2"][m] - quality["RRF 1:1"][m] for m in quality["RRF 1:1"]
        },
        "Final (1:2 - 1:1)": {
            m: quality["Final 1:2"][m] - quality["Final 1:1"][m] for m in quality["Final 1:1"]
        },
    }
    changes = {
        "RRF (1:2 vs 1:1)": compare_ranks(positions["RRF 1:1"], positions["RRF 1:2"], qids),
        "Final (1:2 vs 1:1)": compare_ranks(positions["Final 1:1"], positions["Final 1:2"], qids),
    }

    save(output / "puestos.json", positions)
    payload = {
        "configuracion": {
            "rrf_k": RRF_K,
            "top_k": TOP_K,
            "rerank_depth": RERANK_DEPTH,
            "pesos_base": {"BM25": WEIGHTS_BASE[0], "E5": WEIGHTS_BASE[1]},
            "pesos_variante": {"BM25": WEIGHTS_VARIANT[0], "E5": WEIGHTS_VARIANT[1]},
            "sin_plegar_tildes": True,
            "consultas": len(qids),
            "modelo_reranker": MODEL,
            "revision_reranker": REVISION,
            "cpu": platform.machine(),
            "entorno": {
                pkg: version(pkg) for pkg in ("torch", "sentence-transformers", "transformers")
            },
        },
        "calidad": quality,
        "deltas": deltas,
        "recuentos": counts,
        "cambios_puesto": changes,
        "fusion": fusion_cost,
        "reranking": ce_cost,
        "rankings_sha256": {
            "evidencias/e5/bm25_top100.csv": digest(dense_dir / "bm25_top100.csv"),
            "evidencias/e5/e5_top100.csv": digest(dense_dir / "e5_top100.csv"),
            "evidencias/e5/rrf_top100.csv": digest(dense_dir / "rrf_top100.csv"),
            "evidencias/reranking/ranking_por_etapas.csv": digest(reference / "ranking_por_etapas.csv"),
            str(rrf_out.relative_to(root)): digest(rrf_out),
            str(final_out.relative_to(root)): digest(final_out),
        },
    }
    save(output / "resultados.json", payload)
    return payload


if __name__ == "__main__":
    summary = experiment(Path.cwd())
    print(json.dumps({
        "calidad": summary["calidad"],
        "deltas": summary["deltas"],
        "recuentos": summary["recuentos"],
        "cambios_puesto": {
            k: {m: v for m, v in d.items() if not isinstance(v, list)}
            for k, d in summary["cambios_puesto"].items()
        },
        "fusion_ms": {
            "rrf_1_1_media_ms": summary["fusion"]["rrf_1_1"]["por_consulta_media_ms"],
            "rrf_1_2_media_ms": summary["fusion"]["rrf_1_2"]["por_consulta_media_ms"],
        },
        "reranking": summary["reranking"],
    }, indent=2, ensure_ascii=False))
