"""Acceso a Gephi 0.11.4 y comprobación de la estructura de los GEXF."""

from __future__ import annotations

import ctypes
import glob
import hashlib
import math
import os
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path
from typing import Any


DEFAULT_GEPHI_HOME = Path.home() / ".local/opt/gephi-0.11.4"
GRAFOS_ORDEN = [
    ("EuroSiSGenerale", "EuroSisGenerale.gexf"),
    ("RetGraph", "RetGraph.gexf"),
    ("LesMiserables", "LesMiserables.gexf"),
    ("BoundaryCountries", "BoundaryCountries.gexf"),
]


class JavaVMOption(ctypes.Structure):
    _fields_ = [("optionString", ctypes.c_char_p), ("extraInfo", ctypes.c_void_p)]


class JavaVMInitArgs(ctypes.Structure):
    _fields_ = [
        ("version", ctypes.c_int),
        ("nOptions", ctypes.c_int),
        ("options", ctypes.POINTER(JavaVMOption)),
        ("ignoreUnrecognized", ctypes.c_ubyte),
    ]


class JValue(ctypes.Union):
    _fields_ = [
        ("z", ctypes.c_ubyte),
        ("b", ctypes.c_byte),
        ("c", ctypes.c_ushort),
        ("s", ctypes.c_short),
        ("i", ctypes.c_int),
        ("j", ctypes.c_longlong),
        ("f", ctypes.c_float),
        ("d", ctypes.c_double),
        ("l", ctypes.c_void_p),
    ]


