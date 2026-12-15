#!/usr/bin/env python3
"""Calcula métricas con Gephi 0.11.4 y las contrasta con GEXF estáticos."""
import argparse
from collections import deque
from hashlib import sha256
import json
from math import fsum, isclose
from pathlib import Path
import shutil
import sys

sys.dont_write_bytecode = True
from preparar_grafos_gephi import (
    DEFAULT_GEPHI_HOME, GRAFOS_ORDEN, GephiJVM, compare_graph_fidelity,
    inspect_gephi_workspace, parse_gexf_raw, sha256_file,
)

PLUGIN = "org/gephi/statistics/plugin/"
GRAPH = "org/gephi/graph/api/"
PROJECT = "org/gephi/project/api/"
COLUMNS = {
    "Degree": ("degree", "indegree", "outdegree"),
    "WeightedDegree": ("weighted degree", "weighted indegree", "weighted outdegree"),
    "GraphDistance": ("eccentricity", "closnesscentrality", "betweenesscentrality"),
    "ClusteringCoefficient": ("clustering",),
    "ConnectedComponents": ("componentnumber", "strongcompnum"),
}


def reference(raw):
    nodes = sorted(raw["_node_ids_set"])
    outgoing = {node: set() for node in nodes}
    incoming = {node: set() for node in nodes}
    directed_weights, undirected_loop_weights, weights = [], [], []
    for _, source, target, directed, weight in raw["_edge_records"]:
        weights.append(weight)
        if directed:
            directed_weights.append(weight)
        elif source == target:
            undirected_loop_weights.append(weight)
        if source == target:
            continue
        outgoing[source].add(target)
        incoming[target].add(source)
        if not directed:
            outgoing[target].add(source)
            incoming[source].add(target)
    weak = {node: outgoing[node] | incoming[node] for node in nodes}

    def distances(source, adjacency):
        dist = {source: 0}
        queue = deque([source])
        while queue:
            node = queue.popleft()
            for neighbor in adjacency[node]:
                if neighbor not in dist:
                    dist[neighbor] = dist[node] + 1
                    queue.append(neighbor)
        return dist

    remaining_weak, remaining_strong = set(nodes), set(nodes)
    weak_count = strong_count = diameter = pair_count = distance_sum = 0
    clustering_clean, clustering_native = {}, {}
    loops = {source for _, source, target, _, _ in raw["_edge_records"] if source == target}
    directed_graph = raw["direction_effective"] != "undirected"
    for node in nodes:
        dist = distances(node, outgoing)
        pair_count += len(dist) - 1
        distance_sum += sum(dist.values())
        diameter = max(diameter, max(dist.values()))
        if node in remaining_weak:
            remaining_weak.difference_update(distances(node, weak))
            weak_count += 1
        if directed_graph and node in remaining_strong:
            remaining_strong.difference_update(dist.keys() & distances(node, incoming).keys())
            strong_count += 1
        neighbors = weak[node]
        links = sum(len(outgoing[neighbor] & neighbors) for neighbor in neighbors)
        possible = len(neighbors) * (len(neighbors) - 1)
        clustering_clean[node] = links / possible if possible else 0.0
        # En modo dirigido Gephi admite el propio nodo como vecino si tiene bucle.
        # Cuenta solo arcos entre vecinos distintos.
        native_neighbors = neighbors | {node} if directed_graph and node in loops else neighbors
        native_possible = len(native_neighbors) * (len(native_neighbors) - 1)
        native_links = sum(len(outgoing[neighbor] & native_neighbors) for neighbor in native_neighbors)
        clustering_native[node] = native_links / native_possible if native_possible else 0.0

    eligible = [node for node in nodes if directed_graph or len(weak[node]) >= 2]
    n = len(nodes)
    summary = {
        "nodos": n, "aristas": len(weights), "dirigidas": len(directed_weights),
        "no_dirigidas": len(weights) - len(directed_weights),
        "bucles": raw["self_loops_count"], "pesos_explicitos": raw["explicit_weight_edges"],
        "peso_min": min(weights), "peso_max": max(weights), "suma_pesos": fsum(weights),
        "longitud_media": distance_sum / pair_count if pair_count else None,
        "diametro_finito": diameter, "pares_alcanzables": pair_count,
        "pares_inalcanzables": n * (n - 1) - pair_count,
        "componentes_debiles": weak_count,
        "componentes_fuertes": strong_count if directed_graph else None,
        "clustering_sin_bucles_todos": fsum(clustering_clean.values()) / n,
        "clustering_convencion_gephi": fsum(clustering_native[node] for node in eligible) / len(eligible),
        "nodos_promedio_clustering_gephi": len(eligible),
        "grado_total": 2 * len(weights) / n, "fuerza_total": 2 * fsum(weights) / n,
        "grado_arcos_entrada_salida": len(directed_weights) / n if directed_graph else None,
        "fuerza_arcos_entrada_salida": fsum(directed_weights) / n if directed_graph else None,
        "peso_bucles_no_dirigidos": fsum(undirected_loop_weights),
    }

    return summary, clustering_native


