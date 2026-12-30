"""Workflow orchestrator connecting five independent agents with an approval gate."""
from datetime import datetime
import time
import traceback

from backend.agents.analysis import AnalysisAgent
from backend.agents.planner import ResearchPlannerAgent
from backend.agents.report import ReportAgent
from backend.agents.search import SearchAgent
from backend.agents.summarizer import SummarizationAgent
from models.user import ActivityLog, ROLE_GUEST
from services.runtime import services
from utils.helpers import new_id, utc_now_iso

AGENTS = {
    "planner": ResearchPlannerAgent(),
    "search": SearchAgent(),
    "analysis": AnalysisAgent(),
    "summarizer": SummarizationAgent(),
    "report": ReportAgent(),
}


class WorkflowError(Exception):
    pass


class WorkflowOrchestrator:
    """Each agent runs as a distinct service call; results are persisted for inspection."""

    def create(self, topic: str, user, max_papers: int = 5) -> dict:
        if user.role == ROLE_GUEST:
            raise WorkflowError("Guest accounts cannot run agentic research workflows.")
        wf = {
            "_id": new_id(), "user_id": user.id, "user_name": user.full_name,
            "topic": (topic or "").strip(), "max_papers": max(1, min(10, int(max_papers or 5))),
            "status": "created", "approved": False, "steps": [],
            "created_at": utc_now_iso(), "updated_at": utc_now_iso(),
            "report_markdown": None, "error": None,
        }
        services.store["workflows"].insert_one(wf)
        return wf

    def _get(self, workflow_id: str, user) -> dict:
        wf = services.store["workflows"].find_one({"_id": workflow_id})
        if not wf:
            raise WorkflowError("Workflow not found.")
        if user.role != "administrator" and wf.get("user_id") != user.id:
            raise WorkflowError("You cannot access this workflow.")
        return wf

    def _run_step(self, wf: dict, key: str, context: dict) -> dict:
        agent = AGENTS[key]
        start = time.perf_counter()
        try:
            res = agent.run(context)
            entry = {
                "agent": agent.name, "description": agent.description,
                "status": "completed", "summary": res.summary,
                "duration_ms": res.duration_ms, "data": res.data,
                "finished_at": utc_now_iso(),
            }
        except Exception as exc:  # noqa: BLE001
            entry = {
                "agent": agent.name, "description": agent.description,
                "status": "failed", "summary": str(exc),
                "duration_ms": int((time.perf_counter() - start) * 1000),
                "error": traceback.format_exc(limit=3), "finished_at": utc_now_iso(),
            }
            raise WorkflowError(f"{agent.name} failed: {exc}") from exc
        wf["steps"].append(entry)
        services.store["workflows"].update_one({"_id": wf["_id"]}, {
            "$set": {"steps": wf["steps"], "updated_at": utc_now_iso()}
        })
        return entry

    def execute_discovery(self, workflow_id: str, user) -> dict:
        """Execute read-only discovery agents; stops before the approval-gated report."""
        wf = self._get(workflow_id, user)
        if wf["status"] not in {"created", "failed"}:
            raise WorkflowError("This workflow has already been executed.")
        wf["steps"] = []
        services.store["workflows"].update_one({"_id": wf["_id"]}, {
            "$set": {"status": "running", "steps": [], "error": None}
        })
        context = {"topic": wf["topic"], "max_papers": wf["max_papers"], "user": user}
        try:
            planner = self._run_step(wf, "planner", context)
            wf["planned_steps"] = planner["data"]["steps"]
            search = self._run_step(wf, "search", context)
            context["papers"] = search["data"]["papers"]
            analysis = self._run_step(wf, "analysis", context)
            context["analysis"] = analysis["data"]
            summary = self._run_step(wf, "summarizer", context)
            context["summary"] = summary["data"]
            wf["context"] = {
                "papers": search["data"]["papers"],
                "analysis": analysis["data"],
                "summary": summary["data"],
            }
            services.store["workflows"].update_one({"_id": wf["_id"]}, {"$set": {
                "status": "awaiting_approval", "planned_steps": wf["planned_steps"],
                "context": wf["context"], "updated_at": utc_now_iso(),
            }})
            ActivityLog.record("workflow_discovery", wf["topic"][:200], user.id)
        except WorkflowError as exc:
            services.store["workflows"].update_one({"_id": wf["_id"]}, {
                "$set": {"status": "failed", "error": str(exc)}
            })
        return self._get(workflow_id, user)

    def approve_and_generate_report(self, workflow_id: str, user, approved: bool) -> dict:
        wf = self._get(workflow_id, user)
        if wf["status"] != "awaiting_approval":
            raise WorkflowError("Run discovery steps before generating a report.")
        if not approved:
            services.store["workflows"].update_one({"_id": wf["_id"]}, {
                "$set": {"status": "rejected", "approved": False, "updated_at": utc_now_iso()}
            })
            return self._get(workflow_id, user)
        context = {
            "topic": wf["topic"], "approved": True,
            "analysis": wf.get("context", {}).get("analysis", {}),
            "summary": wf.get("context", {}).get("summary", {}),
        }
        report = self._run_step(wf, "report", context)
        services.store["workflows"].update_one({"_id": wf["_id"]}, {"$set": {
            "status": "completed", "approved": True,
            "approved_at": utc_now_iso(), "report_markdown": report["data"]["markdown"],
            "updated_at": utc_now_iso(),
        }})
        ActivityLog.record("workflow_report_approved", wf["topic"][:200], user.id)
        return self._get(workflow_id, user)

    def list_for_user(self, user, limit: int = 20) -> list[dict]:
        if user.role == "administrator":
            return services.store["workflows"].find({}, sort=[("created_at", -1)], limit=limit)
        return services.store["workflows"].find({"user_id": user.id},
                                                sort=[("created_at", -1)], limit=limit)
