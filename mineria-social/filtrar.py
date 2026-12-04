#!/usr/bin/env python3
"""Filtra ventanas de Meta Stack Exchange y conserva la procedencia de cada fila."""

import argparse
from collections import Counter
import csv
from datetime import datetime
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from unicodedata import normalize
from urllib.parse import parse_qs, urlsplit

from langdetect import DetectorFactory, detect_langs
from langdetect.lang_detect_exception import LangDetectException
from rapidfuzz import fuzz, process

from evaluar_regla import CLASSES, TAG_TO_CLASS
from recolectar import EMAIL, HOST, LICENSE, LICENSE_URL, BodyText, reference_ids, write_jsonl


URL = re.compile(r"https?://[^\s<>]+", re.I)
WORDS = re.compile(r"[^\W\d_]+", re.UNICODE)
HTML_BLOCK = re.compile(r"<(pre|code|blockquote)\b[^>]*>.*?</\1\s*>", re.I | re.S)
QUOTE = re.compile(r"<blockquote\b[^>]*>(.*?)</blockquote\s*>", re.I | re.S)
IMAGE = re.compile(r"<(?:img|iframe|video|object|embed)\b", re.I)
PII = re.compile(
    r"\b(?:my|his|her|their)\s+(?:e-?mail address|phone number|home address|"
    r"mobile number|social security number|passport number)\s*(?:is|:)\s*\S+"
    r"|(?<!\w)\+\d{1,3}[ .-](?:\(?\d{2,4}\)?[ .-]){1,3}\d{3,4}\b"
    r"|\b(?:api[_ -]?key|access[_ -]?token|password)\s*[=:]\s*['\"]?[a-z\d_+=/.-]{12,}\b",
    re.I,
)
CONTEXT = re.compile(
    r"\b(?:see|look at|as shown in)\s+(?:the\s+)?(?:link|screenshot|image|picture|video)"
    r"|\b(?:this|the)\s+(?:link|screenshot|image|picture|video)\s+(?:shows|explains)\b",
    re.I,
)
META = re.compile(
    r"\bstack\s*(?:exchange|overflow)\b|\bstackapps\b|\b(?:meta|se|mse|mso)\b"
    r"|\b(?:question|answer|comment|reputation|privilege|moderator|moderation|flag|tag|badge|bounty"
    r"|vot(?:e|ing)|profile|account|post|edit|revision|site|community|review|queue|search|"
    r"pagination|toolbar|sidebar|notification|inbox|feed|chat|link|interface|page|button)\w*\b",
    re.I,
)
ANNOUNCEMENT = re.compile(
    r"\b(?:scheduled maintenance|community (?:notice|update)|announcement|release notes|changelog|"
    r"site maintenance|is (?:now available|going away)|welcome to)\b", re.I,
)
INTENT = re.compile(r"\?|\b(?:please|should|could we|can we|suggest|request|opinion|feedback|bug|broken)\b", re.I)
DUPLICATE_SCORE = 93
MIN_WORDS = 18
MIN_ENGLISH = 0.90


def read_jsonl(path):
    with path.open(encoding="utf-8") as file:
        return [json.loads(line) for line in file]


def plain_text(html):
    parser = BodyText()
    parser.feed(html)
    parser.close()
    return " ".join("".join(parser.parts).split())


def signature(text):
    return " ".join(re.findall(r"\w+", normalize("NFKC", text).casefold()))


def english(text):
    try:
        lang = detect_langs(text)[0]
    except (LangDetectException, IndexError):
        return False
    return lang.lang == "en" and lang.prob >= MIN_ENGLISH


