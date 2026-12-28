"""Mide tiempos pareados de fusión y reranking para RRF 1:1 y 1:2 en 20 consultas."""
import json
import platform
import sys
from importlib.metadata import version
from pathlib import Path
from statistics import mean, median
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parent))
from experimento2 import (
    MODEL,
    RERANK_DEPTH,
    REVISION,
    RRF_K,
    TOP_K,
    WEIGHTS_BASE,
    WEIGHTS_VARIANT,
    read_rows,
    read_run,
    rrf_weighted_fuse,
)


def measure(root):
    import torch
    from sentence_transformers import CrossEncoder
    from threadpoolctl import threadpool_info, threadpool_limits

    data = root.parent / "T1/materiales/AII/2026-2027/Corpus-IR"
    evidence = root / "evidencias"
    queries = {r["query_id"]: r["text"] for r in read_rows(data / "queries_dev.jsonl")}
    docs = read_rows(data / "corpus.jsonl")
    corpus = {r["doc_id"]: "\n".join(filter(None, (r["title"], r["text"]))) for r in docs}
    bm25 = read_run(evidence / "e5/bm25_top100.csv")
    dense = read_run(evidence / "e5/e5_top100.csv")

    torch.set_num_threads(2)
    torch.set_num_interop_threads(1)
    t_load = perf_counter()
    reranker = CrossEncoder(str(evidence / "reranking/modelo"), device="cpu", local_files_only=True)
    load_seconds = perf_counter() - t_load
    tokenizer = reranker.tokenizer

    def run_stages(qid, weights):
        query = queries[qid]
        t0 = perf_counter()
        merged = rrf_weighted_fuse([bm25[qid], dense[qid]], weights, rrf_k=RRF_K, top_k=TOP_K)
        fusion_s = perf_counter() - t0

        t1 = perf_counter()
        cand_ids = [doc for doc, _ in merged[:RERANK_DEPTH]]
        pairs = [(query.strip(), corpus[doc].strip()) for doc in cand_ids]
        encoded = tokenizer([q for q, _ in pairs], [d for _, d in pairs],
                            truncation=True, max_length=reranker.max_length)
        lengths = [len(ids) for ids in encoded["input_ids"]]
        order = sorted(range(len(cand_ids)), key=lambda i: lengths[i])
        scores = [None] * len(cand_ids)
        with torch.inference_mode():
            for offset in range(0, len(order), 32):
                batch = order[offset:offset + 32]
                features = [{name: values[i] for name, values in encoded.items()} for i in batch]
                inputs = tokenizer.pad(features, return_tensors="pt").to(reranker.device)
                values = reranker.model(**inputs).logits.flatten().tolist()
                for i, value in zip(batch, values, strict=True):
                    scores[i] = value
        top = sorted(zip(cand_ids, scores, strict=True), key=lambda item: (-item[1], item[0]))
        final = top + merged[RERANK_DEPTH:]
        rerank_s = perf_counter() - t1

        assert len(final) == len({doc for doc, _ in final}) == TOP_K
        return {
            "fusion_s": fusion_s,
            "rerank_s": rerank_s,
            "total_adicional_s": fusion_s + rerank_s,
            "tokens_total": sum(lengths),
            "tokens_max": max(lengths),
        }

    ordered_ids = sorted(queries)
    indices = list(range(0, 500, 25))
    sample = [ordered_ids[i] for i in indices]
    branches = {"rrf_1_1": WEIGHTS_BASE, "rrf_1_2": WEIGHTS_VARIANT}
    timings = []

    with threadpool_limits(limits=2):
        warmup = ordered_ids[1]
        for weights in branches.values():
            run_stages(warmup, weights)

        for pos, qid in zip(indices, sample, strict=True):
            order = list(branches)
            if len(timings) % 2:
                order.reverse()
            row = {"indice": pos, "query_id": qid, "orden": order, "resultados": {}}
            for name in order:
                row["resultados"][name] = run_stages(qid, branches[name])
            timings.append(row)
            r1 = row["resultados"]["rrf_1_1"]
            r2 = row["resultados"]["rrf_1_2"]
            print(
                f"{pos:3d} {qid} | rerank 1:1={r1['rerank_s']:.3f}s ({r1['tokens_total']} tok) "
                f"| 1:2={r2['rerank_s']:.3f}s ({r2['tokens_total']} tok)",
                flush=True,
            )
        pools = [{key: pool[key] for key in ("internal_api", "num_threads", "version")}
                 for pool in threadpool_info()]

    def summary(branch):
        fus = [row["resultados"][branch]["fusion_s"] for row in timings]
        rer = [row["resultados"][branch]["rerank_s"] for row in timings]
        tot = [row["resultados"][branch]["total_adicional_s"] for row in timings]
        tok = [row["resultados"][branch]["tokens_total"] for row in timings]
        return {
            "fusion_media_ms": mean(fus) * 1000.0,
            "fusion_mediana_ms": median(fus) * 1000.0,
            "rerank_media_s": mean(rer),
            "rerank_mediana_s": median(rer),
            "total_adicional_media_s": mean(tot),
            "total_adicional_mediana_s": median(tot),
            "tokens_50_pares_media": mean(tok),
            "tokens_50_pares_mediana": median(tok),
        }

    return {
        "muestra": timings,
        "calentamiento_query_id": warmup,
        "carga_ce_s": load_seconds,
        "resumen": {name: summary(name) for name in branches},
        "deltas_pareados": {
            "fusion_mediana_ms": median(
                (row["resultados"]["rrf_1_2"]["fusion_s"] - row["resultados"]["rrf_1_1"]["fusion_s"]) * 1000.0
                for row in timings
            ),
            "rerank_mediana_s": median(
                row["resultados"]["rrf_1_2"]["rerank_s"] - row["resultados"]["rrf_1_1"]["rerank_s"]
                for row in timings
            ),
            "rerank_media_s": mean(
                row["resultados"]["rrf_1_2"]["rerank_s"] - row["resultados"]["rrf_1_1"]["rerank_s"]
                for row in timings
            ),
            "total_adicional_mediana_s": median(
                row["resultados"]["rrf_1_2"]["total_adicional_s"] - row["resultados"]["rrf_1_1"]["total_adicional_s"]
                for row in timings
            ),
            "tokens_50_pares_media": mean(
                row["resultados"]["rrf_1_2"]["tokens_total"] - row["resultados"]["rrf_1_1"]["tokens_total"]
                for row in timings
            ),
        },
        "configuracion": {
            "rrf_k": RRF_K,
            "top_k": TOP_K,
            "rerank_depth": RERANK_DEPTH,
            "batch_size": 32,
            "modelo": MODEL,
            "revision": REVISION,
            "hilos_torch": torch.get_num_threads(),
            "cpu": platform.machine(),
            "entorno": {
                pkg: version(pkg) for pkg in ("torch", "sentence-transformers", "transformers", "threadpoolctl")
            },
            "bibliotecas": pools,
        },
    }


if __name__ == "__main__":
    output = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("evidencias/experimento2/latencia.json")
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix(".tmp")
    temporary.write_text(json.dumps(measure(Path.cwd()), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    temporary.replace(output)
