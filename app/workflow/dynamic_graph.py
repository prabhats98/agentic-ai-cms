from langgraph.graph import StateGraph, END, START
from app.workflow.graph import WorkflowState
from app.agents.extraction_decision_agent import ExtractionDecisionAgent
from app.agents.document_ai_agent import DocumentAIAgent
from app.agents.clause_extraction_agent import ClauseExtractionAgent
from app.agents.training_agent import TrainingAgent
from app.agents.validator_agent import ValidatorAgent
from app.agents.orchestrator_agent import OrchestratorAgent
from app.agents.contract_renewal_agent import ContractRenewalAgent
from app.logger import get_logger
from typing import Dict, List, Any, Optional
import copy

logger = get_logger("workflow.dynamic_graph")

# Map of agent types to agent classes
AGENT_MAP = {
    "extraction_decision": ExtractionDecisionAgent,
    "document_ai": DocumentAIAgent,
    "clause_extraction": ClauseExtractionAgent,
    "training": TrainingAgent,
    "validator": ValidatorAgent,
    "orchestrator": OrchestratorAgent,
    "contract_renewal": ContractRenewalAgent
}


def _get_custom_agent_executor(agent_id: str):
    """
    Create a LangGraph node executor for a custom agent.
    
    Args:
        agent_id: ID of the custom agent (without 'custom_' prefix)
    
    Returns:
        Function that executes the custom agent and updates WorkflowState
    """
    from app.services.agent_factory_service import agent_factory_service
    
    def custom_agent_node(state: WorkflowState):
        """Execute custom agent and update state"""
        try:
            # Convert WorkflowState to agent-compatible format
            agent_input = {
                "contract_id": state.contract_id,
                "gcs_uri": state.gcs_uri,
                "taxonomy": state.taxonomy,
                **state.shared_data,
            }
            
            # Add outputs from previous agents
            for prev_agent_id, prev_outputs in state.agent_outputs.items():
                agent_input[f"{prev_agent_id}_outputs"] = prev_outputs
            
            # Execute custom agent
            result = agent_factory_service.execute_agent(agent_id, agent_input)
            
            # Extract result data
            result_data = result.get("result", {})
            status = result.get("status", "completed")
            
            # Update state with results
            updated_events = list(state.agent_events) + [{
                "agent": agent_id,
                "status": status,
                "result": result_data
            }]
            
            # Update shared_data and agent_outputs
            updated_shared_data = copy.deepcopy(state.shared_data)
            updated_shared_data.update(result_data)
            
            updated_agent_outputs = copy.deepcopy(state.agent_outputs)
            updated_agent_outputs[agent_id] = result_data
            
            # Create updated state
            updated_state = state.model_copy(update={
                "agent_events": updated_events,
                "shared_data": updated_shared_data,
                "agent_outputs": updated_agent_outputs
            })
            
            logger.info(f"Custom agent {agent_id} executed successfully")
            return updated_state
            
        except Exception as e:
            logger.error(f"Error executing custom agent {agent_id}: {e}", exc_info=True)
            # Add error event
            error_event = {
                "agent": agent_id,
                "status": "failed",
                "result": {"error": str(e)}
            }
            updated_events = list(state.agent_events) + [error_event]
            return state.model_copy(update={"agent_events": updated_events})
    
    return custom_agent_node


def _apply_input_mapping(state: WorkflowState, input_mapping: Dict[str, str]) -> Dict[str, Any]:
    """
    Apply input mapping to extract data from state.
    
    Args:
        state: Current workflow state
        input_mapping: Mapping of agent input names to state paths
            e.g., {"contract_text": "shared_data.contract_text"}
    
    Returns:
        Dict of mapped inputs
    """
    mapped_inputs = {}
    
    for input_name, state_path in input_mapping.items():
        # Parse state path (e.g., "shared_data.contract_text" or "agent_outputs.clause_extraction.matched_clauses")
        parts = state_path.split(".")
        value = state
        
        try:
            for part in parts:
                if isinstance(value, dict):
                    value = value.get(part)
                elif hasattr(value, part):
                    value = getattr(value, part)
                else:
                    value = None
                    break
                
                if value is None:
                    break
            
            if value is not None:
                mapped_inputs[input_name] = value
        except Exception as e:
            logger.warning(f"Failed to map input {input_name} from {state_path}: {e}")
    
    return mapped_inputs