def exclusion(row):
    title, html, body = row["titulo"], row["cuerpo_html"], row["texto"]
    full = f"{title} {body}"
    prose = URL.sub(" ", plain_text(HTML_BLOCK.sub(" ", html)))
    words = len(WORDS.findall(prose))
    closed = (row["motivo_cierre"] or "").casefold()
    if not full or EMAIL.search(full) or "mailto:" in html.casefold() or PII.search(full):
        return "posible_dato_personal_o_secreto"
    if re.search(r"spam|off.topic|not about|rude or abusive", closed):
        return "cierre_por_spam_o_fuera_de_tema"
    for quote in QUOTE.findall(html):
        if len(WORDS.findall(plain_text(quote))) >= 25:
            # La licencia de la publicación no acredita por sí sola la de esta cita.
            return "cita_extensa_de_procedencia_no_verificada"
    if words < MIN_WORDS:
        return "texto_autonomo_insuficiente"
    if words < 45 and (IMAGE.search(html) or CONTEXT.search(prose)):
        return "posible_dependencia_de_enlace_o_imagen"
    if not english(f"{title} {prose}"):
        return "ingles_no_confirmado"
    if not META.search(f"{title} {prose}"):
        return "pertinencia_no_confirmada"
    if ANNOUNCEMENT.search(title) and not INTENT.search(prose):
        return "anuncio_sin_peticion"
    if words < 45 and URL.search(html) and re.search(
        r"\b(?:buy now|discount code|limited offer|visit my website)\b", full, re.I,
    ):
        return "posible_publicidad"
    return None


def require(condition, message):
    if not condition:
        raise ValueError(message)


def verify_candidate(row, pages, start, stop, reference):
    pid = row["id"]
    origin = row["captura"]["consulta"]
    attr = row["atribucion"]
    created = datetime.fromisoformat(row["creado_utc"])
    source_tags = TAG_TO_CLASS.keys() & set(row["etiquetas_fuente"])
    require(
        pid not in reference and type(pid) is int and pid > 0
        and start <= created.date().isoformat() < stop and created.utcoffset().total_seconds() == 0
        and len(source_tags) == 1 and TAG_TO_CLASS[next(iter(source_tags))] == row["etiqueta_regla"]
        and origin in pages and pages[origin]["captured_at"] == row["captura"]["fecha_utc"]
        and pages[origin]["tag"] in source_tags
        and attr["licencia"] == LICENSE and attr["url_licencia"] == LICENSE_URL
        and attr["consulta_licencia"] in pages and bool(attr["autor"].strip())
        and urlsplit(attr["url"]).scheme == "https" and urlsplit(attr["url"]).hostname == HOST
        and urlsplit(attr["url"]).path.split("/")[1:3] == ["questions", str(pid)]
        and attr["historial"] == f"https://{HOST}/posts/{pid}/revisions"
        and plain_text(row["cuerpo_html"]) == row["texto"],
        f"Trazabilidad incoherente para {pid}.",
    )


