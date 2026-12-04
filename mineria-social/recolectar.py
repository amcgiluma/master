#!/usr/bin/env python3
"""Recoge publicaciones candidatas de Meta Stack Exchange por tramos UTC."""

import argparse
from collections import Counter
from datetime import date, datetime, time, timezone
import gzip
from hashlib import sha256
from html import unescape
from html.parser import HTMLParser
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from unicodedata import normalize
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

from evaluar_regla import CLASSES, CONFLICT, NO_TAG, TAG_TO_CLASS


SITE = "meta.stackexchange"
HOST = SITE + ".com"
ENDPOINT = "https://api.stackexchange.com/2.3/questions"
# Filtro seguro e inmutable: withbody más cierre, migración y recuento de comentarios.
FILTER = "!2vHqlW)1idY*y*4O4HFN67yAXIGVGjACPpLxYwB_iu"
LICENSE = "CC BY-SA 4.0"
LICENSE_URL = "https://creativecommons.org/licenses/by-sa/4.0/"
FIRST_DATE = date(2018, 5, 2)
EMAIL = re.compile(r"[\w.+%-]+@[\w.-]+\.[a-zA-Z]{2,}")


class CaptureStopped(Exception):
    """La API impide completar la ventana en esta ejecución."""


class BodyText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag in {"p", "br", "li", "pre", "blockquote", "div", "tr", "h1", "h2", "h3"}:
            self.parts.append(" ")

    def handle_endtag(self, tag):
        self.handle_starttag(tag, ())

    def handle_data(self, data):
        self.parts.append(data)


def utcnow():
    return datetime.now(timezone.utc).isoformat()


def unix(day):
    return int(datetime.combine(day, time(), timezone.utc).timestamp())


def write_jsonl(path, rows):
    with path.open("w", encoding="utf-8") as file:
        for row in rows:
            file.write(json.dumps(row, ensure_ascii=False) + "\n")


def reference_ids(path, expected_hash):
    content = path.read_bytes()
    if sha256(content).hexdigest() != expected_hash.lower():
        raise ValueError("El SHA-256 de la referencia no coincide.")
    ids = [json.loads(line)["id"] for line in content.splitlines()]
    if len(ids) != 50 or len(set(ids)) != 50 or any(type(i) is not int or i <= 0 for i in ids):
        raise ValueError("Se esperaban exactamente 50 IDs válidos y únicos.")
    return set(ids)


def get_page(endpoint, params):
    url = endpoint + "?" + urlencode(params)
    request = Request(url, headers={"User-Agent": "MetaStackExchangeCorpus/1.0"})
    try:
        try:
            response = urlopen(request, timeout=30)
        except HTTPError as error:
            response = error
        with response:
            payload = response.read()
            if payload.startswith(b"\x1f\x8b"):
                payload = gzip.decompress(payload)
            data = json.loads(payload)
            status = response.code
            retry_after = response.headers.get("Retry-After")
    except (OSError, ValueError, URLError) as error:
        raise CaptureStopped(f"Fallo al leer la API ({type(error).__name__}).") from error
    if not isinstance(data, dict):
        raise CaptureStopped("La respuesta de la API no es un objeto JSON.")
    return data, url, status, retry_after


def capture_page(queries, endpoint, params, tag, args):
    if queries:
        last = queries[-1]
        if last["quota_remaining"] <= args.reserva_cuota:
            raise CaptureStopped("Se alcanzó la reserva de cuota.")
        # Una espera común respeta el backoff incluso al cambiar de método.
        backoff = last["backoff_seconds"]
        if backoff > args.espera_maxima:
            raise CaptureStopped(f"La API pide esperar {backoff} s. Se conservan las páginas leídas.")
        sleep(max(0, last["_received_at"] + max(0.35, backoff) - monotonic()))
    data, url, status, retry_after = get_page(endpoint, params)
    items = data.get("items")
    backoff = data.get("backoff", 0)
    entry = {
        "query": url, "captured_at": utcnow(), "http_status": status,
        "tag": tag, "page": params["page"], "_received_at": monotonic(),
        "purpose": "captura" if endpoint == ENDPOINT else "verificacion_licencia",
        "received": len(items) if isinstance(items, list) else 0,
        "has_more": data.get("has_more"), "backoff_seconds": backoff,
        "quota_max": data.get("quota_max"), "quota_remaining": data.get("quota_remaining"),
    }
    queries.append(entry)
    if status != 200 or "error_id" in data:
        entry.update(api_error=data.get("error_name"), retry_after=retry_after)
        raise CaptureStopped(f"La API devolvió HTTP {status} ({data.get('error_name')}).")
    if (type(backoff) is not int or backoff < 0 or not isinstance(items, list)
            or type(entry["has_more"]) is not bool
            or type(entry["quota_remaining"]) is not int or type(entry["quota_max"]) is not int):
        raise CaptureStopped("La API no devolvió los campos de control esperados.")
    return items, entry