class GephiJVM:
    """Puente JNI mínimo y autocontenido sobre el JRE 17 y módulos de Gephi 0.11.4."""

    def __init__(self, gephi_home: Path) -> None:
        self.gephi_home = gephi_home
        libjvm = gephi_home / "jre-x64" / "jdk-17.0.21+9-jre" / "lib" / "server" / "libjvm.so"
        if not libjvm.is_file():
            raise FileNotFoundError(f"No se encontró libjvm.so en {libjvm}")

        jars: list[str] = []
        for pattern in [
            "platform/lib/*.jar",
            "platform/core/*.jar",
            "platform/modules/*.jar",
            "gephi/modules/*.jar",
            "gephi/modules/ext/**/*.jar",
        ]:
            for path_str in sorted(glob.glob(str(gephi_home / pattern), recursive=True)):
                base = os.path.basename(path_str)
                if any(
                    skip in base
                    for skip in (
                        "desktop",
                        "-ui",
                        "welcome",
                        "visualization",
                        "jogl",
                        "gluegen",
                        "flatlaf",
                        "swing",
                        "javafx",
                    )
                ):
                    continue
                jars.append(path_str)

        self.jar_count = len(jars)
        self._lib = ctypes.CDLL(str(libjvm))
        vm_options = [
            ("-Djava.class.path=" + ":".join(jars)).encode("utf-8"),
            b"-Djava.awt.headless=true",
            b"-Xmx2g",
            b"--add-opens=java.base/java.net=ALL-UNNAMED",
            b"--add-opens=java.base/java.nio=ALL-UNNAMED",
            b"--add-opens=java.desktop/javax.swing=ALL-UNNAMED",
            b"--add-exports=java.desktop/sun.awt=ALL-UNNAMED",
        ]
        opts = (JavaVMOption * len(vm_options))(
            *(JavaVMOption(opt, None) for opt in vm_options)
        )
        args = JavaVMInitArgs(0x00010008, len(vm_options), opts, 1)
        self._vm = ctypes.c_void_p()
        self._env = ctypes.c_void_p()
        rc = self._lib.JNI_CreateJavaVM(
            ctypes.byref(self._vm), ctypes.byref(self._env), ctypes.byref(args)
        )
        if rc != 0:
            raise RuntimeError(f"JNI_CreateJavaVM devolvió código {rc}")

        vt = ctypes.cast(
            ctypes.cast(self._env, ctypes.POINTER(ctypes.c_void_p))[0],
            ctypes.POINTER(ctypes.c_void_p),
        )
        vp = ctypes.c_void_p
        cp = ctypes.c_char_p
        ci = ctypes.c_int
        cu = ctypes.c_ubyte
        cd = ctypes.c_double

        self._FindClass = ctypes.CFUNCTYPE(vp, vp, cp)(vt[6])
        self._ExceptionOccurred = ctypes.CFUNCTYPE(vp, vp)(vt[15])
        self._ExceptionDescribe = ctypes.CFUNCTYPE(None, vp)(vt[16])
        self._ExceptionClear = ctypes.CFUNCTYPE(None, vp)(vt[17])
        self._DeleteLocalRef = ctypes.CFUNCTYPE(None, vp, vp)(vt[23])
        self._NewObjectA = ctypes.CFUNCTYPE(vp, vp, vp, vp, vp)(vt[30])
        self._GetObjectClass = ctypes.CFUNCTYPE(vp, vp, vp)(vt[31])
        self._GetMethodID = ctypes.CFUNCTYPE(vp, vp, vp, cp, cp)(vt[33])
        self._CallObjectMethodA = ctypes.CFUNCTYPE(vp, vp, vp, vp, vp)(vt[36])
        self._CallBooleanMethodA = ctypes.CFUNCTYPE(cu, vp, vp, vp, vp)(vt[39])
        self._CallIntMethodA = ctypes.CFUNCTYPE(ci, vp, vp, vp, vp)(vt[51])
        self._CallDoubleMethodA = ctypes.CFUNCTYPE(cd, vp, vp, vp, vp)(vt[60])
        self._CallVoidMethodA = ctypes.CFUNCTYPE(None, vp, vp, vp, vp)(vt[63])
        self._GetStaticMethodID = ctypes.CFUNCTYPE(vp, vp, vp, cp, cp)(vt[113])
        self._CallStaticObjectMethodA = ctypes.CFUNCTYPE(vp, vp, vp, vp, vp)(vt[116])
        self._NewStringUTF = ctypes.CFUNCTYPE(vp, vp, cp)(vt[167])
        self._GetStringUTFChars = ctypes.CFUNCTYPE(vp, vp, vp, vp)(vt[169])
        self._ReleaseStringUTFChars = ctypes.CFUNCTYPE(None, vp, vp, vp)(vt[170])
        self._GetArrayLength = ctypes.CFUNCTYPE(ci, vp, vp)(vt[171])
        self._GetObjectArrayElement = ctypes.CFUNCTYPE(vp, vp, vp, ci)(vt[173])
        self._ExceptionCheck = ctypes.CFUNCTYPE(cu, vp)(vt[228])

        self._cls_cache: dict[str, int] = {}
        self._m_toString = self.mid("java/lang/Object", "toString", "()Ljava/lang/String;")

    def _check_exc(self, context: str) -> None:
        if self._ExceptionCheck(self._env):
            exc = self._ExceptionOccurred(self._env)
            self._ExceptionDescribe(self._env)
            self._ExceptionClear(self._env)
            msg = self.to_str(exc) if exc else "Java exception"
            raise RuntimeError(f"Excepción Java en {context}: {msg}")

    def cls(self, name: str) -> int:
        if name not in self._cls_cache:
            c = self._FindClass(self._env, name.encode("utf-8"))
            self._check_exc(f"FindClass({name})")
            if not c:
                raise RuntimeError(f"Clase Java no encontrada: {name}")
            self._cls_cache[name] = c
        return self._cls_cache[name]

    def mid(self, cls_name: str, name: str, sig: str) -> int:
        m = self._GetMethodID(
            self._env, self.cls(cls_name), name.encode("utf-8"), sig.encode("utf-8")
        )
        self._check_exc(f"GetMethodID({cls_name}.{name}{sig})")
        return m

    def smid(self, cls_name: str, name: str, sig: str) -> int:
        m = self._GetStaticMethodID(
            self._env, self.cls(cls_name), name.encode("utf-8"), sig.encode("utf-8")
        )
        self._check_exc(f"GetStaticMethodID({cls_name}.{name}{sig})")
        return m

    def jstring(self, s: str) -> int:
        obj = self._NewStringUTF(self._env, s.encode("utf-8"))
        self._check_exc("NewStringUTF")
        return obj

    def from_jstring(self, jstr_obj: int) -> str | None:
        if not jstr_obj:
            return None
        ptr = self._GetStringUTFChars(self._env, jstr_obj, None)
        self._check_exc("GetStringUTFChars")
        if not ptr:
            return None
        try:
            return ctypes.string_at(ptr).decode("utf-8")
        finally:
            self._ReleaseStringUTFChars(self._env, jstr_obj, ptr)

    def to_str(self, obj: int) -> str | None:
        if not obj:
            return None
        s = self._CallObjectMethodA(self._env, obj, self._m_toString, None)
        self._check_exc("Object.toString")
        try:
            return self.from_jstring(s)
        finally:
            if s:
                self._DeleteLocalRef(self._env, s)

    def _pack(self, args: tuple[Any, ...]) -> Any:
        if not args:
            return None
        arr = (JValue * len(args))()
        for idx, val in enumerate(args):
            if isinstance(val, JValue):
                arr[idx] = val
            elif isinstance(val, bool):
                arr[idx] = JValue(z=1 if val else 0)
            elif isinstance(val, int):
                arr[idx] = JValue(l=val)
            elif isinstance(val, float):
                arr[idx] = JValue(d=val)
            elif val is None:
                arr[idx] = JValue(l=None)
            else:
                raise TypeError(f"Argumento JNI no soportado: {type(val)}")
        return arr

    def new(self, cls_name: str, sig: str, *args: Any) -> int:
        ctor = self.mid(cls_name, "<init>", sig)
        obj = self._NewObjectA(self._env, self.cls(cls_name), ctor, self._pack(args))
        self._check_exc(f"new {cls_name}{sig}")
        return obj

    def call_obj(self, obj: int, m: int, *args: Any, ctx: str = "call_obj") -> int:
        res = self._CallObjectMethodA(self._env, obj, m, self._pack(args))
        self._check_exc(ctx)
        return res

    def call_static_obj(self, cls_name: str, m: int, *args: Any, ctx: str = "call_static_obj") -> int:
        res = self._CallStaticObjectMethodA(self._env, self.cls(cls_name), m, self._pack(args))
        self._check_exc(ctx)
        return res

    def call_void(self, obj: int, m: int, *args: Any, ctx: str = "call_void") -> None:
        self._CallVoidMethodA(self._env, obj, m, self._pack(args))
        self._check_exc(ctx)

    def call_bool(self, obj: int, m: int, *args: Any, ctx: str = "call_bool") -> bool:
        res = self._CallBooleanMethodA(self._env, obj, m, self._pack(args))
        self._check_exc(ctx)
        return bool(res)

    def call_int(self, obj: int, m: int, *args: Any, ctx: str = "call_int") -> int:
        res = self._CallIntMethodA(self._env, obj, m, self._pack(args))
        self._check_exc(ctx)
        return int(res)

    def call_double(self, obj: int, m: int, *args: Any, ctx: str = "call_double") -> float:
        res = self._CallDoubleMethodA(self._env, obj, m, self._pack(args))
        self._check_exc(ctx)
        return float(res)

    def delete_ref(self, obj: int) -> None:
        if obj:
            self._DeleteLocalRef(self._env, obj)

    def iter_java(self, iterable: int):
        m_iter = self.mid("java/lang/Iterable", "iterator", "()Ljava/util/Iterator;")
        m_has = self.mid("java/util/Iterator", "hasNext", "()Z")
        m_next = self.mid("java/util/Iterator", "next", "()Ljava/lang/Object;")
        it = self.call_obj(iterable, m_iter, ctx="Iterable.iterator")
        try:
            while self.call_bool(it, m_has, ctx="Iterator.hasNext"):
                item = self.call_obj(it, m_next, ctx="Iterator.next")
                try:
                    yield item
                finally:
                    self.delete_ref(item)
        finally:
            self.delete_ref(it)

    def new_file(self, path: Path) -> int:
        jpath = self.jstring(str(path))
        try:
            return self.new("java/io/File", "(Ljava/lang/String;)V", jpath)
        finally:
            self.delete_ref(jpath)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def parse_gexf_raw(path: Path) -> dict[str, Any]:
    """Analiza directamente el GEXF original para contrastar con la importación y reapertura."""
    tree = ET.parse(path)
    root = tree.getroot()
    ns = root.tag.split("}")[0][1:] if "}" in root.tag else ""
    q = (lambda tag: f"{{{ns}}}{tag}") if ns else (lambda tag: tag)

    meta_el = root.find(q("meta"))
    meta: dict[str, Any] = {}
    if meta_el is not None:
        meta["lastmodifieddate"] = meta_el.attrib.get("lastmodifieddate")
        for child in meta_el:
            meta[child.tag.split("}")[-1]] = child.text

    graph_el = root.find(q("graph"))
    if graph_el is None:
        raise ValueError(f"Elemento <graph> ausente en {path}")

    default_edge_type = graph_el.attrib.get("defaultedgetype")
    mode = graph_el.attrib.get("mode")

    node_attr_defs: list[dict[str, str | None]] = []
    edge_attr_defs: list[dict[str, str | None]] = []
    for attrs_el in graph_el.findall(q("attributes")):
        cls_attr = attrs_el.attrib.get("class")
        for a in attrs_el.findall(q("attribute")):
            rec = {
                "id": a.attrib.get("id"),
                "title": a.attrib.get("title"),
                "type": a.attrib.get("type"),
            }
            if cls_attr == "node":
                node_attr_defs.append(rec)
            elif cls_attr == "edge":
                edge_attr_defs.append(rec)

    nodes_el = graph_el.find(q("nodes"))
    nodes = nodes_el.findall(q("node")) if nodes_el is not None else []
    node_ids = [n.attrib["id"] for n in nodes]

    edges_el = graph_el.find(q("edges"))
    edges = edges_el.findall(q("edge")) if edges_el is not None else []

    explicit_types = Counter()
    effective_types = Counter()
    explicit_weight_count = 0
    weights: list[float] = []
    edge_records: list[tuple[str, str, str, bool, float]] = []
    dir_pairs = Counter()
    undir_pairs = Counter()
    self_loops = 0

    for e in edges:
        eid = e.attrib.get("id", "")
        src = e.attrib["source"]
        tgt = e.attrib["target"]
        raw_type = e.attrib.get("type")
        explicit_types[raw_type] += 1
        eff_type = raw_type if raw_type is not None else (default_edge_type or "undirected")
        effective_types[eff_type] += 1
        is_dir = eff_type == "directed"
        if "weight" in e.attrib:
            explicit_weight_count += 1
            w = float(e.attrib["weight"])
        else:
            w = 1.0
        weights.append(w)
        edge_records.append((eid, src, tgt, is_dir, w))
        if src == tgt:
            self_loops += 1
        if is_dir:
            dir_pairs[(src, tgt)] += 1
        undir_pairs[tuple(sorted((src, tgt)))] += 1

    parallel_directed_extra = sum(c - 1 for c in dir_pairs.values() if c > 1)
    # Para aristas no dirigidas puras o pares con igual par no ordenado:
    undir_only_pairs = Counter(
        tuple(sorted((s, t))) for _, s, t, is_dir, _ in edge_records if not is_dir
    )
    parallel_undirected_extra = sum(c - 1 for c in undir_only_pairs.values() if c > 1)
    mutual_directed_pairs = sum(1 for (s, t) in dir_pairs if s < t and (t, s) in dir_pairs)

    if effective_types["directed"] > 0 and effective_types["undirected"] > 0:
        direction_kind = "mixed"
    elif effective_types["directed"] > 0:
        direction_kind = "directed"
    else:
        direction_kind = "undirected"

    return {
        "file": path.name,
        "bytes": path.stat().st_size,
        "sha256": sha256_file(path),
        "format": f"GEXF {root.attrib.get('version', 'unknown')}",
        "mode": mode,
        "defaultedgetype_xml": default_edge_type,
        "meta": meta,
        "direction_effective": direction_kind,
        "nodes_count": len(nodes),
        "unique_node_ids": len(set(node_ids)),
        "edges_count": len(edges),
        "directed_edges_count": effective_types["directed"],
        "undirected_edges_count": effective_types["undirected"],
        "self_loops_count": self_loops,
        "parallel_directed_extra": parallel_directed_extra,
        "parallel_undirected_extra": parallel_undirected_extra,
        "mutual_directed_pairs": mutual_directed_pairs,
        "explicit_weight_edges": explicit_weight_count,
        "has_non_unit_weights": any(w != 1.0 for w in weights),
        "weight_min": min(weights) if weights else None,
        "weight_max": max(weights) if weights else None,
        "weight_sum": sum(weights),
        "distinct_weights_count": len(set(weights)),
        "node_attribute_defs": node_attr_defs,
        "edge_attribute_defs": edge_attr_defs,
        "_node_ids_set": set(node_ids),
        "_edge_records": edge_records,
    }


