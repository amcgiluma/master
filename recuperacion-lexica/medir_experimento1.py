"""Mide ambas ramas completas, con índices y modelos calientes."""
import json
import platform
import sys
from importlib.metadata import version
from pathlib import Path
from statistics import median
from time import perf_counter


def notebook_inputs(root):
    notebook = json.loads((root / "T2_recuperacion_semantica.ipynb").read_text())
    cells = ["".join(cell["source"]) for cell in notebook["cells"]]
    state = {"__name__": "__main__"}
    for index in (5, 11, 13):
        exec(cells[index], state)
    state["find_data_dir"] = lambda: root.parent / "T1/materiales/AII/2026-2027/Corpus-IR"
    exec(cells[16], state)
    return cells, state


def measure(root):
    import numpy as np
    import torch
    from rank_bm25 import BM25Okapi
    from sentence_transformers import CrossEncoder
    from threadpoolctl import threadpool_limits, threadpool_info
    from tokenizers import Tokenizer

    cells, state = notebook_inputs(root)
    exec(cells[45].split("CACHE_E5 =")[0], state)
    encode_dir = root / "evidencias/e5"
    encoder = state["E5CPU"](encode_dir)
    tokenizer = Tokenizer.from_file(str(encode_dir / "modelo/tokenizer.json"))
    tokenizer.enable_truncation(max_length=state["MAX_TOKENS"])
    pad = tokenizer.token_to_id("<pad>")
    with np.load(encode_dir / "passage.npz", allow_pickle=False) as archive:
        passages, doc_ids = archive["vectors"], archive["ids"].tolist()
    assert doc_ids == state["doc_ids"]
    queries, corpus = state["queries"], state["corpus"]
    tokenize = state["lexical_tokens"]
    fold = str.maketrans("áéíóú", "aeiou")

    def folded(text):
        return tokenize(text.lower().translate(fold))

    torch.set_num_threads(2)
    torch.set_num_interop_threads(1)
    reranker = CrossEncoder(str(root / "evidencias/reranking/modelo"),
                            device="cpu", local_files_only=True)
    identity = torch.nn.Identity()
    top_k, depth = 100, 50

    def search(query, model, tokens):
        lexical = state["_rank"](doc_ids, model.get_scores(tokens(query)), top_k)
        vector = encoder.infer([tokenizer.encode("query: " + query).ids], pad)[0]
        dense = state["dense_rank"](vector, passages, doc_ids, top_k=top_k)
        merged = state["rrf_fuse"]([lexical, dense], rrf_k=60, top_k=top_k)
        ids = [doc for doc, _ in merged[:depth]]
        scores = reranker.predict([(query.strip(), corpus[doc].strip()) for doc in ids],
                                  batch_size=32, activation_fn=identity,
                                  show_progress_bar=False)
        return state["_rank"](ids, scores, depth) + merged[depth:]

    ordered_ids = sorted(queries)
    indices = list(range(0, 500, 25))
    sample = [ordered_ids[i] for i in indices]
    branches = {"base": tokenize, "plegado": folded}
    timings = []
    with threadpool_limits(limits=2):
        models = {name: BM25Okapi([tokens(corpus[d]) for d in doc_ids])
                  for name, tokens in branches.items()}
        warmup = ordered_ids[1]
        for name, tokens in branches.items():
            search(queries[warmup], models[name], tokens)
        for pos, qid in zip(indices, sample, strict=True):
            order = list(branches)
            if len(timings) % 2:
                order.reverse()
            row = {"indice": pos, "query_id": qid, "orden": order, "segundos": {}}
            for name in order:
                start = perf_counter()
                ranking = search(queries[qid], models[name], branches[name])
                row["segundos"][name] = perf_counter() - start
                assert len(ranking) == len({doc for doc, _ in ranking}) == top_k
            timings.append(row)
            print(pos, qid, row["segundos"], flush=True)
        pools = [{key: pool[key] for key in ("internal_api", "num_threads", "version")}
                 for pool in threadpool_info()]
    return {
        "muestra": timings, "calentamiento_query_id": warmup,
        "mediana_s": {name: median(row["segundos"][name] for row in timings)
                      for name in branches},
        "mediana_delta_pareado_s": median(
            row["segundos"]["plegado"] - row["segundos"]["base"] for row in timings
        ),
        "cpu": platform.machine(), "entorno": {
            name: version(name) for name in
            ("numpy", "onnxruntime", "torch", "tokenizers", "sentence-transformers", "rank-bm25")
        },
        "hilos_torch": torch.get_num_threads(), "bibliotecas": pools,
        "e5": encoder.provenance, "top_k": top_k, "rerank_top_k": depth,
        "reranker_batch_size": 32, "rrf_k": 60,
    }


if __name__ == "__main__":
    output = Path(sys.argv[1])
    output.write_text(json.dumps(measure(Path.cwd()), indent=2) + "\n")