def complete_licenses(items, queries, tag, args):
    missing = {item["question_id"]: item for item in items if not item.get("content_license")}
    if not missing:
        return
    ids = ";".join(str(post_id) for post_id in missing)
    endpoint = f"{ENDPOINT}/{ids}"
    matches, origin = capture_page(
        queries, endpoint, {"site": SITE, "filter": "withbody", "pagesize": 100, "page": 1},
        tag, args,
    )
    if origin["has_more"]:
        raise CaptureStopped("La consulta por ID devolvió una página incompleta.")
    for match in matches:
        original = missing.get(match["question_id"])
        if original and all(original.get(key) == match.get(key)
                            for key in ("title", "body", "creation_date", "last_edit_date")):
            original["content_license"] = match.get("content_license")
            original["license_query"] = origin["query"]


def candidate(item, origin, seen_ids, seen_text):
    post_id = item["question_id"]
    tags = item["tags"]
    if origin["tag"] not in tags:
        raise CaptureStopped("La API devolvió una publicación sin la etiqueta consultada.")
    if post_id in seen_ids:
        return None, "id_repetido"
    seen_ids.add(post_id)
    matched = TAG_TO_CLASS.keys() & set(tags)
    if len(matched) != 1:
        return None, CONFLICT if matched else NO_TAG
    reason = item.get("closed_reason", "").casefold()
    if "duplicate" in reason:
        return None, "cerrada_como_duplicada"
    if item.get("migrated_from") or item.get("migrated_to"):
        return None, "publicacion_migrada"
    if item.get("content_license") != LICENSE:
        return None, "licencia_no_verificada"
    link = item.get("link", "")
    url = urlsplit(link)
    owner = item.get("owner", {})
    author = unescape(owner.get("display_name", "")).strip()
    if (url.scheme, url.hostname) != ("https", HOST) or url.path.split("/")[1:3] != ["questions", str(post_id)]:
        return None, "enlace_original_no_verificado"
    if not author or owner.get("user_type") == "does_not_exist":
        return None, "autor_no_atribuible"
    body = item.get("body", "")
    title = unescape(item.get("title", "")).strip()
    parser = BodyText()
    parser.feed(body)
    parser.close()
    body_text = " ".join("".join(parser.parts).split())
    if not title or not body_text:
        return None, "sin_texto"
    if EMAIL.search(title + " " + body_text) or "mailto:" in body.casefold():
        return None, "posible_correo_en_el_texto"
    normalized = normalize("NFKC", f"{title} {body_text}").casefold()
    signature = " ".join(re.findall(r"\w+", normalized))
    if signature in seen_text:
        return None, "texto_repetido"
    seen_text.add(signature)
    label = TAG_TO_CLASS[matched.pop()]
    return {
        "id": post_id, "titulo": title, "cuerpo_html": body, "texto": body_text,
        "idioma_verificado": None, "creado_utc": datetime.fromtimestamp(
            item["creation_date"], timezone.utc).isoformat(),
        "ultima_edicion_utc": datetime.fromtimestamp(item["last_edit_date"], timezone.utc).isoformat()
        if "last_edit_date" in item else None,
        "etiquetas_fuente": tags, "etiqueta_regla": label, "puntuacion": item.get("score"),
        "respuestas": item.get("answer_count"), "comentarios": item.get("comment_count"),
        "visitas": item.get("view_count"), "motivo_cierre": item.get("closed_reason"),
        "captura": {"consulta": origin["query"], "fecha_utc": origin["captured_at"]},
        "atribucion": {
            "fuente": "Meta Stack Exchange (Stack Exchange Network)", "url": link,
            "autor": author, "perfil": owner.get("link"),
            "historial": f"https://{HOST}/posts/{post_id}/revisions",
            "licencia": LICENSE, "url_licencia": LICENSE_URL,
            "consulta_licencia": item.get("license_query", origin["query"]),
            "cambios": "Conversión de HTML a texto sin imágenes e incorporación de etiqueta automática.",
        },
    }, None