class GephiMetrics:
    def __init__(self, home):
        self.j = GephiJVM(home)
        j = self.j
        lookup_class = "org/openide/util/Lookup"
        method = j.smid(lookup_class, "getDefault", "()Lorg/openide/util/Lookup;")
        lookup = j.call_static_obj(lookup_class, method)
        get = j.mid(lookup_class, "lookup", "(Ljava/lang/Class;)Ljava/lang/Object;")
        self.pc = j.call_obj(lookup, get, j.cls(PROJECT + "ProjectController"))
        self.gc = j.call_obj(lookup, get, j.cls(GRAPH + "GraphController"))

    def open(self, path):
        return self.j.call_obj(self.pc, self.j.mid(
            PROJECT + "ProjectController", "openProject", "(Ljava/io/File;)Lorg/gephi/project/api/Project;"
        ), self.j.new_file(path))

    def close(self, project):
        owner = PROJECT + "ProjectController"
        self.j.call_void(self.pc, self.j.mid(owner, "closeCurrentProject", "()V"))
        self.j.call_void(self.pc, self.j.mid(owner, "removeProject", "(Lorg/gephi/project/api/Project;)V"), project)

    def save(self, project, path):
        self.j.call_void(self.pc, self.j.mid(
            PROJECT + "ProjectController", "saveProject", "(Lorg/gephi/project/api/Project;Ljava/io/File;)V"
        ), project, self.j.new_file(path))

    def workspaces(self, project):
        j = self.j
        workspaces = j.call_obj(project, j.mid(PROJECT + "Project", "getWorkspaces", "()Ljava/util/Collection;"))
        for workspace in j.iter_java(workspaces):
            info = inspect_gephi_workspace(j, self.gc, workspace)
            model = j.call_obj(self.gc, j.mid(
                GRAPH + "GraphController", "getGraphModel",
                "(Lorg/gephi/project/api/Workspace;)Lorg/gephi/graph/api/GraphModel;"
            ), workspace)
            yield info, model

    def execute(self, model, directed):
        j = self.j
        table = j.call_obj(model, j.mid(GRAPH + "GraphModel", "getNodeTable", "()Lorg/gephi/graph/api/Table;"))
        has_column = j.mid(GRAPH + "Table", "hasColumn", "(Ljava/lang/String;)Z")
        remove = j.mid(GRAPH + "Table", "removeColumn", "(Ljava/lang/String;)V")
        for keys in COLUMNS.values():
            for key in keys:
                column_id = j.jstring(key)
                if j.call_bool(table, has_column, column_id):
                    j.call_void(table, remove, column_id)
                j.delete_ref(column_id)
        result = {}
        for plugin, getters in {
            "Degree": {"grado_medio": ("getAverageDegree", "D")},
            "WeightedDegree": {"grado_ponderado_medio": ("getAverageDegree", "D")},
            "GraphDistance": {"longitud_media": ("getPathLength", "D"), "diametro_finito": ("getDiameter", "D")},
            "ClusteringCoefficient": {"clustering": ("getAverageClusteringCoefficient", "D")},
            "ConnectedComponents": {"componentes_debiles": ("getConnectedComponentsCount", "I")},
        }.items():
            owner = PLUGIN + plugin
            stat = j.new(owner, "()V")
            if plugin in {"GraphDistance", "ClusteringCoefficient", "ConnectedComponents"}:
                j.call_void(stat, j.mid(owner, "setDirected", "(Z)V"), directed)
            j.call_void(stat, j.mid(owner, "execute", "(Lorg/gephi/graph/api/GraphModel;)V"), model)
            for key, (getter, kind) in getters.items():
                call = j.call_double if kind == "D" else j.call_int
                result[key] = call(stat, j.mid(owner, getter, "()" + kind))
        return result

    def columns(self, model):
        j = self.j
        table = j.call_obj(model, j.mid(GRAPH + "GraphModel", "getNodeTable", "()Lorg/gephi/graph/api/Table;"))
        graph = j.call_obj(model, j.mid(GRAPH + "GraphModel", "getGraph", "()Lorg/gephi/graph/api/Graph;"))
        nodes = j.call_obj(graph, j.mid(GRAPH + "Graph", "getNodes", "()Lorg/gephi/graph/api/NodeIterable;"))
        get_column = j.mid(GRAPH + "Table", "getColumn", "(Ljava/lang/String;)Lorg/gephi/graph/api/Column;")
        get_value = j.mid(GRAPH + "Element", "getAttribute", "(Lorg/gephi/graph/api/Column;)Ljava/lang/Object;")
        get_id = j.mid(GRAPH + "Element", "getId", "()Ljava/lang/Object;")
        columns = {}
        for keys in COLUMNS.values():
            for key in keys:
                col = j.call_obj(table, get_column, j.jstring(key))
                if col:
                    columns[key] = col
        values = {key: {} for key in columns}
        for node in j.iter_java(nodes):
            node_id = j.call_obj(node, get_id)
            key_id = j.to_str(node_id)
            j.delete_ref(node_id)
            for key, col in columns.items():
                value = j.call_obj(node, get_value, col)
                values[key][key_id] = j.to_str(value)
                j.delete_ref(value)
        return values


