from .base_agent import BaseAgent

# Stub for map_connectors since agents.connector_mapper is deleted
def map_connectors(taxonomy):
    # Return a minimal structure for downstream compatibility
    return []

class ConnectorMapperAgent(BaseAgent):
    def __init__(self):
        super().__init__("connector_mapper")
        self.success_criteria = {
            "connectors_identified": True,
            "priority_assigned": True,
            "routing_logic_applied": True
        }

    def execute(self, state):
        taxonomy = state.taxonomy or {}
        connectors = map_connectors(taxonomy)
        prioritized_connectors = [{"name": c, "priority": i+1} for i, c in enumerate(connectors)]
        result = {
            "connectors_identified": len(connectors) > 0,
            "priority_assigned": True,
            "routing_logic_applied": True,
            "connectors": prioritized_connectors
        }
        agent_events = list(getattr(state, "agent_events", []))
        agent_status = "completed" if self.validate_success(result) else "failed"
        error_message = None
        if agent_status == "failed":
            error_message = "Connector mapping failed: One or more success criteria not met."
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