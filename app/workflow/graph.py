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
from app.logger import get_logger
from app.crud import get_contract_extracted_clauses

logger = get_logger("workflow.graph")

class WorkflowState(BaseModel):
    contract_id: str
    gcs_uri: str
    taxonomy: Dict[str, Any] = {}
    route: Optional[str] = None
    matched_clauses: Optional[Any] = None
    agent_events: list = []  # Cumulative agent event log
    converted_json_gcs_uri: Optional[str] = None  # GCS URI for converted Document AI JSON
    clause_extraction_gcs_uri: Optional[str] = None  # GCS URI for clause extraction results
    renewal_analysis_completed: Optional[bool] = None  # Whether renewal analysis was completed
    renewal_automation_enabled: Optional[bool] = None  # Whether renewal automation was set up
    pipeline_order: Optional[List[str]] = None  # Custom agent execution order from pipeline recommendation
    # Enhanced state for agent collaboration
    shared_data: Dict[str, Any] = {}  # Shared data between agents
    agent_outputs: Dict[str, Dict[str, Any]] = {}  # Per-agent outputs: {agent_id: {output_data}}
    execution_context: Dict[str, Any] = {}  # Execution metadata (timestamps, errors, etc.)
    parallel_results: Dict[str, Any] = {}  # Results from parallel execution branches