def summarize(columns):
    return {
        key: {
            "sha256": sha256(json.dumps(values, sort_keys=True).encode()).hexdigest(),
            "valores": sum(v is not None for v in values.values()),
            "distintos": len(set(values.values()) - {None}),
            "media": fsum(float(v) for v in values.values() if v is not None) / len(values),
        }
        for key, values in columns.items()
    }


def contrast_metrics(ref, native, expected_clustering, values):
    def close(actual, expected, tolerance=1e-8):
        if actual is None or expected is None:
            return actual is expected
        return isclose(actual, expected, rel_tol=0, abs_tol=tolerance)

    pure_directed = ref["dirigidas"] > 0 and not ref["no_dirigidas"]
    entry = ref["grado_arcos_entrada_salida"]
    strength = ref["fuerza_arcos_entrada_salida"]
    checks = {
        key: close(native[key], ref[key])
        for key in ("longitud_media", "diametro_finito", "componentes_debiles",
                    "componentes_fuertes", "grado_total", "fuerza_total")
    }
    checks.update({
        "grado_medio": close(native["grado_medio"], entry if pure_directed else ref["grado_total"]),
        "grado_ponderado_medio": close(
            native["grado_ponderado_medio"], strength if pure_directed else ref["fuerza_total"]
        ),
        "entrada_salida": all(close(native[key], entry) for key in ("indegree", "outdegree")),
        "entrada_salida_ponderadas": all(
            close(native[key], strength) for key in ("weighted indegree", "weighted outdegree")
        ),
        "clustering_medio": close(native["clustering"], ref["clustering_convencion_gephi"], 2e-7),
        "clustering_por_nodo": expected_clustering.keys() == values["clustering"].keys() and all(
            close(float(values["clustering"][node]), value, 1e-7)
            for node, value in expected_clustering.items()
        ),
    })
    return checks


def format_number(value):
    if value is None:
        return "—"
    if isinstance(value, int):
        return f"{value:,}".replace(",", " ")
    if 0 < abs(value) < 0.0001:
        return f"{value:.8g}".replace(".", ",")
    return f"{value:.6f}".rstrip("0").rstrip(".").replace(".", ",")


