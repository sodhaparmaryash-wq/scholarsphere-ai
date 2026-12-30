"""Agent 4: Summarization Agent — produces a structured, source-cited synthesis."""
import time
from backend.agents.base import AgentResult, BaseAgent


class SummarizationAgent(BaseAgent):
    name = "SummarizationAgent"
    description = "Combines analysis results into a structured summary with page citations."

    def run(self, context: dict) -> AgentResult:
        start = time.perf_counter()
        analyses = (context.get("analysis") or {}).get("analyses", [])
        shared = (context.get("analysis") or {}).get("shared_themes", [])
        if not analyses:
            return AgentResult(self.name, "No evidence retrieved; nothing to summarize.",
                               {"sections": {}}, int((time.perf_counter() - start) * 1000))
        sections = {"Findings": [], "Methodology": [], "Limitations": [], "Shared themes": []}
        for item in analyses:
            for key in ("findings", "methodology", "limitations"):
                sec = item["sections"].get(key)
                if sec and sec.get("text"):
                    sections[key.capitalize()].append(
                        f"- {item['title']} (p. {sec['page']}): {sec['text']}"
                    )
        for theme in shared[:6]:
            sections["Shared themes"].append(
                f"- '{theme['keyword']}' appears in {len(theme['papers'])} retrieved papers"
            )
        if not sections["Findings"]:
            sections["Findings"].append(
                "- Explicit findings sections were not detected in the indexed text of these papers."
            )
        return AgentResult(
            agent=self.name,
            summary=f"Produced structured synthesis across {len(analyses)} papers",
            data={"sections": sections, "paper_count": len(analyses)},
            duration_ms=int((time.perf_counter() - start) * 1000),
        )
