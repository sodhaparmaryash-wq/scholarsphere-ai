"""Academic knowledge graph backed by Neo4j when available, else a local graph store.

Entity types: Researcher, Publication, University, Department, Subject, Keyword
Relationships: AUTHORED, AFFILIATED_WITH, PUBLISHED, RELATED_TO, BELONGS_TO, COLLABORATED_WITH

Neo4j mode writes genuine Cypher MERGE statements. Local mode persists the same
node/edge model in the document store and runs the same query services over it,
so the visualization and graph queries work identically without a database server.
"""
from collections import Counter, defaultdict
import json
import re

from config import Config
from models.extensions import logger
from services.runtime import services

SLUG_RE = re.compile(r"[^a-z0-9]+")


def _slug(value: str) -> str:
    return SLUG_RE.sub("_", (value or "").lower()).strip("_")


class KnowledgeGraphService:
    def __init__(self, uri: str = "", user: str = "", password: str = "",
                 timeout_ms: int = 1500, driver=None):
        self.mode = "local_json"
        self.connection_error = ""
        self.driver = driver
        if driver is not None:
            self._init_neo4j()
        elif uri:
            try:
                from neo4j import GraphDatabase
                candidate = GraphDatabase.driver(uri, auth=(user, password),
                                                 connection_timeout=timeout_ms / 1000)
                candidate.verify_connectivity()
                self.driver = candidate
                self._init_neo4j()
            except Exception as exc:  # noqa: BLE001
                self.connection_error = str(exc)[:250]
        if self.mode != "neo4j":
            logger.info("Knowledge graph running in local persistent mode")

    def _init_neo4j(self) -> None:
        try:
            self.driver.verify_connectivity()
            self.mode = "neo4j"
            logger.info("Knowledge graph connected to Neo4j")
        except Exception as exc:  # noqa: BLE001
            self.connection_error = str(exc)[:250]
            self.driver = None

    def status(self) -> dict:
        return {
            "backend": self.mode,
            "database": "Neo4j" if self.mode == "neo4j" else "Local knowledge graph (offline fallback)",
            "connected": self.mode == "neo4j",
            "error": self.connection_error,
        }

    @staticmethod
    def _build_model(docs: list[dict]) -> tuple[list[dict], list[dict]]:
        nodes: dict[str, dict] = {}
        edges: dict[str, dict] = {}

        def add_node(kind: str, key: str, label: str, props: dict | None = None):
            nid = f"{kind.lower()}:{_slug(key) or 'unknown'}"
            if nid not in nodes:
                nodes[nid] = {"id": nid, "type": kind, "label": label,
                              "properties": props or {}}
            elif props:
                nodes[nid]["properties"].update(props)
            return nid

        def add_edge(source: str, target: str, rel_type: str):
            if source == target:
                return
            eid = f"{source}|{rel_type}|{target}"
            edges[eid] = {"_id": eid, "source": source, "target": target, "type": rel_type}

        co_authors: dict[str, set[str]] = defaultdict(set)
        for doc in docs:
            pub_id = add_node("Publication", doc["_id"], doc.get("title", "Untitled")[:90], {
                "year": doc.get("year"), "document_id": doc["_id"],
                "subjects": doc.get("subjects", []), "is_sample": bool(doc.get("is_sample")),
            })
            researchers = []
            for author in doc.get("authors", []):
                if not author or not author.strip():
                    continue
                rid = add_node("Researcher", author.strip(), author.strip(),
                               {"orcid": doc.get("orcid", "")})
                researchers.append(rid)
                add_edge(rid, pub_id, "AUTHORED")
                if doc.get("institution"):
                    uid = add_node("University", doc["institution"], doc["institution"])
                    add_edge(rid, uid, "AFFILIATED_WITH")
                    add_edge(uid, pub_id, "PUBLISHED")
                if doc.get("department"):
                    did = add_node("Department", f"{doc.get('institution', '')}:{doc['department']}",
                                   doc["department"])
                    add_edge(rid, did, "AFFILIATED_WITH")
            for a in researchers:
                for b in researchers:
                    if a != b:
                        co_authors[a].add(b)
            for subject in doc.get("subjects", []):
                sid = add_node("Subject", subject, subject)
                add_edge(pub_id, sid, "BELONGS_TO")
            for keyword in doc.get("keywords", [])[:8]:
                kid = add_node("Keyword", keyword, keyword)
                add_edge(pub_id, kid, "RELATED_TO")
        for a, peers in co_authors.items():
            for b in peers:
                add_edge(a, b, "COLLABORATED_WITH")
        return list(nodes.values()), list(edges.values())

    def sync_documents(self, store=None) -> None:
        store = store or services.store
        nodes, edges = self._build_model(store["documents"].all())
        if self.mode == "neo4j":
            try:
                self._sync_neo4j(nodes, edges)
                return
            except Exception as exc:  # noqa: BLE001
                logger.warning("Neo4j sync failed (%s); falling back to local graph store", exc)
                self.mode = "local_json"
                self.connection_error = str(exc)[:250]
        store["graph_nodes"].delete_many({})
        store["graph_edges"].delete_many({})
        if nodes:
            store["graph_nodes"].insert_many(nodes)
        if edges:
            store["graph_edges"].insert_many(edges)

    def _sync_neo4j(self, nodes: list[dict], edges: list[dict]) -> None:
        """Write the node/edge model to Neo4j with idempotent Cypher MERGE."""
        with self.driver.session() as session:
            session.run("MATCH (n:ScholarNode) DETACH DELETE n")
            session.run("""
                UNWIND $nodes AS row
                MERGE (n:ScholarNode {id: row.id})
                SET n.name = row.label, n.type = row.type, n.props = row.properties
            """, nodes=[{"id": n["id"], "label": n["label"], "type": n["type"],
                         "properties": json.dumps(n["properties"], default=str)} for n in nodes])
            session.run("""
                UNWIND $edges AS row
                MATCH (a:ScholarNode {id: row.source}), (b:ScholarNode {id: row.target})
                MERGE (a)-[r:ScholarEdge {kind: row.type}]->(b)
            """, edges=edges)

    def get_graph(self, node_type: str | None = None, limit: int | None = None,
                  store=None) -> dict:
        if self.mode == "neo4j":
            try:
                return self._read_neo4j(node_type, limit)
            except Exception as exc:  # noqa: BLE001
                logger.warning("Neo4j read failed: %s", exc)
        store = store or services.store
        nodes = store["graph_nodes"].all()
        if node_type:
            nodes = [n for n in nodes if n.get("type") == node_type]
        ids = {n["id"] for n in nodes}
        edges = [e for e in store["graph_edges"].all()
                 if e["source"] in ids and e["target"] in ids]
        if limit:
            nodes = nodes[:limit]
            keep = {n["id"] for n in nodes}
            edges = [e for e in edges if e["source"] in keep and e["target"] in keep]
        return {
            "nodes": [{"id": n["id"], "label": n["label"], "type": n["type"],
                       "properties": n.get("properties", {})} for n in nodes],
            "edges": [{"source": e["source"], "target": e["target"], "type": e["type"]}
                      for e in edges],
            "backend": self.mode,
        }

    def _read_neo4j(self, node_type: str | None, limit: int | None) -> dict:
        cypher = "MATCH (n:ScholarNode) RETURN n.id AS id, n.name AS label, n.type AS type, n.props AS props"
        if node_type:
            cypher += " WHERE n.type = $node_type"
        if limit:
            cypher += f" LIMIT {int(limit)}"
        with self.driver.session() as session:
            node_rows = list(session.run(cypher, node_type=node_type))
            nodes = [{"id": r["id"], "label": r["label"], "type": r["type"],
                      "properties": json.loads(r["props"] or "{}")} for r in node_rows]
            ids = [n["id"] for n in nodes]
            edge_rows = list(session.run("""
                MATCH (a:ScholarNode)-[r:ScholarEdge]->(b:ScholarNode)
                WHERE a.id IN $ids AND b.id IN $ids
                RETURN a.id AS source, b.id AS target, r.kind AS type
            """, ids=ids))
        return {"nodes": nodes,
                "edges": [{"source": r["source"], "target": r["target"], "type": r["type"]}
                          for r in edge_rows], "backend": "neo4j"}

    def _adjacency(self, store=None) -> tuple[dict, dict]:
        graph = self.get_graph(store=store)
        by_id = {n["id"]: n for n in graph["nodes"]}
        out: dict[str, list[dict]] = defaultdict(list)
        inc: dict[str, list[dict]] = defaultdict(list)
        for edge in graph["edges"]:
            out[edge["source"]].append({**edge, "other": by_id.get(edge["target"])})
            inc[edge["target"]].append({**edge, "other": by_id.get(edge["source"])})
        return by_id, {"out": out, "in": inc}

    def search_authors(self, query: str, store=None) -> list[dict]:
        by_id, adj = self._adjacency(store)
        text = (query or "").strip().lower()
        results = []
        for nid, node in by_id.items():
            if node["type"] != "Researcher":
                continue
            if text and text not in node["label"].lower():
                continue
            pubs = [e["other"] for e in adj["out"][nid] if e["type"] == "AUTHORED" and e["other"]]
            institutions = [e["other"]["label"] for e in adj["out"][nid]
                            if e["type"] == "AFFILIATED_WITH" and e["other"]
                            and e["other"]["type"] == "University"]
            results.append({"id": nid, "name": node["label"], "publications": len(pubs),
                            "institutions": institutions})
        return sorted(results, key=lambda r: -r["publications"])[:25]

    def similar_researchers(self, author: str, store=None) -> list[dict]:
        by_id, adj = self._adjacency(store)
        target = f"researcher:{_slug(author)}"
        if target not in by_id:
            return []
        def topic_set(nid):
            pubs = [e["target"] for e in adj["out"][nid] if e["type"] == "AUTHORED"]
            topics = set()
            for p in pubs:
                for e in adj["out"][p] if p in adj["out"] else []:
                    if e["type"] in {"RELATED_TO", "BELONGS_TO"}:
                        topics.add(e["target"])
            return topics
        base_topics = topic_set(target)
        collaborators = {e["target"] for e in adj["out"][target] if e["type"] == "COLLABORATED_WITH"}
        scores = []
        for nid, node in by_id.items():
            if node["type"] != "Researcher" or nid == target:
                continue
            shared = base_topics & topic_set(nid)
            if not shared and nid not in collaborators:
                continue
            shared_labels = sorted(by_id[t]["label"] for t in shared if t in by_id)
            scores.append({
                "name": node["label"], "id": nid,
                "shared_topics": shared_labels,
                "direct_collaboration": nid in collaborators,
                "score": round(len(shared) + (2 if nid in collaborators else 0), 2),
            })
        return sorted(scores, key=lambda s: -s["score"])[:12]

    def publications_for_topic(self, topic: str, store=None) -> list[dict]:
        graph = self.get_graph(store=store)
        text = (topic or "").strip().lower()
        matches = {n["id"] for n in graph["nodes"]
                   if n["type"] in {"Keyword", "Subject"} and text in n["label"].lower()}
        results = []
        for edge in graph["edges"]:
            if edge["target"] in matches and edge["type"] in {"RELATED_TO", "BELONGS_TO"}:
                pub = next((n for n in graph["nodes"] if n["id"] == edge["source"]), None)
                if pub:
                    results.append({"id": pub["id"], "title": pub["label"],
                                    "year": pub["properties"].get("year"),
                                    "document_id": pub["properties"].get("document_id"),
                                    "via": edge["type"]})
        return sorted({r["id"]: r for r in results}.values(), key=lambda r: -(r["year"] or 0))[:20]

    def institutional_collaborations(self, store=None) -> list[dict]:
        graph = self.get_graph(store=store)
        docs = (store or services.store)["documents"].all()
        pair_counts: Counter = Counter()
        for doc in docs:
            authors = doc.get("authors", [])
            inst_by_author = {}
            for a in authors:
                rid = f"researcher:{_slug(a)}"
                inst = next((e["target"] for e in graph["edges"]
                             if e["source"] == rid and e["type"] == "AFFILIATED_WITH"), None)
                if inst:
                    inst_by_author[a] = inst
            insts = sorted(set(inst_by_author.values()))
            for i in range(len(insts)):
                for j in range(i + 1, len(insts)):
                    pair_counts[(insts[i], insts[j])] += 1
        labels = {n["id"]: n["label"] for n in graph["nodes"]}
        return [{"source": labels.get(a, a), "target": labels.get(b, b), "papers": count}
                for (a, b), count in pair_counts.most_common(20)]

    def statistics(self, store=None) -> dict:
        graph = self.get_graph(store=store)
        return {
            "nodes": len(graph["nodes"]),
            "edges": len(graph["edges"]),
            "by_type": dict(Counter(n["type"] for n in graph["nodes"])),
            "by_relationship": dict(Counter(e["type"] for e in graph["edges"])),
            "backend": graph["backend"],
        }


def get_graph_service() -> KnowledgeGraphService:
    if getattr(services, "graph", None) is None:
        from flask import current_app, has_app_context
        cfg = current_app.config if has_app_context() else Config
        services.graph = KnowledgeGraphService(
            uri=cfg.get("NEO4J_URI", ""), user=cfg.get("NEO4J_USER", "neo4j"),
            password=cfg.get("NEO4J_PASSWORD", ""),
            timeout_ms=int(cfg.get("NEO4J_TIMEOUT_MS", 1500)),
        )
    return services.graph


def sync_document_graph(store=None) -> KnowledgeGraphService:
    svc = get_graph_service()
    svc.sync_documents(store)
    return svc
