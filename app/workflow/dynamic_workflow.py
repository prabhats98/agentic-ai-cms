from langgraph.graph import StateGraph, END, START
from pydantic import BaseModel
from typing import Any, Dict, Optional, List
from app.agents.extraction_decision_agent import ExtractionDecisionAgent
from app.agents.document_ai_agent import DocumentAIAgent
from app.agents.clause_extraction_agent import ClauseExtractionAgent
from app.agents.training_agent import TrainingAgent
from app.agents.validator_agent import ValidatorAgent
from app.agents.connector_mapper_agent import ConnectorMapperAgent
from app.agents.orchestrator_agent import OrchestratorAgent
from app.agents.contract_renewal_agent import ContractRenewalAgent
from app.services.hil_service import hil_service
from app.services.langgraph_agent_integration import langgraph_integration
from app.logger import get_logger, time_step
from app.crud import get_contract_extracted_clauses

logger = get_logger("workflow.dynamic")

class WorkflowState(BaseModel):
    contract_id: str
    gcs_uri: str
    taxonomy: Dict[str, Any] = {}
    route: Optional[str] = None
    matched_clauses: Optional[Any] = None
    agent_events: list = []
    converted_json_gcs_uri: Optional[str] = None
    clause_extraction_gcs_uri: Optional[str] = None
    renewal_analysis_completed: Optional[bool] = None
    renewal_automation_enabled: Optional[bool] = None
    pipeline_order: Optional[List[str]] = None
    current_agent_index: int = 0  # Track current position in custom pipeline
    # Enhanced state for agent collaboration
    shared_data: Dict[str, Any] = {}  # Shared data between agents
    agent_outputs: Dict[str, Dict[str, Any]] = {}  # Per-agent outputs: {agent_id: {output_data}}
    execution_context: Dict[str, Any] = {}  # Execution metadata (timestamps, errors, etc.)
    parallel_results: Dict[str, Any] = {}  # Results from parallel execution branches

def create_dynamic_workflow(
    pipeline_order: Optional[List[str]] = None,
    custom_agents: Optional[List[Dict[str, Any]]] = None,
):
    """
    Create a dynamic workflow that respects custom pipeline order and includes custom agents.
    
    Args:
        pipeline_order: Optional custom order for standard agents
        custom_agents: Optional list of custom agent configs:
            [{"agent_id": "risk_validator", "insert_after": "validator", "critical": False}]
    
    Returns:
        Compiled LangGraph workflow
    """
    
    # Initialize all agents
    agent_map = {
        "extraction_decision": ExtractionDecisionAgent(),
        "document_ai": DocumentAIAgent(),
        "clause_extraction": ClauseExtractionAgent(),
        "contract_renewal": ContractRenewalAgent(),
        "training": TrainingAgent(),
        "validator": ValidatorAgent(),
        "orchestrator": OrchestratorAgent(),
        "connector_mapper": ConnectorMapperAgent(),
    }

    with time_step(
        "dynamic_workflow",
        "build_graph",
        logger=logger,
        extra={
            "has_custom_order": bool(pipeline_order),
            "custom_agents_count": len(custom_agents or []),
        },
    ):
        workflow = StateGraph(state_schema=WorkflowState)

        # If no custom pipeline order, use default hardcoded workflow
        if not pipeline_order:
            logger.info("No custom pipeline order provided, using default workflow")
            workflow = _create_default_workflow(agent_map, workflow)
        else:
            logger.info("Creating dynamic workflow with custom order: %s", pipeline_order)
            workflow = _create_custom_order_workflow(agent_map, workflow, pipeline_order)

        # Add custom agents if provided (Approach 3: LangGraph Integration)
        if custom_agents:
            logger.info("Adding %d custom agents to workflow", len(custom_agents))
            workflow = langgraph_integration.add_custom_agents_to_workflow(
                workflow,
                custom_agents,
            )

    # Compilation can be non‑trivial, so time it separately
    with time_step("dynamic_workflow", "compile_graph", logger=logger):
        return workflow.compile()


