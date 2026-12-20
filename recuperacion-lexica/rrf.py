"""Fusión de rankings por rangos recíprocos (RRF)."""


def rrf_fuse(rankings, *, rrf_k=60, top_k=100):
    """Fusiona listas de IDs o pares (ID, score) con desempate por ID.

    Cada lista aporta el rango original de la primera aparición del ID.
    Los rangos empiezan en uno y los scores de entrada se ignoran.
    """
    totals = {}
    for ranking in rankings:
        first_rank = {}
        for rank, item in enumerate(ranking, start=1):
            doc_id = item if isinstance(item, str) else str(item[0])
            first_rank.setdefault(doc_id, rank)
        for doc_id, rank in first_rank.items():
            totals[doc_id] = totals.get(doc_id, 0.0) + 1.0 / (rrf_k + rank)
    return sorted(totals.items(), key=lambda result: (-result[1], result[0]))[:top_k]
