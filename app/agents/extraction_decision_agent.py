from .base_agent import BaseAgent
from app.config import settings

class ExtractionDecisionAgent(BaseAgent):
    def __init__(self):
        super().__init__("extraction_decision")
        self.success_criteria = {"decision_made": True}

    def execute(self, state):
        if settings.DOCUMENT_AI_NEEDED:
            result = {"route": "document_ai", "decision_made": True}
        else:
            result = {"route": "clause_extraction", "decision_made": True}
        # Append agent event
        agent_events = list(getattr(state, "agent_events", []))
        agent_status = "completed" if self.validate_success(result) else "failed"
        error_message = None
        if agent_status == "failed":
            error_message = "Extraction decision failed: One or more success criteria not met."
            result["status"] = "failed"
            result["error_message"] = error_message
        else:
            result["status"] = "completed"
        agent_events.append({
            "agent": self.__class__.__name__,
            "status": agent_status,
            "result": result
        })
        self.log_execution(state, result)
        self.persist_state(state.contract_id, self.name, agent_status, {**result}, agent_events)
        return state.copy(update={**result, "agent_events": agent_events}) 