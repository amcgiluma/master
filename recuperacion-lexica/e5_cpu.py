"""Codificación E5 en CPU con caché por lotes y búsqueda coseno exacta."""

import hashlib
import json
from pathlib import Path
from urllib.request import urlretrieve

import numpy as np

MODEL = "intfloat/multilingual-e5-base"
REVISION = "d13f1b27baf31030b7fd040960d60d909913633f"
DIM = 768
MAX_TOKENS = 512
FILE_HASHES = {
    "model.onnx": "84a4d426f7e87a6bf5bf195f0bae2c4a7d15f675b23ca96f42fab8326d7a77aa",
    "tokenizer.json": "62c24cdc13d4c9952d63718d6c9fa4c287974249e16b7ade6d5a85e7bbb75626",
}


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


class E5CPU:
    def __init__(self, cache):
        from importlib.metadata import version

        self.cache = Path(cache)
        self.model_dir = self.cache / "modelo"
        self.model_dir.mkdir(parents=True, exist_ok=True)
        for name, expected in FILE_HASHES.items():
            path = self.model_dir / name
            if not path.exists():
                temporary = path.with_suffix(".part")
                urlretrieve(f"https://huggingface.co/{MODEL}/resolve/{REVISION}/onnx/{name}", temporary)
                if sha256(temporary) != expected:
                    raise ValueError(f"Descarga incompleta o distinta de la revisión fijada: {name}")
                temporary.replace(path)
            elif sha256(path) != expected:
                raise ValueError(f"El archivo local no coincide con la revisión fijada: {path}")
        self.provenance = {
            "model": MODEL, "revision": REVISION, "pooling": "masked_mean_l2",
            "max_tokens": MAX_TOKENS, "dtype": "float32",
            "model_sha256": FILE_HASHES["model.onnx"],
            "tokenizer_sha256": FILE_HASHES["tokenizer.json"],
            "onnxruntime": version("onnxruntime"), "tokenizers": version("tokenizers"),
        }
        self._session = None

    def infer(self, rows, pad_id):
        import onnxruntime as ort

        if self._session is None:
            options = ort.SessionOptions()
            options.intra_op_num_threads = 2
            options.inter_op_num_threads = 1
            self._session = ort.InferenceSession(
                str(self.model_dir / "model.onnx"), options, providers=["CPUExecutionProvider"]
            )
        width = max(map(len, rows))
        tokens = np.full((len(rows), width), pad_id, dtype=np.int64)
        mask = np.zeros_like(tokens)
        for i, row in enumerate(rows):
            tokens[i, :len(row)] = row
            mask[i, :len(row)] = 1
        inputs = {"input_ids": tokens, "attention_mask": mask, "token_type_ids": np.zeros_like(tokens)}
        hidden, = self._session.run(
            ["last_hidden_state"], {item.name: inputs[item.name] for item in self._session.get_inputs()}
        )
        pooled = (hidden * mask[:, :, None].astype(np.float32)).sum(axis=1) / mask.sum(axis=1, keepdims=True)
        return (pooled / np.linalg.norm(pooled, axis=1, keepdims=True)).astype(np.float32)

    def encode(self, texts, role, batch_size=16):
        from tokenizers import Tokenizer

        prefix = {"query": "query: ", "passage": "passage: ", "probe": ""}[role]
        ids = list(texts)
        protocol = {**self.provenance, "prefix": prefix, "batch_size": batch_size}
        fingerprint = hashlib.sha256(json.dumps(
            [protocol, list(texts.items())], ensure_ascii=False
        ).encode()).hexdigest()
        directory = self.cache / role / fingerprint
        directory.mkdir(parents=True, exist_ok=True)
        tokenizer = Tokenizer.from_file(str(self.model_dir / "tokenizer.json"))
        tokenizer.enable_truncation(max_length=MAX_TOKENS)
        tokenizer.no_padding()
        rows = [item.ids for item in tokenizer.encode_batch([prefix + texts[key] for key in ids])]
        order = sorted(range(len(ids)), key=lambda index: (len(rows[index]), index))
        vectors = np.empty((len(ids), DIM), dtype=np.float32)
        for start in range(0, len(ids), batch_size):
            indices = order[start:start + batch_size]
            path = directory / f"{start:05d}.npz"
            if path.exists():
                with np.load(path, allow_pickle=False) as saved:
                    if not np.array_equal(saved["ids"], [ids[i] for i in indices]):
                        raise ValueError(f"Identificadores inesperados en {path}")
                    batch = saved["vectors"]
            else:
                batch = self.infer([rows[i] for i in indices], tokenizer.token_to_id("<pad>"))
                validate_vectors(batch, len(indices))
                save_npz(path, ids=[ids[i] for i in indices], vectors=batch)
                if start % (batch_size * 16) == 0 or start + batch_size >= len(ids):
                    print(f"{role}: {min(start + batch_size, len(ids))}/{len(ids)}", flush=True)
            validate_vectors(batch, len(indices))
            vectors[indices] = batch
        save_npz(self.cache / f"{role}.npz", ids=ids, vectors=vectors)
        (directory / "protocolo.json").write_text(json.dumps(protocol, indent=2))
        return vectors


def validate_vectors(vectors, count):
    if (vectors.shape != (count, DIM) or vectors.dtype != np.float32
            or not np.isfinite(vectors).all()
            or not np.allclose(np.linalg.norm(vectors, axis=1), 1, atol=1e-6)):
        raise ValueError("Vectores E5 inválidos")


def save_npz(path, **arrays):
    # Un lote interrumpido queda sin publicar y se repite al reanudar.
    temporary = path.with_suffix(".tmp")
    with temporary.open("wb") as stream:
        np.savez(stream, **arrays)
    temporary.replace(path)


def exact_run(query_vectors, passage_vectors, query_ids, doc_ids, top_k):
    validate_vectors(query_vectors, len(query_ids))
    validate_vectors(passage_vectors, len(doc_ids))
    ids = np.asarray(doc_ids)
    run = {}
    for start in range(0, len(query_ids), 32):
        scores = query_vectors[start:start + 32] @ passage_vectors.T
        for query_id, row in zip(query_ids[start:start + 32], scores, strict=True):
            order = np.lexsort((ids, -row))[:top_k]
            run[query_id] = [(doc_ids[i], float(row[i])) for i in order]
    return run
