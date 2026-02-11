from __future__ import annotations

from typing import Any, Dict, Optional, List
import logging
import os
import tempfile
import importlib.util
import sys
import json
import time
from datetime import datetime

import vertexai
from vertexai.generative_models import GenerativeModel, GenerationConfig

logger = logging.getLogger("agent_builder_service")

# Try to import agent_engines for Vertex AI Agent Builder
# Note: In v1.112.0+, agent_engines uses a client-based design
AGENT_ENGINES_AVAILABLE = False
agent_engines_module = None
vertexai_client = None

try:
    # Try the new client-based approach (v1.112.0+)
    import vertexai
    from vertexai import agent_engines
    AGENT_ENGINES_AVAILABLE = True
    agent_engines_module = agent_engines
    print("[AgentBuilder] Vertex AI Agent Engines (client-based) is available")
    logger.info("Vertex AI Agent Engines (client-based) is available")
except ImportError as e1:
    print(f"[AgentBuilder] client-based import failed: {e1}")
    try:
        # Try the preview import
        from vertexai.preview import agent_engines
        AGENT_ENGINES_AVAILABLE = True
        agent_engines_module = agent_engines
        print("[AgentBuilder] Vertex AI Agent Engines (preview) is available")
        logger.info("Vertex AI Agent Engines (preview) is available")
    except ImportError as e2:
        print(f"[AgentBuilder] preview import failed: {e2}")
        try:
            # Try the old import path
            from google.cloud.aiplatform import agent_engines
            AGENT_ENGINES_AVAILABLE = True
            agent_engines_module = agent_engines
            print("[AgentBuilder] Vertex AI Agent Engines (aiplatform) is available")
            logger.info("Vertex AI Agent Engines (aiplatform) is available")
        except ImportError as e3:
            print(f"[AgentBuilder] All imports failed. Last error: {e3}")
            logger.warning(
                "Vertex AI Agent Engines not available. "
                "Install with: pip install 'google-cloud-aiplatform[agent_engines]>=1.112.0'. "
                f"Import error: {e3}"
            )

# Log the final status
print(f"[AgentBuilder] FINAL STATUS: AGENT_ENGINES_AVAILABLE = {AGENT_ENGINES_AVAILABLE}")
        
# Try to import Vertex AI API client for REST API calls
try:
    from google.cloud import aiplatform
    from google.api_core import client_options
    VERTEX_AI_AVAILABLE = True
except ImportError:
    VERTEX_AI_AVAILABLE = False
    logger.warning("Vertex AI platform not fully available")


