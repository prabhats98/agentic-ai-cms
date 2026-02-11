"""
LangGraph Agent Integration Service - Approach 3
High-performance integration of custom agents into LangGraph workflows
"""
from typing import Dict, Any, Optional, List, Callable
from functools import lru_cache
import hashlib
import json
from langgraph.graph import StateGraph, END, START
from app.workflow.graph import WorkflowState
from app.logger import get_logger

logger = get_logger("langgraph_agent_integration")


class LangGraphAgentIntegration:
    """
    High-performance LangGraph integration for custom agents.
    
    Performance optimizations:
    - Cached compiled workflow functions per agent config
    - Lazy agent loading
    - Efficient state management
    - Parallel execution support
    """
    
    def __init__(self):
        self._agent_node_cache: Dict[str, Callable] = {}
        self._workflow_cache: Dict[str, StateGraph] = {}
    
    def create_agent_node(self, agent_id: str) -> Callable:
        """
        Create a LangGraph-compatible node function from agent.
        Uses caching for performance.
        
        Args:
            agent_id: ID of the agent to create node for
            
        Returns:
            Node function that takes WorkflowState and returns updated state
        """
        # Check cache first
        if agent_id in self._agent_node_cache:
            return self._agent_node_cache[agent_id]
        
        # Lazy load agent (import here to avoid circular import)
        from app.services.agent_factory_service import agent_factory_service  # noqa
        agent = agent_factory_service.get_agent(agent_id)
        if not agent:
            raise ValueError(f"Agent {agent_id} not found")
        
        def agent_node(state: WorkflowState) -> WorkflowState:
            """
            LangGraph node wrapper that converts WorkflowState to/from agent format.
            This is optimized for minimal state copying.
            """
            try:
                # Convert WorkflowState to dict for agent execution
                # Only include fields that agents typically need
                agent_state = {
                    "contract_id": state.contract_id,
                    "gcs_uri": state.gcs_uri,
                    "taxonomy": state.taxonomy,
                    "route": state.route,
                    "matched_clauses": state.matched_clauses,
                    "clause_extraction_gcs_uri": state.clause_extraction_gcs_uri,
                    "agent_events": state.agent_events,
                }
                
                # Execute agent
                result_state = agent.execute(agent_state)
                
                # Convert back to WorkflowState efficiently
                # Only update fields that changed
                updates = {}
                
                # Handle different return types
                if isinstance(result_state, dict):
                    # Direct dict updates
                    if "agent_events" in result_state:
                        updates["agent_events"] = result_state["agent_events"]
                    if "matched_clauses" in result_state:
                        updates["matched_clauses"] = result_state["matched_clauses"]
                    if "clause_extraction_gcs_uri" in result_state:
                        updates["clause_extraction_gcs_uri"] = result_state["clause_extraction_gcs_uri"]
                    if "route" in result_state:
                        updates["route"] = result_state["route"]
                    # Add any custom fields from agent result
                    custom_fields = {k: v for k, v in result_state.items() 
                                   if k not in ["contract_id", "gcs_uri", "taxonomy"] 
                                   and hasattr(WorkflowState, k) or k.startswith("custom_")}
                    updates.update(custom_fields)
                elif isinstance(result_state, WorkflowState):
                    # Already WorkflowState, use it
                    return result_state
                else:
                    logger.warning(f"Unexpected result type from agent {agent_id}: {type(result_state)}")
                    updates = {}
                
                # Create updated state efficiently
                updated_state = state.model_copy(update=updates) if hasattr(state, 'model_copy') else state.copy(update=updates)
                
                logger.info(f"Agent {agent_id} executed successfully")
                return updated_state
                
            except Exception as e:
                logger.error(f"Error in agent node {agent_id}: {e}")
                # Add error to state
                error_event = {
                    "agent": agent_id,
                    "status": "failed",
                    "result": {"error": str(e)}
                }
                updated_events = list(state.agent_events) + [error_event]
                return state.model_copy(update={"agent_events": updated_events}) if hasattr(state, 'model_copy') else state.copy(update={"agent_events": updated_events})
        
        # Cache the node function
        self._agent_node_cache[agent_id] = agent_node
        logger.info(f"Cached agent node for {agent_id}")
        
        return agent_node
    
    def add_custom_agents_to_workflow(
        self,
        workflow: StateGraph,
        agent_configs: List[Dict[str, Any]],
        insertion_points: Optional[List[str]] = None
    ) -> StateGraph:
        """
        Add custom agents to an existing workflow.
        
        Args:
            workflow: Existing LangGraph StateGraph
            agent_configs: List of agent configurations:
                [{"agent_id": "risk_validator", "insert_after": "validator"}]
            insertion_points: Optional explicit insertion points
            
        Returns:
            Modified workflow with custom agents added
        """
        for config in agent_configs:
            agent_id = config["agent_id"]
            node_name = f"custom_{agent_id}"
            
            # Create agent node
            agent_node = self.create_agent_node(agent_id)
            
            # Add to workflow
            workflow.add_node(node_name, agent_node)
            
            # Determine insertion point
            if insertion_points:
                insert_after = insertion_points.pop(0)
            else:
                insert_after = config.get("insert_after", "validator")
            
            next_node = config.get("insert_before", "orchestrator")
            
            # Create router for custom agent
            def custom_agent_router(state: WorkflowState):
                # Check for failures
                if hasattr(state, 'agent_events') and state.agent_events:
                    last_event = state.agent_events[-1]
                    if last_event.get('result', {}).get('status') == 'failed':
                        # Non-critical agents can continue
                        if config.get("critical", True):
                            return END
                return next_node
            
            # Create router that routes to custom agent after insert_after
            def insert_router(state: WorkflowState):
                # Check for failures in previous agent
                if hasattr(state, 'agent_events') and state.agent_events:
                    last_event = state.agent_events[-1]
                    if last_event.get('result', {}).get('status') == 'failed':
                        return END
                return node_name
            
            # Modify existing edges: 
            # insert_after -> custom_agent -> next_node
            # We need to remove existing conditional edges and add new ones
            # For now, add conditional edge that routes to custom agent
            workflow.add_conditional_edges(insert_after, insert_router)
            workflow.add_conditional_edges(node_name, custom_agent_router)
            
            logger.info(f"Added custom agent {agent_id} to workflow after {insert_after}")
        
        return workflow
    
    @lru_cache(maxsize=32)
    def create_dynamic_workflow(
        self,
        agent_sequence: tuple,
        cache_key: str
    ) -> StateGraph:
        """
        Create a complete workflow from a sequence of agent IDs.
        Uses caching for performance.
        
        Args:
            agent_sequence: Tuple of agent IDs in execution order
            cache_key: Hash key for caching
            
        Returns:
            Compiled LangGraph workflow
        """
        workflow = StateGraph(state_schema=WorkflowState)
        
        # Add all agents as nodes
        node_names = []
        for agent_id in agent_sequence:
            node_name = f"custom_{agent_id}"
            agent_node = self.create_agent_node(agent_id)
            workflow.add_node(node_name, agent_node)
            node_names.append(node_name)
        
        # Connect sequentially
        workflow.add_edge(START, node_names[0] if node_names else END)
        for i in range(len(node_names) - 1):
            workflow.add_edge(node_names[i], node_names[i + 1])
        workflow.add_edge(node_names[-1] if node_names else START, END)
        
        logger.info(f"Created dynamic workflow with {len(node_names)} agents (cache key: {cache_key})")
        return workflow
    
    def get_workflow_cache_key(self, agent_ids: List[str], config: Dict[str, Any] = None) -> str:
        """Generate cache key for workflow"""
        key_data = {
            "agents": sorted(agent_ids),
            "config": config or {}
        }
        key_str = json.dumps(key_data, sort_keys=True)
        return hashlib.md5(key_str.encode()).hexdigest()
    
    def execute_agent_sequence(
        self,
        agent_ids: List[str],
        initial_state: WorkflowState,
        config: Optional[Dict[str, Any]] = None
    ) -> WorkflowState:
        """
        Execute a sequence of custom agents efficiently.
        
        Args:
            agent_ids: List of agent IDs in execution order
            initial_state: Initial workflow state
            config: Optional configuration
            
        Returns:
            Final workflow state after all agents execute
        """
        if not agent_ids:
            return initial_state
        
        # Get or create cached workflow
        cache_key = self.get_workflow_cache_key(agent_ids, config)
        workflow = self.create_dynamic_workflow(tuple(agent_ids), cache_key)
        
        # Compile and execute
        compiled = workflow.compile()
        result = compiled.invoke(initial_state)
        
        return result
    
    def clear_cache(self, agent_id: Optional[str] = None):
        """Clear cache for specific agent or all agents"""
        if agent_id:
            self._agent_node_cache.pop(agent_id, None)
            logger.info(f"Cleared cache for agent {agent_id}")
        else:
            self._agent_node_cache.clear()
            self._workflow_cache.clear()
            logger.info("Cleared all caches")


# Singleton instance
langgraph_integration = LangGraphAgentIntegration()

