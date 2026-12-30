"""Agent 2: Search Agent — retrieves candidate publications from the repository."""
import time
from backend.agents.base import AgentResult, BaseAgent
from backend.semantic_search import service as search_service


class SearchAgent(BaseAgent):
    name = "SearchAgent"
    description = "Searches the academic repository using semantic/hybrid similarity."

    def run(self, context: dict) -> AgentResult:
        start = time.perf_counter()
        topic = context.get("topic", "")
        limit = int(context.get("max_papers", 5))
        result = search_service.search(
            topic, top_k=limit, mode="hybrid",
            user=context.get("user"),
        )
        papers = result["results"]
        return AgentResult(
            agent=self.name,
            summary=f"Retrieved {len(papers)} candidate publications for '{topic}'",
            data={"papers": papers, "query": topic, "backend": result["backend"]},
            duration_ms=int((time.perf_counter() - start) * 1000),
        )
