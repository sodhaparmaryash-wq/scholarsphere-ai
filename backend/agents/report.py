"""Agent 5: Report Agent — generates the final Markdown report only after approval."""
import time
from backend.agents.base import AgentResult, BaseAgent


class ReportAgent(BaseAgent):
    name = "ReportAgent"
    description = "Assembles an evidence-linked Markdown research report (approval-gated)."

    def run(self, context: dict) -> AgentResult:
        start = time.perf_counter()
        if not context.get("approved"):
            raise PermissionError("Report generation requires explicit user approval.")
        topic = context.get("topic", "")
        analyses = (context.get("analysis") or {}).get("analyses", [])
        sections = (context.get("summary") or {}).get("sections", {})
        lines = [
            f"# Research Report: {topic}",
            "",
            "## Evidence Base",
            "",
            f"Generated from {len(analyses)} repository publications retrieved by SearchAgent.",
            "All statements below are derived from indexed document text; no external sources were invented.",
            "",
            "## Included Publications",
            "",
        ]
        for item in analyses:
            lines.append(f"{item['rank']}. {item['title']} ({item['year'] or 'n.d.'}) — relevance {item['score']}")
        lines.append("")
        for heading, items in sections.items():
            lines.append(f"## {heading}")
            lines.append("")
            lines.extend(items if items else ["- No evidence found in indexed text."])
            lines.append("")
        lines.extend([
            "## Evidence Limitations",
            "",
            "- Only publications accessible to this account and indexed in the local repository were considered.",
            "- Automated section extraction may miss content in tables, figures or scanned pages.",
            "- This report is a synthesis of repository text, not a peer-reviewed literature review.",
        ])
        markdown = "\n".join(lines)
        return AgentResult(
            agent=self.name,
            summary=f"Generated Markdown report ({len(markdown)} characters)",
            data={"markdown": markdown, "paper_count": len(analyses)},
            duration_ms=int((time.perf_counter() - start) * 1000),
        )
