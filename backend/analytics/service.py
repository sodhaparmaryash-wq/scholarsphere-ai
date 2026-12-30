"""Analytics aggregations computed from live document and graph data."""
from collections import Counter, defaultdict

from backend.knowledge_graph.service import get_graph_service
from services.runtime import services


def _docs():
    return services.store["documents"].all()


def overview() -> dict:
    docs = _docs()
    return {
        "publications": len(docs),
        "researchers": len({a for d in docs for a in d.get("authors", [])}),
        "institutions": len({d.get("institution") for d in docs if d.get("institution")}),
        "departments": len({d.get("department") for d in docs if d.get("department")}),
        "subjects": len({s for d in docs for s in d.get("subjects", [])}),
        "keywords": len({k for d in docs for k in d.get("keywords", [])}),
        "chunks": services.store["document_chunks"].count_documents({}),
        "graph": get_graph_service().statistics(),
    }


def publications_by_year() -> list[dict]:
    counts = Counter(d.get("year") for d in _docs() if d.get("year"))
    return [{"year": y, "count": counts[y]} for y in sorted(counts)]


def publications_by_subject() -> list[dict]:
    counts = Counter(s for d in _docs() for s in d.get("subjects", []))
    return [{"subject": s, "count": c} for s, c in counts.most_common(12)]


def popular_keywords(limit: int = 15) -> list[dict]:
    counts = Counter(k.lower() for d in _docs() for k in d.get("keywords", []))
    return [{"keyword": k, "count": c} for k, c in counts.most_common(limit)]


def most_active_authors(limit: int = 10) -> list[dict]:
    counts = Counter(a for d in _docs() for a in d.get("authors", []))
    return [{"author": a, "publications": c} for a, c in counts.most_common(limit)]


def institution_trends() -> dict:
    """Yearly publication counts for the top institutions."""
    inst_counts = Counter(d.get("institution") for d in _docs() if d.get("institution"))
    top = [name for name, _ in inst_counts.most_common(6)]
    years = sorted({d["year"] for d in _docs() if d.get("year")})
    series = {name: [sum(1 for d in _docs()
                         if d.get("institution") == name and d.get("year") == y) for y in years]
              for name in top}
    return {"years": years, "series": series}


def access_breakdown() -> dict:
    return dict(Counter(d.get("access", "public") for d in _docs()))


def collaboration_network() -> list[dict]:
    return get_graph_service().institutional_collaborations()


def all_analytics() -> dict:
    return {
        "overview": overview(),
        "by_year": publications_by_year(),
        "by_subject": publications_by_subject(),
        "keywords": popular_keywords(),
        "authors": most_active_authors(),
        "institution_trends": institution_trends(),
        "access": access_breakdown(),
        "collaborations": collaboration_network(),
    }
