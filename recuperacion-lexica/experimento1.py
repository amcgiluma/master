"""Contraste pareado del plegado de tildes vocálicas en BM25."""
import csv
import hashlib
import heapq
import json
import math
import re
import sys
from pathlib import Path
from statistics import mean
from time import perf_counter

from rank_bm25 import BM25Okapi

TOKEN = re.compile(r"\b\w\w+\b")
FOLD = str.maketrans("áéíóú", "aeiou")
MODEL = "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1"
REVISION = "1427fd652930e4ba29e8149678df786c240d8825"


def tokens(text):
    return TOKEN.findall(text.lower())


def read_rows(path):
    with path.open(encoding="utf-8") as source:
        return [json.loads(line) for line in source if line.strip()]


def read_run(path):
    run = {}
    with path.open(newline="") as source:
        for row in csv.DictReader(source):
            entries = run.setdefault(row["query_id"], [])
            assert int(row["rank"]) == len(entries) + 1
            entries.append((row["doc_id"], float(row["score"])))
    assert len(run) == 500
    assert all(len({doc for doc, _ in rows}) == len(rows) == 100 for rows in run.values())
    return run


def save(path, data):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    temporary.replace(path)


def write_run(path, run, final=False):
    with path.open("w", newline="") as out:
        writer = csv.writer(out)
        writer.writerow(["query_id", "doc_id", "rank", "score"] + (["etapa"] if final else []))
        for qid, rows in run.items():
            for rank, (doc, score) in enumerate(rows, 1):
                stage = ["cross-encoder" if rank <= 50 else "RRF"] if final else []
                writer.writerow([qid, doc, rank, score] + stage)


def deep_size(value, seen):
    """Bytes de objetos Python alcanzables, contando una vez cada identidad."""
    if id(value) in seen:
        return 0
    seen.add(id(value))
    size = sys.getsizeof(value)
    if isinstance(value, dict):
        return size + sum(deep_size(k, seen) + deep_size(v, seen) for k, v in value.items())
    if isinstance(value, (tuple, list)):
        return size + sum(deep_size(item, seen) for item in value)
    return size


def fit_and_rank(corpus, queries, tokenize):
    ids = list(corpus)
    start = perf_counter()
    model = BM25Okapi([tokenize(corpus[doc]) for doc in ids])
    build = perf_counter() - start
    size = deep_size(vars(model), set())
    ranking, times = {}, {}
    for qid, query in queries.items():
        start = perf_counter()
        scores = model.get_scores(tokenize(query))
        ranking[qid] = heapq.nsmallest(100, zip(ids, map(float, scores)),
                                       key=lambda item: (-item[1], item[0]))
        times[qid] = perf_counter() - start
    return ranking, {"indice_s": build, "indice_bytes": size, "bm25_s": times}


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
    start = perf_counter()
    for offset in range(0, len(qids), 10):
        keys = [(qid, doc) for qid in qids[offset:offset+10] for doc, _ in old[qid][:50]]
        signature = identity(keys, texts(keys))
        entry = json.loads((reference / "lotes" / f"{offset:04d}-{signature}.json").read_text())
        assert entry["identity"] == signature
        assert all(math.isfinite(x) for x in entry["scores"])
        logits.update(zip(keys, entry["scores"], strict=True))
        original_seconds += entry["seconds"]
    cache_seconds = perf_counter() - start
    missing = {}
    for qid in qids:
        keys = [(qid, doc) for doc, _ in new[qid][:50] if (qid, doc) not in logits]
        if keys:
            missing[qid] = keys
    count = sum(map(len, missing.values()))
    print(f"Pares nuevos: {count}; pares reutilizados: {25000 - count}", flush=True)

    import torch
    from sentence_transformers import CrossEncoder

    torch.set_num_threads(2)
    encoder = None
    load_seconds = 0.0
    measured, cached = {}, {}
    blocks.mkdir(parents=True, exist_ok=True)
    for offset in range(0, len(qids), 10):
        block = qids[offset:offset+10]
        keys = [key for qid in block for key in missing.get(qid, [])]
        if not keys:
            continue
        pairs = texts(keys)
        signature = identity(keys, pairs)
        path = blocks / f"{offset:04d}-{signature}.json"
        if path.exists():
            entry = json.loads(path.read_text())
            assert entry["identity"] == signature
            cached[offset] = entry["seconds"]
        else:
            if encoder is None:
                start = perf_counter()
                encoder = CrossEncoder(str(reference / "modelo"), device="cpu",
                                       local_files_only=True)
                load_seconds = perf_counter() - start
            start = perf_counter()
            tokenizer = encoder.tokenizer
            encoded = tokenizer([q for q, _ in pairs], [d for _, d in pairs],
                                truncation=True, max_length=encoder.max_length)
            order = sorted(range(len(keys)), key=lambda i: len(encoded["input_ids"][i]))
            scores = [None] * len(keys)
            with torch.inference_mode():
                for index in range(0, len(order), 32):
                    batch = order[index:index+32]
                    features = [{name: values[i] for name, values in encoded.items()} for i in batch]
                    inputs = tokenizer.pad(features, return_tensors="pt").to(encoder.device)
                    values = encoder.model(**inputs).logits.flatten().tolist()
                    for i, value in zip(batch, values, strict=True):
                        scores[i] = value
            elapsed = perf_counter() - start
            assert all(math.isfinite(x) for x in scores)
            entry = {"identity": signature, "scores": scores, "seconds": elapsed}
            save(path, entry)
            measured[offset] = elapsed
        assert all(math.isfinite(x) for x in entry["scores"])
        logits.update(zip(keys, entry["scores"], strict=True))
        if offset in measured:
            print(f"Bloque {offset:03d}: {len(keys)} logits calculados", flush=True)

    def apply(run):
        return {
            qid: sorted(((doc, logits[qid, doc]) for doc, _ in rows[:50]),
                        key=lambda item: (-item[1], item[0])) + rows[50:]
            for qid, rows in run.items()
        }

    baseline = apply(old)
    start = perf_counter()
    variant = apply(new)
    return baseline, variant, {
        "pares_nuevos": count, "pares_reutilizados": 25000 - count,
        "lectura_cache_base_s": cache_seconds, "carga_ce_s": load_seconds,
        "inferencia_nueva_esta_ejecucion_s": sum(measured.values()),
        "inferencia_nueva_historica_s": sum(cached.values()),
        "inferencia_base_historica_s": original_seconds,
        "ordenacion_ce_variante_s": perf_counter() - start,
    }


