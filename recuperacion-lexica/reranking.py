"""Reordena un prefijo con un cross-encoder y guarda bloques reanudables."""

import hashlib
import json
import math
from pathlib import Path
from time import perf_counter

import torch


def save_json(path, payload):
    """Publica solo bloques completamente escritos."""
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    temporary.replace(path)


def rerank_blocks(
    run, queries, corpus, cache, model_id, revision, load_model,
    *, depth=50, block_size=10, batch_size=32, report=print,
):
    cache = Path(cache)
    cache.mkdir(parents=True, exist_ok=True)
    query_ids = sorted(queries)
    ranking, timings = {}, []
    encoder = None
    load_seconds = 0.0
    for start in range(0, len(query_ids), block_size):
        block = query_ids[start:start + block_size]
        keys = [(qid, doc) for qid in block for doc, _ in run[qid][:depth]]
        pairs = [(queries[qid].strip(), corpus[doc].strip()) for qid, doc in keys]
        identity = hashlib.sha256(json.dumps(
            [model_id, revision, "torch-fp32-v1", keys, pairs], ensure_ascii=False
        ).encode()).hexdigest()
        path = cache / f"{start:04d}-{identity}.json"
        cached = None
        if path.exists():
            try:
                entry = json.loads(path.read_text(encoding="utf-8"))
                if (entry["identity"] == identity and len(entry["scores"]) == len(keys)
                    and all(math.isfinite(x) for x in entry["scores"])
                    and math.isfinite(entry["seconds"]) and entry["seconds"] > 0):
                    cached = entry
            except (OSError, ValueError, TypeError, KeyError):
                pass
        if cached is None:
            if encoder is None:
                t0 = perf_counter()
                encoder = load_model()
                load_seconds = perf_counter() - t0
            t0 = perf_counter()
            tokenizer = encoder.tokenizer
            encoded = tokenizer(
                [query for query, _ in pairs], [doc for _, doc in pairs],
                truncation=True, max_length=encoder.max_length,
            )
            order = sorted(range(len(keys)), key=lambda index: len(encoded["input_ids"][index]))
            scores = [None] * len(keys)
            with torch.inference_mode():
                for offset in range(0, len(order), batch_size):
                    indices = order[offset:offset + batch_size]
                    features = [
                        {name: values[i] for name, values in encoded.items()} for i in indices
                    ]
                    inputs = tokenizer.pad(features, return_tensors="pt").to(encoder.device)
                    logits = encoder.model(**inputs).logits.flatten()
                    for index, value in zip(indices, logits.tolist(), strict=True):
                        scores[index] = value
            elapsed = perf_counter() - t0
            if not all(math.isfinite(x) for x in scores):
                raise ValueError("El modelo devolvió puntuaciones no finitas.")
            if not timings:
                sample = order[::max(1, len(order) // 12)][:12]
                reference = encoder.predict([pairs[i] for i in sample], show_progress_bar=False)
                error = max(abs(float(value) - scores[i]) for i, value in zip(sample, reference, strict=True))
                if error > 0.0001:
                    raise ValueError(f"Diferencia frente a CrossEncoder.predict: {error:g}")
                report(f"Prueba FP32 ({len(sample)} pares), diferencia máxima {error:.3g}")
            cached = {"identity": identity, "scores": scores, "seconds": elapsed}
            save_json(path, cached)
            report(f"{start + len(block)}/{len(query_ids)} consultas | {len(keys)} pares | {elapsed:.2f} s")
        timings.append({"start": start, "pairs": len(keys), "seconds": cached["seconds"]})
        for i, qid in enumerate(block):
            original = run[qid]
            scores = cached["scores"][i * depth:(i + 1) * depth]
            top = sorted(
                ((doc, score) for (doc, _), score in zip(original[:depth], scores, strict=True)),
                key=lambda item: (-item[1], item[0]),
            )
            ranking[qid] = top + list(original[depth:])
    return ranking, timings, load_seconds
