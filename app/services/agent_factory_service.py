"""
Agent Factory Service - Creates agents dynamically from prompts/descriptions
"""
import logging
import importlib
import types
from typing import Dict, Any, List, Optional
from app.logger import get_logger
from app.agents.base_agent import BaseAgent
from app.services.vertexai_service import vertexai_service
from app.agents.risk_validator_agent import RiskValidatorAgent
from app.crud import create_entity, list_entities
from app.services.langgraph_agent_integration import langgraph_integration

logger = get_logger("agent_factory_service")


class AgentFactoryService:
    """Service for creating agents dynamically from prompts"""
    
    def __init__(self):
        self.registered_agents: Dict[str, BaseAgent] = {}
        self.agent_metadata: Dict[str, Dict[str, Any]] = {}
        # No pre-defined agents - all created from prompts
        # Agents are fetched from Firestore in real-time, not loaded on startup
    
    def create_agent_from_prompt(self, prompt: str, config: Dict[str, Any] = None) -> Dict[str, Any]:
        """
        Create an agent dynamically from a natural language prompt.
        
        Args:
            prompt: Description of what the agent should do
            config: Additional configuration (name, goal, etc.)
        
        Returns:
            Dict with agent_id and metadata
        """
        config = config or {}
        agent_name = config.get("name") or self._extract_agent_name_from_prompt(prompt)
        agent_id = agent_name.lower().replace(" ", "_")
        
        # Use LLM to generate agent structure/code from prompt
        agent_structure = self._generate_agent_structure(prompt, config)
        
        # Create agent instance dynamically
        agent = self._instantiate_agent(agent_structure, prompt, config)
        
        if not agent:
            return {
                "error": "Failed to create agent",
                "agent_id": agent_id
            }
        
        # Register agent
        self.registered_agents[agent_id] = agent
        
        # Store metadata
        self.agent_metadata[agent_id] = {
            "id": agent_id,
            "name": agent_name,
            "prompt": prompt,
            "description": config.get("description", prompt[:200]),
            "goal": config.get("goal", ""),
            "created_from": "prompt",
            "structure": agent_structure,
            "version": 1,
            "status": "active"
        }
        
        logger.info(f"Created agent '{agent_id}' from prompt")
        # Persist to store
        try:
            self._save_agent_to_store(self.agent_metadata[agent_id])
        except Exception as e:
            logger.warning(f"Failed to persist agent {agent_id}: {e}")
        return {
            "id": agent_id,
            "name": agent_name,
            "status": "created",
            "description": config.get("description", prompt[:200])
        }
    
    def _extract_agent_name_from_prompt(self, prompt: str) -> str:
        """Extract a suggested agent name from prompt"""
        name_prompt = f"""
Given this agent description, suggest a short, descriptive name (2-4 words):
{prompt}

Return only the name, nothing else.
"""
        try:
            name = vertexai_service.generate_text(name_prompt).strip()
            # Clean up name
            name = name.replace('"', '').replace("'", "").strip()
            if not name or len(name) > 50:
                name = "Custom Agent"
            return name
        except Exception as e:
            logger.warning(f"Failed to generate name: {e}")
            return "Custom Agent"
    
    def _generate_agent_structure(self, prompt: str, config: Dict[str, Any]) -> Dict[str, Any]:
        """Use LLM to generate agent structure/plan from prompt"""
        structure_prompt = f"""
You are designing an AI agent for contract management. Given this description:
"{prompt}"

Generate a JSON structure describing how this agent should work:

{{
    "agent_type": "validator|extractor|mapper|analyzer|orchestrator",
    "required_tools": ["rag", "vertexai", "storage"],
    "key_capabilities": ["list of what it can do"],
    "input_requirements": ["what inputs it needs"],
    "output_format": "description of output",
    "execution_steps": [
        "step 1: do X",
        "step 2: do Y"
    ]
}}

Return only valid JSON.
"""
        try:
            response = vertexai_service.generate_text(structure_prompt)
            import json
            # Extract JSON from response
            if "{" in response and "}" in response:
                start = response.find("{")
                end = response.rfind("}") + 1
                json_str = response[start:end]
                return json.loads(json_str)
        except Exception as e:
            logger.warning(f"Failed to generate structure: {e}")
        
        # Fallback structure
        return {
            "agent_type": "analyzer",
            "required_tools": ["vertexai"],
            "key_capabilities": ["Analyze contract data"],
            "execution_steps": ["Analyze input", "Generate results"]
        }
    
    def _instantiate_agent(self, structure: Dict[str, Any], prompt: str, config: Dict[str, Any]) -> Optional[BaseAgent]:
        """Instantiate agent based on structure and prompt"""
        agent_type = structure.get("agent_type", "analyzer")
        agent_name = config.get("name") or self._extract_agent_name_from_prompt(prompt)
        
        # For now, use template-based approach with prompt-driven customization
        # You could generate actual Python code and import it, but that's more complex
        
        # Check if it's a known template we can customize
        if "risk" in prompt.lower() or "risk" in agent_name.lower():
            # Use Risk Validator as base, customize with prompt
            return RiskValidatorAgent(config={"prompt": prompt, **config})
        
        # For other types, create a generic dynamic agent
        return self._create_dynamic_agent(agent_name, prompt, structure, config)
    
    def _create_dynamic_agent(self, name: str, prompt: str, structure: Dict[str, Any], config: Dict[str, Any]) -> BaseAgent:
        """Create a generic dynamic agent"""
        
        class DynamicAgent(BaseAgent):
            def __init__(self, name, prompt, structure, config):
                super().__init__(name)
                self.prompt = prompt
                self.structure = structure
                self.config = config
                self.success_criteria = {"completed": True}
            
            def execute(self, state: Dict[str, Any]) -> Dict[str, Any]:
                """Execute based on prompt and structure"""
                # Build execution prompt
                exec_prompt = f"""
Agent Goal: {self.prompt}

Current Context:
- Contract ID: {state.get('contract_id', 'N/A')}
- State: {str(state)[:500]}

Execution Steps from Structure:
{chr(10).join(f'{i+1}. {step}' for i, step in enumerate(self.structure.get('execution_steps', [])))}

Execute the agent's task and return results in JSON format:
{{
    "status": "completed|failed",
    "result": {{...}},
    "message": "description"
}}
"""
                # Use LLM to execute
                response = vertexai_service.generate_text(exec_prompt)
                
                # Parse response
                try:
                    import json
                    if "{" in response:
                        start = response.find("{")
                        end = response.rfind("}") + 1
                        json_str = response[start:end]
                        result = json.loads(json_str)
                    else:
                        result = {"status": "completed", "result": {"output": response}}
                except:
                    result = {"status": "completed", "result": {"output": response}}
                
                # Format as state update
                # Handle both dict and Pydantic models
                if isinstance(state, dict):
                    updated = {**state}
                else:
                    # For Pydantic models, convert to dict first
                    updated = dict(state) if hasattr(state, "__dict__") else {}
                
                updated.update({
                    "status": result.get("status", "completed"),
                    "agent_result": result.get("result", {}),
                    "message": result.get("message", "Agent executed"),
                    **result.get("result", {})
                })
                
                # Return appropriate type
                if hasattr(state, "copy") and hasattr(state, "update"):
                    return state.copy(update=updated)
                else:
                    return updated
        
        return DynamicAgent(name, prompt, structure, config)
    
    def suggest_agents_for_context(self, context: Dict[str, Any] = None) -> List[Dict[str, Any]]:
        """Suggest agents based on context"""
        if not context:
            # General suggestions
            return [
                {
                    "id": "risk_validator",
                    "name": "Risk Validator Agent",
                    "description": "Validates contracts against risk policies. Use prompt: 'Create an agent that validates contracts for high-risk clauses and policy deviations'",
                    "prompt_template": "Create an agent that validates contracts for high-risk clauses and policy deviations",
                    "category": "validation"
                }
            ]
        
        # Context-aware suggestions using LLM
        suggestion_prompt = f"""
Given this contract management context, suggest 3 specialized agents:
{context}

For each agent, provide:
- name
- description
- suggested prompt to create it
- use case

Return JSON array format.
"""
        try:
            response = vertexai_service.generate_text(suggestion_prompt)
            import json
            if "[" in response:
                start = response.find("[")
                end = response.rfind("]") + 1
                suggestions = json.loads(response[start:end])
                return suggestions if isinstance(suggestions, list) else []
        except Exception as e:
            logger.warning(f"Failed to generate suggestions: {e}")
        
        return []
    
    def get_agent(self, agent_id: str) -> Optional[BaseAgent]:
        """Get registered agent"""
        return self.registered_agents.get(agent_id)
    
    def get_agent_metadata(self, agent_id: str) -> Optional[Dict[str, Any]]:
        """Get agent metadata - fetched from Firestore in real-time if not in memory"""
        # First check in-memory cache
        if agent_id in self.agent_metadata:
            return self.agent_metadata[agent_id]
        
        # Fetch from Firestore in real-time
        try:
            from app.crud import get_entity
            metadata = get_entity("custom_agents", agent_id)
            if metadata:
                # Update in-memory cache
                self.agent_metadata[agent_id] = metadata
                return metadata
        except Exception as e:
            logger.warning(f"Failed to fetch agent {agent_id} from Firestore: {e}")
        
        return None
    
    def invalidate_caches(self, agent_id: Optional[str] = None) -> None:
        """Invalidate integration caches when agent changes"""
        try:
            langgraph_integration.clear_cache(agent_id)
        except Exception as e:
            logger.warning(f"Failed to invalidate caches for {agent_id}: {e}")
    
    def execute_agent(self, agent_id: str, state: Dict[str, Any]) -> Dict[str, Any]:
        """Execute an agent with given state"""
        agent = self.get_agent(agent_id)
        if not agent:
            raise ValueError(f"Agent {agent_id} not found")
        
        try:
            # Execute agent - returns updated state
            updated_state = agent.execute(state)
            
            # Extract result from state
            result = {
                "agent_id": agent_id,
                "status": updated_state.get("status", "completed"),
                "result": {
                    k: v for k, v in updated_state.items() 
                    if k not in ["contract_id"] and not k.startswith("_")
                }
            }
            
            # Include specific result fields if present
            if "agent_result" in updated_state:
                result["result"]["output"] = updated_state["agent_result"]
            if "message" in updated_state:
                result["message"] = updated_state["message"]
            
            return result
        except Exception as e:
            logger.error(f"Error executing agent {agent_id}: {e}")
            return {
                "agent_id": agent_id,
                "status": "failed",
                "error": str(e)
            }
    
    def list_agents(self) -> List[Dict[str, Any]]:
        """List all agents - fetched from Firestore in real-time"""
        try:
            from app.crud import list_entities
            saved = list_entities("custom_agents") or []
            # Include agents with status "active", "deployed", "deploy_complete", or no status (default to active)
            # Exclude only explicitly deleted/inactive agents
            excluded_statuses = {"deleted", "inactive", "rolled_back"}
            active = [
                a for a in saved 
                if a.get("status", "active") not in excluded_statuses
            ]
            
            # Update in-memory cache with fetched agents
            for agent in active:
                agent_id = agent.get("id")
                if agent_id:
                    self.agent_metadata[agent_id] = agent
            
            return active
        except Exception as e:
            logger.warning(f"Failed to fetch agents from Firestore: {e}")
            # Fallback to in-memory only
            return list(self.agent_metadata.values())

    # -------------------- Persistence Layer --------------------
    def _save_agent_to_store(self, metadata: Dict[str, Any]) -> None:
        """Persist agent metadata to Firestore (collection: custom_agents)."""
        try:
            create_entity("custom_agents", metadata)
            logger.info(f"Persisted agent {metadata.get('id')} to store")
        except Exception as e:
            logger.warning(f"Failed to save agent {metadata.get('id')} to store: {e}")

    def _load_agents_from_store(self) -> None:
        """Load active agents from Firestore and register them."""
        try:
            saved = list_entities("custom_agents") or []
            active = [a for a in saved if a.get("status", "active") == "active"]
            logger.info(f"Loading {len(active)} agents from store")
            for meta in active:
                agent_id = meta.get("id")
                prompt = meta.get("prompt", "")
                structure = meta.get("structure") or {}
                config = {
                    "name": meta.get("name", agent_id),
                    "description": meta.get("description", ""),
                    "goal": meta.get("goal", ""),
                }
                agent = self._instantiate_agent(structure, prompt, config)
                if agent:
                    self.registered_agents[agent_id] = agent
                    self.agent_metadata[agent_id] = meta
                    logger.info(f"Registered agent from store: {agent_id}")
        except Exception as e:
            logger.warning(f"Failed to load agents from store: {e}")


# Singleton
agent_factory_service = AgentFactoryService()

class GeneratedAgentRuntime:
    """Lightweight runtime to host generated Vertex agents for preview/production chat."""
    def __init__(self):
        self._instances: Dict[str, Any] = {}

    def get_agent(self, agent_id: str):
        # In production, look up per-agent/version config. Using defaults here.
        if agent_id not in self._instances:
            from app.auth_service import auth_service
            from app.agents.generated.my_vertex_agent import MyVertexAgent
            self._instances[agent_id] = MyVertexAgent(project_id=auth_service.project_id)
        return self._instances[agent_id]

    def chat(self, agent_id: str, message: str, context_chunks=None) -> Dict[str, Any]:
        agent = self.get_agent(agent_id)
        return agent.respond(message, context_chunks or [])


generated_agent_runtime = GeneratedAgentRuntime()

    