def rank_of(rows, doc):
    return next((rank for rank, (candidate, _) in enumerate(rows, 1) if candidate == doc), 101)


def metrics(ranks):
    return [
        mean(1 / math.log2(rank + 1) if rank <= 10 else 0 for rank in ranks),
        mean(1 / rank if rank <= 10 else 0 for rank in ranks),
        mean(rank <= 50 for rank in ranks),
    ]


def experiment(root, *, output=None, checkpoints=None):
    sys.path.insert(0, str(root / "scripts/publicable"))
    from rrf import rrf_fuse

    data = root.parent / "T1/materiales/AII/2026-2027/Corpus-IR"
    evidence = root / "evidencias"
    output = Path(output) if output is not None else evidence / "experimento1"
    checkpoints = Path(checkpoints) if checkpoints is not None else output / "lotes"
    output.mkdir(exist_ok=True)
    dense_dir, reference = evidence / "e5", evidence / "reranking"
    manifest = json.loads((dense_dir / "comparacion-rrf.json").read_text())
    for name, expected in manifest["datos_sha256"].items():
        with (data / name).open("rb") as source:
            assert hashlib.file_digest(source, "sha256").hexdigest() == expected
    queries = {r["query_id"]: r["text"] for r in read_rows(data / "queries_dev.jsonl")}
    docs = read_rows(data / "corpus.jsonl")
    corpus = {r["doc_id"]: "\n".join(filter(None, (r["title"], r["text"]))) for r in docs}
    with (data / "qrels_dev.tsv").open(newline="") as source:
        rows = list(csv.DictReader(source, delimiter="\t"))
    gold = {row["query_id"]: row["doc_id"] for row in rows}
    assert len(rows) == len(gold) == len(queries) == 500 and set(gold) == set(queries)
    assert all(row["relevance"] == "1" for row in rows)
    cohort = {}
    for qid, query in sorted(queries.items()):
        passage = set(tokens(corpus[gold[qid]]))
        folded_passage = {word.translate(FOLD) for word in passage}
        matches = sorted(word for word in set(tokens(query)) - passage
                         if word.translate(FOLD) in folded_passage)
        if matches:
            cohort[qid] = matches
    save(output / "subconjunto.json", cohort)
    print(f"Subconjunto prefijado: {len(cohort)} consultas", flush=True)

    base, base_cost = fit_and_rank(corpus, queries, tokens)
    fold, fold_cost = fit_and_rank(corpus, queries, lambda text: tokens(text.lower().translate(FOLD)))
    old_bm25 = read_run(dense_dir / "bm25_top100.csv")
    assert all([doc for doc, _ in rows] == [doc for doc, _ in old_bm25[qid]]
               for qid, rows in base.items())
    dense = read_run(dense_dir / "e5_top100.csv")

    def fuse(run, cost):
        merged, times = {}, {}
        for qid, rows in run.items():
            start = perf_counter()
            merged[qid] = rrf_fuse([rows, dense[qid]])
            times[qid] = perf_counter() - start
        cost["rrf_s"] = times
        return merged

    old, new = fuse(base, base_cost), fuse(fold, fold_cost)
    assert old == read_run(dense_dir / "rrf_top100.csv")
    write_run(output / "bm25_sin_tildes.csv", fold)
    write_run(output / "rrf_sin_tildes.csv", new)
    baseline, variant, ce_cost = rerank_variant(old, new, queries, corpus, reference, checkpoints)
    assert baseline == read_run(reference / "ranking_por_etapas.csv")
    write_run(output / "final_sin_tildes.csv", variant, final=True)
    runs = {"BM25 base": base, "BM25 plegado": fold, "E5 fijo": dense,
            "RRF base": old, "RRF plegado": new, "Final base": baseline, "Final plegado": variant}
    positions = {label: {qid: rank_of(rows, gold[qid]) for qid, rows in run.items()}
                 for label, run in runs.items()}
    quality = {group: {label: metrics([ranks[qid] for qid in ids])
                      for label, ranks in positions.items()}
               for group, ids in (("dev", queries), ("subconjunto", cohort))}
    save(output / "puestos.json", positions)
    save(output / "resultados.json", {"calidad": quality, "base": base_cost,
                                      "plegado": fold_cost, "ce": ce_cost})
    return quality


if __name__ == "__main__":
    print(json.dumps(experiment(Path.cwd()), indent=2))