def render_table(report):
    rows = [
        ("Nodos", "gexf", "nodos"), ("Aristas", "gexf", "aristas"),
        ("Aristas dirigidas", "gexf", "dirigidas"), ("Aristas no dirigidas", "gexf", "no_dirigidas"),
        ("Bucles", "gexf", "bucles"), ("Aristas con peso explícito", "gexf", "pesos_explicitos"),
        ("Peso mínimo", "gexf", "peso_min"), ("Peso máximo", "gexf", "peso_max"),
        ("Suma de pesos", "gexf", "suma_pesos"),
        ("Longitud media de caminos", "gephi", "longitud_media"),
        ("Diámetro finito", "gephi", "diametro_finito"),
        ("Pares ordenados alcanzables", "gexf", "pares_alcanzables"),
        ("Pares ordenados inalcanzables", "gexf", "pares_inalcanzables"),
        ("Clustering medio de Gephi", "gephi", "clustering"),
        ("Clustering sin bucles, media de todos los nodos", "gexf", "clustering_sin_bucles_todos"),
        ("Grado medio de Gephi", "gephi", "grado_medio"),
        ("Grado ponderado medio de Gephi", "gephi", "grado_ponderado_medio"),
        ("Grado total medio", "gephi", "grado_total"),
        ("Grado ponderado total medio", "gephi", "fuerza_total"),
        ("Grado medio de entrada", "gephi", "indegree"),
        ("Grado medio de salida", "gephi", "outdegree"),
        ("Grado ponderado medio de entrada", "gephi", "weighted indegree"),
        ("Grado ponderado medio de salida", "gephi", "weighted outdegree"),
        ("Componentes conexas o débilmente conexas", "gephi", "componentes_debiles"),
        ("Componentes fuertemente conexas", "gephi", "componentes_fuertes"),
    ]
    names = list(report)
    lines = [
        "# Métricas de los cuatro grafos",
        "",
        "| Métrica | " + " | ".join(names) + " |",
        "| --- |" + " ---: |" * len(names),
        "| Tipo | Dirigido | Mixto | No dirigido | Dirigido |",
        "| Pesos | Variables | Variables | Variables | Unitarios |",
    ]
    for label, source, key in rows:
        cells = [format_number(report[name][source][key]) for name in names]
        lines.append("| " + " | ".join([label, *cells]) + " |")
    lines.extend(["", *METHOD.splitlines(), ""])
    return "\n".join(lines)


