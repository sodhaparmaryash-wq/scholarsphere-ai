"""Agent 1: Research Planner — turns a free-text topic into an explicit workflow."""
import time
from backend.agents.base import AgentResult, BaseAgent
from backend.repository import service as repo


class ResearchPlannerAgent(BaseAgent):
    name = "ResearchPlannerAgent"
    description = "Understands the research request and defines executable workflow steps."

    def run(self, context: dict) -> AgentResult:
        start = time.perf_counter()
        topic = (context.get("topic") or "").strip()
        if len(topic) < 3:
            raise ValueError("Research topic must be at least 3 characters.")
        words = [w.lower() for w in topic.split() if len(w) > 3]
        options = repo.filter_options()
        matched_subject = next((s for s in options["subjects"]
                                if any(w in s.lower() for w in words)), None)
        steps = [
            {"order": 1, "agent": "ResearchPlannerAgent", "action": "Define research steps and scope"},
            {"order": 2, "agent": "SearchAgent", "action": f"Retrieve publications relevant to: {topic}"},
            {"order": 3, "agent": "AnalysisAgent", "action": "Extract findings, methods and limitations; compare papers"},
            {"order": 4, "agent": "SummarizationAgent", "action": "Produce structured, cited synthesis"},
            {"order": 5, "agent": "ReportAgent", "action": "Generate research report (requires explicit user approval)"},
        ]
        return AgentResult(
            agent=self.name,
            summary=f"Planned {len(steps)} steps for topic '{topic}'"
                    + (f" (subject hint: {matched_subject})" if matched_subject else ""),
            data={"topic": topic, "steps": steps, "subject_hint": matched_subject,
                  "keywords": words[:10]},
            duration_ms=int((time.perf_counter() - start) * 1000),
        )