def verify_window(window, summary, candidates, rejects, reference):
    start, stop = summary["ventana_utc"]
    pages = {query["query"]: query for query in summary["consultas"]}
    captures = {url: query for url, query in pages.items() if query["purpose"] == "captura"}
    fromdate = str(int(datetime.fromisoformat(start + "T00:00:00+00:00").timestamp()))
    todate = str(int(datetime.fromisoformat(stop + "T00:00:00+00:00").timestamp()) - 1)
    for url, query in captures.items():
        parts = urlsplit(url)
        params = parse_qs(parts.query)
        require(parts.scheme == "https" and parts.netloc == "api.stackexchange.com"
                and parts.path == "/2.3/questions" and params.get("site") == [summary["sitio"]]
                and params.get("fromdate") == [fromdate] and params.get("todate") == [todate]
                and params.get("tagged") == [query["tag"]] and params.get("page") == [str(query["page"])],
                f"Consulta incoherente en {window.name}.")
    expected = Counter((q["tag"], q["page"]) for q in captures.values() if q["http_status"] == 200)
    require(all(n == 1 for n in expected.values()), f"Consulta repetida en {window.name}.")
    for tag in TAG_TO_CLASS:
        tag_pages = [q for q in captures.values() if q["tag"] == tag and q["http_status"] == 200]
        require([q["page"] for q in tag_pages] == list(range(1, len(tag_pages) + 1)),
                f"Paginación interrumpida en {window.name}/{tag}.")
        if summary["estado_por_etiqueta"][tag] == "completa":
            require(bool(tag_pages) and all(q["has_more"] for q in tag_pages[:-1])
                    and tag_pages[-1]["has_more"] is False, f"Cobertura incoherente en {window.name}/{tag}.")
    for row in candidates:
        verify_candidate(row, pages, start, stop, reference)
    ref_count = sum(summary["referencias_excluidas_por_consulta"].values())
    require(
        summary["recibidas"] == len(candidates) + len(rejects) + ref_count
        and summary["admitidas_provisionales"] == len(candidates)
        and summary["descartadas"] == len(rejects) + ref_count
        and not reference.intersection(row["id"] for row in rejects),
        f"Recuento incoherente en {window.name}.",
    )
    raw = window / "original.jsonl"
    if not raw.exists():
        return None
    original_rows = {}
    appearances = Counter()
    observed = Counter()
    for entry in read_jsonl(raw):
        item, url = entry["publicacion"], entry["consulta"]
        q = captures[url]
        pid = item["question_id"]
        key = (q["tag"], pid)
        require(pid not in reference and entry["fecha_utc"] == q["captured_at"]
                and q["tag"] in item["tags"], f"Solicitud original incoherente para {pid}.")
        original_rows.setdefault((url, pid), item)
        appearances[key] += 1
        observed[url] += 1
    omitted = Counter()
    for url, q in captures.items():
        missing = q["received"] - observed[url]
        require(missing >= 0, f"Sobran filas originales en {window.name}.")
        omitted[q["tag"]] += missing
    require(omitted == Counter(summary["referencias_excluidas_por_consulta"]),
            f"Faltan filas originales en {window.name}.")
    decisions = Counter((captures[r["captura"]["consulta"]]["tag"], r["id"]) for r in candidates)
    decisions.update((r["etiqueta_consultada"], r["id"]) for r in rejects)
    require(decisions == appearances, f"Las decisiones no cubren la captura en {window.name}.")
    for row in candidates:
        item = original_rows[(row["captura"]["consulta"], row["id"])]
        require(item["body"] == row["cuerpo_html"]
                and item["tags"] == row["etiquetas_fuente"], f"Desajuste con el original para {row['id']}.")
    return sum(appearances.values())