def _create_custom_order_workflow(agent_map, workflow, pipeline_order):
    """Create workflow with custom agent order"""
    
    # Add all agent nodes
    for agent_name in agent_map.keys():
        workflow.add_node(agent_name, agent_map[agent_name].execute)
    
    # Add edges based on custom pipeline order
    workflow.add_edge(START, pipeline_order[0])
    
    for i in range(len(pipeline_order)):
        current_agent = pipeline_order[i]
        
        # Determine next agent
        if i < len(pipeline_order) - 1:
            next_agent = pipeline_order[i + 1]
            
            # Check if current agent needs conditional routing
            if _needs_conditional_routing(current_agent):
                logger.info(f"Adding conditional edge from {current_agent}")
                routing_func = _get_routing_function(current_agent, next_agent)
                workflow.add_conditional_edges(current_agent, routing_func)
            else:
                logger.info(f"Adding sequential edge from {current_agent} to {next_agent}")
                workflow.add_edge(current_agent, next_agent)
        else:
            # Last agent in pipeline
            logger.info(f"Last agent in pipeline: {current_agent}")
            workflow.add_edge(current_agent, END)
    
    # Return uncompiled workflow so custom agents can be added
    return workflow

def _create_default_workflow(agent_map, workflow):
    """Create the default hardcoded workflow as fallback"""
    for agent_name, agent_instance in agent_map.items():
        workflow.add_node(agent_name, agent_instance.execute)
    
    workflow.add_edge(START, "extraction_decision")
    
    # Default routing logic (extracted from original graph.py)
    def extraction_decision_router(state):
        if hil_service.is_hil_ready_for_resume(state.contract_id):
            logger.info(f"HIL ready for resume - continuing workflow for contract {state.contract_id}")
            hil_service.reset_hil_for_next_agent(state.contract_id)
        
        if hasattr(state, 'agent_events') and state.agent_events:
            last_event = state.agent_events[-1]
            if last_event.get('result', {}).get('status') == 'failed':
                if last_event.get('agent') == 'contract_renewal':
                    logger.warning("ContractRenewalAgent failed - continuing workflow")
                else:
                    return END
        
        return "document_ai"
    
    def document_ai_router(state):
        if hil_service.is_hil_ready_for_resume(state.contract_id):
            logger.info(f"HIL ready for resume after document_ai")
            hil_service.reset_hil_for_next_agent(state.contract_id)
        
        return "clause_extraction"
    
    def clause_extraction_router(state):
        if hil_service.is_hil_ready_for_resume(state.contract_id):
            logger.info(f"HIL ready for resume after clause_extraction")
            hil_service.reset_hil_for_next_agent(state.contract_id)
        
        # Check if HIL is needed (e.g., connector recommendations require human review)
        if hasattr(state, 'agent_events') and state.agent_events:
            last_event = state.agent_events[-1]
            if last_event.get('needsHuman') or last_event.get('result', {}).get('needs_hil'):
                logger.info(f"HIL required after clause extraction - pausing workflow for contract {state.contract_id}")
                return END
        
        return "contract_renewal"
    
    def contract_renewal_router(state):
        # Contract renewal is optional, continue to training
        return "training"
    
    def training_router(state):
        if hil_service.is_hil_ready_for_resume(state.contract_id):
            logger.info(f"HIL ready for resume after training")
            hil_service.reset_hil_for_next_agent(state.contract_id)
        
        return "validator"
    
    def validator_router(state):
        if hil_service.is_hil_ready_for_resume(state.contract_id):
            logger.info(f"HIL ready for resume after validator")
            hil_service.reset_hil_for_next_agent(state.contract_id)
        
        # Check if any clause (excluding DocuSign) has a connector mapped
        # If no clauses are mapped, halt workflow and mark as successful
        contract_clauses = get_contract_extracted_clauses(state.contract_id)
        if contract_clauses:
            clauses = contract_clauses.get("clauses", [])
            # Check if any clause has a connector_id mapped (excluding DocuSign)
            has_mapped_clause = False
            for clause in clauses:
                connector_id = clause.get("connector_id")
                if connector_id and connector_id.lower() not in ["docusign_connector", "docusign"]:
                    has_mapped_clause = True
                    break
            
            if not has_mapped_clause:
                logger.info(f"[ValidatorRouter] No clauses mapped with data points (excluding DocuSign) for contract {state.contract_id}. Halting workflow after Validator Agent.")
                # Update contract status to completed
                from app.crud import get_entity, update_entity
                contract = get_entity("contracts", state.contract_id)
                if contract:
                    contract["status"] = "completed"
                    update_entity("contracts", state.contract_id, contract)
                    logger.info(f"[ValidatorRouter] Contract {state.contract_id} marked as completed - processing successful")
                return END
        
        return "orchestrator"
    
    workflow.add_conditional_edges("extraction_decision", extraction_decision_router)
    workflow.add_conditional_edges("document_ai", document_ai_router)
    workflow.add_conditional_edges("clause_extraction", clause_extraction_router)
    workflow.add_conditional_edges("contract_renewal", contract_renewal_router)
    workflow.add_conditional_edges("training", training_router)
    workflow.add_conditional_edges("validator", validator_router)
    workflow.add_edge("orchestrator", END)
    
    # Return uncompiled workflow so custom agents can be added
    return workflow