def collect(args, excluded, original=None):
    queries, admitted, discarded = [], [], []
    seen_ids, seen_text = set(), set()
    overlaps = Counter()
    coverage = dict.fromkeys(TAG_TO_CLASS, "sin_consultar")
    start, stop = unix(args.desde), unix(args.hasta)
    params = {
        "site": SITE, "fromdate": start, "todate": stop - 1, "sort": "creation",
        "order": "asc", "pagesize": args.tamano, "filter": FILTER,
    }
    stopped = None
    try:
        for tag in TAG_TO_CLASS:
            for page in range(1, args.paginas + 1):
                items, origin = capture_page(
                    queries, ENDPOINT, dict(params, tagged=tag, page=page), tag, args,
                )
                eligible = []
                for item in items:
                    post_id = item["question_id"]
                    if type(post_id) is not int or post_id <= 0 or not start <= item["creation_date"] < stop:
                        raise CaptureStopped("La API devolvió un ID inválido o una fecha fuera del tramo.")
                    if post_id in excluded:
                        overlaps[tag] += 1
                        continue
                    if original is not None:
                        original.write(json.dumps({
                            "consulta": origin["query"], "fecha_utc": origin["captured_at"],
                            "publicacion": item,
                        }, ensure_ascii=False) + "\n")
                    eligible.append(item)
                try:
                    complete_licenses(eligible, queries, tag, args)
                except CaptureStopped as error:
                    stopped = str(error)
                for item in eligible:
                    row, reason = candidate(item, origin, seen_ids, seen_text)
                    if reason:
                        discarded.append({"id": item["question_id"], "etiqueta_consultada": tag, "motivo": reason})
                    else:
                        admitted.append(row)
                coverage[tag] = "truncada" if origin["has_more"] else "completa"
                if stopped:
                    raise CaptureStopped(stopped)
                if not origin["has_more"]:
                    break
    except (CaptureStopped, KeyError, TypeError, ValueError) as error:
        stopped = str(error)

    counts = Counter(row["etiqueta_regla"] for row in admitted)
    reasons = Counter(row["motivo"] for row in discarded)
    reasons["id_de_referencia"] = sum(overlaps.values())
    for query in queries:
        del query["_received_at"]
    summary = {
        "sitio": SITE, "ventana_utc": [args.desde.isoformat(), args.hasta.isoformat()],
        "extremo_superior_excluido": True, "filtro": FILTER, "consultas": queries,
        "estado_por_etiqueta": coverage, "interrupcion": stopped,
        "recibidas": sum(query["received"] for query in queries if query["purpose"] == "captura"),
        "admitidas_provisionales": len(admitted), "descartadas": sum(reasons.values()),
        "admitidas_por_clase": {label: counts[label] for label in CLASSES},
        "descartes_por_motivo": dict(reasons), "referencias_excluidas_por_consulta": dict(overlaps),
        "solape_exportado": len(excluded & {row["id"] for row in admitted + discarded}),
        "revisiones_pendientes": ["idioma", "pertinencia", "contexto autónomo", "datos personales",
                                 "material de terceros", "duplicados cercanos"],
        "referencia_sha256": args.sha256,
    }
    return admitted, discarded, summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--desde", type=date.fromisoformat, required=True, help="Fecha inicial UTC inclusive")
    parser.add_argument("--hasta", type=date.fromisoformat, required=True, help="Fecha final UTC exclusiva")
    parser.add_argument("--referencia", type=Path, required=True, help="JSONL congelado de 50 filas")
    parser.add_argument("--sha256", required=True, help="Hash verificado de la referencia congelada")
    parser.add_argument("--salida", type=Path, required=True, help="Directorio nuevo para este tramo")
    parser.add_argument("--tamano", type=int, default=100, choices=range(1, 101), metavar="1..100")
    parser.add_argument("--paginas", type=int, default=25, choices=range(1, 26), metavar="1..25")
    parser.add_argument("--reserva-cuota", type=int, default=5)
    parser.add_argument("--espera-maxima", type=int, default=120, help="Segundos máximos de backoff asumibles")
    parser.add_argument("--guardar-original", action="store_true",
                        help="Conservar el resultado original de cada consulta fuera de la referencia")
    args = parser.parse_args()
    if not FIRST_DATE <= args.desde < args.hasta <= datetime.now(timezone.utc).date():
        parser.error("Indica un tramo cerrado, posterior o igual al 02/05/2018.")
    if args.reserva_cuota < 0 or args.espera_maxima < 0:
        parser.error("La reserva y la espera deben ser no negativas.")
    if args.salida.exists():
        parser.error("El directorio de salida ya existe.")
    try:
        excluded = reference_ids(args.referencia, args.sha256)
    except (OSError, KeyError, TypeError, ValueError) as error:
        parser.error(str(error))

    args.salida.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=args.salida.parent) as temp:
        stage = Path(temp)
        if args.guardar_original:
            with (stage / "original.jsonl").open("w", encoding="utf-8") as original:
                admitted, discarded, summary = collect(args, excluded, original)
        else:
            admitted, discarded, summary = collect(args, excluded)
        write_jsonl(stage / "muestra.jsonl", admitted)
        write_jsonl(stage / "descartes.jsonl", discarded)
        (stage / "recuento.json").write_text(
            json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
        )
        stage.rename(args.salida)
    print(f"Meta Stack Exchange (Stack Exchange Network) · {args.salida / 'recuento.json'}")
    return 2 if summary["interrupcion"] or "truncada" in summary["estado_por_etiqueta"].values() else 0


if __name__ == "__main__":
    raise SystemExit(main())