def combined(args):
    reference = reference_ids(args.referencia, args.sha256)
    DetectorFactory.seed = 0
    reference_texts = [signature(row["texto"]) for row in read_jsonl(args.referencia)]
    originals, accepted, rejects, windows = [], [], [], {}
    accepted_ids, accepted_texts = set(), []
    for window in sorted(args.ventanas, key=lambda p: p.name):
        name = window.name.removesuffix("-verificado")
        require(name not in windows, f"Ventana repetida: {name}.")
        summary = json.loads((window / "recuento.json").read_text(encoding="utf-8"))
        require(summary["referencia_sha256"] == args.sha256, f"Referencia distinta en {name}.")
        candidates = read_jsonl(window / "muestra.jsonl")
        initial_rejects = read_jsonl(window / "descartes.jsonl")
        raw_count = verify_window(window, summary, candidates, initial_rejects, reference)
        rejects.extend(dict(row, ventana=name, etapa="captura") for row in initial_rejects)
        per_class, per_reason = Counter(), Counter()
        for row in candidates:
            pid = row["id"]
            original = dict(row, ventana=name)
            originals.append(original)
            body = signature(row["texto"])
            if pid in accepted_ids:
                reason = "id_repetido_entre_ventanas"
            elif body in reference_texts:
                reason = "texto_igual_a_referencia"
            elif body in accepted_texts:
                reason = "texto_repetido_en_corpus"
            else:
                reason = exclusion(row)
                if reason is None and process.extractOne(
                    body, reference_texts, scorer=fuzz.ratio, score_cutoff=DUPLICATE_SCORE,
                ):
                    reason = "texto_cercano_a_referencia"
                if reason is None and process.extractOne(
                    body, accepted_texts, scorer=fuzz.ratio, score_cutoff=DUPLICATE_SCORE,
                ):
                    reason = "texto_cercano_en_corpus"
            if reason:
                per_reason[reason] += 1
                rejects.append({"id": pid, "ventana": name, "etapa": "contenido", "motivo": reason,
                                "etiqueta_regla": row["etiqueta_regla"], "captura": row["captura"]})
                continue
            accepted_ids.add(pid)
            accepted_texts.append(body)
            per_class[row["etiqueta_regla"]] += 1
            filtered = {key: value for key, value in original.items() if key != "cuerpo_html"}
            filtered["idioma_verificado"] = "en"
            filtered["metodo_idioma"] = "langdetect 1.0.9, semilla 0"
            accepted.append(filtered)
        by_tag = Counter()
        for query in summary["consultas"]:
            if query["purpose"] == "captura":
                by_tag[query["tag"]] += query["received"]
        windows[name] = {
            "ventana_utc": summary["ventana_utc"], "recibidas": summary["recibidas"],
            "recibidas_por_etiqueta_consultada": dict(by_tag),
            "filas_originales_de_api": raw_count, "candidatas": len(candidates),
            "filtradas": sum(per_class.values()),
            "filtradas_por_clase": {label: per_class[label] for label in CLASSES},
            "exclusiones_captura": summary["descartes_por_motivo"],
            "exclusiones_contenido": dict(per_reason),
            "estado_por_etiqueta": summary["estado_por_etiqueta"],
            "paginas_captura": sum(q["purpose"] == "captura" for q in summary["consultas"]),
            "peticiones_totales": len(summary["consultas"]),
            "ultima_cuota": summary["consultas"][-1]["quota_remaining"] if summary["consultas"] else None,
            "interrupcion": summary["interrupcion"],
        }
    valid = len(accepted)
    require(valid == len(accepted_ids) == len(set(accepted_texts)) and not reference & accepted_ids,
            "IDs o textos duplicados en el corpus filtrado.")
    ref_excluded = sum(w["exclusiones_captura"].get("id_de_referencia", 0) for w in windows.values())
    received = sum(w["recibidas"] for w in windows.values())
    require(received == valid + len(rejects) + ref_excluded, "El total de decisiones no concilia.")
    counts = Counter(row["etiqueta_regla"] for row in accepted)
    result = {
        "referencia_sha256": args.sha256, "recibidas": received, "candidatas": len(originals),
        "filtradas": valid, "filtradas_por_clase": {label: counts[label] for label in CLASSES},
        "exclusiones": len(rejects) + ref_excluded,
        "exclusiones_por_motivo": dict(Counter(row["motivo"] for row in rejects)),
        "apariciones_referencia_excluidas": ref_excluded, "solape_ids_referencia": 0,
        "ids_duplicados_filtrado": 0, "textos_exactos_duplicados_filtrado": 0,
        "umbral_similitud_indel_normalizada": DUPLICATE_SCORE,
        "umbral_ingles": MIN_ENGLISH, "minimo_palabras_prosa": MIN_WORDS,
        "deficit_minimo_1000": max(0, 1000 - valid), "deficit_objetivo_2000": max(0, 2000 - valid),
        "ventanas": windows,
    }
    return originals, accepted, rejects, result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--referencia", required=True, type=Path)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--salida", required=True, type=Path)
    parser.add_argument("ventanas", nargs="+", type=Path)
    args = parser.parse_args()
    if args.salida.exists():
        parser.error("El directorio de salida ya existe.")
    originals, accepted, rejects, result = combined(args)
    args.salida.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=args.salida.parent) as temp:
        stage = Path(temp)
        write_jsonl(stage / "original.jsonl", originals)
        write_jsonl(stage / "filtrado.jsonl", accepted)
        write_jsonl(stage / "descartes.jsonl", rejects)
        (stage / "recuento.json").write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n",
                                           encoding="utf-8")
        with (stage / "recuento-ventanas.csv").open("w", encoding="utf-8", newline="") as file:
            writer = csv.writer(file)
            writer.writerow(["ventana", "desde_utc", "hasta_utc_exclusiva", "recibidas",
                             "candidatas", "filtradas", *CLASSES])
            for name, row in result["ventanas"].items():
                writer.writerow([name, *row["ventana_utc"], row["recibidas"], row["candidatas"],
                                 row["filtradas"], *(row["filtradas_por_clase"][label] for label in CLASSES)])
        stage.rename(args.salida)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
