"""Agent 3: Analysis Agent — extracts and compares evidence across retrieved papers."""
import time
from backend.agents.base import AgentResult, BaseAgent
from backend.rag.service import _section_sentences
from services.runtime import services


class AnalysisAgent(BaseAgent):
    name = "AnalysisAgent"
    description = "Extracts methodology, findings and limitations, then compares papers."

    SECTIONS = {
        "methodology": ("Methodology", "Methods", "Method"),
        "findings": ("Findings", "Results"),
        "limitations": ("Limitations",),
        "conclusion": ("Conclusion", "Conclusions"),
    }

    def run(self, context: dict) -> AgentResult:
        start = time.perf_counter()
        papers = context.get("papers") or []
        analyses = []
        for rank, paper in enumerate(papers, start=1):
            doc_id = paper["document_id"]
            chunks = services.store["document_chunks"].find(
                {"document_id": doc_id}, sort=[("chunk_index", 1)]
            )
            combined = " ".join(c.get("text", "") for c in chunks)
            sections = {}
            for key, headers in self.SECTIONS.items():
                sentences = _section_sentences(combined, headers)
                section_page = next(
                    (c.get("page", 1) for c in chunks
                     if any(h.lower() in c.get("text", "").lower() for h in headers)),
                    paper.get("page", 1),
                )
                sections[key] = {"text": " ".join(sentences[:3]), "page": section_page} if sentences else None
            analyses.append({
                "rank": rank,
                "document_id": doc_id,
                "title": paper["title"],
                "year": paper.get("year"),
                "score": paper.get("score"),
                "sections": sections,
                "keywords": paper.get("keywords", []),
            })
        shared_keywords: dict[str, list[str]] = {}
        for item in analyses:
            for kw in item["keywords"]:
                shared_keywords.setdefault(kw.lower(), []).append(item["title"])
        common = [{"keyword": k, "papers": titles}
                  for k, titles in shared_keywords.items() if len(titles) > 1]
        return AgentResult(
            agent=self.name,
            summary=f"Analysed {len(analyses)} papers; found {len(common)} shared keyword themes",
            data={"analyses": analyses, "shared_themes": common[:10]},
            duration_ms=int((time.perf_counter() - start) * 1000),
        )