METHOD = """La longitud de los caminos se mide en saltos. Los pesos intervienen en el grado ponderado. El peso implícito vale 1. En BoundaryCountries el grado ponderado coincide con el grado sin pesos, por lo que aporta la misma información.

La media y el diámetro finito se calculan sobre pares distintos alcanzables, respetando la orientación. En LesMiserables cada par aparece en ambos sentidos. Cuando hay pares inalcanzables, la media global y el diámetro global son infinitos si se asigna distancia infinita a esos pares. En BoundaryCountries todos los caminos mínimos alcanzables tienen un solo salto, pero predominan los pares inalcanzables.

El clustering dirigido de Gephi calcula la proporción de arcos entre vecinos distintos respecto de los posibles y promedia sobre todos los nodos. En RetGraph los cinco bucles no dirigidos hacen que Gephi incluya al propio nodo entre sus vecinos y elevan el clustering de 0,004064 a 0,004377. Los bucles no acortan caminos ni conectan nodos distintos. En LesMiserables Gephi promedia sobre los 60 nodos con al menos dos vecinos. Con los otros 17 a cero, la media baja a 0,573137.

En los grafos puramente dirigidos el grado medio de Gephi equivale al grado de entrada o de salida medio. El grado total suma ambos. Gephi informa del grado total para RetGraph y LesMiserables. En RetGraph cada bucle suma dos incidencias al grado total, también al ponderarlo. Gephi solo genera las columnas de grado total en el grafo mixto. Las medias de entrada y salida de RetGraph en la tabla se calcularon sobre los 6 703 arcos dirigidos del espacio Gephi. Si se asignara una incidencia de cada bucle a cada sentido, ambas medias serían 5,16 y ambas medias ponderadas, 0,260081.

En LesMiserables se informa de componentes conexas. La distinción entre conexidad fuerte y débil, y los grados de entrada y salida, se reservan para grafos con dirección. Para las componentes débiles se ignora la orientación. Para las fuertes se exige alcanzabilidad mutua.

Gephi 0.11.4 recalculó las columnas de estas cinco estadísticas en la copia, sustituyendo las columnas del mismo identificador que traían RetGraph y BoundaryCountries. El informe JSON recoge el contraste con los GEXF y comprueba la estructura y los valores de las columnas después de reabrir el proyecto."""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gephi-home", type=Path, default=DEFAULT_GEPHI_HOME)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--gexf-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    output = args.output_dir.resolve()
    output.mkdir(parents=True, exist_ok=True)
    project_path = output / "grafos_t2_metricas.gephi"
    report_path = output / "verificacion_metricas.json"
    if project_path.exists() or report_path.exists():
        parser.error("Usa un destino sin un proyecto o informe previo.")
    inputs = {name: parse_gexf_raw(args.gexf_dir / filename) for name, filename in GRAFOS_ORDEN}
    source_digest = sha256_file(args.source)
    shutil.copyfile(args.source, project_path)
    api = GephiMetrics(args.gephi_home)
    project = api.open(project_path)
    report = {}
    for info, model in api.workspaces(project):
        name = info["workspace_name"]
        raw = inputs[name]
        ref, expected_clustering = reference(raw)
        baseline = compare_graph_fidelity(raw, info, "antes")
        if not baseline["all_passed"]:
            raise ValueError(f"{name}: la copia no coincide con el GEXF.")
        native = api.execute(model, raw["direction_effective"] != "undirected")
        values = api.columns(model)
        columns = summarize(values)
        native["componentes_fuertes"] = columns.get("strongcompnum", {}).get("distintos")
        native["grado_total"] = columns["degree"]["media"]
        native["fuerza_total"] = columns["weighted degree"]["media"]
        for key in ("indegree", "outdegree", "weighted indegree", "weighted outdegree"):
            native[key] = columns.get(key, {}).get("media")
        if raw["direction_effective"] == "mixed":
            arc_weights = [weight for _, _, _, directed, weight in info["_edge_records"] if directed]
            for key in ("indegree", "outdegree"):
                native[key] = len(arc_weights) / ref["nodos"]
            for key in ("weighted indegree", "weighted outdegree"):
                native[key] = fsum(arc_weights) / ref["nodos"]
            native["fuente_entrada_salida"] = "arcos dirigidos del espacio Gephi"
        checks = contrast_metrics(ref, native, expected_clustering, values)

        report[name] = {
            "gexf_sha256": raw["sha256"], "gexf": ref, "gephi": native,
            "columnas": columns, "estructura_antes": baseline, "contraste_metricas": checks,
        }
    api.save(project, project_path)
    api.close(project)
    project = api.open(project_path)
    reopened = []
    for info, model in api.workspaces(project):
        name = info["workspace_name"]
        reopened.append(name)
        entry = report[name]
        entry["estructura_reabierta"] = compare_graph_fidelity(inputs[name], info, "reapertura")
        entry["columnas_reabiertas"] = entry["columnas"] == summarize(api.columns(model))
    api.close(project)
    verified = (
        reopened == list(inputs) and sha256_file(args.source) == source_digest
        and all(e["estructura_reabierta"]["all_passed"] and e["columnas_reabiertas"] for e in report.values())
    )
    metrics_verified = all(all(e["contraste_metricas"].values()) for e in report.values())
    report_path.write_text(json.dumps({
        "metricas_contrastadas": metrics_verified, "reapertura_correcta": verified, "sha256_origen": source_digest,
        "sha256_resultado": sha256_file(project_path), "grafos": report,
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if verified and metrics_verified:
        (output / "metricas.md").write_text(render_table(report), encoding="utf-8")
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