def _needs_conditional_routing(agent_name: str) -> bool:
    """Determine if an agent needs conditional routing based on state"""
    # These agents typically need conditional routing
    conditional_agents = ["validator", "clause_extraction", "training"]
    return agent_name in conditional_agents

def _get_routing_function(current_agent: str, next_agent: str):
    """Get routing function for agents that need conditional logic"""
    
    def simple_router(state):
        """Simple router that always goes to next agent"""
        # Check HIL status
        if hil_service.is_hil_ready_for_resume(state.contract_id):
            logger.info(f"HIL ready for resume after {current_agent}")
            hil_service.reset_hil_for_next_agent(state.contract_id)
        
        # Special handling for validator agent: check if any clause (excluding DocuSign) has connector mapped
        if current_agent == "validator":
            contract_clauses = get_contract_extracted_clauses(state.contract_id)
            if contract_clauses:
                clauses = contract_clauses.get("clauses", [])
                # Check if any clause has a connector_id mapped (excluding DocuSign)
                has_mapped_clause = False
                for clause in clauses:
                    connector_id = clause.get("connector_id")
                    if connector_id and connector_id.lower() not in ["docusign_connector", "docusign"]:
                        has_mapped_clause = True
                        break
                
                if not has_mapped_clause:
                    logger.info(f"[ValidatorRouter] No clauses mapped with data points (excluding DocuSign) for contract {state.contract_id}. Halting workflow after Validator Agent.")
                    # Update contract status to completed
                    from app.crud import get_entity, update_entity
                    contract = get_entity("contracts", state.contract_id)
                    if contract:
                        contract["status"] = "completed"
                        update_entity("contracts", state.contract_id, contract)
                        logger.info(f"[ValidatorRouter] Contract {state.contract_id} marked as completed - processing successful")
                    return END
        
        # Check for failures and HIL requirements
        if hasattr(state, 'agent_events') and state.agent_events:
            last_event = state.agent_events[-1]
            if last_event.get('result', {}).get('status') == 'failed':
                # Renewal is non-critical
                if last_event.get('agent') == 'contract_renewal':
                    logger.warning(f"{current_agent} failed but continuing for contract_renewal")
                    return next_agent
                else:
                    logger.error(f"{current_agent} failed - ending workflow")
                    return END
            
            # Check if HIL is needed (e.g., connector recommendations require human review)
            if last_event.get('needsHuman') or last_event.get('result', {}).get('needs_hil'):
                logger.info(f"HIL required after {current_agent} - pausing workflow for contract {state.contract_id}")
                return END
        
        return next_agent
    
    return simple_router