def _apply_output_mapping(agent_result: Dict[str, Any], output_mapping: Dict[str, str], state: WorkflowState) -> WorkflowState:
    """
    Apply output mapping to store agent results in state.
    
    Args:
        agent_result: Result from agent execution
        output_mapping: Mapping of agent output names to state paths
            e.g., {"matched_clauses": "shared_data.extracted_clauses"}
        state: Current workflow state
    
    Returns:
        Updated workflow state
    """
    updated_shared_data = copy.deepcopy(state.shared_data)
    
    for output_name, state_path in output_mapping.items():
        # Get value from agent result
        value = agent_result.get(output_name)
        if value is None:
            continue
        
        # Parse state path and set value
        parts = state_path.split(".")
        if len(parts) >= 2 and parts[0] == "shared_data":
            # Store in shared_data
            target = updated_shared_data
            for part in parts[1:-1]:
                if part not in target:
                    target[part] = {}
                target = target[part]
            target[parts[-1]] = value
    
    return state.model_copy(update={"shared_data": updated_shared_data})

def create_dynamic_workflow(nodes: List[Dict], edges: List[Dict]):
    """
    Create a workflow dynamically from pipeline definition.
    
    Args:
        nodes: List of node definitions with structure:
            [{"id": "node1", "data": {"agentType": "clause_extraction", ...}}, ...]
        edges: List of edge definitions with structure:
            [{"source": "node1", "target": "node2"}, ...]
    
    Returns:
        Compiled workflow graph ready for execution
    """
    try:
        logger.info(f"Creating dynamic workflow with {len(nodes)} nodes and {len(edges)} edges")
        
        # Validate inputs
        if not nodes:
            raise ValueError("Cannot create workflow with no nodes")
        
        # Initialize agents for each node
        agent_instances = {}
        node_configs = {}  # Store node configurations (input/output mappings, etc.)
        
        for node in nodes:
            agent_type = node.get('data', {}).get('agentType')
            node_id = node.get('id')
            node_data = node.get('data', {})
            
            if not agent_type:
                logger.warning(f"Node {node_id} has no agentType, skipping")
                continue
            
            # Check if it's a custom agent (starts with 'custom_' or is a custom agent ID)
            is_custom_agent = agent_type.startswith('custom_') or agent_type not in AGENT_MAP
            
            if is_custom_agent:
                # Extract agent ID (remove 'custom_' prefix if present)
                custom_agent_id = agent_type.replace('custom_', '')
                
                # Create custom agent executor
                agent_instances[node_id] = _get_custom_agent_executor(custom_agent_id)
                logger.info(f"Initialized custom agent {custom_agent_id} for node {node_id}")
            elif agent_type in AGENT_MAP:
                # Built-in agent
                agent_class = AGENT_MAP[agent_type]
                agent_instances[node_id] = agent_class()
                logger.info(f"Initialized built-in agent {agent_type} for node {node_id}")
            else:
                logger.warning(f"Unknown agent type: {agent_type}, skipping node {node_id}")
                continue
            
            # Store node configuration (input/output mappings, parameters)
            node_configs[node_id] = {
                "input_mapping": node_data.get("inputMapping", {}),
                "output_mapping": node_data.get("outputMapping", {}),
                "parameters": node_data.get("parameters", {}),
                "agent_type": agent_type,
                "is_custom": is_custom_agent
            }
        
        if not agent_instances:
            raise ValueError("No valid agents found in pipeline definition")
        
        # Create workflow graph
        workflow = StateGraph(state_schema=WorkflowState)
        
        # Add nodes to the graph with input/output mapping support
        def create_node_executor(node_id: str, agent_executor):
            """Create a node executor that applies input/output mapping"""
            config = node_configs.get(node_id, {})
            input_mapping = config.get("input_mapping", {})
            output_mapping = config.get("output_mapping", {})
            
            def mapped_executor(state: WorkflowState):
                # Apply input mapping if configured
                if input_mapping:
                    mapped_inputs = _apply_input_mapping(state, input_mapping)
                    # Merge mapped inputs into state for agent access
                    # (agents can access via state.shared_data or state.agent_outputs)
                    temp_state = state.model_copy(update={
                        "shared_data": {**state.shared_data, **mapped_inputs}
                    })
                else:
                    temp_state = state
                
                # Execute agent
                if hasattr(agent_executor, 'execute'):
                    # Built-in agent with execute method
                    result_state = agent_executor.execute(temp_state)
                else:
                    # Custom agent executor function
                    result_state = agent_executor(temp_state)
                
                # Apply output mapping if configured
                if output_mapping and result_state.agent_events:
                    last_event = result_state.agent_events[-1]
                    agent_result = last_event.get("result", {})
                    if agent_result:
                        result_state = _apply_output_mapping(agent_result, output_mapping, result_state)
                
                return result_state
            
            return mapped_executor
        
        for node_id, agent_executor in agent_instances.items():
            executor = create_node_executor(node_id, agent_executor)
            workflow.add_node(node_id, executor)
            logger.info(f"Added node {node_id} to workflow")
        
        # Build adjacency map from edges
        adjacency = {}
        for edge in edges:
            source = edge.get('source')
            target = edge.get('target')
            
            if source not in agent_instances:
                logger.warning(f"Edge source {source} not in agent instances, skipping edge")
                continue
            if target not in agent_instances:
                logger.warning(f"Edge target {target} not in agent instances, skipping edge")
                continue
            
            if source not in adjacency:
                adjacency[source] = []
            adjacency[source].append(target)
        
        # Find entry nodes (nodes with no incoming edges)
        all_targets = set()
        for targets in adjacency.values():
            all_targets.update(targets)
        
        entry_nodes = [node_id for node_id in agent_instances.keys() if node_id not in all_targets]
        
        if not entry_nodes:
            # If no clear entry node, use the first node as entry
            entry_nodes = [list(agent_instances.keys())[0]]
            logger.warning(f"No entry nodes found, using first node: {entry_nodes[0]}")
        
        # Find exit nodes (nodes with no outgoing edges)
        exit_nodes = [node_id for node_id in agent_instances.keys() if node_id not in adjacency]
        
        if not exit_nodes:
            # If no clear exit node, use the last node as exit
            exit_nodes = [list(agent_instances.keys())[-1]]
            logger.warning(f"No exit nodes found, using last node: {exit_nodes[0]}")
        
        # Build edge metadata map for conditions
        edge_metadata = {}
        for edge in edges:
            source = edge.get('source')
            target = edge.get('target')
            condition = edge.get('condition')  # e.g., "success", "failure", "custom_condition"
            if source and target:
                if source not in edge_metadata:
                    edge_metadata[source] = []
                edge_metadata[source].append({
                    "target": target,
                    "condition": condition
                })
        
        # Add edges with support for parallel execution and conditional routing
        for source, targets in adjacency.items():
            edges_for_source = edge_metadata.get(source, [])
            
            if len(targets) == 1:
                # Single edge - direct connection
                workflow.add_edge(source, targets[0])
                logger.info(f"Added direct edge: {source} -> {targets[0]}")
            else:
                # Multiple edges - check if parallel or conditional
                has_conditions = any(edge.get('condition') for edge in edges_for_source)
                
                if has_conditions:
                    # Conditional routing - create router function
                    def create_conditional_router(source_node: str, edge_list: List[Dict]):
                        def conditional_router(state: WorkflowState):
                            # Find the event for the source node
                            source_event = None
                            for event in reversed(state.agent_events):
                                if event.get("agent") == source_node:
                                    source_event = event
                                    break
                            
                            if source_event:
                                status = source_event.get("status", "completed")
                                result = source_event.get("result", {})
                                
                                # Route based on conditions
                                for edge_info in edge_list:
                                    condition = edge_info.get("condition")
                                    target = edge_info.get("target")
                                    
                                    if condition == "success" and status == "completed":
                                        logger.info(f"Routing from {source_node} to {target} (success)")
                                        return target
                                    elif condition == "failure" and status == "failed":
                                        logger.info(f"Routing from {source_node} to {target} (failure)")
                                        return target
                                    elif condition and condition.startswith("custom_"):
                                        # Custom condition - check result data or shared_data
                                        condition_key = condition.replace("custom_", "")
                                        if result.get(condition_key) or state.shared_data.get(condition_key):
                                            logger.info(f"Routing from {source_node} to {target} (custom: {condition_key})")
                                            return target
                                
                                # Default: route to first target if no condition matches
                                logger.warning(f"No condition matched for {source_node}, routing to first target")
                                return edge_list[0]["target"]
                            
                            # If no event found, route to first target
                            logger.warning(f"No event found for {source_node}, routing to first target")
                            return edge_list[0]["target"]
                        
                        return conditional_router
                    
                    router = create_conditional_router(source, edges_for_source)
                    # Get all possible targets for conditional edges
                    possible_targets = {edge["target"] for edge in edges_for_source}
                    workflow.add_conditional_edges(source, router)
                    logger.info(f"Added conditional edges from {source} to {possible_targets}")
                else:
                    # Parallel execution - all targets execute in parallel
                    # LangGraph doesn't directly support parallel execution in a single call,
                    # so we'll create a merge node and route all targets to it
                    merge_node_id = f"{source}_merge"
                    
                    def create_merge_node(source_node: str):
                        def merge_node(state: WorkflowState):
                            # Collect results from parallel branches
                            # In LangGraph, parallel execution happens through multiple conditional edges
                            # We'll store results in parallel_results
                            updated_parallel_results = copy.deepcopy(state.parallel_results)
                            if source_node not in updated_parallel_results:
                                updated_parallel_results[source_node] = {}
                            
                            # Store current state in parallel results
                            if state.agent_events:
                                last_event = state.agent_events[-1]
                                agent_id = last_event.get("agent")
                                if agent_id in targets:
                                    updated_parallel_results[source_node][agent_id] = last_event.get("result", {})
                            
                            return state.model_copy(update={"parallel_results": updated_parallel_results})
                        
                        return merge_node
                    
                    # Add merge node
                    workflow.add_node(merge_node_id, create_merge_node(source))
                    
                    # Route all parallel targets to merge node
                    for target in targets:
                        workflow.add_edge(target, merge_node_id)
                    
                    # Route source to all targets (parallel execution)
                    # Note: LangGraph will execute all conditional edge targets in parallel
                    def parallel_router(state: WorkflowState):
                        return list(targets)  # Return all targets for parallel execution
                    
                    workflow.add_conditional_edges(source, parallel_router)
                    logger.info(f"Added parallel execution from {source} to {targets} with merge node {merge_node_id}")
        
        # Connect START to entry nodes
        for entry_node in entry_nodes:
            workflow.add_edge(START, entry_node)
            logger.info(f"Connected START to entry node: {entry_node}")
        
        # Connect exit nodes to END
        for exit_node in exit_nodes:
            workflow.add_edge(exit_node, END)
            logger.info(f"Connected exit node {exit_node} to END")
        
        # Compile and return the workflow
        compiled_workflow = workflow.compile()
        logger.info("Dynamic workflow compiled successfully")
        
        return compiled_workflow
        
    except Exception as e:
        logger.error(f"Error creating dynamic workflow: {e}", exc_info=True)
        raise