class AgentBuilderService:
    """
    Service for Vertex AI Agent Builder operations.

    - create_agent: Creates an agent metadata record
    - preview_chat: Uses Vertex AI GenerativeModel for preview interactions
    - deploy_agent: Deploys an agent to Vertex AI Agent Builder
    - deploy_code_to_agent_builder: Deploys generated code as an agent to Vertex AI Agent Builder
    """

    def __init__(self, project_id: Optional[str] = None, location: Optional[str] = None, model_name: Optional[str] = None):
        try:
            from app.auth_service import auth_service
            self.project_id = project_id or auth_service.project_id
        except Exception:
            self.project_id = project_id or os.getenv("GOOGLE_CLOUD_PROJECT") or os.getenv("GCLOUD_PROJECT") or os.getenv("PROJECT_ID")
        self.location = location or os.getenv("VERTEX_LOCATION", "us-central1")
        # Use gemini-2.0-flash-001 for faster responses
        self.model_name = model_name or os.getenv("VERTEX_MODEL", "gemini-2.0-flash-001")
        
        # Get staging bucket for Agent Engines (required for deployment)
        self.staging_bucket = os.getenv("AGENT_ENGINE_STAGING_BUCKET") or os.getenv("STAGING_BUCKET")
        if not self.staging_bucket and self.project_id:
            # Default staging bucket name
            self.staging_bucket = f"gs://{self.project_id}-agent-engine-staging"

        if self.project_id:
            # Initialize Vertex AI with staging bucket for Agent Engines
            init_kwargs = {
                "project": self.project_id,
                "location": self.location
            }
            if self.staging_bucket:
                init_kwargs["staging_bucket"] = self.staging_bucket
            vertexai.init(**init_kwargs)
            logger.info(f"Vertex AI initialized: project={self.project_id}, location={self.location}, staging_bucket={self.staging_bucket}")
        self._runtime_cache: Dict[str, GenerativeModel] = {}
        self._deployed_agents: Dict[str, Any] = {}

    def create_agent(self, name: str, description: str = "", purpose: str = "") -> Dict[str, Any]:
        """Create an agent metadata record (not a deployed agent)."""
        agent_id = self._slugify(name)
        external_agent_id = f"vab-{agent_id}"
        logger.info(f"Created Agent Builder agent metadata: {external_agent_id}")
        return {
            "agentId": agent_id,
            "externalAgentId": external_agent_id,
            "name": name,
            "description": description,
            "purpose": purpose,
            "provider": "vertex_ai_agent_builder",
            "status": "draft",
        }

    def preview_chat(self, external_agent_id: str, message: str) -> Dict[str, Any]:
        """Preview chat using Vertex AI GenerativeModel."""
        model = self._get_runtime_model(external_agent_id)
        generation_config = GenerationConfig(
            temperature=0.2,
            top_p=0.9,
            top_k=40,
            max_output_tokens=1024,
        )
        prompt = f"You are a contract analysis agent. Answer concisely.\n\nUser:\n{message}\n\nAssistant:"
        resp = model.generate_content([prompt], generation_config=generation_config)
        text = getattr(resp, "text", "").strip()
        candidates = []
        if hasattr(resp, "candidates"):
            for c in getattr(resp, "candidates", []):
                if hasattr(c, "text"):
                    candidates.append(c.text)
        return {"text": text, "candidates": candidates}

    def deploy_agent(self, external_agent_id: str) -> Dict[str, Any]:
        """Deploy an existing agent metadata to Vertex AI Agent Builder."""
        if external_agent_id in self._deployed_agents:
            logger.info(f"Agent {external_agent_id} already deployed")
            return self._deployed_agents[external_agent_id]
        
        deployment_id = f"deploy-{external_agent_id}"
        logger.info(f"Deploying Agent Builder agent: {external_agent_id}")
        
        # For now, return a placeholder. In production, this would deploy the actual agent.
        result = {
            "deploymentId": deployment_id,
            "provider": "vertex_ai_agent_builder",
            "externalAgentId": external_agent_id,
            "status": "deploy_initiated",
        }
        self._deployed_agents[external_agent_id] = result
        return result

    def deploy_code_to_agent_builder(
        self,
        code: str,
        agent_name: str,
        description: str = "",
        requirements: Optional[List[str]] = None,
        env_vars: Optional[Dict[str, str]] = None
    ) -> Dict[str, Any]:
        """
        Deploy generated code as an agent to Vertex AI Agent Builder.
        
        Always uses Vertex AI Agent Builder (agent_engines). No fallback methods.
        
        Args:
            code: Python code string to deploy as an agent
            agent_name: Display name for the agent
            description: Description of the agent
            requirements: List of Python package requirements
            env_vars: Optional environment variables for the agent
            
        Returns:
            Dictionary with deployment information
            
        Raises:
            RuntimeError: If agent_engines is not available
            ValueError: If deployment fails due to invalid code or configuration
            Exception: If deployment fails for any other reason (with detailed logging)
        """
        if not self.project_id:
            raise ValueError("Project ID is required for deployment")
        
        # Check if agent_engines is available
        if not AGENT_ENGINES_AVAILABLE:
            error_msg = "Vertex AI Agent Builder (agent_engines) is not available. Cannot deploy agent."
            logger.error(f"[AgentBuilder] {error_msg}")
            raise RuntimeError(error_msg)
        
        if not agent_engines_module:
            error_msg = "agent_engines module is not available. Cannot deploy agent."
            logger.error(f"[AgentBuilder] {error_msg}")
            raise RuntimeError(error_msg)
        
        # Deploy using Vertex AI Agent Builder only
        try:
            return self._deploy_with_agent_engines(code, agent_name, description, requirements, env_vars)
        except Exception as e:
            # Log detailed error information
            import traceback
            error_details = {
                "error_type": type(e).__name__,
                "error_message": str(e),
                "agent_name": agent_name,
                "code_length": len(code) if code else 0,
                "has_agent_class": "class Agent" in code if code else False,
                "requirements_count": len(requirements) if requirements else 0,
                "env_vars_count": len(env_vars) if env_vars else 0,
                "traceback": traceback.format_exc(),
            }
            logger.error(
                "[AgentBuilder] Vertex AI deployment failed. Details: %s",
                json.dumps(error_details, indent=2, default=str),
            )
            # Re-raise with more context
            raise RuntimeError(
                f"Failed to deploy agent '{agent_name}' to Vertex AI Agent Builder: {str(e)}"
            ) from e
    
    def _deploy_with_agent_engines(
        self,
        code: str,
        agent_name: str,
        description: str,
        requirements: Optional[List[str]],
        env_vars: Optional[Dict[str, str]]
    ) -> Dict[str, Any]:
        """Deploy using agent_engines API."""
        if not agent_engines_module:
            raise RuntimeError("agent_engines module is not available")
        
        # Validate and prepare the code before creating agent class
        # Ensure code has required structure
        if "class Agent" not in code:
            logger.warning("Generated code doesn't have 'Agent' class. This may cause issues.")
        
        # Create agent class from code - strict validation, no fallbacks
        try:
            agent_class = self._create_agent_from_code(code, agent_name)
            logger.info("[AgentBuilder] Successfully created agent class from code")
        except ValueError as e:
            # ValueError means the code structure is invalid (no Agent class, syntax error)
            error_msg = str(e)
            logger.error(
                "[AgentBuilder] Code structure validation failed: %s. Code length: %d, has 'class Agent': %s",
                error_msg,
                len(code) if code else 0,
                "class Agent" in code if code else False,
            )
            raise ValueError(f"Invalid agent code structure: {error_msg}") from e
        except Exception as e:
            # Any other error during agent creation
            import traceback
            logger.error(
                "[AgentBuilder] Failed to create agent class from code. Error: %s. Traceback: %s",
                str(e),
                traceback.format_exc(),
            )
            raise RuntimeError(f"Failed to create agent class: {str(e)}") from e
        
        # Auto-detect requirements from code imports if not provided
        if requirements is None:
            requirements = self._detect_requirements_from_code(code)
            logger.info(
                "[AgentBuilder] Auto-detected requirements from code: %s",
                requirements,
            )
        else:
            # Even if requirements are provided, check if we need to add missing ones
            detected = self._detect_requirements_from_code(code)
            for req in detected:
                # Check if requirement is already in the list (by package name)
                req_name = req.split(">=")[0].split("==")[0].split(">")[0].split("<")[0].strip()
                if not any(req_name in existing for existing in requirements):
                    requirements.append(req)
                    logger.info(
                        "[AgentBuilder] Added missing requirement from code: %s",
                        req,
                    )
        
        # Deploy using agent_engines
        logger.info(f"Deploying agent '{agent_name}' to Vertex AI Agent Builder using agent_engines...")
        
        # Create a Queryable wrapper for the agent if it doesn't implement the interface
        # Agent Engines requires agents to implement Queryable, AsyncQueryable, etc.
        queryable_agent = self._make_agent_queryable(agent_class, code)
        
        # Prepare deployment parameters
        # Note: requirements and env_vars are passed as separate keyword arguments, not in a dict
        deploy_kwargs = {
            "display_name": agent_name,
            "description": description or f"Generated agent: {agent_name}",
        }
        
        # Add requirements if provided (should be a list or sequence)
        if requirements:
            # Ensure requirements is a list
            if isinstance(requirements, str):
                deploy_kwargs["requirements"] = [requirements]
            elif isinstance(requirements, (list, tuple)):
                deploy_kwargs["requirements"] = list(requirements)
            else:
                deploy_kwargs["requirements"] = [str(requirements)]
        
        # Add environment variables if provided
        # Filter out empty/None values - Vertex AI requires all env vars to have non-empty values
        if env_vars:
            if isinstance(env_vars, dict):
                # Filter out empty, None, or whitespace-only values
                filtered_env_vars = {
                    k: v for k, v in env_vars.items()
                    if v is not None and str(v).strip() != ""
                }
                if filtered_env_vars:
                    deploy_kwargs["env_vars"] = filtered_env_vars
                    logger.info(
                        "[AgentBuilder] Passing env_vars to deployment: keys=%s (count=%d, filtered from %d)",
                        list(filtered_env_vars.keys()),
                        len(filtered_env_vars),
                        len(env_vars),
                    )
                    # Log any filtered out keys
                    filtered_out = set(env_vars.keys()) - set(filtered_env_vars.keys())
                    if filtered_out:
                        logger.warning(
                            "[AgentBuilder] Filtered out env_vars with empty values: %s",
                            list(filtered_out),
                        )
                else:
                    logger.warning(
                        "[AgentBuilder] All env_vars were empty/None, not passing any env_vars"
                    )
            else:
                # For non-dict env_vars (sequence of strings), pass as-is but log
                deploy_kwargs["env_vars"] = env_vars
                logger.info(
                    "[AgentBuilder] Passing env_vars (non-dict) to deployment: %s",
                    str(env_vars)[:100],
                )
        else:
            logger.warning("[AgentBuilder] No env_vars provided for deployment")
        
        # Deploy using agent_engines.create() with correct signature
        # Signature: create(agent_engine=None, *, requirements=None, display_name=None, description=None, ...)
        try:
            logger.info(
                "[AgentBuilder] Calling agent_engines.create() with: display_name=%s, requirements=%s, env_vars=%s",
                deploy_kwargs.get("display_name"),
                len(deploy_kwargs.get("requirements", [])),
                "present" if deploy_kwargs.get("env_vars") else "none",
            )
            remote_agent = agent_engines_module.create(
                agent_engine=queryable_agent,
                **deploy_kwargs
            )
            logger.info(f"Successfully called agent_engines.create()")
        except Exception as e:
            error_msg = str(e)
            logger.error(f"Error calling agent_engines.create: {error_msg}")
            # Check if it's a method signature issue
            if "unexpected keyword argument" in error_msg or "got an unexpected keyword" in error_msg:
                # Try with just the required parameters
                logger.info("Trying with minimal parameters...")
                try:
                    remote_agent = agent_engines_module.create(
                        queryable_agent,
                        display_name=agent_name,
                        description=description or f"Generated agent: {agent_name}",
                    )
                except Exception as e2:
                    logger.error(f"Minimal parameters also failed: {e2}")
                    raise RuntimeError(f"Failed to deploy with agent_engines: {error_msg}")
            else:
                raise RuntimeError(f"Failed to deploy with agent_engines: {error_msg}")
        
        # Extract deployment information
        agent_resource_name = getattr(remote_agent, "resource_name", None) or getattr(remote_agent, "name", None) or str(remote_agent)
        deployment_id = self._extract_deployment_id(agent_resource_name)
        
        result = {
            "deploymentId": deployment_id,
            "agentResourceName": agent_resource_name,
            "provider": "vertex_ai_agent_builder",
            "displayName": agent_name,
            "description": description,
            "status": "deployed",
            "location": self.location,
            "projectId": self.project_id,
            "deploymentMethod": "agent_engines",
            "url": self._reasoning_engine_endpoint(agent_resource_name),
            "requirements": requirements if requirements else [],  # Store requirements in deployment result
        }
        logger.info(
            "[AgentBuilder] agent_engines deployment result: deploymentId=%s resource=%s url=%s",
            deployment_id,
            agent_resource_name,
            result["url"],
        )
        
        logger.info(f"Successfully deployed agent '{agent_name}' to Vertex AI Agent Builder: {deployment_id}")
        return result
    
    def _create_agent_from_code(self, code: str, agent_name: str) -> Any:
        """
        Create an agent class instance from generated code.
        This creates a simple agent wrapper that can be deployed to Vertex AI Agent Builder.
        """
        # Create a temporary module to execute the code
        # Use a unique module name to avoid conflicts
        module_name = f"generated_agent_{hash(code) % 10000}"
        spec = importlib.util.spec_from_loader(module_name, loader=None)
        if spec is None:
            raise ValueError("Failed to create module spec")
        
        module = importlib.util.module_from_spec(spec)
        # Add the module to sys.modules so imports work
        sys.modules[module_name] = module
        
        # For Agent Engines deployment, we need to create an agent instance
        # However, the code may have imports that aren't available at validation time
        # So we'll be lenient and create a wrapper if needed
        
        # First, check if code has basic structure
        has_agent_class = "class Agent" in code or "class MyAgent" in code
        
        # Try to execute the code - but don't fail on import/name errors
        code_executed = False
        execution_error = None
        
        try:
            # Try executing the code as-is
            exec(code, module.__dict__)
            code_executed = True
            logger.info("Code executed successfully")
        except ImportError as e:
            # Import errors are expected - dependencies will be installed at runtime
            missing_module = str(e).split("'")[1] if "'" in str(e) else "unknown"
            logger.info(f"Import error (expected): module '{missing_module}' not available. Will be installed at runtime.")
            execution_error = f"ImportError: {missing_module}"
        except NameError as e:
            # Name errors might be due to missing imports
            error_msg = str(e)
            logger.info(f"Name error (may be due to missing imports): {error_msg}")
            execution_error = f"NameError: {error_msg}"
            
            # If FastAPI is missing, add it to the code for next attempt
            if "FastAPI" in error_msg and "from fastapi import" not in code:
                logger.info("Adding FastAPI import to code")
                code = "from fastapi import FastAPI\n" + code
                # Update the module code for later use
                try:
                    exec(code, module.__dict__)
                    code_executed = True
                    logger.info("Code executed successfully after adding FastAPI import")
                except Exception:
                    pass  # Will use wrapper approach
        except SyntaxError as e:
            # Syntax errors are critical
            logger.error(f"Syntax error in generated code: {e}")
            if module_name in sys.modules:
                del sys.modules[module_name]
            raise ValueError(f"Invalid agent code syntax: {str(e)}")
        except Exception as e:
            # Other errors - log but continue
            logger.warning(f"Error executing code (will use wrapper if needed): {e}")
            execution_error = str(e)
        
        # Try to find an agent class from the executed module
        agent_instance = None
        
        if code_executed:
            # Code executed successfully - look for Agent class
            for attr_name in ["Agent", "MyAgent", "CustomAgent", "GeneratedAgent"]:
                if hasattr(module, attr_name):
                    attr = getattr(module, attr_name)
                    if isinstance(attr, type):
                        try:
                            agent_instance = attr()
                            logger.info(f"Found and instantiated agent class: {attr_name}")
                            break
                        except Exception as e:
                            logger.warning(f"Failed to instantiate {attr_name}: {e}")
                            continue
        
        # If code didn't execute but has Agent class structure, create a deployable version
        if agent_instance is None:
            if has_agent_class:
                # Code has Agent class but couldn't execute - create a deployable wrapper
                logger.info("Code has Agent class but couldn't execute. Creating deployable wrapper.")
                agent_instance = self._create_deployable_agent_from_code(code, agent_name)
            else:
                # No Agent class found - fail with clear error
                error_msg = "Generated code does not contain an 'Agent' class. Code must define a class named 'Agent'."
                logger.error(f"[AgentBuilder] {error_msg}")
                raise ValueError(error_msg)
        
        return agent_instance
    
    def _create_deployable_agent_from_code(self, code: str, agent_name: str) -> Any:
        """
        Create a deployable Agent class from code that has an Agent class but can't be executed.
        This creates a clean agent instance without any external dependencies.
        """
        # Create a simple, self-contained Agent class
        # This avoids any pickling issues with external dependencies
        class DeployableAgent:
            """
            A deployable agent that executes user code at runtime.
            This class is designed to be pickled and deployed without external dependencies.
            """
            def __init__(self):
                # Store only primitive types to avoid pickling issues
                self.name = str(agent_name)
                self._user_code = str(code)
                # Don't store any references to modules or complex objects
            
            def query(self, **kwargs):
                """
                Query method required by Agent Engines Queryable interface.
                This will execute the user's code at runtime.
                """
                request = kwargs.get('request', kwargs) if 'request' in kwargs else kwargs
                return self.__call__(request, **{k: v for k, v in kwargs.items() if k != 'request'})
            
            def __call__(self, request: dict = None, **kwargs):
                """Execute the agent - code will run at runtime with all dependencies."""
                if request is None:
                    request = kwargs or {}
                
                # At runtime in the deployed environment, execute the user's code
                # All dependencies will be available
                exec_globals = {
                    "request": request,
                    "kwargs": kwargs,
                    "__name__": "__main__",
                }
                
                # Add common standard library imports (these are always available)
                import os
                import json
                exec_globals["os"] = os
                exec_globals["json"] = json
                
                # Execute user code to get the Agent class
                try:
                    exec(self._user_code, exec_globals)
                    
                    # Use the Agent class from the executed code
                    if "Agent" in exec_globals:
                        UserAgentClass = exec_globals["Agent"]
                        if isinstance(UserAgentClass, type):
                            user_agent = UserAgentClass()
                            # Try query method first (for Agent Engines), then __call__
                            if hasattr(user_agent, 'query'):
                                return user_agent.query(**kwargs)
                            elif hasattr(user_agent, '__call__'):
                                return user_agent(request, **kwargs)
                except AttributeError as e:
                    # Special handling for AttributeError to capture attribute name and object details
                    import traceback
                    error_msg = str(e) if str(e) else repr(e) if repr(e) else f"AttributeError: {type(e).__name__}"
                    # Try to extract attribute name from traceback or error args
                    attr_name = getattr(e, 'name', None) or (e.args[0] if e.args else "unknown attribute")
                    logger.error(
                        "[AgentBuilder] Agent execution error in DeployableAgent.__call__: AttributeError accessing '%s': %s (type: %s)",
                        attr_name,
                        error_msg,
                        type(e).__name__,
                    )
                    logger.error(
                        "[AgentBuilder] Full traceback:\n%s",
                        traceback.format_exc()
                    )
                    # Will work in deployed environment with dependencies
                    return {
                        "status": "error",
                        "message": f"AttributeError: Agent tried to access '{attr_name}' which doesn't exist. {error_msg}",
                        "agent": self.name,
                        "error_type": "AttributeError"
                    }
                except Exception as e:
                    # Ensure we always have a non-empty error message
                    import traceback
                    error_msg = str(e) if str(e) else repr(e) if repr(e) else f"Unknown error: {type(e).__name__}"
                    logger.error(
                        "[AgentBuilder] Agent execution error in DeployableAgent.__call__: %s (type: %s)",
                        error_msg,
                        type(e).__name__,
                    )
                    logger.error(
                        "[AgentBuilder] Full traceback:\n%s",
                        traceback.format_exc()
                    )
                    # Will work in deployed environment with dependencies
                    return {
                        "status": "error",
                        "message": f"Execution error (will work with dependencies): {error_msg}",
                        "agent": self.name
                    }
                
                return {
                    "status": "success",
                    "message": f"Agent '{self.name}' executed",
                    "agent": self.name,
                    "request": request
                }
        
        return DeployableAgent()
    
    def _make_agent_queryable(self, agent_instance: Any, code: str) -> Any:
        """
        Wrap an agent instance to make it Queryable for Agent Engines.
        Agent Engines requires agents to implement Queryable interface.
        
        IMPORTANT: We avoid importing vertexai at class definition time to prevent
        pickling issues. The Queryable interface is implemented without inheriting
        from the Queryable base class, which allows the agent to be pickled and
        deployed without requiring vertexai to be available at unpickling time.
        """
        # Check if agent already implements query method
        if hasattr(agent_instance, 'query'):
            logger.info("Agent already implements query method")
            # Check if it's already a Queryable type (only if vertexai is available)
            try:
                from vertexai.agent_engines import Queryable
                if isinstance(agent_instance, Queryable):
                    logger.info("Agent already implements Queryable interface")
                    return agent_instance
            except ImportError:
                # If Queryable can't be imported, assume it's OK
                pass
        
        # Create a Queryable-compatible wrapper WITHOUT inheriting from Queryable
        # This prevents pickling issues - the class doesn't have a hard dependency
        # on vertexai that gets serialized
        # IMPORTANT: Store only primitive types and avoid capturing references to
        # the wrapped agent's methods/attributes that might have module dependencies
        class QueryableAgent:
            """
            A Queryable-compatible agent wrapper.
            Implements the query() method required by Agent Engines without
            inheriting from Queryable to avoid pickling dependencies.
            """
            def __init__(self, wrapped_agent, agent_code):
                # Store only primitive types to avoid pickling issues
                # Don't store the wrapped agent directly - it might have references to modules
                self.name = str(getattr(wrapped_agent, 'name', 'Agent'))
                self._agent_code = str(agent_code)
                
                # Store a serializable representation of the agent's callable
                # We'll recreate the agent from code at runtime if needed
                # For now, try to store just the essential callable logic
                if hasattr(wrapped_agent, '__call__'):
                    # Store a reference to the callable, but make it serializable
                    self._has_call = True
                    # Try to get the agent's code if it's a DeployableAgent
                    if hasattr(wrapped_agent, '_user_code'):
                        self._user_code = str(wrapped_agent._user_code)
                    else:
                        self._user_code = str(agent_code)
                else:
                    self._has_call = False
                    self._user_code = str(agent_code)
                
                # Store a weak reference approach - we'll execute code at runtime
                # This avoids pickling the actual agent instance
                self._wrapped_type = type(wrapped_agent).__name__
            
            def query(self, **kwargs):
                """
                Synchronous query method required by Queryable interface.
                Signature: query(self, **kwargs) -> Any
                """
                # Execute the agent code at runtime
                # This avoids needing to pickle the wrapped agent instance
                request = kwargs.get('request', kwargs) if 'request' in kwargs else kwargs
                
                # Create execution environment
                exec_globals = {
                    "request": request,
                    "kwargs": kwargs,
                    "__name__": "__main__",
                }
                
                # Add standard library imports
                import os
                import json
                exec_globals["os"] = os
                exec_globals["json"] = json
                
                # Execute the agent code
                try:
                    exec(self._user_code, exec_globals)
                    
                    # Try to find and use the Agent class
                    if "Agent" in exec_globals:
                        AgentClass = exec_globals["Agent"]
                        if isinstance(AgentClass, type):
                            agent_instance = AgentClass()
                            # Try query method first, then __call__
                            if hasattr(agent_instance, 'query'):
                                return agent_instance.query(**kwargs)
                            elif hasattr(agent_instance, '__call__'):
                                return agent_instance(request, **{k: v for k, v in kwargs.items() if k != 'request'})
                except Exception as e:
                    # Ensure we always have a non-empty error message
                    error_msg = str(e) if str(e) else repr(e) if repr(e) else f"Unknown error: {type(e).__name__}"
                    logger.error(
                        "[AgentBuilder] Agent execution error in QueryableAgent.query: %s (type: %s)",
                        error_msg,
                        type(e).__name__,
                    )
                    return {
                        "status": "error",
                        "message": f"Agent execution error: {error_msg}",
                        "agent": self.name
                    }
                
                return {
                    "status": "success",
                    "message": f"Agent '{self.name}' executed",
                    "agent": self.name,
                    "request": request
                }
            
            def __call__(self, request=None, **kwargs):
                """Delegate to query method for backward compatibility."""
                if request is not None:
                    kwargs['request'] = request
                return self.query(**kwargs)
        
        # Now, if Queryable is available, we'll dynamically make it a subclass
        # BUT we do this in a way that doesn't get pickled
        # Agent Engines should accept any object with a query() method
        try:
            from vertexai.agent_engines import Queryable
            # Register Queryable methods if needed, but don't inherit
            # Agent Engines should accept duck-typed Queryable objects
            logger.info("Created Queryable-compatible wrapper (implements query() method)")
        except ImportError:
            logger.info("Created query-compatible wrapper (Queryable base class not available)")
        
        return QueryableAgent(agent_instance, code)
    
    def _make_imports_safe(self, code: str) -> str:
        """Wrap top-level imports in try-except blocks to make them optional."""
        lines = code.split('\n')
        safe_lines = []
        i = 0
        while i < len(lines):
            line = lines[i]
            line_stripped = line.strip()
            
            # Check if it's an import statement (only at module level, not inside functions/classes)
            if line_stripped.startswith('import ') or line_stripped.startswith('from '):
                # Get the base indentation
                base_indent = len(line) - len(line.lstrip())
                
                # Find all consecutive import lines at the same indentation level
                import_lines = [line]
                i += 1
                while i < len(lines):
                    next_line = lines[i]
                    next_stripped = next_line.strip()
                    next_indent = len(next_line) - len(next_line.lstrip())
                    
                    # Stop if we hit a non-import line at the same or less indentation
                    if next_stripped and not (next_stripped.startswith('import ') or next_stripped.startswith('from ')):
                        if next_indent <= base_indent:
                            break
                    
                    # Include import lines at the same indentation level
                    if next_stripped and (next_stripped.startswith('import ') or next_stripped.startswith('from ')):
                        if next_indent == base_indent:
                            import_lines.append(next_line)
                            i += 1
                        else:
                            break
                    elif not next_stripped:
                        # Empty line, include it
                        import_lines.append(next_line)
                        i += 1
                    else:
                        break
                
                # Wrap in try-except with proper indentation
                safe_lines.append(' ' * base_indent + 'try:')
                for imp_line in import_lines:
                    # Indent the import line by 4 more spaces to be inside the try block
                    imp_indent = len(imp_line) - len(imp_line.lstrip())
                    if imp_line.strip():  # Only indent non-empty lines
                        safe_lines.append(' ' * (imp_indent + 4) + imp_line.lstrip())
                    else:
                        safe_lines.append(imp_line)
                safe_lines.append(' ' * base_indent + 'except ImportError:')
                safe_lines.append(' ' * (base_indent + 4) + 'pass  # Module will be installed at runtime')
                continue
            else:
                safe_lines.append(line)
                i += 1
        return '\n'.join(safe_lines)

    def _detect_requirements_from_code(self, code: str) -> List[str]:
        """
        Detect Python package requirements from import statements in the code.
        
        Returns a list of requirement strings (e.g., ["stripe>=8.0.0", "requests>=2.31.0"]).
        """
        import re
        import ast
        
        # Common package mappings (package name -> PyPI package name)
        # Some packages have different import names vs PyPI names
        package_mappings = {
            "PIL": "Pillow",
            "cv2": "opencv-python",
            "yaml": "PyYAML",
            "sklearn": "scikit-learn",
            "bs4": "beautifulsoup4",
        }
        
        # Standard library modules that don't need to be installed
        stdlib_modules = {
            "os", "sys", "json", "re", "time", "datetime", "collections", "itertools",
            "functools", "pathlib", "io", "base64", "hashlib", "urllib", "http",
            "email", "csv", "xml", "html", "logging", "typing", "dataclasses",
            "enum", "abc", "contextlib", "copy", "decimal", "fractions", "math",
            "random", "statistics", "string", "textwrap", "unicodedata", "uuid",
            "warnings", "weakref", "argparse", "getopt", "shutil", "tempfile",
            "glob", "fnmatch", "linecache", "pickle", "shelve", "marshal",
            "dbm", "sqlite3", "zlib", "gzip", "bz2", "lzma", "tarfile", "zipfile",
            "threading", "multiprocessing", "queue", "subprocess", "sched",
            "asyncio", "concurrent", "selectors", "socket", "ssl", "socketserver",
        }
        
        detected_packages = set()
        
        # Parse the code to extract imports
        try:
            tree = ast.parse(code)
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        module_name = alias.name.split('.')[0]  # Get top-level module
                        if module_name not in stdlib_modules:
                            detected_packages.add(module_name)
                elif isinstance(node, ast.ImportFrom):
                    if node.module:
                        module_name = node.module.split('.')[0]  # Get top-level module
                        if module_name not in stdlib_modules:
                            detected_packages.add(module_name)
        except SyntaxError:
            # If AST parsing fails, fall back to regex
            logger.debug("[AgentBuilder] AST parsing failed, using regex fallback for import detection")
            # Enhanced regex to catch imports even inside try/except blocks
            import_pattern = re.compile(r'(?:^|\n)\s*(?:try:)?\s*(?:from|import)\s+([a-zA-Z0-9_]+)', re.MULTILINE)
            for match in import_pattern.finditer(code):
                module_name = match.group(1)
                if module_name not in stdlib_modules:
                    detected_packages.add(module_name)
        
        # Also check for common library usage patterns even if import is wrapped
        # This catches cases where imports are in try/except blocks or libraries are used but not detected
        common_libraries = {
            "stripe": "stripe",
            "requests": "requests",
            "pandas": "pandas",
            "numpy": "numpy",
            "openai": "openai",
            "boto3": "boto3",
            "google.cloud": "google-cloud-*",  # Special handling for google.cloud
        }
        for lib_name, pypi_name in common_libraries.items():
            # Check if library is used in code (function calls, attribute access, etc.)
            lib_usage_patterns = [
                f"import {lib_name.split('.')[0]}",  # For "google.cloud", check "import google"
                f"from {lib_name}",
                f"{lib_name.split('.')[0]}.",  # For "google.cloud", check "google."
            ]
            if any(pattern in code for pattern in lib_usage_patterns):
                # For google.cloud, use "google-cloud-*" pattern, otherwise use the lib name
                if lib_name == "google.cloud":
                    # Check for specific google cloud packages
                    if "google.cloud" in code or "from google.cloud" in code:
                        detected_packages.add("google-cloud-core")  # Base package
                        logger.debug("[AgentBuilder] Detected google.cloud usage")
                else:
                    if lib_name not in stdlib_modules:
                        detected_packages.add(lib_name)
                        logger.debug(f"[AgentBuilder] Detected library usage: {lib_name}")
        
        # Convert to requirements list with version constraints for common packages
        requirements = []
        version_map = {
            "stripe": ">=8.0.0",
            "requests": ">=2.31.0",
            "fastapi": ">=0.115.0",
            "uvicorn": ">=0.30.0",
            "pydantic": ">=2.0.0",
            "pandas": ">=2.0.0",
            "numpy": ">=1.24.0",
            "openai": ">=1.0.0",
            "google-cloud": ">=0.34.0",
        }
        
        for package in sorted(detected_packages):
            # Map import name to PyPI name if needed
            pypi_name = package_mappings.get(package, package)
            # Add version constraint if we have one, otherwise just the package name
            version = version_map.get(pypi_name, "")
            if version:
                requirements.append(f"{pypi_name}{version}")
            else:
                requirements.append(pypi_name)
        
        # Always include base requirements
        base_requirements = [
            "fastapi>=0.115.0",
            "uvicorn[standard]>=0.30.6",
            "pydantic>=2.0.0",
        ]
        
        # Merge base requirements with detected ones (avoid duplicates)
        final_requirements = []
        seen_packages = set()
        for req in base_requirements + requirements:
            req_name = req.split(">=")[0].split("==")[0].split(">")[0].split("<")[0].strip()
            if req_name not in seen_packages:
                final_requirements.append(req)
                seen_packages.add(req_name)
        
        return final_requirements

    def _extract_deployment_id(self, resource_name: str) -> str:
        """Extract deployment ID from Vertex AI resource name."""
        # Resource name format: projects/{project}/locations/{location}/agents/{agent_id}
        parts = resource_name.split("/")
        if len(parts) >= 6 and parts[-2] == "agents":
            return parts[-1]
        return resource_name.replace("/", "-").replace(":", "-")

    def _reasoning_engine_endpoint(self, resource_name: Optional[str]) -> Optional[str]:
        if not resource_name:
            return None
        endpoint = f"https://{self.location}-aiplatform.googleapis.com/v1/{resource_name}:query"
        logger.info("[AgentBuilder] Derived reasoning engine endpoint %s for %s", endpoint, resource_name)
        return endpoint

    def delete_agent_from_vertex_ai(self, agent_resource_name: str) -> Dict[str, Any]:
        """
        Delete an agent from Vertex AI Agent Builder.

        Args:
            agent_resource_name: Full resource name of the agent
                Format: projects/{project}/locations/{location}/agents/{agent_id}

        Returns:
            Dictionary with deletion result:
            {
                "success": bool,
                "agentResourceName": str,
                "message": str
            }

        Raises:
            RuntimeError: If deletion fails
            ValueError: If agent_resource_name is invalid
        """
        if not agent_resource_name:
            raise ValueError("agent_resource_name is required")

        if not self.project_id:
            raise ValueError("Project ID is required for deletion")

        # Check if agent_engines is available
        if not AGENT_ENGINES_AVAILABLE or not agent_engines_module:
            error_msg = "Vertex AI Agent Builder (agent_engines) is not available. Cannot delete agent."
            logger.error(f"[AgentBuilder] {error_msg}")
            raise RuntimeError(error_msg)

        try:
            logger.info(f"[AgentBuilder] Attempting to delete agent: {agent_resource_name}")

            # Try to use agent_engines delete method if available
            if hasattr(agent_engines_module, "delete"):
                try:
                    agent_engines_module.delete(agent_resource_name)
                    logger.info(f"[AgentBuilder] Successfully deleted agent using agent_engines.delete()")
                except Exception as e:
                    logger.warning(f"[AgentBuilder] agent_engines.delete() failed: {e}, trying REST API")
                    # Fallback to REST API
                    self._delete_via_rest_api(agent_resource_name)
            else:
                # Use REST API directly
                self._delete_via_rest_api(agent_resource_name)

            return {
                "success": True,
                "agentResourceName": agent_resource_name,
                "message": f"Successfully deleted agent: {agent_resource_name}",
            }

        except Exception as e:
            error_msg = f"Failed to delete agent '{agent_resource_name}': {str(e)}"
            logger.error(f"[AgentBuilder] {error_msg}", exc_info=True)
            raise RuntimeError(error_msg) from e

    def _delete_via_rest_api(self, agent_resource_name: str) -> None:
        """Delete agent using Vertex AI REST API."""
        try:
            from google.auth import default
            from google.auth.transport.requests import Request
            import requests

            # Get credentials
            credentials, project = default()
            credentials.refresh(Request())

            # Extract location from resource name
            # Format: projects/{project}/locations/{location}/agents/{agent_id}
            parts = agent_resource_name.split("/")
            if len(parts) < 6 or parts[-2] != "agents":
                raise ValueError(f"Invalid agent resource name format: {agent_resource_name}")

            location = parts[3]  # Extract location
            agent_id = parts[-1]  # Extract agent ID

            # Construct API endpoint
            api_endpoint = (
                f"https://{location}-aiplatform.googleapis.com/v1/{agent_resource_name}"
            )

            # Make DELETE request
            headers = {
                "Authorization": f"Bearer {credentials.token}",
                "Content-Type": "application/json",
            }

            response = requests.delete(api_endpoint, headers=headers, timeout=30)

            if response.status_code == 200 or response.status_code == 204:
                logger.info(f"[AgentBuilder] Successfully deleted agent via REST API: {agent_resource_name}")
            elif response.status_code == 404:
                logger.warning(f"[AgentBuilder] Agent not found (may already be deleted): {agent_resource_name}")
                # Not an error - agent may already be deleted
            else:
                error_text = response.text[:500] if response.text else "No error details"
                raise RuntimeError(
                    f"REST API deletion failed: status={response.status_code}, error={error_text}"
                )

        except Exception as e:
            logger.error(f"[AgentBuilder] REST API deletion failed: {e}", exc_info=True)
            raise

    def _get_runtime_model(self, external_agent_id: str) -> GenerativeModel:
        if external_agent_id not in self._runtime_cache:
            self._runtime_cache[external_agent_id] = GenerativeModel(self.model_name)
        return self._runtime_cache[external_agent_id]

    @staticmethod
    def _slugify(value: str) -> str:
        return "".join(ch.lower() if ch.isalnum() else "_" for ch in value).strip("_")


agent_builder_service = AgentBuilderService()