def inspect_gephi_workspace(jvm: GephiJVM, gc: int, ws: int) -> dict[str, Any]:
    """Extrae la estructura completa del grafo cargado en un Workspace de Gephi."""
    m_ws_name = jvm.mid("org/gephi/project/api/Workspace", "getName", "()Ljava/lang/String;")
    m_ws_source = jvm.mid("org/gephi/project/api/Workspace", "getSource", "()Ljava/lang/String;")
    m_get_model = jvm.mid(
        "org/gephi/graph/api/GraphController",
        "getGraphModel",
        "(Lorg/gephi/project/api/Workspace;)Lorg/gephi/graph/api/GraphModel;",
    )
    m_get_graph = jvm.mid(
        "org/gephi/graph/api/GraphModel", "getGraph", "()Lorg/gephi/graph/api/Graph;"
    )
    m_gm_is_dir = jvm.mid("org/gephi/graph/api/GraphModel", "isDirected", "()Z")
    m_gm_is_undir = jvm.mid("org/gephi/graph/api/GraphModel", "isUndirected", "()Z")
    m_gm_is_mixed = jvm.mid("org/gephi/graph/api/GraphModel", "isMixed", "()Z")
    m_gm_is_multi = jvm.mid("org/gephi/graph/api/GraphModel", "isMultiGraph", "()Z")
    m_gm_node_table = jvm.mid(
        "org/gephi/graph/api/GraphModel", "getNodeTable", "()Lorg/gephi/graph/api/Table;"
    )
    m_gm_edge_table = jvm.mid(
        "org/gephi/graph/api/GraphModel", "getEdgeTable", "()Lorg/gephi/graph/api/Table;"
    )

    m_g_nodes_cnt = jvm.mid("org/gephi/graph/api/Graph", "getNodeCount", "()I")
    m_g_edges_cnt = jvm.mid("org/gephi/graph/api/Graph", "getEdgeCount", "()I")
    m_g_is_dir = jvm.mid("org/gephi/graph/api/Graph", "isDirected", "()Z")
    m_g_is_undir = jvm.mid("org/gephi/graph/api/Graph", "isUndirected", "()Z")
    m_g_is_mixed = jvm.mid("org/gephi/graph/api/Graph", "isMixed", "()Z")
    m_g_nodes = jvm.mid(
        "org/gephi/graph/api/Graph", "getNodes", "()Lorg/gephi/graph/api/NodeIterable;"
    )
    m_g_edges = jvm.mid(
        "org/gephi/graph/api/Graph", "getEdges", "()Lorg/gephi/graph/api/EdgeIterable;"
    )
    m_g_read_lock = jvm.mid("org/gephi/graph/api/Graph", "readLock", "()V")
    m_g_read_unlock = jvm.mid("org/gephi/graph/api/Graph", "readUnlock", "()V")

    m_el_id = jvm.mid("org/gephi/graph/api/Element", "getId", "()Ljava/lang/Object;")
    m_edge_src = jvm.mid("org/gephi/graph/api/Edge", "getSource", "()Lorg/gephi/graph/api/Node;")
    m_edge_tgt = jvm.mid("org/gephi/graph/api/Edge", "getTarget", "()Lorg/gephi/graph/api/Node;")
    m_edge_dir = jvm.mid("org/gephi/graph/api/Edge", "isDirected", "()Z")
    m_edge_loop = jvm.mid("org/gephi/graph/api/Edge", "isSelfLoop", "()Z")
    m_edge_weight = jvm.mid("org/gephi/graph/api/Edge", "getWeight", "()D")
    m_edge_type = jvm.mid("org/gephi/graph/api/Edge", "getType", "()I")

    m_col_id = jvm.mid("org/gephi/graph/api/Column", "getId", "()Ljava/lang/String;")
    m_col_title = jvm.mid("org/gephi/graph/api/Column", "getTitle", "()Ljava/lang/String;")
    m_col_prop = jvm.mid("org/gephi/graph/api/Column", "isProperty", "()Z")

    ws_name = jvm.from_jstring(jvm.call_obj(ws, m_ws_name, ctx="Workspace.getName"))
    ws_source = jvm.from_jstring(jvm.call_obj(ws, m_ws_source, ctx="Workspace.getSource"))

    gm = jvm.call_obj(gc, m_get_model, ws, ctx="GraphController.getGraphModel")
    graph = jvm.call_obj(gm, m_get_graph, ctx="GraphModel.getGraph")

    def read_columns(table_obj: int) -> list[dict[str, Any]]:
        cols = []
        for col in jvm.iter_java(table_obj):
            cid = jvm.from_jstring(jvm.call_obj(col, m_col_id, ctx="Column.getId"))
            ctitle = jvm.from_jstring(jvm.call_obj(col, m_col_title, ctx="Column.getTitle"))
            cprop = jvm.call_bool(col, m_col_prop, ctx="Column.isProperty")
            cols.append({"id": cid, "title": ctitle, "is_property": cprop})
        return cols

    node_cols = read_columns(jvm.call_obj(gm, m_gm_node_table, ctx="getNodeTable"))
    edge_cols = read_columns(jvm.call_obj(gm, m_gm_edge_table, ctx="getEdgeTable"))

    jvm.call_void(graph, m_g_read_lock, ctx="Graph.readLock")
    try:
        node_ids: set[str] = set()
        nodes_it = jvm.call_obj(graph, m_g_nodes, ctx="Graph.getNodes")
        for node in jvm.iter_java(nodes_it):
            nid_obj = jvm.call_obj(node, m_el_id, ctx="Node.getId")
            node_ids.add(str(jvm.to_str(nid_obj)))
            jvm.delete_ref(nid_obj)
        jvm.delete_ref(nodes_it)

        directed_edges = 0
        undirected_edges = 0
        self_loops = 0
        weights: list[float] = []
        edge_types_seen = Counter()
        dir_pairs = Counter()
        undir_only_pairs = Counter()
        edge_sigs: list[tuple[str, str, str, bool, float]] = []

        edges_it = jvm.call_obj(graph, m_g_edges, ctx="Graph.getEdges")
        for edge in jvm.iter_java(edges_it):
            eid_obj = jvm.call_obj(edge, m_el_id, ctx="Edge.getId")
            src_node = jvm.call_obj(edge, m_edge_src, ctx="Edge.getSource")
            tgt_node = jvm.call_obj(edge, m_edge_tgt, ctx="Edge.getTarget")
            src_id_obj = jvm.call_obj(src_node, m_el_id, ctx="Node.getId")
            tgt_id_obj = jvm.call_obj(tgt_node, m_el_id, ctx="Node.getId")

            eid = str(jvm.to_str(eid_obj))
            src_id = str(jvm.to_str(src_id_obj))
            tgt_id = str(jvm.to_str(tgt_id_obj))
            is_dir = jvm.call_bool(edge, m_edge_dir, ctx="Edge.isDirected")
            is_loop = jvm.call_bool(edge, m_edge_loop, ctx="Edge.isSelfLoop")
            w = jvm.call_double(edge, m_edge_weight, ctx="Edge.getWeight")
            etype = jvm.call_int(edge, m_edge_type, ctx="Edge.getType")

            if is_dir:
                directed_edges += 1
                dir_pairs[(src_id, tgt_id)] += 1
            else:
                undirected_edges += 1
                undir_only_pairs[tuple(sorted((src_id, tgt_id)))] += 1
            if is_loop:
                self_loops += 1
            weights.append(w)
            edge_types_seen[etype] += 1
            edge_sigs.append((eid, src_id, tgt_id, is_dir, w))

            for ref in (eid_obj, src_node, tgt_node, src_id_obj, tgt_id_obj):
                jvm.delete_ref(ref)
        jvm.delete_ref(edges_it)

        res = {
            "workspace_name": ws_name,
            "workspace_source": ws_source,
            "model_is_directed": jvm.call_bool(gm, m_gm_is_dir, ctx="GraphModel.isDirected"),
            "model_is_undirected": jvm.call_bool(gm, m_gm_is_undir, ctx="GraphModel.isUndirected"),
            "model_is_mixed": jvm.call_bool(gm, m_gm_is_mixed, ctx="GraphModel.isMixed"),
            "model_is_multigraph": jvm.call_bool(gm, m_gm_is_multi, ctx="GraphModel.isMultiGraph"),
            "graph_is_directed": jvm.call_bool(graph, m_g_is_dir, ctx="Graph.isDirected"),
            "graph_is_undirected": jvm.call_bool(graph, m_g_is_undir, ctx="Graph.isUndirected"),
            "graph_is_mixed": jvm.call_bool(graph, m_g_is_mixed, ctx="Graph.isMixed"),
            "node_count": jvm.call_int(graph, m_g_nodes_cnt, ctx="Graph.getNodeCount"),
            "edge_count": jvm.call_int(graph, m_g_edges_cnt, ctx="Graph.getEdgeCount"),
            "directed_edges_count": directed_edges,
            "undirected_edges_count": undirected_edges,
            "self_loops_count": self_loops,
            "parallel_directed_extra": sum(c - 1 for c in dir_pairs.values() if c > 1),
            "parallel_undirected_extra": sum(c - 1 for c in undir_only_pairs.values() if c > 1),
            "mutual_directed_pairs": sum(
                1 for (s, t) in dir_pairs if s < t and (t, s) in dir_pairs
            ),
            "edge_type_ids": dict(sorted(edge_types_seen.items())),
            "has_non_unit_weights": any(w != 1.0 for w in weights),
            "non_unit_weights_count": sum(1 for w in weights if w != 1.0),
            "weight_min": min(weights) if weights else None,
            "weight_max": max(weights) if weights else None,
            "weight_sum": sum(weights),
            "distinct_weights_count": len(set(weights)),
            "node_columns": node_cols,
            "edge_columns": edge_cols,
            "_node_ids_set": node_ids,
            "_edge_records": edge_sigs,
        }
    finally:
        jvm.call_void(graph, m_g_read_unlock, ctx="Graph.readUnlock")
        jvm.delete_ref(graph)
        jvm.delete_ref(gm)

    return res