def create_workflow():
    extraction_decision_agent = ExtractionDecisionAgent()
    document_ai_agent = DocumentAIAgent()
    clause_extraction_agent = ClauseExtractionAgent()
    training_agent = TrainingAgent()
    validator_agent = ValidatorAgent()
    connector_mapper_agent = ConnectorMapperAgent()
    orchestrator_agent = OrchestratorAgent()
    contract_renewal_agent = ContractRenewalAgent()

    workflow = StateGraph(state_schema=WorkflowState)
    workflow.add_node("extraction_decision", extraction_decision_agent.execute)
    workflow.add_node("document_ai", document_ai_agent.execute)
    workflow.add_node("clause_extraction", clause_extraction_agent.execute)
    workflow.add_node("contract_renewal", contract_renewal_agent.execute)
    workflow.add_node("training", training_agent.execute)
    workflow.add_node("validator", validator_agent.execute)
    workflow.add_node("orchestrator", orchestrator_agent.execute)

    workflow.add_edge(START, "extraction_decision")
    
    def extraction_decision_router(state):
        # Check if HIL is ready to resume workflow
        if hil_service.is_hil_ready_for_resume(state.contract_id):
            logger.info(f"HIL ready for resume - continuing workflow for contract {state.contract_id}")
            # Reset HIL for next agent
            hil_service.reset_hil_for_next_agent(state.contract_id)
        
        # Check status from the most recent agent result
        if hasattr(state, 'agent_events') and state.agent_events:
            last_event = state.agent_events[-1]
            if last_event.get('result', {}).get('status') == 'failed':
                # Contract Renewal is non-critical; don't fail the flow on its errors
                if last_event.get('agent') == 'contract_renewal':
                    logger.warning("ContractRenewalAgent failed - continuing workflow")
                else:
                    return END
        
        if state.route == "document_ai":
            return "document_ai"
        else:
            return "clause_extraction"
    
    workflow.add_conditional_edges("extraction_decision", extraction_decision_router)

    def document_ai_router(state):
        # Check if HIL is ready to resume workflow
        if hil_service.is_hil_ready_for_resume(state.contract_id):
            logger.info(f"HIL ready for resume - continuing workflow for contract {state.contract_id}")
            # Reset HIL for next agent
            hil_service.reset_hil_for_next_agent(state.contract_id)
        
        # Check status from the most recent agent result
        if hasattr(state, 'agent_events') and state.agent_events:
            last_event = state.agent_events[-1]
            if last_event.get('result', {}).get('status') == 'failed':
                if last_event.get('agent') == 'contract_renewal':
                    logger.warning("ContractRenewalAgent failed - continuing workflow")
                else:
                    return END
        return "clause_extraction"
    
    workflow.add_conditional_edges("document_ai", document_ai_router)

    def clause_extraction_router(state):
        # Check if HIL is ready to resume workflow
        if hil_service.is_hil_ready_for_resume(state.contract_id):
            logger.info(f"HIL ready for resume - continuing workflow for contract {state.contract_id}")
            # Reset HIL for next agent
            hil_service.reset_hil_for_next_agent(state.contract_id)
        
        # Check status from the most recent agent result
        if hasattr(state, 'agent_events') and state.agent_events:
            last_event = state.agent_events[-1]
            if last_event.get('result', {}).get('status') == 'failed':
                if last_event.get('agent') == 'contract_renewal':
                    logger.warning("ContractRenewalAgent failed - continuing workflow")
                else:
                    return END
            
            # Check if HIL is needed (e.g., connector recommendations require human review)
            if last_event.get('needsHuman') or last_event.get('result', {}).get('needs_hil'):
                logger.info(f"HIL required after clause extraction - pausing workflow for contract {state.contract_id}")
                return END
        
        return "contract_renewal"
    
    workflow.add_conditional_edges("clause_extraction", clause_extraction_router)

    def contract_renewal_router(state):
        # Check if HIL is ready to resume workflow
        if hil_service.is_hil_ready_for_resume(state.contract_id):
            logger.info(f"HIL ready for resume - continuing workflow for contract {state.contract_id}")
            # Reset HIL for next agent
            hil_service.reset_hil_for_next_agent(state.contract_id)
        
        # Check status from the most recent agent result
        if hasattr(state, 'agent_events') and state.agent_events:
            last_event = state.agent_events[-1]
            if last_event.get('result', {}).get('status') == 'failed':
                if last_event.get('agent') == 'contract_renewal':
                    logger.warning("ContractRenewalAgent failed - continuing workflow")
                else:
                    return END
        return "training"
    
    workflow.add_conditional_edges("contract_renewal", contract_renewal_router)

    def training_router(state):
        # Check if HIL is ready to resume workflow
        if hil_service.is_hil_ready_for_resume(state.contract_id):
            logger.info(f"HIL ready for resume - continuing workflow for contract {state.contract_id}")
            # Reset HIL for next agent
            hil_service.reset_hil_for_next_agent(state.contract_id)
        
        # Check status from the most recent agent result
        if hasattr(state, 'agent_events') and state.agent_events:
            last_event = state.agent_events[-1]
            if last_event.get('result', {}).get('status') == 'failed':
                if last_event.get('agent') == 'contract_renewal':
                    logger.warning("ContractRenewalAgent failed - continuing workflow")
                else:
                    return END
        return "validator"
    
    workflow.add_conditional_edges("training", training_router)

    def validator_router(state):
        # Check if HIL is ready to resume workflow
        if hil_service.is_hil_ready_for_resume(state.contract_id):
            logger.info(f"HIL ready for resume - continuing workflow for contract {state.contract_id}")
            # Reset HIL for next agent
            hil_service.reset_hil_for_next_agent(state.contract_id)
        
        # Check status from the most recent agent result
        if hasattr(state, 'agent_events') and state.agent_events:
            last_event = state.agent_events[-1]
            if last_event.get('result', {}).get('status') == 'failed':
                if last_event.get('agent') == 'contract_renewal':
                    logger.warning("ContractRenewalAgent failed - continuing workflow")
                else:
                    return END
        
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
    
    workflow.add_conditional_edges("validator", validator_router)

    def orchestrator_router(state):
        # Check if HIL is ready to resume workflow
        if hil_service.is_hil_ready_for_resume(state.contract_id):
            logger.info(f"HIL ready for resume - continuing workflow for contract {state.contract_id}")
            # Reset HIL for next agent
            hil_service.reset_hil_for_next_agent(state.contract_id)
        
        # Check status from the most recent agent result
        if hasattr(state, 'agent_events') and state.agent_events:
            last_event = state.agent_events[-1]
            if last_event.get('result', {}).get('status') == 'failed':
                if last_event.get('agent') == 'contract_renewal':
                    logger.warning("ContractRenewalAgent failed - continuing workflow")
                else:
                    return END
        return END
    
    workflow.add_conditional_edges("orchestrator", orchestrator_router)

    return workflow.compile()

workflow = create_workflow() 