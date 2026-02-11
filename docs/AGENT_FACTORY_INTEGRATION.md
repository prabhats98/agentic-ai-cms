# Agent Factory Integration Guide

## Overview

The Agent Factory allows you to create custom AI agents on-the-fly using natural language prompts. These agents can be integrated into your existing contract management pipeline.

## Architecture Approaches

### Approach 1: Runtime Agent Registration (Current Implementation) ✅

**How it works:**
- Agents are created from prompts and registered in-memory in `AgentFactoryService`
- Agents extend `BaseAgent` and implement the `execute()` method
- Can be executed directly via API: `POST /agents/{agent_id}/execute`

**Pros:**
- Simple and fast to implement
- No database changes needed
- Immediate availability after creation

**Cons:**
- Agents are lost on server restart
- No versioning or history

**Integration with Pipeline:**
```python
# In your workflow/graph.py or pipeline code:
from app.services.agent_factory_service import agent_factory_service

def execute_custom_agent(state: WorkflowState, agent_id: str):
    agent = agent_factory_service.get_agent(agent_id)
    if agent:
        return agent.execute(state)
    raise ValueError(f"Agent {agent_id} not found")
```

---

### Approach 2: Firestore Persistence (Recommended for Production)

**How it works:**
- Store agent metadata and configuration in Firestore
- Re-instantiate agents from stored config on server start or on-demand
- Support agent versioning and updates

**Implementation:**
```python
# In agent_factory_service.py:
def save_agent_to_firestore(self, agent_id: str, config: Dict[str, Any]):
    agent_metadata = {
        "id": agent_id,
        "name": config.get("name"),
        "prompt": config.get("prompt"),
        "structure": config.get("structure"),
        "created_at": datetime.utcnow(),
        "version": 1,
        "status": "active"
    }
    from app.crud import create_entity
    create_entity("custom_agents", agent_metadata)

def load_agents_from_firestore(self):
    from app.crud import list_entities
    saved_agents = list_entities("custom_agents", filters={"status": "active"})
    for agent_meta in saved_agents:
        # Re-instantiate agent
        agent = self._instantiate_agent(
            agent_meta["structure"],
            agent_meta["prompt"],
            agent_meta
        )
        self.registered_agents[agent_meta["id"]] = agent
```

**Pros:**
- Persistent across restarts
- Supports versioning and rollback
- Can share agents across instances

**Cons:**
- Requires Firestore schema updates
- More complex initialization

---

### Approach 3: LangGraph Integration (Advanced)

**How it works:**
- Generate LangGraph StateGraph dynamically from agent prompt/structure
- Agents become composable graph nodes that can be inserted into workflows
- Full integration with existing workflow orchestration

**Implementation:**
```python
from langgraph.graph import StateGraph

def create_agent_graph_node(agent_config: Dict[str, Any]):
    """Create a LangGraph node from agent config"""
    agent = agent_factory_service.get_agent(agent_config["agent_id"])
    
    def agent_node(state: WorkflowState):
        result_state = agent.execute(state)
        return result_state
    
    return agent_node

# In workflow creation:
def add_custom_agent_to_workflow(workflow: StateGraph, agent_id: str, after_node: str):
    agent_node = create_agent_graph_node({"agent_id": agent_id})
    workflow.add_node(f"custom_{agent_id}", agent_node)
    workflow.add_edge(after_node, f"custom_{agent_id}")
    return workflow
```

**Pros:**
- Full workflow integration
- Can use conditional edges, loops, etc.
- Leverages LangGraph's powerful features

**Cons:**
- More complex to implement
- Requires understanding LangGraph state management

---

## Recommended Approach: Hybrid

**For MVP:** Use Approach 1 (Runtime Registration)
- Fast to implement
- Meets immediate needs

**For Production:** Migrate to Approach 2 (Firestore Persistence)
- Add persistence layer
- Maintain backward compatibility

**For Advanced Use Cases:** Add Approach 3 (LangGraph Integration)
- Allow agents to be full workflow nodes
- Enable complex orchestration

---

## Pipeline Integration Examples

### Option A: Direct Execution in Pipeline Step

```python
# In your workflow graph:
def custom_agent_step(state: WorkflowState):
    agent_id = state.custom_agent_id  # Set this in previous step
    agent = agent_factory_service.get_agent(agent_id)
    result_state = agent.execute(state)
    
    # Add agent result to state
    state.agent_events.append({
        "agent": agent_id,
        "status": result_state.get("status"),
        "result": result_state
    })
    return state
```

### Option B: Conditional Agent Execution

```python
def conditional_agent_router(state: WorkflowState):
    """Route to different agents based on contract type"""
    contract_type = state.taxonomy_type
    
    if contract_type == "vendor_agreement":
        agent_id = "vendor_risk_validator"
    elif contract_type == "employment_contract":
        agent_id = "employment_compliance_checker"
    else:
        agent_id = "general_validator"
    
    agent = agent_factory_service.get_agent(agent_id)
    return agent.execute(state)
```

### Option C: Agent as Validation Step

```python
# In validator_agent.py or similar:
def validator_with_custom_agents(state: WorkflowState):
    # Run standard validation
    standard_result = standard_validator.execute(state)
    
    # Run any custom validation agents
    custom_agent_ids = state.get("custom_validators", [])
    for agent_id in custom_agent_ids:
        custom_agent = agent_factory_service.get_agent(agent_id)
        custom_result = custom_agent.execute(state)
        
        # Merge results
        if not custom_result.get("validation_passed", True):
            standard_result["validation_passed"] = False
            standard_result["errors"].extend(custom_result.get("errors", []))
    
    return standard_result
```

---

## UI Integration

The Pipeline Builder already supports custom agents:
1. Created agents appear in the "Agent Pool" sidebar under "custom" category
2. Drag and drop onto pipeline canvas
3. Connect with other agents

**To enable:**
- The `AgentPool` component already fetches from both endpoints
- Custom agents are automatically available in the pool

---

## API Endpoints for Pipeline Integration

```bash
# Create agent from prompt
POST /agents/create-from-prompt
{
  "prompt": "Validate contracts for GDPR compliance",
  "name": "GDPR Compliance Validator"
}

# Get agent for pipeline
GET /agents/{agent_id}

# Execute agent standalone
POST /agents/{agent_id}/execute
{
  "contract_id": "contract_123",
  "input_data": {}
}
```

---

## Next Steps

1. **Immediate:** Use Approach 1 for MVP
2. **Short-term:** Add Firestore persistence (Approach 2)
3. **Long-term:** Full LangGraph integration (Approach 3)

## Questions?

See the AgentFactoryService code or API documentation for more details.