def compare_graph_fidelity(
    raw: dict[str, Any], gephi: dict[str, Any], label: str
) -> dict[str, Any]:
    """Compara exactitud estructural y de pesos entre el GEXF original y el Workspace de Gephi."""
    checks: dict[str, Any] = {}
    checks["node_count_match"] = raw["nodes_count"] == gephi["node_count"]
    checks["node_ids_exact_match"] = raw["_node_ids_set"] == gephi["_node_ids_set"]
    checks["edge_count_match"] = raw["edges_count"] == gephi["edge_count"]
    checks["directed_edges_match"] = (
        raw["directed_edges_count"] == gephi["directed_edges_count"]
    )
    checks["undirected_edges_match"] = (
        raw["undirected_edges_count"] == gephi["undirected_edges_count"]
    )
    checks["self_loops_match"] = raw["self_loops_count"] == gephi["self_loops_count"]
    checks["parallel_directed_match"] = (
        raw["parallel_directed_extra"] == gephi["parallel_directed_extra"]
    )
    checks["parallel_undirected_match"] = (
        raw["parallel_undirected_extra"] == gephi["parallel_undirected_extra"]
    )
    checks["mutual_directed_pairs_match"] = (
        raw["mutual_directed_pairs"] == gephi["mutual_directed_pairs"]
    )

    if raw["direction_effective"] == "directed":
        checks["direction_kind_match"] = gephi["graph_is_directed"] and not gephi["graph_is_mixed"]
    elif raw["direction_effective"] == "undirected":
        checks["direction_kind_match"] = (
            gephi["graph_is_undirected"] and not gephi["graph_is_mixed"]
        )
    else:
        checks["direction_kind_match"] = gephi["graph_is_mixed"]

    # Comparación arista a arista: para no dirigidas normalizamos (min(s,t), max(s,t))
    def canonical(records: list[tuple[str, str, str, bool, float]]) -> dict[tuple, list[float]]:
        out: dict[tuple, list[float]] = {}
        for _eid, s, t, is_dir, w in records:
            key = (s, t, True) if is_dir else (min(s, t), max(s, t), False)
            out.setdefault(key, []).append(w)
        for v in out.values():
            v.sort()
        return out

    raw_map = canonical(raw["_edge_records"])
    gephi_map = canonical(gephi["_edge_records"])
    keys_match = set(raw_map.keys()) == set(gephi_map.keys())
    max_weight_diff = 0.0
    multiplicity_match = keys_match
    if keys_match:
        for k, raw_ws in raw_map.items():
            g_ws = gephi_map[k]
            if len(raw_ws) != len(g_ws):
                multiplicity_match = False
                break
            for rw, gw in zip(raw_ws, g_ws):
                diff = abs(rw - gw)
                if diff > max_weight_diff:
                    max_weight_diff = diff

    checks["edge_endpoints_and_direction_exact_match"] = keys_match
    checks["edge_multiplicity_exact_match"] = multiplicity_match
    checks["max_abs_weight_diff"] = max_weight_diff
    checks["weights_within_1e-6"] = multiplicity_match and max_weight_diff <= 1e-6
    checks["weight_sum_diff"] = abs(raw["weight_sum"] - gephi["weight_sum"])
    checks["all_passed"] = all(
        v for k, v in checks.items() if isinstance(v, bool)
    )
    checks["stage"] = label
    return checks