def validate_pipeline_structure(nodes: List[Dict], edges: List[Dict]) -> Dict[str, Any]:
    """
    Validate pipeline structure for correctness.
    
    Returns:
        Dict with validation results: {"valid": bool, "errors": List[str], "warnings": List[str]}
    """
    errors = []
    warnings = []
    
    # Check for empty pipeline
    if not nodes:
        errors.append("Pipeline must contain at least one node")
        return {"valid": False, "errors": errors, "warnings": warnings}
    
    # Check for valid agent types
    from app.services.agent_factory_service import agent_factory_service
    
    node_ids = set()
    for node in nodes:
        node_id = node.get('id')
        agent_type = node.get('data', {}).get('agentType')
        
        if not node_id:
            errors.append(f"Node missing 'id' field")
            continue
            
        node_ids.add(node_id)
        
        if not agent_type:
            errors.append(f"Node {node_id} missing 'agentType'")
        else:
            # Check if it's a built-in agent
            if agent_type in AGENT_MAP:
                continue
            # Check if it's a custom agent
            elif agent_type.startswith('custom_'):
                custom_agent_id = agent_type.replace('custom_', '')
                custom_agents = agent_factory_service.list_agents()
                if not any(a.get('id') == custom_agent_id for a in custom_agents):
                    errors.append(f"Node {node_id} references unknown custom agent: {custom_agent_id}")
            else:
                # Might be a custom agent ID without prefix
                custom_agents = agent_factory_service.list_agents()
                if not any(a.get('id') == agent_type for a in custom_agents):
                    errors.append(f"Node {node_id} has unknown agent type: {agent_type}")
    
    # Check for valid edges
    for edge in edges:
        source = edge.get('source')
        target = edge.get('target')
        
        if not source:
            errors.append(f"Edge missing 'source' field")
        elif source not in node_ids:
            errors.append(f"Edge references unknown source node: {source}")
        
        if not target:
            errors.append(f"Edge missing 'target' field")
        elif target not in node_ids:
            errors.append(f"Edge references unknown target node: {target}")
    
    # Check for cycles (basic check)
    # Build adjacency list
    adjacency = {}
    for edge in edges:
        source = edge.get('source')
        target = edge.get('target')
        if source and target:
            if source not in adjacency:
                adjacency[source] = []
            adjacency[source].append(target)
    
    # Check for disconnected nodes
    connected_nodes = set()
    for edge in edges:
        connected_nodes.add(edge.get('source'))
        connected_nodes.add(edge.get('target'))
    
    disconnected = node_ids - connected_nodes
    if len(disconnected) > 0 and len(nodes) > 1:
        warnings.append(f"Disconnected nodes found: {', '.join(disconnected)}")
    
    valid = len(errors) == 0
    
    return {
        "valid": valid,
        "errors": errors,
        "warnings": warnings
    }

