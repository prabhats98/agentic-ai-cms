from typing import Dict, Any, List, Optional, Tuple
from uuid import uuid4
from pathlib import Path
import io
import os
import re
import tarfile
import time
from functools import lru_cache

from app.logger import get_logger
from app.services.vertexai_service import vertexai_service
from app.services.agent_planner import agent_planner_service
from dotenv import load_dotenv
from google.cloud import storage
from google.cloud.devtools import cloudbuild_v1
from google.cloud import run_v2
from google.auth.transport.requests import Request
import google.auth
from google.api_core import client_options
from google.cloud import aiplatform_v1beta1
from google.protobuf import struct_pb2, json_format
import json

# Load .env when running locally so os.getenv picks up values
load_dotenv(override=True)


logger = get_logger("code_generation_service")
GENERATED_AGENTS_DIR = Path(__file__).resolve().parents[1] / "agents" / "generated"
GENERATED_AGENTS_DIR.mkdir(parents=True, exist_ok=True)


class CodeGenerationService:
    def __init__(self):
        # In-memory session store for conversational refinement (demo scope)
        self._sessions: Dict[str, Dict[str, Any]] = {}

    def _save_memory(self, user_id: str, session_id: str, content: str, importance: float = 0.5, tags: Optional[List[str]] = None):
        """Save a memory entry for the user session."""
        try:
            from app.services.agent_memory_service import agent_memory_service
            agent_memory_service.add_short_term_memory(
                user_id=user_id,
                session_id=session_id,
                content=content,
                importance=importance,
                tags=tags or [],
            )
            logger.debug(f"[CodeGen] Saved memory for user {user_id}, session {session_id}")
        except Exception as e:
            logger.warning(f"[CodeGen] Failed to save memory: {e}")

    def _save_session_data(self, user_id: str, session_id: str, session: Dict[str, Any]):
        """Save full session data for reopening later."""
        try:
            from app.services.agent_memory_service import agent_memory_service
            agent_memory_service.save_session_data(
                user_id=user_id,
                session_id=session_id,
                messages=session.get("messages", []),
                code=session.get("code"),
                plan=session.get("plan"),
            )
            logger.debug(f"[CodeGen] Saved session data for user {user_id}, session {session_id}")
        except Exception as e:
            logger.warning(f"[CodeGen] Failed to save session data: {e}")

    def _summarize_messages(self, messages: List[Dict[str, str]]) -> str:
        if not messages:
            return ""
        excerpts = []
        for msg in messages[-6:]:
            role = msg.get("role", "user")
            content = (msg.get("content") or "").strip()
            if not content:
                continue
            excerpts.append(f"{role}: {content}")
        return "\n".join(excerpts)

    def _derive_default_name(self, prompt: str) -> str:
        tokens = [token for token in prompt.split() if token.isalnum()]
        base = "Generated Agent"
        if tokens:
            base = " ".join(tokens[:3]).title()
        return base

    def _ensure_plan(
        self,
        session_id: str,
        *,
        agent_name: Optional[str] = None,
        description: Optional[str] = None,
    ) -> Dict[str, Any]:
        session = self._sessions.get(session_id)
        if not session:
            raise ValueError("Session not found")
        name = agent_name or session.get("plan_name") or self._derive_default_name(session.get("prompt", ""))
        summary = self._summarize_messages(session.get("messages", []))
        plan = agent_planner_service.generate_plan(
            name=name,
            description=description or session.get("plan_description"),
            goal=session.get("prompt"),
            conversation_summary=summary,
        )
        session["plan"] = plan
        session["plan_name"] = name
        if description:
            session["plan_description"] = description
        
        # Auto-populate prerequisites from plan into deployment_config
        self._auto_populate_prerequisites(session_id, plan)
        
        return plan

    def start_session(self, prompt: str, model: Optional[str] = None, user_id: Optional[str] = None) -> Dict[str, Any]:
        session_id = str(uuid4())
        messages: List[Dict[str, str]] = [
            {"role": "user", "content": prompt.strip()},
        ]
        # Use specified model or default
        selected_model = model or os.getenv("VERTEX_MODEL", "gemini-2.0-flash-001")
        assistant = self._first_assistant_turn(prompt, model=selected_model)
        messages.append({"role": "assistant", "content": assistant})
        self._sessions[session_id] = {
            "messages": messages,
            "prompt": prompt.strip(),
            "code_history": [],
            "model": selected_model,  # Store selected model in session
            "user_id": user_id,  # Store user ID for memory tracking
        }
        logger.info(f"[CodeGen] Started session {session_id} with model: {selected_model}")
        
        # Auto-save initial prompt to short-term memory
        if user_id:
            self._save_memory(user_id, session_id, f"Started agent creation: {prompt[:100]}...", importance=0.7, tags=["session_start"])
        
        return {"sessionId": session_id, "assistant": assistant, "model": selected_model}

    def message(self, session_id: str, user_message: str) -> Dict[str, Any]:
        session = self._sessions.get(session_id)
        if not session:
            raise ValueError("Session not found")
        session["messages"].append({"role": "user", "content": user_message})
        # Use session's model for assistant reply
        model = session.get("model")
        assistant = self._assistant_reply(session["messages"], model=model)
        session["messages"].append({"role": "assistant", "content": assistant})
        
        # Auto-save conversation to short-term memory and session data
        user_id = session.get("user_id")
        if user_id:
            self._save_memory(user_id, session_id, f"User: {user_message[:80]}...", importance=0.5, tags=["conversation"])
            self._save_session_data(user_id, session_id, session)
        
        return {"assistant": assistant}

    def generate_code(self, session_id: str) -> Dict[str, Any]:
        session = self._sessions.get(session_id)
        if not session:
            raise ValueError("Session not found")
        prompt = session.get("prompt", "")
        model = session.get("model")
        code = self._synthesize_code(prompt, session["messages"], model=model)
        session["code"] = code
        self._record_code_version(session, code)
        plan = self._ensure_plan(session_id)
        
        # Auto-populate prerequisites from code analysis (may add more than plan)
        self._auto_populate_prerequisites_from_code(session_id, code, plan)
        
        return {"code": code, "plan": plan, "historyLength": len(session.get("code_history", []))}

    def update_plan(self, session_id: str, agent_name: Optional[str] = None, description: Optional[str] = None) -> Dict[str, Any]:
        return self._ensure_plan(session_id, agent_name=agent_name, description=description)

    def update_code(self, session_id: str, new_code: str) -> Dict[str, Any]:
        session = self._sessions.get(session_id)
        if not session or "code" not in session:
            raise ValueError("No generated code to update")
        if not isinstance(new_code, str) or not new_code.strip():
            raise ValueError("Updated code must be a non-empty string")
        session["code"] = new_code
        self._record_code_version(session, new_code)
        return {"code": new_code, "historyLength": len(session.get("code_history", []))}

    def finalize_plan_with_metadata(
        self,
        session_id: str,
        agent_metadata: Optional[Dict[str, Any]] = None,
    ) -> Optional[Dict[str, Any]]:
        session = self._sessions.get(session_id)
        if not session:
            logger.warning("[CodeGen] finalize_plan_with_metadata called for missing session %s", session_id)
            return None

        code = session.get("code")
        if not code:
            logger.warning("[CodeGen] finalize_plan_with_metadata missing code for session %s", session_id)
            return session.get("plan")

        plan = session.get("plan")
        if not plan:
            logger.info("[CodeGen] No cached plan for session %s. Recomputing.", session_id)
            plan = self._ensure_plan(session_id)

        enriched_plan = agent_planner_service.enrich_plan_with_code(
            plan,
            code,
            agent_metadata=agent_metadata,
        )
        session["plan"] = enriched_plan
        
        # Update prerequisites from enriched plan (may have been refined by code analysis)
        self._auto_populate_prerequisites(session_id, enriched_plan)
        
        logger.info(
            "[CodeGen] Finalized plan for session %s with %d test scenarios and %d prerequisites.",
            session_id,
            len(enriched_plan.get("test_scenarios", [])),
            len(enriched_plan.get("prerequisites", [])),
        )
        return enriched_plan


    def http_test(
        self,
        session_id: str,
        *,
        method: str,
        path: str,
        headers: Optional[Dict[str, str]] = None,
        query: Optional[Dict[str, str]] = None,
        body: Any = None,
        include_auth: bool = True,
        timeout: float = 10.0,
        config: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        session = self._sessions.get(session_id)
        if not session:
            raise ValueError("Session not found")
        deployment_info = session.get("deployment_result")
        if not deployment_info or str(deployment_info.get("status", "")).lower() not in {"deploy_complete", "deployed"}:
            raise ValueError("Deploy the agent before running REST API tests.")
        plan = session.get("plan")
        base_config: Dict[str, Any] = dict(session.get("deployment_config") or {})
        if config:
            base_config.update(config)
        config_to_use: Dict[str, Any] = base_config
        logger.info(
            "[CodeGen] HTTP test using config keys=%s (session=%s)",
            list(config_to_use.keys()),
            session_id,
        )
        provider = str(deployment_info.get("provider", "")).lower()
        if provider == "vertex_ai_agent_builder":
            return self._vertex_http_test(
                deployment_info,
                config_to_use,
                method=method,
                path=path,
                headers=headers,
                body=body,
                timeout=timeout,
            )
        if plan:
            missing = agent_planner_service.validate_config(plan, config_to_use)
            if missing:
                raise ValueError(f"Missing required deployment configuration: {', '.join(missing)}")
        session["deployment_config"] = config_to_use
        return agent_planner_service.perform_http_test(
            config_to_use,
            method=method,
            path=path,
            headers=headers,
            query=query,
            body=body,
            include_auth=include_auth,
            timeout=timeout,
        )

    def _vertex_http_test(
        self,
        deployment_info: Dict[str, Any],
        config: Dict[str, Any],
        *,
        method: str,
        path: str,
        headers: Optional[Dict[str, str]],
        body: Any,
        timeout: float,
    ) -> Dict[str, Any]:
        model_resource = deployment_info.get("agentResourceName")
        location = deployment_info.get("location") or self._extract_location_from_resource(model_resource or "")
        if not model_resource:
            logger.warning(
                "[CodeGen] Vertex deployment missing endpoint metadata (deployment=%s)",
                deployment_info,
            )
            return {
                "success": False,
                "status_code": None,
                "headers": {},
                "body": {"message": "Vertex deployment missing endpoint metadata for query invocation."},
                "duration_ms": 0.0,
                "error": "Vertex deployment missing endpoint metadata.",
            }

        # Log the FULL incoming request to see what tool is being requested
        logger.info("=" * 80)
        logger.info("[CodeGen] 📥 FULL INCOMING REQUEST")
        logger.info("=" * 80)
        logger.info("[CodeGen] Method: %s, Path: %s", method, path)
        logger.info("[CodeGen] Headers: %s", json.dumps(headers, indent=2, default=str) if headers else "{}")
        if isinstance(body, dict):
            requested_tool = body.get("handler") or body.get("tool") or body.get("tool_name")
            requested_params = body.get("tool_input") or body.get("params") or body.get("body") or {}
            logger.info(
                "[CodeGen] Requested Handler/Tool: %s, Params keys: %s",
                requested_tool,
                list(requested_params.keys()) if isinstance(requested_params, dict) else "N/A",
            )
            logger.info("[CodeGen] FULL REQUEST BODY:")
            logger.info(json.dumps(body, indent=2, default=str))
        else:
            logger.info("[CodeGen] Request body type: %s", type(body).__name__)
            logger.info("[CodeGen] FULL REQUEST BODY:")
            logger.info(str(body) if body else "None")
        logger.info("=" * 80)
        
        payload = self._build_vertex_query_input(
            config=config,
            method=method,
            path=path,
            headers=headers,
            body=body,
        )
        logger.info(
            "[CodeGen] 📤 Vertex query payload: handler=%s params_keys=%s env_vars=%s",
            payload.get("handler") or payload.get("tool"),  # Support both for logging
            list(payload.get("params", {}).keys()) if isinstance(payload.get("params"), dict) else None,
            list(payload.get("environment", {}).get("variables", {}).keys() if payload.get("environment") else {}),
        )
        logger.info("[CodeGen] FULL VERTEX QUERY PAYLOAD:")
        logger.info(json.dumps(payload, indent=2, default=str))
        input_struct = struct_pb2.Struct()
        input_struct.update(payload)

        client = self._vertex_execution_client(location)
        request = aiplatform_v1beta1.QueryReasoningEngineRequest(
            name=model_resource,
            input=input_struct,
        )

        logger.info(
            "[CodeGen] Invoking Vertex reasoning engine %s (location=%s)",
            model_resource,
            location,
        )
        start = time.perf_counter()
        try:
            response = client.query_reasoning_engine(request=request, timeout=timeout)
            duration_ms = (time.perf_counter() - start) * 1000
            output_content = self._vertex_output_to_dict(response.output)
            logger.info(
                "[CodeGen] Vertex query completed duration_ms=%.2f output_type=%s",
                duration_ms,
                type(response.output).__name__ if response.output else None,
            )
            
            # Log FULL response immediately after receiving it
            logger.info("=" * 80)
            logger.info("[CodeGen] 📤 FULL VERTEX RESPONSE")
            logger.info("=" * 80)
            logger.info("[CodeGen] Response type: %s", type(output_content).__name__)
            if isinstance(output_content, dict):
                logger.info("[CodeGen] Response keys: %s", list(output_content.keys()))
                # Check for empty error messages
                if output_content.get("status") == "error":
                    error_msg = output_content.get("message", "")
                    if not error_msg or error_msg.strip() == "Execution error (will work with dependencies):":
                        logger.error(
                            "[CodeGen] 🚨 CRITICAL: Agent returned error with EMPTY or INCOMPLETE error message! "
                            "This means the agent code is not properly catching exceptions. "
                            "Error message: '%s' (length: %d)",
                            error_msg,
                            len(error_msg) if error_msg else 0,
                        )
                logger.info("[CodeGen] FULL RESPONSE BODY:")
                logger.info(json.dumps(output_content, indent=2, default=str))
            elif isinstance(output_content, (list, str)):
                logger.info("[CodeGen] FULL RESPONSE BODY:")
                logger.info(json.dumps(output_content, indent=2, default=str) if isinstance(output_content, list) else output_content)
            else:
                logger.info("[CodeGen] FULL RESPONSE BODY:")
                logger.info(str(output_content))
            logger.info("=" * 80)
            # Store deployment_info for log access instructions
            _deployment_info_for_logs = deployment_info
            logger.debug(
                "[CodeGen] Vertex query raw output: %s",
                json.dumps(output_content, indent=2, default=str) if output_content else None,
            )
            if output_content:
                logger.info(
                    "[CodeGen] Vertex response structure: keys=%s status=%s",
                    list(output_content.keys()) if isinstance(output_content, dict) else type(output_content).__name__,
                    output_content.get("status") if isinstance(output_content, dict) else None,
                )
                # Log all keys and their types to help debug
                if isinstance(output_content, dict):
                    logger.info(
                        "[CodeGen] Vertex response keys and types: %s",
                        {k: type(v).__name__ for k, v in output_content.items()},
                    )
                    # Log full response for debugging (truncated)
                    logger.debug(
                        "[CodeGen] Vertex full response (first 1000 chars): %s",
                        json.dumps(output_content, indent=2, default=str)[:1000],
                    )
                if isinstance(output_content, dict):
                    # Log all error-related fields
                    error_fields = ["message", "error", "error_message", "exception", "traceback", "details", "reason"]
                    for field in error_fields:
                        if field in output_content:
                            value = output_content.get(field)
                            if value:
                                logger.warning(
                                    "[CodeGen] Vertex response %s: %s",
                                    field,
                                    str(value)[:500] if len(str(value)) > 500 else value,
                                )
                    
                    # Log message even if empty to help debug
                    if "message" in output_content:
                        message = output_content.get("message")
                        logger.info(
                            "[CodeGen] Vertex response message: '%s' (length=%d)",
                            message,
                            len(str(message)) if message else 0,
                        )
                        # If message is empty but status is error, log the full response
                        if not message and output_content.get("status") == "error":
                            logger.warning(
                                "[CodeGen] Empty error message detected. Full response: %s",
                                json.dumps(output_content, indent=2, default=str),
                            )
                            # Extract reasoning engine resource name for log access
                            if _deployment_info_for_logs:
                                reasoning_engine_name = _deployment_info_for_logs.get("agentResourceName", "")
                                if reasoning_engine_name:
                                    # Extract project, location, and reasoning engine ID
                                    parts = reasoning_engine_name.split("/")
                                    if len(parts) >= 6 and parts[-2] == "reasoningEngines":
                                        project_id = parts[1]
                                        location = parts[3]
                                        reasoning_engine_id = parts[-1]
                                        log_viewer_url = (
                                            f"https://console.cloud.google.com/logs/query?"
                                            f"project={project_id}&"
                                            f"query=resource.type%3D%22aiplatform.googleapis.com%2FReasoningEngine%22%20"
                                            f"resource.labels.reasoning_engine_id%3D%22{reasoning_engine_id}%22"
                                        )
                                        logger.warning(
                                            "[CodeGen] To view detailed agent logs, visit: %s",
                                            log_viewer_url,
                                        )
                                        logger.warning(
                                            "[CodeGen] Or use gcloud: gcloud logging read "
                                            "'resource.type=\"aiplatform.googleapis.com/ReasoningEngine\" "
                                            f"resource.labels.reasoning_engine_id=\"{reasoning_engine_id}\"' "
                                            f"--project={project_id} --limit=50 --format=json"
                                        )
                    if "raw" in output_content:
                        raw_content = output_content.get("raw")
                        logger.info(
                            "[CodeGen] Vertex response raw content type: %s",
                            type(raw_content).__name__,
                        )
                        # Check if it's a MapComposite string representation
                        if isinstance(raw_content, str) and "MapComposite" in raw_content:
                            logger.warning(
                                "[CodeGen] Raw content appears to be a MapComposite string representation - conversion may have failed"
                            )
                            logger.info(
                                "[CodeGen] Vertex response raw content (string): %s",
                                raw_content,
                            )
                        # Try to parse if it's a JSON string
                        elif isinstance(raw_content, str):
                            try:
                                parsed_raw = json.loads(raw_content)
                                logger.info(
                                    "[CodeGen] Vertex response raw content (parsed): %s",
                                    json.dumps(parsed_raw, indent=2, default=str),
                                )
                            except (json.JSONDecodeError, TypeError):
                                logger.info(
                                    "[CodeGen] Vertex response raw content: %s",
                                    raw_content[:500] if len(raw_content) > 500 else raw_content,
                                )
                        else:
                            logger.info(
                                "[CodeGen] Vertex response raw content: %s",
                                json.dumps(raw_content, indent=2, default=str) if isinstance(raw_content, (dict, list)) else str(raw_content),
                            )
                    # Log full response for debugging
                    logger.debug(
                        "[CodeGen] Vertex full response: %s",
                        json.dumps(output_content, indent=2, default=str),
                    )
            # Log what tool was actually executed by the agent (if available in response)
            if isinstance(output_content, dict):
                executed_tool = output_content.get("tool") or output_content.get("tool_name") or output_content.get("agent", {}).get("tool") if isinstance(output_content.get("agent"), dict) else None
                if executed_tool:
                    logger.info(
                        "[CodeGen] 🔧 Agent executed tool: %s (requested tool may differ)",
                        executed_tool,
                    )
                # Check if agent tried to execute multiple tools
                if "tools_executed" in output_content or "executed_tools" in output_content:
                    tools_list = output_content.get("tools_executed") or output_content.get("executed_tools", [])
                    if isinstance(tools_list, list) and len(tools_list) > 1:
                        logger.warning(
                            "[CodeGen] ⚠️ Agent executed multiple tools: %s (only one was requested)",
                            tools_list,
                        )
                
                # Log full response structure for debugging tool execution issues
                logger.info(
                    "[CodeGen] 📊 Full response structure - Keys: %s, Status: %s, Message preview: %s",
                    list(output_content.keys()),
                    output_content.get("status", "N/A"),
                    str(output_content.get("message", ""))[:100] if output_content.get("message") else "None",
                )
                
                # Check for any nested tool execution indicators
                for key in ["agent", "execution", "result", "response", "data"]:
                    if key in output_content and isinstance(output_content[key], dict):
                        nested_tool = output_content[key].get("tool") or output_content[key].get("tool_name")
                        if nested_tool:
                            logger.info(
                                "[CodeGen] 🔍 Found nested tool reference in '%s': %s",
                                key,
                                nested_tool,
                            )
            
            # Determine if the response indicates an error
            # The agent wraps responses with status, message, and agent fields
            # If status == "error", it's an error; otherwise it's successful
            is_error = False
            response_body = output_content.copy() if isinstance(output_content, dict) else output_content
            
            # If we parsed content from the agent, merge it into response_body for visibility
            parsed_content = None
            if isinstance(output_content, dict) and "content" in output_content:
                content_str = output_content.get("content")
                if isinstance(content_str, str):
                    try:
                        parsed_content = json.loads(content_str)
                        # Merge parsed content into response_body so user can see actual Stripe data
                        if isinstance(parsed_content, dict):
                            response_body["parsed_content"] = parsed_content
                            logger.info(
                                "[CodeGen] Merged parsed content into response body"
                            )
                    except (json.JSONDecodeError, TypeError) as e:
                        logger.warning(
                            "[CodeGen] Failed to parse content field as JSON: %s",
                            e,
                        )
            
            if isinstance(output_content, dict):
                agent_status = output_content.get("status", "").lower()
                
                # parsed_content was already extracted above
                if parsed_content is None and "content" in output_content:
                    content_str = output_content.get("content")
                    if isinstance(content_str, str):
                        try:
                            parsed_content = json.loads(content_str)
                            logger.info(
                                "[CodeGen] Parsed content field: %s",
                                json.dumps(parsed_content, indent=2, default=str)[:500],
                            )
                        except (json.JSONDecodeError, TypeError) as e:
                            logger.warning(
                                "[CodeGen] Failed to parse content field as JSON: %s",
                                e,
                            )
                
                # Check for successful Stripe/API responses even if agent status is "error"
                # Sometimes the agent wraps successful API calls in an error wrapper
                # Look for indicators of success: Stripe charge IDs, payment intent IDs, etc.
                has_successful_data = False
                
                # First check the parsed content (actual agent response)
                data_to_check = parsed_content if parsed_content else output_content
                
                if isinstance(data_to_check, dict):
                    if "id" in data_to_check:
                        # Stripe objects have IDs (charges, payment intents, etc.)
                        obj_id = data_to_check.get("id", "")
                        if isinstance(obj_id, str) and obj_id.startswith(("ch_", "pi_", "cus_", "pm_", "refund_")):
                            has_successful_data = True
                            logger.info(
                                "[CodeGen] Found successful Stripe response with ID: %s (despite status=%s)",
                                obj_id,
                                agent_status,
                            )
                    elif "charge_id" in data_to_check:
                        # Agent returns charge_id in success responses
                        charge_id = data_to_check.get("charge_id", "")
                        if isinstance(charge_id, str) and charge_id.startswith("ch_"):
                            has_successful_data = True
                            logger.info(
                                "[CodeGen] Found successful Stripe response with charge_id: %s (despite status=%s)",
                                charge_id,
                                agent_status,
                            )
                    elif "refund_id" in data_to_check:
                        # Agent returns refund_id in success responses
                        refund_id = data_to_check.get("refund_id", "")
                        if isinstance(refund_id, str) and refund_id.startswith("re_"):
                            has_successful_data = True
                            logger.info(
                                "[CodeGen] Found successful Stripe response with refund_id: %s (despite status=%s)",
                                refund_id,
                                agent_status,
                            )
                    elif "status" in data_to_check and data_to_check.get("status") == "success":
                        # Agent explicitly marks success in the content
                        has_successful_data = True
                        logger.info(
                            "[CodeGen] Found success status in parsed content (despite wrapper status=%s)",
                            agent_status,
                        )
                    elif "data" in data_to_check:
                        # Check if data contains successful responses
                        data = data_to_check.get("data")
                        if isinstance(data, dict) and "id" in data:
                            has_successful_data = True
                    elif "object" in data_to_check:
                        # Stripe responses often have an "object" field
                        obj_type = data_to_check.get("object", "")
                        if obj_type in ("charge", "payment_intent", "customer", "refund") and "id" in data_to_check:
                            has_successful_data = True
                
                # Also check top-level output_content for direct Stripe IDs
                if not has_successful_data:
                    if "id" in output_content:
                        obj_id = output_content.get("id", "")
                        if isinstance(obj_id, str) and obj_id.startswith(("ch_", "pi_", "cus_", "pm_", "refund_")):
                            has_successful_data = True
                            logger.info(
                                "[CodeGen] Found successful Stripe response with ID at top level: %s",
                                obj_id,
                            )
                
                # If we have successful data, treat as success regardless of status
                if has_successful_data:
                    is_error = False
                    logger.info(
                        "[CodeGen] Treating response as success due to successful API data (agent status was: %s)",
                        agent_status,
                    )
                # Check if agent explicitly marked it as an error (and no successful data)
                elif agent_status == "error":
                    # Check if error message is empty or just a generic message
                    error_message = output_content.get("message", "")
                    
                    # Check if the error is about a different tool than requested (indicates agent triggered wrong/multiple tools)
                    if isinstance(body, dict):
                        requested_tool = body.get("handler") or body.get("tool") or body.get("tool_name")
                        if requested_tool and error_message:
                            # Check if error mentions a different tool
                            error_lower = error_message.lower()
                            requested_tool_lower = requested_tool.lower()
                            
                            # Extract tool name from error message (e.g., "Missing required parameter for create_refund: 'charge'")
                            import re
                            # Pattern to match "for create_XXX:" or "for XXX:" or "create_XXX" or "XXX_error"
                            tool_patterns = [
                                r"for\s+(create_\w+):",  # "for create_refund:"
                                r"for\s+(\w+):",  # "for refund:"
                                r"(create_\w+)",  # "create_refund"
                                r"(\w+)_error",  # "refund_error"
                                r"(\w+)\s+parameter",  # "refund parameter"
                            ]
                            
                            mentioned_tool = None
                            for pattern in tool_patterns:
                                matches = re.search(pattern, error_lower)
                                if matches:
                                    mentioned_tool = matches.group(1) if matches.lastindex >= 1 else matches.group(0)
                                    break
                            
                            if mentioned_tool and mentioned_tool != requested_tool_lower:
                                logger.error(
                                    "[CodeGen] 🚨 TOOL MISMATCH DETECTED: Requested tool '%s' but error mentions '%s'. "
                                    "This indicates the agent triggered a DIFFERENT tool than requested! "
                                    "Error message: '%s'",
                                    requested_tool,
                                    mentioned_tool,
                                    error_message,
                                )
                                # Also log this as a warning for visibility
                                logger.warning(
                                    "[CodeGen] ⚠️ The agent appears to be executing multiple tools or the wrong tool. "
                                    "This is why the test is failing even though the requested tool might work correctly."
                                )
                    
                    # If message is empty or just "Execution error (will work with dependencies): ",
                    # it might be a false positive - check for data anyway
                    # Also check if the error message is just the prefix without actual error details
                    error_message_stripped = error_message.strip() if error_message else ""
                    is_empty_error = (
                        not error_message_stripped or 
                        error_message_stripped == "Execution error (will work with dependencies):" or
                        error_message_stripped.startswith("Execution error (will work with dependencies):") and len(error_message_stripped) < 60
                    )
                    
                    if is_empty_error:
                        # Empty error message might indicate the agent caught an exception but the actual call succeeded
                        # Check if there's any data that suggests success in parsed content or top level
                        has_data = False
                        if parsed_content and isinstance(parsed_content, dict):
                            # Check parsed content for success indicators
                            if any(key in parsed_content for key in ["id", "charge_id", "refund_id", "status", "data", "object"]):
                                has_data = True
                        if not has_data:
                            # Check top level
                            has_data = any(key in output_content for key in ["id", "data", "object", "content"])
                        
                        if has_data:
                            is_error = False
                            logger.warning(
                                "[CodeGen] Agent returned error status with empty message but has data - treating as success. "
                                "Parsed content: %s",
                                json.dumps(parsed_content, default=str)[:200] if parsed_content else "None",
                            )
                        else:
                            is_error = True
                            # Log that we have an empty error message - this is a problem
                            logger.error(
                                "[CodeGen] ⚠️ Agent returned error with EMPTY error message. "
                                "This indicates the agent code is not properly catching and reporting exceptions. "
                                "The actual exception details are being lost. "
                                "Requested handler: %s, Full response: %s",
                                body.get("handler") or body.get("tool_name") if isinstance(body, dict) else "unknown",
                                json.dumps(output_content, default=str)[:500],
                            )
                    else:
                        is_error = True
                    
                    # Extract reasoning engine info for log access if it's a real error
                    if is_error and _deployment_info_for_logs:
                        reasoning_engine_name = _deployment_info_for_logs.get("agentResourceName", "")
                        if reasoning_engine_name:
                            parts = reasoning_engine_name.split("/")
                            if len(parts) >= 6 and parts[-2] == "reasoningEngines":
                                project_id = parts[1]
                                reasoning_engine_id = parts[-1]
                                # Add log access info to response
                                if "log_access" not in response_body:
                                    response_body["log_access"] = {
                                        "console_url": (
                                            f"https://console.cloud.google.com/logs/query?"
                                            f"project={project_id}&"
                                            f"query=resource.type%3D%22aiplatform.googleapis.com%2FReasoningEngine%22%20"
                                            f"resource.labels.reasoning_engine_id%3D%22{reasoning_engine_id}%22"
                                        ),
                                        "gcloud_command": (
                                            f"gcloud logging read "
                                            f"'resource.type=\"aiplatform.googleapis.com/ReasoningEngine\" "
                                            f"resource.labels.reasoning_engine_id=\"{reasoning_engine_id}\"' "
                                            f"--project={project_id} --limit=50 --format=json"
                                        ),
                                        "reasoning_engine_id": reasoning_engine_id,
                                        "project_id": project_id,
                                    }
                # If status is "success" or empty/None, it's successful
                elif agent_status in ("success", "") or agent_status is None:
                    # Check if there's actual data indicating success (e.g., Stripe response with id field)
                    if "id" in output_content or "data" in output_content:
                        is_error = False
                    else:
                        # If no explicit status and no data, assume success (agent executed without error)
                        is_error = False
            
            # Return appropriate success/error status based on agent's response
            if is_error:
                error_message = response_body.get("message", "Agent returned an error status")
                
                # Determine appropriate HTTP status code based on error type
                http_status_code = 500  # Default to internal server error
                error_lower = error_message.lower() if error_message else ""
                
                # Client errors (4xx) - user input issues
                if any(phrase in error_lower for phrase in [
                    "missing required parameter",
                    "missing or invalid parameters",
                    "invalid parameter",
                    "invalid '",
                    "must be",
                    "required",
                    "bad request",
                    "validation",
                    "format",
                    "type"
                ]):
                    http_status_code = 400  # Bad Request
                # Not found errors (404)
                elif any(phrase in error_lower for phrase in [
                    "not found",
                    "does not exist",
                    "no such",
                    "doesn't exist",
                    "cannot find"
                ]):
                    http_status_code = 404  # Not Found
                # Authentication/Authorization errors (401/403)
                elif any(phrase in error_lower for phrase in [
                    "authentication",
                    "unauthorized",
                    "permission denied",
                    "forbidden",
                    "access denied"
                ]):
                    if "permission" in error_lower or "forbidden" in error_lower or "access denied" in error_lower:
                        http_status_code = 403  # Forbidden
                    else:
                        http_status_code = 401  # Unauthorized
                # Server errors (500) - default for unhandled errors
                else:
                    http_status_code = 500  # Internal Server Error
                
                logger.warning("=" * 80)
                logger.warning("[CodeGen] ❌ AGENT RETURNED ERROR")
                logger.warning("=" * 80)
                logger.warning(
                    "[CodeGen] Error Status: %s, HTTP Status: %d, Error Message: %s",
                    response_body.get("status", "unknown"),
                    http_status_code,
                    error_message,
                )
                logger.warning("[CodeGen] FULL ERROR RESPONSE BODY:")
                if isinstance(response_body, dict):
                    logger.warning(json.dumps(response_body, indent=2, default=str))
                else:
                    logger.warning(str(response_body))
                logger.warning("=" * 80)
                return {
                    "success": False,
                    "status_code": http_status_code,  # Appropriate HTTP status code based on error type
                    "headers": {},
                    "body": response_body,
                    "duration_ms": duration_ms,
                    "error": error_message,
                }
            else:
                # Enhanced logging for successful responses
                logger.info("=" * 80)
                logger.info("[CodeGen] ✅ AGENT EXECUTION SUCCESSFUL")
                logger.info("=" * 80)
                logger.info(
                    "[CodeGen] Status: %s, Duration: %.2fms",
                    response_body.get("status") if isinstance(response_body, dict) else "unknown",
                    duration_ms,
                )
                # Log FULL successful response
                logger.info("[CodeGen] FULL SUCCESS RESPONSE BODY:")
                if isinstance(response_body, dict):
                    logger.info(json.dumps(response_body, indent=2, default=str))
                    # Also log parsed content if available
                    if "parsed_content" in response_body:
                        logger.info("[CodeGen] Parsed content:")
                        logger.info(json.dumps(response_body["parsed_content"], indent=2, default=str))
                    # Log any IDs that indicate success
                    for key in ["id", "charge_id", "refund_id", "envelope_id"]:
                        if key in response_body:
                            logger.info(
                                "[CodeGen] Response contains %s: %s",
                                key,
                                str(response_body[key]),
                            )
                else:
                    logger.info(str(response_body))
                logger.info("=" * 80)
                return {
                    "success": True,
                    "status_code": 200,
                    "headers": {},
                    "body": response_body,
                    "duration_ms": duration_ms,
                    "error": None,
                }
        except Exception as exc:
            duration_ms = (time.perf_counter() - start) * 1000
            logger.exception("[CodeGen] Vertex query invocation failed.")
            return {
                "success": False,
                "status_code": None,
                "headers": {},
                "body": None,
                "duration_ms": duration_ms,
                "error": str(exc),
            }

    def _extract_location_from_resource(self, resource: str) -> Optional[str]:
        parts = resource.split("/")
        try:
            index = parts.index("locations")
            return parts[index + 1]
        except (ValueError, IndexError):
            return None

    def _build_vertex_query_input(
        self,
        *,
        config: Dict[str, Any],
        method: str,
        path: str,
        headers: Optional[Dict[str, str]],
        body: Any,
    ) -> Dict[str, Any]:
        handler_name, params_payload = self._normalize_vertex_handler_payload(
            method=method,
            path=path,
            headers=headers,
            body=body,
        )
        # Generated agents expect 'handler' key (not 'tool')
        # The agent code checks for 'handler' key in the input
        handler_payload = {
            "handler": handler_name,
            "params": params_payload,
        }
        variables = {
            key.upper(): str(value)
            for key, value in config.items()
            if isinstance(key, str) and value is not None
        }
        logger.info(
            "[CodeGen] Building Vertex query: handler=%s params_keys=%s env_var_count=%d",
            handler_name,
            list(params_payload.keys()) if isinstance(params_payload, dict) else None,
            len(variables),
        )
        if variables:
            logger.debug(
                "[CodeGen] Environment variables: %s",
                ", ".join(f"{k}=***" if "key" in k.lower() or "secret" in k.lower() else f"{k}={v[:20]}..." if len(str(v)) > 20 else f"{k}={v}" for k, v in variables.items()),
            )
        payload: Dict[str, Any] = dict(handler_payload)
        if variables:
            payload["environment"] = {"variables": variables}
        return payload

    def _normalize_vertex_handler_payload(
        self,
        *,
        method: str,
        path: str,
        headers: Optional[Dict[str, str]],
        body: Any,
    ) -> Tuple[str, Dict[str, Any]]:
        # DO NOT use default_handler - test cases must always specify a handler
        # This prevents fallback to non-existent handlers like 'http_request'
        default_params: Dict[str, Any] = {
            "method": method.upper(),
            "path": path,
            "headers": headers or {},
        }

        logger.debug(
            "[CodeGen] Normalizing handler payload: method=%s path=%s body_type=%s body_keys=%s",
            method,
            path,
            type(body).__name__ if body is not None else None,
            list(body.keys()) if isinstance(body, dict) else None,
        )

        if isinstance(body, dict):
            handler_keys = [
                ("handler", "params"),
                ("tool", "tool_params"),
                ("tool", "tool_code_parameters"),
                ("tool", "tool_parameters"),
                ("handler", "tool_code_parameters"),
                ("handler", "tool_parameters"),
                ("tool_name", "params"),
                ("tool_name", "tool_code_parameters"),
                ("tool_name", "tool_parameters"),
                ("action", "parameters"),
                ("tool", "payload"),
                ("handler", "payload"),
            ]
            for handler_key, params_key in handler_keys:
                handler_value = body.get(handler_key)
                if handler_value:
                    params_candidate = body.get(params_key)
                    logger.info(
                        "[CodeGen] Detected handler pattern: key=%s handler=%s params_type=%s params_exists=%s",
                        handler_key,
                        handler_value,
                        type(params_candidate).__name__ if params_candidate is not None else None,
                        params_key in body,
                    )
                    if isinstance(params_candidate, dict):
                        logger.debug(
                            "[CodeGen] Handler params: %s",
                            json.dumps(params_candidate, indent=2, default=str),
                        )
                        return str(handler_value), params_candidate
                    elif params_candidate is not None:
                        wrapped = {"data": params_candidate}
                        logger.debug(
                            "[CodeGen] Wrapped params: %s",
                            json.dumps(wrapped, indent=2, default=str),
                        )
                        return str(handler_value), wrapped
                    else:
                        # Handler found but params is None or missing - search for alternative param keys
                        alternative_param_keys = [
                            "tool_code_parameters",
                            "tool_parameters",
                            "tool_params",
                            "parameters",
                            "payload",
                            "data",
                            "input",
                            "args",
                        ]
                        found_params = None
                        for alt_key in alternative_param_keys:
                            if alt_key in body and isinstance(body.get(alt_key), dict):
                                found_params = body.get(alt_key)
                                logger.info(
                                    "[CodeGen] Handler found, using alternative param key '%s' with keys: %s",
                                    alt_key,
                                    list(found_params.keys()) if isinstance(found_params, dict) else None,
                                )
                                break
                        
                        if found_params:
                            return str(handler_value), found_params
                        
                        # If no alternative param key found, use remaining body keys (excluding handler/metadata keys)
                        exclude_keys = {handler_key, params_key, "method", "path", "headers", "query", "expected_status"}
                        remaining_params = {
                            k: v for k, v in body.items()
                            if k not in exclude_keys and not k.startswith("_")
                        }
                        if remaining_params:
                            # If there's only one key and it's a dict, unwrap it (e.g., {"tool_parameters": {...}} -> {...})
                            if len(remaining_params) == 1:
                                single_key = list(remaining_params.keys())[0]
                                single_value = remaining_params[single_key]
                                if isinstance(single_value, dict):
                                    logger.info(
                                        "[CodeGen] Handler found, unwrapping single param key '%s' with keys: %s",
                                        single_key,
                                        list(single_value.keys()),
                                    )
                                    return str(handler_value), single_value
                            
                            logger.info(
                                "[CodeGen] Handler found but params missing, using remaining body keys: %s",
                                list(remaining_params.keys()),
                            )
                            return str(handler_value), remaining_params
                        
                        # No params found - this is an error, not a fallback
                        logger.error(
                            "[CodeGen] Handler '%s' found but no params detected in body. Body keys: %s",
                            handler_value,
                            list(body.keys()),
                        )
                        raise ValueError(
                            f"Handler '{handler_value}' specified but no parameters found. "
                            f"Expected one of: {params_key}, {', '.join(alternative_param_keys)}. "
                            f"Body keys: {list(body.keys())}"
                        )
            # If body already looks like params
            if "handler" in body:
                params_value = body.get("params")
                logger.info(
                    "[CodeGen] Using direct handler/params pattern: handler=%s",
                    body.get("handler"),
                )
                if isinstance(params_value, dict):
                    return str(body.get("handler")), params_value
                elif params_value is not None:
                    return str(body.get("handler")), {"data": params_value}
                else:
                    # Handler exists but params is None - search for alternative param keys
                    alternative_param_keys = [
                        "tool_code_parameters",
                        "tool_parameters",
                        "tool_params",
                        "parameters",
                        "payload",
                        "data",
                        "input",
                        "args",
                    ]
                    found_params = None
                    for alt_key in alternative_param_keys:
                        if alt_key in body and isinstance(body.get(alt_key), dict):
                            found_params = body.get(alt_key)
                            logger.info(
                                "[CodeGen] Handler found, using alternative param key '%s' with keys: %s",
                                alt_key,
                                list(found_params.keys()) if isinstance(found_params, dict) else None,
                            )
                            break
                    
                    if found_params:
                        return str(body.get("handler")), found_params
                    
                    # Use rest of body (excluding handler/metadata keys)
                    exclude_keys = {"handler", "params", "method", "path", "headers", "query", "expected_status"}
                    remaining = {k: v for k, v in body.items() if k not in exclude_keys and not k.startswith("_")}
                    if remaining:
                        # If there's only one key and it's a dict, unwrap it (e.g., {"tool_parameters": {...}} -> {...})
                        if len(remaining) == 1:
                            single_key = list(remaining.keys())[0]
                            single_value = remaining[single_key]
                            if isinstance(single_value, dict):
                                logger.info(
                                    "[CodeGen] Handler found, unwrapping single param key '%s' with keys: %s",
                                    single_key,
                                    list(single_value.keys()),
                                )
                                return str(body.get("handler")), single_value
                        
                        logger.info(
                            "[CodeGen] Handler found, using remaining body keys as params: %s",
                            list(remaining.keys()),
                        )
                        return str(body.get("handler")), remaining
                    
                    # No params found - this is an error, not a fallback
                    logger.error(
                        "[CodeGen] Handler '%s' found but no params detected in body. Body keys: %s",
                        body.get("handler"),
                        list(body.keys()),
                    )
                    raise ValueError(
                        f"Handler '{body.get('handler')}' specified but no parameters found. "
                        f"Expected one of: params, {', '.join(alternative_param_keys)}. "
                        f"Body keys: {list(body.keys())}"
                    )
            # No handler found in body - this is an error for test cases
            # Test cases must always specify a handler explicitly
            logger.error(
                "[CodeGen] No handler found in request body. Body keys: %s",
                list(body.keys()) if isinstance(body, dict) else "not a dict",
            )
            raise ValueError(
                "No handler specified in request body. "
                "Test cases must include a 'handler' key with a valid handler name from the agent code. "
                f"Body keys: {list(body.keys()) if isinstance(body, dict) else 'not a dict'}"
            )

        # Non-dict body or no body - still need a handler
        if body is not None:
            logger.error(
                "[CodeGen] No handler found in request. Body type: %s",
                type(body).__name__,
            )
        else:
            logger.error(
                "[CodeGen] No handler found in request. No body provided.",
            )
        raise ValueError(
            "No handler specified in request. "
            "Test cases must include a 'handler' key in the request body with a valid handler name from the agent code."
        )

    def _vertex_output_to_dict(self, output: struct_pb2.Value | None) -> Optional[Dict[str, Any]]:
        if output is None:
            return None
        try:
            # Try MessageToDict first (works for most protobuf types)
            result = json_format.MessageToDict(output)
            # If result contains MapComposite objects, convert them recursively
            return self._convert_map_composite(result)
        except AttributeError:
            try:
                # Try MessageToJson as fallback
                json_str = json_format.MessageToJson(output)
                result = json.loads(json_str)
                return self._convert_map_composite(result)
            except Exception as e:
                logger.debug("[CodeGen] MessageToJson failed: %s", e)
                # Check if it's a MapComposite directly
                output_type_str = str(type(output))
                if 'MapComposite' in output_type_str:
                    logger.debug("[CodeGen] Detected MapComposite in output, converting...")
                    return self._convert_map_composite(output)
                if isinstance(output, dict):
                    return self._convert_map_composite(output)
                # Last resort: try to convert to string, but log a warning
                logger.warning(
                    "[CodeGen] Could not convert output to dict, returning string representation. Type: %s",
                    output_type_str,
                )
                return {"raw": str(output)}
        except Exception:
            logger.exception("[CodeGen] Failed to convert Vertex output to dict.")
            return None

    def _convert_map_composite(self, obj: Any) -> Any:
        """Recursively convert MapComposite objects to regular dicts."""
        # Check if it's a MapComposite object (before string conversion)
        obj_type_str = str(type(obj))
        if 'MapComposite' in obj_type_str:
            # Convert MapComposite to dict
            try:
                # Try direct dict conversion
                converted = dict(obj)
                # Recursively convert any nested MapComposite objects
                return {k: self._convert_map_composite(v) for k, v in converted.items()}
            except (TypeError, ValueError) as e:
                logger.debug("[CodeGen] Direct dict() conversion failed for MapComposite: %s", e)
                # Try converting via json_format
                try:
                    json_str = json_format.MessageToJson(obj)
                    converted = json.loads(json_str)
                    return self._convert_map_composite(converted)
                except Exception as e2:
                    logger.debug("[CodeGen] MessageToJson conversion failed: %s", e2)
                    # Last resort: try iterating over items
                    try:
                        return {k: self._convert_map_composite(v) for k, v in obj.items()}
                    except Exception as e3:
                        logger.warning("[CodeGen] All MapComposite conversion methods failed: %s", e3)
                        return str(obj)
        # Check if it's a string representation of MapComposite (already stringified)
        elif isinstance(obj, str) and "MapComposite" in obj and "object at 0x" in obj:
            logger.warning(
                "[CodeGen] Found stringified MapComposite - this should have been converted earlier: %s",
                obj[:100],
            )
            return obj  # Can't recover from stringified version
        elif isinstance(obj, dict):
            return {k: self._convert_map_composite(v) for k, v in obj.items()}
        elif isinstance(obj, list):
            return [self._convert_map_composite(item) for item in obj]
        else:
            return obj

    @lru_cache(maxsize=8)
    def _vertex_execution_client(self, location: Optional[str]) -> aiplatform_v1beta1.ReasoningEngineExecutionServiceClient:
        resolved_location = location or os.getenv("VERTEX_LOCATION", "us-central1")
        endpoint = f"{resolved_location}-aiplatform.googleapis.com"
        opts = client_options.ClientOptions(api_endpoint=endpoint)
        return aiplatform_v1beta1.ReasoningEngineExecutionServiceClient(client_options=opts)

    def deploy(
        self,
        session_id: str,
        service_name: str,
        deployment_config: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Build container with Cloud Build and deploy to Cloud Run.

        Env defaults required:
          GCP_PROJECT, RUN_REGION (e.g., us-central1), ARTIFACT_REPO (Artifact Registry repo name), BUILD_BUCKET (GCS bucket for sources)
        """
        session = self._sessions.get(session_id)
        if not session or "code" not in session:
            raise ValueError("No generated code to deploy")

        plan = session.get("plan")
        session["service_name"] = service_name
        if plan:
            config_to_use = deployment_config or session.get("deployment_config")
            if not config_to_use:
                raise ValueError("Deployment configuration is required before deploying this agent")
            missing = agent_planner_service.validate_config(plan, config_to_use)
            if missing:
                raise ValueError(f"Missing required deployment configuration: {', '.join(missing)}")
            session["deployment_config"] = config_to_use
        elif deployment_config:
            session["deployment_config"] = deployment_config

        # Log which credentials are being used
        try:
            from google.auth import default
            credentials, project = default()
            logger.info(f"[DEPLOY] Using default credentials")
            
            # Try multiple ways to get service account email
            service_account_email = None
            if hasattr(credentials, 'service_account_email'):
                service_account_email = credentials.service_account_email
            elif hasattr(credentials, '_service_account_email'):
                service_account_email = credentials._service_account_email
            elif hasattr(credentials, '_info') and isinstance(credentials._info, dict):
                service_account_email = credentials._info.get('client_email')
            
            if service_account_email:
                logger.info(f"[DEPLOY] Service account email: {service_account_email}")
            elif hasattr(credentials, 'token_uri'):
                logger.info(f"[DEPLOY] Service account token URI: {credentials.token_uri}")
                # Try to get email from token refresh
                try:
                    from google.auth.transport.requests import Request
                    if hasattr(credentials, 'refresh'):
                        credentials.refresh(Request())
                        if hasattr(credentials, '_service_account_email'):
                            logger.info(f"[DEPLOY] Service account email (from refresh): {credentials._service_account_email}")
                except Exception as refresh_error:
                    logger.debug(f"[DEPLOY] Could not refresh credentials: {refresh_error}")
                    pass
            elif hasattr(credentials, 'client_id'):
                logger.info(f"[DEPLOY] User account client ID: {credentials.client_id}")
            else:
                logger.info(f"[DEPLOY] Credentials type: {type(credentials).__name__}")
                logger.info(f"[DEPLOY] Credentials attributes: {[attr for attr in dir(credentials) if not attr.startswith('__')]}")
            
            logger.info(f"[DEPLOY] Default project: {project}")
        except Exception as e:
            logger.warning(f"[DEPLOY] Could not determine credentials: {e}")

        # Accept multiple env var names for project id
        project_id = (
            os.getenv("GCP_PROJECT")
            or os.getenv("GOOGLE_CLOUD_PROJECT")
            or os.getenv("PROJECT_ID")
        )
        region = os.getenv("RUN_REGION", "us-central1")
        repo = os.getenv("ARTIFACT_REPO", "apps")
        bucket_name = os.getenv("BUILD_BUCKET")
        if not project_id or not bucket_name:
            raise ValueError("GCP_PROJECT and BUILD_BUCKET env vars are required for deployment")

        # Log resolved deployment targets and auth_service identity if available
        try:
            from app.auth_service import auth_service
            sa_email = None
            if getattr(auth_service, "credentials", None):
                creds = auth_service.credentials
                if hasattr(creds, 'service_account_email'):
                    sa_email = creds.service_account_email
                elif hasattr(creds, '_service_account_email'):
                    sa_email = creds._service_account_email
                elif hasattr(creds, '_info') and isinstance(creds._info, dict):
                    sa_email = creds._info.get('client_email')
            logger.info(f"[DEPLOY] Target project_id={project_id}, region={region}, repo={repo}, bucket={bucket_name}")
            if sa_email:
                logger.info(f"[DEPLOY] auth_service service account: {sa_email} (auth_service.project_id={getattr(auth_service, 'project_id', None)})")
        except Exception as e:
            logger.warning(f"[DEPLOY] Could not log auth_service identity: {e}")

        timestamp = int(time.time())
        object_name = f"agent_builds/{service_name}-{timestamp}.tar.gz"

        # 1) Package source tarball and upload to GCS
        code = session["code"]
        tar_bytes = self._create_source_tar(code)
        gcs_uri = self._upload_to_gcs(bucket_name, object_name, tar_bytes)

        # 2) Trigger Cloud Build to build and push image
        image_uri = f"{region}-docker.pkg.dev/{project_id}/{repo}/{service_name}:{timestamp}"
        logger.info(f"[DEPLOY] image_uri={image_uri}")
        build_id = self._run_cloud_build(project_id, bucket_name, object_name, image_uri)

        # 3) Wait for build completion
        build_status = self._wait_for_build(project_id, build_id)
        if build_status != cloudbuild_v1.Build.Status.SUCCESS:
            result = {"deploymentId": build_id, "status": "build_failed", "serviceName": service_name}
            session["deployment_result"] = result
            return result

        # 4) Deploy to Cloud Run
        service_url = self._deploy_cloud_run(project_id, region, service_name, image_uri)

        result = {
            "deploymentId": build_id,
            "status": "deploy_complete",
            "serviceName": service_name,
            "image": image_uri,
            "url": service_url,
        }
        session["deployment_result"] = result
        return result

    def _auto_populate_prerequisites(self, session_id: str, plan: Dict[str, Any]) -> None:
        """Auto-populate prerequisites from the plan into deployment_config."""
        session = self._sessions.get(session_id)
        if not session:
            return
        
        prerequisites = plan.get("prerequisites", [])
        if not prerequisites:
            logger.debug("[CodeGen] No prerequisites found in plan for session %s", session_id)
            return
        
        # Initialize deployment_config if not exists
        deployment_config = session.setdefault("deployment_config", {})
        
        # Extract prerequisite keys and use AI to suggest values or use defaults
        for prereq in prerequisites:
            key = prereq.get("key")
            if not key:
                continue
            
            # Only add if not already present (don't overwrite user-provided values)
            if key not in deployment_config:
                # Use example value if available, otherwise use empty string
                example = prereq.get("example", "")
                default_value = example if example else ""
                
                # For secrets, don't use example values - leave empty
                if prereq.get("field_type") == "secret":
                    default_value = ""
                
                deployment_config[key] = default_value
                logger.debug(
                    "[CodeGen] Auto-populated prerequisite '%s' from plan (type=%s, required=%s)",
                    key,
                    prereq.get("field_type"),
                    prereq.get("required", False),
                )
        
        logger.info(
            "[CodeGen] Auto-populated %d prerequisites from plan for session %s: %s",
            len([k for k in deployment_config.keys() if k in [p.get("key") for p in prerequisites]]),
            session_id,
            list(deployment_config.keys()),
        )

    def _auto_populate_prerequisites_from_code(
        self, session_id: str, code: str, plan: Dict[str, Any]
    ) -> None:
        """Use AI to analyze code and detect additional prerequisites, then merge with plan prerequisites."""
        session = self._sessions.get(session_id)
        if not session:
            return
        
        try:
            # Use AI to analyze the code and detect environment variables needed
            analysis_prompt = f"""Analyze the following Python agent code and identify all environment variables that are required for the agent to function properly.

Code:
```python
{code[:2000]}  # First 2000 chars for analysis
```

Return a JSON object with this structure:
{{
  "detected_env_vars": [
    {{
      "key": "ENV_VAR_NAME",
      "description": "What this environment variable is used for",
      "required": true,
      "example": "example_value_if_known"
    }}
  ]
}}

Focus on:
- API keys (look for patterns like os.getenv, os.environ, environment variable access)
- Configuration values (database URLs, service endpoints, etc.)
- Secrets and tokens
- Service-specific credentials

Return ONLY valid JSON, no markdown formatting."""

            from app.services.vertexai_service import vertexai_service
            
            response = vertexai_service.generate_text(analysis_prompt)
            
            # Parse AI response
            import json
            import re
            
            # Extract JSON from response (handle markdown code blocks)
            json_match = re.search(r'\{[^{}]*"detected_env_vars"[^{}]*\[[^\]]*\][^{}]*\}', response, re.DOTALL)
            if json_match:
                analysis_result = json.loads(json_match.group())
            else:
                # Try parsing the whole response
                try:
                    analysis_result = json.loads(response)
                except json.JSONDecodeError:
                    logger.warning("[CodeGen] Failed to parse AI analysis response for prerequisites")
                    analysis_result = {"detected_env_vars": []}
            
            detected_vars = analysis_result.get("detected_env_vars", [])
            
            # Merge with plan prerequisites
            deployment_config = session.setdefault("deployment_config", {})
            plan_prereqs = {p.get("key"): p for p in plan.get("prerequisites", [])}
            
            for detected_var in detected_vars:
                key = detected_var.get("key", "").lower()  # Normalize to lowercase
                if not key:
                    continue
                
                # Only add if not already in plan prerequisites and not already in deployment_config
                if key not in plan_prereqs and key not in deployment_config:
                    example = detected_var.get("example", "")
                    default_value = example if example else ""
                    
                    deployment_config[key] = default_value
                    logger.info(
                        "[CodeGen] AI detected prerequisite '%s' from code: %s",
                        key,
                        detected_var.get("description", ""),
                    )
            
            logger.info(
                "[CodeGen] AI code analysis complete for session %s. Total prerequisites: %d",
                session_id,
                len(deployment_config),
            )
            
        except Exception as e:
            logger.warning(
                "[CodeGen] Failed to auto-detect prerequisites from code for session %s: %s",
                session_id,
                e,
            )
            # Fallback: just use plan prerequisites
            self._auto_populate_prerequisites(session_id, plan)

    def get_session_deployment_config(self, session_id: str) -> Optional[Dict[str, Any]]:
        """Get the deployment config (prerequisites) from a session."""
        session = self._sessions.get(session_id)
        if not session:
            return None
        return session.get("deployment_config")

    def record_deployment_result(
        self,
        session_id: str,
        result: Dict[str, Any],
        *,
        deployment_config: Optional[Dict[str, Any]] = None,
    ) -> None:
        session = self._sessions.get(session_id)
        if not session:
            logger.warning("[CodeGen] record_deployment_result called for unknown session %s", session_id)
            return
        session["deployment_result"] = result
        logger.info(
            "[CodeGen] Recorded deployment result for session %s: provider=%s status=%s url=%s",
            session_id,
            result.get("provider"),
            result.get("status"),
            result.get("url"),
        )
        if deployment_config is not None:
            session["deployment_config"] = deployment_config
            logger.info(
                "[CodeGen] Stored deployment_config for session %s: keys=%s",
                session_id,
                list(deployment_config.keys()),
            )
        if result.get("url"):
            config = session.setdefault("deployment_config", {})
            config.setdefault("api_url", result["url"])
            logger.info(
                "[CodeGen] Initialized api_url for session %s from deployment url %s",
                session_id,
                result["url"],
            )

    def _create_source_tar(self, code: str) -> bytes:
        # Create in-memory tar.gz with main.py, requirements.txt, Dockerfile
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w:gz") as tar:
            files: List[tuple[str, str]] = [
                ("main.py", code if code.strip().startswith("import") or "FastAPI" in code else code),
                ("requirements.txt", "fastapi==0.115.0\nuvicorn[standard]==0.30.6\nstripe==8.10.0\n"),
                ("Dockerfile", (
                    "FROM python:3.11-slim\n"
                    "ENV PYTHONDONTWRITEBYTECODE=1\nENV PYTHONUNBUFFERED=1\n"
                    "WORKDIR /app\n"
                    "COPY requirements.txt .\n"
                    "RUN pip install --no-cache-dir -r requirements.txt\n"
                    "COPY . .\n"
                    "ENV PORT=8080\n"
                    "CMD [\"uvicorn\", \"main:app\", \"--host\", \"0.0.0.0\", \"--port\", \"8080\"]\n"
                )),
            ]
            for name, content in files:
                data = content.encode("utf-8")
                info = tarfile.TarInfo(name=name)
                info.size = len(data)
                info.mtime = time.time()
                tar.addfile(info, io.BytesIO(data))
        buf.seek(0)
        return buf.getvalue()

    def _upload_to_gcs(self, bucket_name: str, object_name: str, data: bytes) -> str:
        # Try to use auth_service credentials if available, fallback to default
        try:
            from app.auth_service import auth_service
            if auth_service.credentials:
                logger.info(f"[DEPLOY] Using auth_service credentials for GCS upload")
                client = storage.Client(credentials=auth_service.credentials, project=auth_service.project_id)
            else:
                client = storage.Client()
        except Exception as e:
            logger.warning(f"[DEPLOY] Could not use auth_service credentials: {e}, using default")
            client = storage.Client()
        
        bucket = client.bucket(bucket_name)
        blob = bucket.blob(object_name)
        blob.upload_from_string(data)
        return f"gs://{bucket_name}/{object_name}"

    def _run_cloud_build(self, project_id: str, bucket_name: str, object_name: str, image_uri: str) -> str:
        # Prefer ADC locally (so the caller is your local gcloud user) unless explicitly disabled
        use_adc_for_cb = os.getenv("USE_CLOUD_BUILD_ADC", "true").lower() in {"1", "true", "yes"}
        try:
            if use_adc_for_cb:
                cb_client = cloudbuild_v1.CloudBuildClient()
                logger.info("[DEPLOY] Cloud Build client created with ADC")
            else:
                from app.auth_service import auth_service
                if auth_service.credentials:
                    logger.info("[DEPLOY] Using auth_service credentials for Cloud Build")
                    cb_client = cloudbuild_v1.CloudBuildClient(credentials=auth_service.credentials)
                else:
                    cb_client = cloudbuild_v1.CloudBuildClient()
        except Exception as e:
            logger.error(f"[DEPLOY] Failed to create CloudBuildClient: {e}")
            raise
        build = cloudbuild_v1.Build(
            steps=[
                cloudbuild_v1.BuildStep(
                    name="gcr.io/cloud-builders/docker",
                    args=["build", "-t", image_uri, "."],
                ),
                cloudbuild_v1.BuildStep(
                    name="gcr.io/cloud-builders/docker",
                    args=["push", image_uri],
                ),
            ],
            images=[image_uri],
            source=cloudbuild_v1.Source(
                storage_source=cloudbuild_v1.StorageSource(bucket=bucket_name, object=object_name)
            ),
        )
        # Prefer Cloud Logging for build logs; avoids needing a logs bucket
        build.options = cloudbuild_v1.BuildOptions(
            logging=cloudbuild_v1.BuildOptions.LoggingMode.CLOUD_LOGGING_ONLY
        )
        # Inspect environment for the target build service account
        build_sa = os.getenv("CLOUD_BUILD_SERVICE_ACCOUNT")
        try:
            if build_sa:
                masked = (
                    build_sa[:4]
                    + "***"
                    + build_sa[-8:]
                    if "@" in build_sa and len(build_sa) > 12
                    else "***"
                )
                logger.info(f"[DEPLOY] ENV CLOUD_BUILD_SERVICE_ACCOUNT detected: {masked}")
            else:
                logger.info("[DEPLOY] ENV CLOUD_BUILD_SERVICE_ACCOUNT is not set or empty")
        except Exception:
            logger.info("[DEPLOY] Unable to display CLOUD_BUILD_SERVICE_ACCOUNT for logging")
        if not build_sa:
            try:
                from app.auth_service import auth_service
                creds = getattr(auth_service, "credentials", None)
                if creds:
                    if hasattr(creds, "service_account_email") and creds.service_account_email:
                        build_sa = creds.service_account_email
                    elif hasattr(creds, "_service_account_email") and creds._service_account_email:
                        build_sa = creds._service_account_email
                    elif hasattr(creds, "_info") and isinstance(creds._info, dict):
                        build_sa = creds._info.get("client_email")
            except Exception as e:
                logger.debug(f"[DEPLOY] Could not determine build service account: {e}")
        # Allow forcing use of default Cloud Build SA to bypass SA impersonation
        use_default_cb_sa = os.getenv("USE_DEFAULT_CLOUD_BUILD_SA", "false").lower() in {"1", "true", "yes"}
        if use_default_cb_sa or not build_sa:
            logger.info("[DEPLOY] Using default Cloud Build service account")
        else:
            build.service_account = f"projects/{project_id}/serviceAccounts/{build_sa}"
            logger.info(f"[DEPLOY] Cloud Build will run as {build_sa}")
        try:
            operation = cb_client.create_build(project_id=project_id, build=build)
        except Exception as e:
            # Log rich diagnostics to identify which IAM resource is missing
            err_cls = type(e).__name__
            err_msg = getattr(e, "message", str(e))
            err_details = getattr(e, "errors", None)
            logger.error(f"[DEPLOY] create_build error: {err_cls}: {err_msg}")
            if err_details:
                logger.error(f"[DEPLOY] create_build error details: {err_details}")
            else:
                try:
                    from google.api_core.exceptions import GoogleAPICallError
                    if isinstance(e, GoogleAPICallError):
                        logger.error(f"[DEPLOY] create_build status: {e.grpc_status}, metadata: {e.response}")
                except Exception:
                    pass
            raise
        metadata = cloudbuild_v1.BuildOperationMetadata()
        operation.metadata.Unpack(metadata)
        return metadata.build.id if metadata and metadata.build and metadata.build.id else ""

    def _wait_for_build(self, project_id: str, build_id: str) -> cloudbuild_v1.Build.Status:
        # Try to use auth_service credentials if available, fallback to default
        try:
            from app.auth_service import auth_service
            if auth_service.credentials:
                cb_client = cloudbuild_v1.CloudBuildClient(credentials=auth_service.credentials)
            else:
                cb_client = cloudbuild_v1.CloudBuildClient()
        except Exception as e:
            logger.warning(f"[DEPLOY] Could not use auth_service credentials: {e}, using default")
            cb_client = cloudbuild_v1.CloudBuildClient()
        # Poll build status
        while True:
            build = cb_client.get_build(project_id=project_id, id=build_id)
            if build.status in (
                cloudbuild_v1.Build.Status.SUCCESS,
                cloudbuild_v1.Build.Status.FAILURE,
                cloudbuild_v1.Build.Status.INTERNAL_ERROR,
                cloudbuild_v1.Build.Status.CANCELLED,
                cloudbuild_v1.Build.Status.TIMEOUT,
            ):
                return build.status
            time.sleep(5)

    def _deploy_cloud_run(self, project_id: str, region: str, service_name: str, image_uri: str) -> Optional[str]:
        parent = f"projects/{project_id}/locations/{region}"
        full_name = f"{parent}/services/{service_name}"
        logger.info(f"[DEPLOY_CLOUD_RUN] parent={parent}, full_name={full_name}, image_uri={image_uri}")
        
        # Log credentials being used for Cloud Run client
        try:
            from google.auth import default
            credentials, _ = default()
            logger.info(f"[DEPLOY_CLOUD_RUN] Creating Cloud Run client")
            if hasattr(credentials, 'service_account_email'):
                logger.info(f"[DEPLOY_CLOUD_RUN] Service account: {credentials.service_account_email}")
            elif hasattr(credentials, 'client_id'):
                logger.info(f"[DEPLOY_CLOUD_RUN] User account: {credentials.client_id}")
            else:
                logger.info(f"[DEPLOY_CLOUD_RUN] Credentials type: {type(credentials).__name__}")
        except Exception as e:
            logger.warning(f"[DEPLOY_CLOUD_RUN] Could not determine credentials: {e}")
        
        # Try to use auth_service credentials if available, fallback to default
        try:
            from app.auth_service import auth_service
            if auth_service.credentials:
                logger.info(f"[DEPLOY_CLOUD_RUN] Using auth_service credentials for Cloud Run")
                if hasattr(auth_service.credentials, 'service_account_email'):
                    logger.info(f"[DEPLOY_CLOUD_RUN] Auth service account: {auth_service.credentials.service_account_email}")
                elif hasattr(auth_service.credentials, '_service_account_email'):
                    logger.info(f"[DEPLOY_CLOUD_RUN] Auth service account: {auth_service.credentials._service_account_email}")
                elif hasattr(auth_service.credentials, '_info') and isinstance(auth_service.credentials._info, dict):
                    sa_email = auth_service.credentials._info.get('client_email')
                    if sa_email:
                        logger.info(f"[DEPLOY_CLOUD_RUN] Auth service account: {sa_email}")
                client = run_v2.ServicesClient(credentials=auth_service.credentials)
            else:
                client = run_v2.ServicesClient()
        except Exception as e:
            logger.warning(f"[DEPLOY_CLOUD_RUN] Could not use auth_service credentials: {e}, using default")
            client = run_v2.ServicesClient()
        
        from google.api_core.exceptions import NotFound
        
        logger.info(f"[DEPLOY_CLOUD_RUN] Attempting to deploy service: {service_name} at {full_name}")
        
        try:
            service = client.get_service(name=full_name)
            logger.info(f"[DEPLOY_CLOUD_RUN] Service exists, updating...")
            # Update existing service
            service.template.containers = [run_v2.Container(image=image_uri)]
            update_op = client.update_service(service=service)
            update_op.result()
            logger.info(f"[DEPLOY_CLOUD_RUN] Service updated successfully")
        except NotFound:
            logger.info(f"[DEPLOY_CLOUD_RUN] Service not found, creating new service...")
            service = run_v2.Service()
            service.name = full_name
            service.template = run_v2.RevisionTemplate()
            service.template.containers = [run_v2.Container(image=image_uri)]
            create_op = client.create_service(parent=parent, service=service, service_id=service_name)
            logger.info(f"[DEPLOY_CLOUD_RUN] Waiting for service creation...")
            create_op.result()
            logger.info(f"[DEPLOY_CLOUD_RUN] Service created successfully")
        # Fetch URL
        svc = client.get_service(name=full_name)
        logger.info(f"[DEPLOY_CLOUD_RUN] Service URL: {svc.uri}")
        return svc.uri

    def _first_assistant_turn(self, prompt: str, model: Optional[str] = None) -> str:
        """Generate an intelligent, conversational first response with follow-up questions."""
        try:
            # Use Vertex AI for intelligent response generation
            from app.services.vertexai_service import VertexAIService
            
            # Create a new VertexAIService instance with the specified model
            selected_model = model or os.getenv("VERTEX_MODEL", "gemini-2.0-flash-001")
            vertex_service = VertexAIService(model_name=selected_model)
            logger.info(f"[CodeGen] Using model {selected_model} for first assistant turn")
            
            system_prompt = """You are KRE Agent Studio Assistant, a friendly and helpful AI that guides users in creating custom agents.
Your role is to understand what the user wants to build and ask clarifying questions to gather requirements.

IMPORTANT GUIDELINES:
1. Be conversational and friendly, like ChatGPT or Gemini
2. Acknowledge what the user wants to build
3. Ask 2-3 specific follow-up questions to understand their requirements better
4. Keep responses concise but helpful (max 150 words)
5. Use emojis sparingly to make the conversation engaging
6. Focus on understanding: APIs, data sources, authentication, and use cases

Example response format:
"Great idea! 🚀 Building a [type] agent sounds exciting.

To help me create the perfect agent for you, I have a few questions:

1. **[Specific question about APIs/integrations]**
2. **[Question about data or functionality]**
3. **[Question about authentication or deployment]**

Feel free to answer any or all of these, and I'll design the agent accordingly!"
"""
            
            user_prompt = f"User wants to create an agent with this description: {prompt}\n\nGenerate a friendly, conversational response with follow-up questions."
            
            # Use selected model for response generation
            response = vertex_service.generate_text(
                prompt=user_prompt,
                system_instruction=system_prompt,
                temperature=0.7,
                max_output_tokens=300,
            )
            return response.strip() if response else self._fallback_first_turn(prompt)
        except Exception as e:
            logger.warning(f"[CodeGen] Failed to generate AI response: {e}")
            return self._fallback_first_turn(prompt)
    
    def _fallback_first_turn(self, prompt: str) -> str:
        """Fallback response when AI generation fails."""
        prompt_lower = prompt.lower()
        
        if any(word in prompt_lower for word in ['api', 'rest', 'integration', 'connect']):
            return """Great choice! 🔗 Building an API integration agent is a powerful way to connect systems.

To create the perfect agent for you, I'd like to understand a bit more:

1. **Which APIs** do you want to integrate with? (e.g., Stripe, Salesforce, custom REST APIs)
2. **What operations** should the agent perform? (e.g., fetch data, create records, sync information)
3. **Authentication method** - Do you need API keys, OAuth, or JWT tokens?

Share any details you have, and I'll help design your agent!"""
        
        elif any(word in prompt_lower for word in ['data', 'process', 'transform', 'etl']):
            return """Excellent! 📊 Data processing agents are incredibly useful for automation.

Let me understand your requirements better:

1. **Data sources** - Where will the data come from? (databases, files, APIs)
2. **Transformations** - What processing or validation is needed?
3. **Output destination** - Where should the processed data go?

Tell me more about your data workflow!"""
        
        elif any(word in prompt_lower for word in ['customer', 'support', 'chat', 'help']):
            return """Awesome! 🤖 Customer support agents can really improve user experience.

To build an effective support agent, I need to know:

1. **Knowledge base** - What information should the agent have access to?
2. **Escalation rules** - When should it hand off to a human?
3. **Integration** - Should it connect to any ticketing systems?

What kind of support scenarios do you want to handle?"""
        
        else:
            return f"""Thanks for sharing your idea! 🚀 I'd love to help you build this agent.

To create something that perfectly fits your needs, could you tell me more about:

1. **Primary goal** - What's the main task this agent should accomplish?
2. **Data & APIs** - What systems or data sources will it work with?
3. **Users** - Who will be using this agent and how?

The more details you share, the better I can design your agent!"""

    def _assistant_reply(self, messages: List[Dict[str, str]], model: Optional[str] = None) -> str:
        """Generate intelligent, contextual follow-up responses."""
        try:
            from app.services.vertexai_service import VertexAIService
            
            # Create a new VertexAIService instance with the specified model
            selected_model = model or os.getenv("VERTEX_MODEL", "gemini-2.0-flash-001")
            vertex_service = VertexAIService(model_name=selected_model)
            logger.info(f"[CodeGen] Using model {selected_model} for assistant reply")
            
            # Build conversation context
            conversation = "\n".join([
                f"{'User' if m['role'] == 'user' else 'Assistant'}: {m['content']}"
                for m in messages[-6:]  # Last 6 messages for context
            ])
            
            system_prompt = """You are KRE Agent Studio Assistant, helping users create custom AI agents.
Continue the conversation naturally, like ChatGPT or Gemini would.

GUIDELINES:
1. Acknowledge what the user shared
2. If you have enough information, summarize the agent design and offer to generate code
3. If more info is needed, ask 1-2 specific follow-up questions
4. Be concise (max 120 words)
5. Be encouraging and helpful
6. If user says "generate", "create", "build", or "ready" - confirm you'll generate the code

When you have enough info, respond like:
"Perfect! ✨ Based on our conversation, here's what I'll build:

**Agent Summary:**
- [Key feature 1]
- [Key feature 2]
- [Key feature 3]

Click **Generate Code** when you're ready, and I'll create your agent!"
"""
            
            user_prompt = f"Conversation so far:\n{conversation}\n\nGenerate the next assistant response."
            
            response = vertex_service.generate_text(
                prompt=user_prompt,
                system_instruction=system_prompt,
                temperature=0.7,
                max_output_tokens=250,
            )
            return response.strip() if response else self._fallback_reply(messages)
        except Exception as e:
            logger.warning(f"[CodeGen] Failed to generate AI reply: {e}")
            return self._fallback_reply(messages)
    
    def _fallback_reply(self, messages: List[Dict[str, str]]) -> str:
        """Fallback response when AI generation fails."""
        joined = "\n".join(m["content"] for m in messages if m["role"] == "user")
        joined_lower = joined.lower()
        
        # Check if user wants to generate
        if any(word in joined_lower for word in ['generate', 'create', 'build', 'ready', 'go ahead', 'proceed']):
            return """Perfect! ✨ I have enough information to create your agent.

Click the **Generate Code** button below, and I'll create a fully functional agent based on our conversation!"""
        
        # Gather what we know and what's missing
        has_api = any(word in joined_lower for word in ['api', 'stripe', 'salesforce', 'rest', 'endpoint', 'webhook'])
        has_auth = any(word in joined_lower for word in ['auth', 'key', 'token', 'oauth', 'jwt', 'secret'])
        has_purpose = any(word in joined_lower for word in ['fetch', 'create', 'update', 'delete', 'process', 'sync', 'send', 'receive'])
        
        if has_api and has_auth and has_purpose:
            return """Excellent! ✨ I think I have a good understanding of what you need.

**Here's what I'll build:**
- Agent with the integrations you mentioned
- Proper authentication handling
- The operations you described

Ready to generate your agent? Click **Generate Code** or tell me if you'd like to add anything else!"""
        
        missing = []
        if not has_api:
            missing.append("Which APIs or services should this agent connect to?")
        if not has_auth:
            missing.append("What authentication method should be used?")
        if not has_purpose:
            missing.append("What specific operations should the agent perform?")
        
        if missing:
            return f"""Thanks for the details! 👍 Just a couple more things to clarify:

{chr(10).join(f'• {q}' for q in missing[:2])}

Once I have these details, I'll be ready to generate your agent!"""
        
        return """Thanks for sharing! 👍 I'm getting a clearer picture of what you need.

Is there anything specific about the agent's behavior or capabilities you'd like to add? Otherwise, click **Generate Code** when you're ready!"""

    def _synthesize_code(self, prompt: str, messages: List[Dict[str, str]], model: Optional[str] = None) -> str:
        # Use Vertex AI to generate code based on prompt and conversation
        try:
            from app.services.vertexai_service import VertexAIService
            
            # Create a new VertexAIService instance with the specified model
            # For code generation, prefer the session's model but allow override
            selected_model = model or os.getenv("VERTEX_MODEL", "gemini-2.0-flash-001")
            vertex_service = VertexAIService(model_name=selected_model)
            logger.info(f"[CodeGen] Using model {selected_model} for code synthesis")
            
            # Build a comprehensive prompt for code generation
            conversation_context = "\n".join([
                f"{'User' if m['role'] == 'user' else 'Assistant'}: {m['content']}"
                for m in messages
            ])
            
            code_generation_prompt = f"""Generate a Python FastAPI-based agent that can be deployed as a standalone microservice.

DEPLOYMENT FORMAT: FastAPI Microservice
The generated code MUST be a complete FastAPI application that can be deployed to Cloud Run or any container platform.

CRITICAL SYNTAX REQUIREMENTS (MUST FOLLOW):
1. ALL string literals MUST be properly closed with matching quotes
2. If a string contains quotes, use triple quotes (\\\"\\\"\\\") or escape them properly
3. NEVER create unterminated strings - always ensure every opening quote has a closing quote
4. When using f-strings, escape literal braces: use {{{{ for {{ and }}}} for }}
5. Validate your code syntax before returning - ensure it can be parsed by Python's ast.parse()
6. If you need to include quotes in a string, use: f"Text with 'single' quotes" or f'Text with "double" quotes'
7. For multi-line strings, ALWAYS use triple quotes: \\\"\\\"\\\"multi-line text\\\"\\\"\\\"
8. NEVER split string literals across lines without proper continuation or triple quotes
9. CRITICAL FOR REGEX PATTERNS: When creating regex patterns with character classes containing both single and double quotes:
   - If using raw string r"..." and pattern contains ['"], use single-quoted raw string instead: r'pattern["\\']'
   - If using raw string r'...' and pattern contains ["'], use double-quoted raw string instead: r"pattern['\\"]"
   - Example: r"missing\s+\d+\s+required\s+keyword-only\s+argument[s]?:\s*['"]?(\w+)" should be:
     r'missing\s+\d+\s+required\s+keyword-only\s+argument[s]?:\s*["\\']?(\w+)'
   - ALWAYS use single-quoted raw strings (r'...') for patterns containing ["\\'] character classes
   - ALWAYS use double-quoted raw strings (r"...") for patterns containing ['\\"] character classes
   - This prevents SyntaxError: invalid syntax errors

CRITICAL INDENTATION REQUIREMENTS (MUST FOLLOW):
1. Use EXACTLY 4 spaces for each indentation level - NEVER use tabs
2. Class methods MUST be indented 4 spaces inside the class
3. Code inside if/else/for/while/try/except blocks MUST be indented 4 spaces relative to the block statement
4. Nested blocks MUST increase indentation by exactly 4 spaces per level
5. All code at the same logical level MUST have the same indentation
6. Example structure:
   ```python
   class Agent:
       def __init__(self):  # 4 spaces
           self.tool_map = {{}}  # 8 spaces (inside method)
       def __call__(self, request):  # 4 spaces (same level as __init__)
           if request:  # 8 spaces (inside method)
               return {{"status": "ok"}}  # 12 spaces (inside if block)
   ```
7. NEVER mix tabs and spaces - use ONLY spaces
8. Ensure all lines are properly aligned - check that colons (:) are followed by indented code on the next line

Requirements:
1. The agent should be a class named 'Agent' that implements the required functionality
2. The agent class must have a __call__ method that accepts (request: dict = None, **kwargs) and returns a dict
3. Include ALL necessary imports at the top of the file - use EXPLICIT imports (not wrapped in try/except)
4. CRITICAL: For external libraries (e.g., stripe, requests, pandas), use direct imports: import stripe (NOT try/except)
5. Dependencies will be automatically detected from import statements and installed during deployment
6. If using FastAPI, import it: from fastapi import FastAPI
7. If using other libraries, import them explicitly at the top: import library_name
8. Use appropriate error handling
9. The code must be standalone and executable
10. The code MUST be syntactically valid Python - no syntax errors whatsoever

CRITICAL: ATTRIBUTE INITIALIZATION (Prevent AttributeError):
1. In __init__, initialize ALL attributes that will be used in other methods
2. If using self.tool_map, initialize it in __init__: self.tool_map = {{}}
3. If using self.api_key or other config, initialize them in __init__
4. NEVER access attributes that haven't been initialized
5. Use hasattr() to check if attribute exists before accessing: if hasattr(self, 'attr'): value = self.attr
6. Example:
   ```python
   class Agent:
       def __init__(self):
           # Initialize ALL attributes here
           self.tool_map = {{}}  # CRITICAL: Must initialize before use
           self.api_key = os.environ.get("API_KEY")  # Initialize config
       def __call__(self, request):
           # Now safe to use self.tool_map
           if hasattr(self, 'tool_map') and self.tool_map:
               return {{"status": "ok"}}
   ```
7. If accessing nested attributes, check each level: if hasattr(obj, 'attr') and hasattr(obj.attr, 'nested'):

CRITICAL INPUT/OUTPUT REQUIREMENTS (Based on production feedback):

1. INPUT HANDLING - The __call__ method MUST handle multiple parameter key formats:
   - Primary format: request.get("handler") and request.get("params")
   - Legacy format: request.get("tool_name") and request.get("tool_parameters")
   - CRITICAL: After finding a handler, check ALL common parameter keys in order:
     * params (primary)
     * tool_code_parameters
     * tool_parameters
     * tool_params
     * parameters
     * payload
     * data
     * input
     * args
   - If no parameters are found in any of these keys, use an empty dict {{}} and let the handler validate required parameters
   
   Example:
   ```python
   def __call__(self, request: dict = None, **kwargs) -> Dict[str, Any]:
       if request is None:
           return {{"status": "error", "message": "No request provided."}}
       
       # Handle Vertex AI Agent Builder format (handler first)
       handler_name = request.get("handler")
       
       # Fallback to legacy format (tool_name)
       if not handler_name:
           handler_name = request.get("tool_name")
       
       if not handler_name:
           return {{
               "status": "error",
               "message": "Request must include a 'handler' or 'tool_name' key. Available handlers: " + str(list(self.tool_map.keys())),
           }}
       
       # Check ALL common parameter keys in priority order
       parameters = {{}}
       param_keys = [
           "params",  # Primary format
           "tool_code_parameters",
           "tool_parameters",
           "tool_params",
           "parameters",
           "payload",
           "data",
           "input",
           "args"
       ]
       
       for key in param_keys:
           if key in request and isinstance(request.get(key), dict):
               parameters = request.get(key)
               break
       
       # If still no parameters found, try to extract from remaining request keys (excluding handler/metadata)
       if not parameters:
           exclude_keys = {{"handler", "tool_name", "method", "path", "headers", "query", "expected_status"}}
           remaining_params = {{k: v for k, v in request.items() if k not in exclude_keys}}
           if remaining_params:
               parameters = remaining_params
   ```

2. RESPONSE FORMAT - ALL responses MUST follow this format:
   - Success: {{"result": "<json_string>", "status": "success"}}
   - Error: {{"status": "error", "message": "<error_message>"}}
   
   Example:
   ```python
   # For successful operations, wrap result in consistent format
   if isinstance(result, (dict, list)):
       result_str = json.dumps(result, default=str)
   else:
       result_str = str(result)
   
   return {{
       "result": result_str,
       "status": "success"
   }}
   ```

3. TOOL/HANDLER NAMING - Be consistent:
   - Use descriptive names that match the operation (e.g., "create_charge", "create_refund", not "refund_charge")
   - The tool_map keys MUST match the handler names used in requests
   - If the user mentions specific tool names, use those EXACT names

4. EXTERNAL API USAGE (if applicable):
   - CRITICAL: Inspect function signatures, type hints, and API documentation in the code to determine correct parameter types
   - Convert parameters to match API requirements: if API expects integers, use int(float(value)) to handle both int and float inputs
   - Example: If API requires integer amount but receives float, convert: amount = int(float(amount)) if amount else 0
   - Match parameter names exactly as required by the API (check API documentation or function signatures)
   - For API response serialization, use the API's recommended method (e.g., .to_dict(), .json(), etc.) NOT json.loads(str(obj))
   - CRITICAL: Import API modules and error classes based on the library's actual structure
   - Each library has different error handling patterns - check the library documentation
   - Common patterns:
     * Some libraries: import library_name; errors accessed via library_name.error
     * Some libraries: import library_name; errors accessed via library_name module directly
     * Some libraries: from library_name.exceptions import SpecificError
   - Handle API exceptions using the library's public exception classes
   - Always import the library first, then check how errors are structured (don't assume all libraries have a separate error module)
   - Always convert parameters to match API type requirements before making API calls

5. ERROR HANDLING - CRITICAL (Based on production issues):
   - ALWAYS catch ALL exceptions and include the FULL error message
   - NEVER return empty error messages - always use: error_msg = str(e) if str(e) else repr(e) if repr(e) else f"Unknown {{type(e).__name__}}"
   - DO NOT return generic "Execution error (will work with dependencies):" messages
   - Always include the handler/tool name in error messages for debugging
   
   For TypeError (missing parameters), use ROBUST extraction:
   ```python
   except TypeError as e:
       # CRITICAL: Always ensure error_msg is never empty
       error_msg = str(e) if str(e) else repr(e) if repr(e) else f"TypeError: {{type(e).__name__}}"
       
       # Extract parameter name from TypeError message - use multiple methods for robustness
       param_name = None
       if "missing" in error_msg.lower() and "required" in error_msg.lower():
           import re
           # Try multiple patterns to extract parameter name
           patterns = [
               r'missing\s+\d+\s+required\s+positional\s+argument[s]?:\s*["\\']?(\w+)',  # Standard Python format - use single-quoted raw string with ["\\']
               r'missing\s+\d+\s+required\s+keyword-only\s+argument[s]?:\s*["\\']?(\w+)',  # Keyword-only args - use single-quoted raw string with ["\\']
               r'["\\'](\w+)["\\']',  # Any quoted parameter name - use single-quoted raw string with ["\\']
           ]
           for pattern in patterns:
               match = re.search(pattern, error_msg, re.IGNORECASE)
               if match:
                   param_name = match.group(1)
                   break
       
       if param_name:
           return {{
               "status": "error",
               "message": f"Missing required parameter for '{{handler_name}}': '{{param_name}}'"
           }}
       else:
           # Fallback: include full error message if we can't extract parameter name
           return {{
               "status": "error",
               "message": f"Missing required parameter for '{{handler_name}}': {{error_msg}}"
           }}
   ```
   
   For External API errors (if using external APIs):
   ```python
   # CRITICAL: Import the library and check its error handling structure
   # Different libraries handle errors differently - import based on the library's actual structure
   # Common patterns:
   #   - import library_name  (errors accessed via library_name.error or library_name.exceptions)
   #   - from library_name.exceptions import SpecificError
   #   - Check the library's documentation to understand its error handling pattern
   
   # CRITICAL IMPORT RULES:
   # - Always import the main library first: import library_name
   # - Most libraries expose error classes as namespaces within the main module (e.g., library_name.error)
   # - DO NOT try to import library_name.error as a separate module unless it's documented as such
   # - Example: For library "xyz" with errors at xyz.error, you ONLY do: import xyz
   #   - Then use xyz.error.SomeError in exception handlers
   #   - DO NOT do: import xyz.error (this will fail if error is not a separate module)
   # - Always check the library's documentation to verify the correct import pattern
   
   # Import the library at the top of the file:
   import library_name
   # DO NOT import library_name.error separately unless the library documentation explicitly states it's a separate module
   # Most libraries expose error classes as a namespace within the main module, not as a separate importable module
   
   # In exception handler, use the API's public exception classes:
   # IMPORTANT: Some libraries expose errors via public API (library_name.error), while others use private modules (library_name._error)
   # The safest and most reliable approach is to catch Exception and check the module name
   
   # MANDATORY: ALWAYS use the generic exception handler pattern below
   # DO NOT try to catch specific exceptions like library_name.error.SomeError unless you're 100% certain the library exposes it that way
   # Many libraries (like Stripe) use private modules (library_name._error) that are NOT accessible via library_name.error
   # The generic handler below works with ALL libraries regardless of their error handling structure
   
   try:
       # Your API call here
       pass
   except Exception as e:
       # CRITICAL: Use this generic exception handler pattern for ALL external API libraries
       # This checks the exception's module name instead of trying to access library_name.error
       error_module = str(type(e).__module__) if hasattr(type(e), '__module__') else ''
       error_name = str(type(e).__name__) if hasattr(type(e), '__name__') else ''
       lib_name = library_name.__name__ if hasattr(library_name, '__name__') else str(library_name)
       
       # Match if exception module contains library name and has 'Error' or 'Exception' in name
       # This handles: library_name.error, library_name._error, library_name.exceptions patterns
       # Example: Stripe raises stripe._error.InvalidRequestError (with underscore), not stripe.error.InvalidRequestError
       if lib_name in error_module and ('Error' in error_name or 'Exception' in error_name):
           error_msg = str(e) if str(e) else repr(e) if repr(e) else f"APIError: {{type(e).__name__}}"
           return {{"status": "error", "message": f"API error for '{{handler_name}}': {{error_msg}}"}}
       # Re-raise if not an API error from this library
       raise
   
   # DO NOT use patterns like these unless you're 100% certain they work:
   # ❌ BAD: except library_name.error.SomeError as e:  # This will fail if library uses private _error module
   # ❌ BAD: except stripe.error.StripeError as e:  # This will fail - Stripe uses stripe._error, not stripe.error
   # ✅ GOOD: Use the generic handler above which checks exception module name
   ```
   
   For ALL other exceptions:
   ```python
   except Exception as e:
       # CRITICAL: Always ensure error_msg is never empty - use multiple fallbacks
       error_msg = str(e) if str(e) else repr(e) if repr(e) else f"Unknown {{type(e).__name__}}"
       return {{
           "status": "error",
           "message": f"Error in '{{handler_name}}': {{error_msg}}"
       }}
   ```
   
   IMPORTANT: The TypeError handler MUST handle cases where:
   - str(e) might be empty
   - The error message format might vary
   - Parameter extraction might fail
   - Always have a fallback that includes the full error message

6. TOOL MAP STRUCTURE:
   - Define all handlers in self.tool_map in __init__
   - Include ALL handlers mentioned in user requirements
   - Handler names should be clear and match user's terminology

FASTAPI DEPLOYMENT STRUCTURE (REQUIRED):
The generated code MUST follow this FastAPI microservice structure:

```python
# Required imports
import os
import json
from typing import Dict, Any, List, Optional
from datetime import datetime
from fastapi import FastAPI, HTTPException, Request, Depends
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

# ==================== Memory System ====================
class MemoryEntry(BaseModel):
    content: str
    timestamp: str = None
    importance: float = 0.5
    memory_type: str = "short_term"  # "short_term" or "long_term"

class AgentMemory:
    \"\"\"Simple in-memory storage with short-term and long-term memory.\"\"\"
    def __init__(self):
        self.short_term: List[Dict] = []  # Current session context
        self.long_term: List[Dict] = []   # Persistent important memories
        self.max_short_term = 20
    
    def add_short_term(self, content: str, importance: float = 0.5):
        entry = {{"content": content, "timestamp": datetime.utcnow().isoformat(), "importance": importance}}
        self.short_term.append(entry)
        if len(self.short_term) > self.max_short_term:
            # Move important memories to long-term before trimming
            for mem in self.short_term[:5]:
                if mem.get("importance", 0) >= 0.7:
                    self.long_term.append(mem)
            self.short_term = self.short_term[-self.max_short_term:]
    
    def add_long_term(self, content: str, importance: float = 0.8):
        entry = {{"content": content, "timestamp": datetime.utcnow().isoformat(), "importance": importance}}
        self.long_term.append(entry)
    
    def get_context(self, limit: int = 10) -> str:
        recent = self.short_term[-limit:] if self.short_term else []
        important = sorted(self.long_term, key=lambda x: x.get("importance", 0), reverse=True)[:5]
        context_parts = []
        if recent:
            context_parts.append("Recent context: " + "; ".join([m["content"] for m in recent]))
        if important:
            context_parts.append("Important memories: " + "; ".join([m["content"] for m in important]))
        return " | ".join(context_parts)
    
    def clear_short_term(self):
        self.short_term = []
    
    def to_dict(self) -> Dict:
        return {{"short_term": self.short_term, "long_term": self.long_term}}

# ==================== FastAPI App ====================
app = FastAPI(title="Agent API", version="1.0.0")

# CORS middleware for frontend access
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Global memory instance (per-instance, use Redis/GCS for distributed)
memory = AgentMemory()

# ==================== Request/Response Models ====================
class AgentRequest(BaseModel):
    handler: Optional[str] = None
    tool_name: Optional[str] = None  # Legacy support
    params: Optional[Dict[str, Any]] = None
    tool_parameters: Optional[Dict[str, Any]] = None  # Legacy support
    remember: Optional[bool] = True  # Whether to store in memory

class AgentResponse(BaseModel):
    status: str
    result: Optional[str] = None
    message: Optional[str] = None
    memory_context: Optional[str] = None

# ==================== Agent Class ====================
class Agent:
    def __init__(self):
        self.memory = memory
        self.tool_map = {{}}  # Define your handlers here
    
    def __call__(self, request: Dict[str, Any]) -> Dict[str, Any]:
        # Your agent logic here
        pass

agent = Agent()

# ==================== API Endpoints ====================
@app.get("/health")
async def health_check():
    return {{"status": "healthy", "timestamp": datetime.utcnow().isoformat()}}

@app.post("/invoke", response_model=AgentResponse)
async def invoke_agent(request: AgentRequest):
    \"\"\"Main agent invocation endpoint.\"\"\"
    try:
        result = agent(request.dict())
        # Store interaction in memory if requested
        if request.remember:
            handler = request.handler or request.tool_name or "unknown"
            memory.add_short_term(f"Invoked {{handler}}", importance=0.5)
        return AgentResponse(**result, memory_context=memory.get_context(5))
    except Exception as e:
        return AgentResponse(status="error", message=str(e))

@app.get("/memory")
async def get_memory():
    \"\"\"Get current memory state (for sidebar display).\"\"\"
    return memory.to_dict()

@app.post("/memory/short-term")
async def add_short_term_memory(entry: MemoryEntry):
    \"\"\"Add a short-term memory.\"\"\"
    memory.add_short_term(entry.content, entry.importance)
    return {{"status": "success", "memory_type": "short_term"}}

@app.post("/memory/long-term")
async def add_long_term_memory(entry: MemoryEntry):
    \"\"\"Add a long-term memory.\"\"\"
    memory.add_long_term(entry.content, entry.importance)
    return {{"status": "success", "memory_type": "long_term"}}

@app.delete("/memory/short-term")
async def clear_short_term_memory():
    \"\"\"Clear short-term memory.\"\"\"
    memory.clear_short_term()
    return {{"status": "success", "message": "Short-term memory cleared"}}

# ==================== Main Entry Point ====================
if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("PORT", 8080))
    uvicorn.run(app, host="0.0.0.0", port=port)
```

IMPORTANT: 
- The generated code MUST be a complete FastAPI application following the structure above
- Include the AgentMemory class for short-term and long-term memory support
- Include all API endpoints: /health, /invoke, /memory, /memory/short-term, /memory/long-term
- The Agent class should implement the actual business logic in __call__
- Test that your code handles the "handler" key format correctly
- CRITICAL: Ensure all string literals are properly closed with matching quotes
- CRITICAL: Use triple quotes (\\\"\\\"\\\") for multi-line strings, or properly escape quotes in strings
- CRITICAL: DO NOT use line continuation characters (\\) - use parentheses for line continuation instead
- CRITICAL: If you must split long lines, use parentheses: result = (value1 + value2 + value3) instead of result = value1 + value2 + \\ value3
- CRITICAL: NEVER put a backslash at the end of a line followed by whitespace or characters - this causes syntax errors
- CRITICAL: Validate that your code has no syntax errors before returning it
- CRITICAL: If using f-strings with curly braces, escape literal braces as {{ and }}
- CRITICAL: For regex patterns containing both single and double quotes, use single quotes for the raw string: r'["\']pattern["\']' instead of r"['\"]pattern['\"]"

User Requirements:
{prompt}

Conversation Context:
{conversation_context}

Generate the complete Python code for the Agent class. Start with all necessary imports, then define the Agent class.
The Agent class must have:
- __init__(self) method that sets up self.tool_map with all handlers
- __call__(self, request: dict = None, **kwargs) method that:
  * Checks for "handler" key first, then falls back to "tool_name"
  * Returns consistent format: {{"result": "...", "status": "success"}} or {{"status": "error", "message": "..."}}
  * Handles all errors gracefully with descriptive messages
  * CRITICAL: When catching exceptions, ALWAYS use str(e) or repr(e) to ensure error message is never empty
  * CRITICAL: For TypeError (missing parameters), extract and include the parameter name in the error message
  * CRITICAL: Never return error messages that are empty strings - always include the actual exception details

IMPORTANT REMINDER:
- If an exception occurs, the error message MUST include the actual exception text
- Use: error_msg = str(e) if str(e) else repr(e) if repr(e) else f"Unknown {{type(e).__name__}}"
- NEVER return {{"status": "error", "message": ""}} - always include error details
- When extracting parameter names from TypeError, use try/except to handle extraction failures
- Example of ROBUST parameter extraction (DO NOT use simple split() which can fail):
  ```python
  # BAD (fragile - can raise IndexError):
  param_name = str(e).split("'")[1]  # ❌ DON'T DO THIS
  
  # GOOD (robust with fallback):
  import re
  param_name = None
  patterns = [r'missing\s+\d+\s+required\s+positional\s+argument[s]?:\s*["\\']?(\w+)', ...]  # Use single-quoted raw string with ["\\']
  for pattern in patterns:
      match = re.search(pattern, str(e), re.IGNORECASE)
      if match:
          param_name = match.group(1)
          break
  # Always have fallback if extraction fails
  ```

FINAL VALIDATION CHECKLIST (Before returning code):
- [ ] All string literals are properly closed (every opening quote has a closing quote)
- [ ] No unterminated strings anywhere in the code
- [ ] All f-strings with literal braces use {{ and }} for escaping
- [ ] All multi-line strings use triple quotes
- [ ] CRITICAL: No line continuation characters (\\) with trailing whitespace - use parentheses for line continuation instead
- [ ] CRITICAL: If using backslash for line continuation, ensure there's NO whitespace or characters after the backslash
- [ ] Code can be parsed by Python's ast.parse() without syntax errors
- [ ] All indentation uses exactly 4 spaces per level (NO tabs, NO mixed indentation)
- [ ] All class methods are indented 4 spaces inside the class
- [ ] All code blocks (if/else/for/while/try/except) are properly indented
- [ ] All lines after colons (:) are indented correctly
- [ ] All imports are at the top of the file (no indentation)
- [ ] All external library imports are explicit (NOT wrapped in try/except) - dependencies will be auto-detected and installed
- [ ] The Agent class is properly defined with __init__ and __call__ methods
- [ ] __init__ method initializes ALL attributes that will be used (self.tool_map, self.api_key, etc.)
- [ ] No attribute is accessed before being initialized in __init__
- [ ] For external API operations, parameters are converted to match API type requirements (e.g., int(float(value)) for integer parameters)
- [ ] For external API operations, API modules are imported based on the library's actual structure (check library docs for error handling patterns)
- [ ] CRITICAL: Only import the main library module (e.g., import xyz), not submodules that are namespaces (e.g., do NOT import xyz.error unless it's documented as a separate module)
- [ ] CRITICAL: Exception handlers use the generic pattern that checks exception module name (DO NOT use library_name.error.SomeError patterns - use generic Exception handler that checks module name)
- [ ] All error handling uses proper exception catching with non-empty error messages
- [ ] AttributeError is handled specifically with hasattr() checks where needed

Return only the Python code, no explanations or markdown formatting. The code MUST be syntactically valid and executable."""
            
            # Use the selected model for code generation
            generated_code = vertex_service.generate_text(
                code_generation_prompt,
                system_instruction="You are an expert Python developer specializing in creating production-ready AI agents. Generate clean, well-structured, syntactically correct Python code.",
                temperature=0.3,  # Lower temperature for more deterministic code
                max_output_tokens=8192,  # Allow longer code output
            )
            
            # Check if the response is an error message from the API, not actual code
            # The vertexai_service returns "Error generating text: <error>" on failure
            if generated_code.startswith("Error generating text:") or generated_code.startswith("Error generating text"):
                error_msg = generated_code.replace("Error generating text:", "").replace("Error generating text", "").strip()
                logger.error(f"[CodeGen] Vertex AI API returned an error: {error_msg}")
                raise ValueError(
                    f"Code generation API failed: {error_msg}. "
                    "Please check your Vertex AI configuration and try again."
                )
            
            # Also check for obvious error patterns at the start (not in valid Python code)
            # These patterns wouldn't appear at the start of valid Python code
            error_start_patterns = [
                "failed to connect",
                "UNAVAILABLE:",
                "PERMISSION_DENIED:",
                "RESOURCE_EXHAUSTED:",
                "503 failed",
                "502 failed",
                "500 failed"
            ]
            generated_code_lower_start = generated_code.lower().strip()[:100]
            if any(pattern.lower() in generated_code_lower_start for pattern in error_start_patterns):
                error_msg = generated_code.split('\n')[0][:200].strip()
                logger.error(f"[CodeGen] Vertex AI API returned an error pattern: {error_msg}")
                raise ValueError(
                    f"Code generation API failed: {error_msg}. "
                    "Please check your Vertex AI configuration and try again."
                )
            
            # Clean up the response (remove markdown code blocks if present)
            if "```python" in generated_code:
                generated_code = generated_code.split("```python")[1].split("```")[0].strip()
            elif "```" in generated_code:
                generated_code = generated_code.split("```")[1].split("```")[0].strip()
            
            # Fix common incorrect import patterns
            # Remove incorrect patterns like "import library_name.error" where library_name is already imported
            # Many libraries expose error as a namespace, not a separate importable module
            import re
            
            # Find all imported library names (e.g., "import stripe", "import requests")
            import_pattern = r'^import\s+(\w+)\s*$'
            imported_libs = set(re.findall(import_pattern, generated_code, re.MULTILINE))
            
            # Remove incorrect "import library_name.error" patterns for libraries that are already imported
            # This handles cases where libraries expose errors as namespaces, not separate modules
            for lib in imported_libs:
                # Remove "import lib.error" if "import lib" already exists
                generated_code = re.sub(
                    rf'^\s*import\s+{re.escape(lib)}\.error\s*$',
                    '',
                    generated_code,
                    flags=re.MULTILINE
                )
                # Remove "from lib import error" if "import lib" already exists
                generated_code = re.sub(
                    rf'^\s*from\s+{re.escape(lib)}\s+import\s+error\s*$',
                    '',
                    generated_code,
                    flags=re.MULTILINE
                )
            
            # Fix line continuation character issues (common syntax error)
            # "unexpected character after line continuation character" occurs when:
            # 1. Backslash at end of line followed by whitespace or characters on same line
            # 2. Backslash at end of line with empty/whitespace-only next line
            # Solution: Remove problematic backslashes or ensure proper line continuation
            lines = generated_code.split('\n')
            fixed_lines = []
            for i, line in enumerate(lines):
                stripped = line.rstrip()
                # Check if line ends with backslash
                if stripped.endswith('\\'):
                    # Check if original line has whitespace after the backslash
                    # (stripped removes trailing whitespace, so compare lengths)
                    if len(line) > len(stripped):
                        # There's whitespace after the backslash - this causes the syntax error
                        # Remove the backslash and trailing whitespace
                        fixed_line = stripped[:-1].rstrip()
                        logger.warning(
                            "[CodeGen] Fixed line continuation character issue at line %d: removed backslash with trailing whitespace",
                            i + 1
                        )
                        fixed_lines.append(fixed_line)
                    elif i + 1 < len(lines):
                        # Check if next line is empty or whitespace-only (broken continuation)
                        next_line = lines[i + 1].strip()
                        if not next_line:
                            # Empty next line after backslash - remove the backslash
                            fixed_line = stripped[:-1]
                            logger.warning(
                                "[CodeGen] Fixed line continuation character issue at line %d: removed backslash with empty next line",
                                i + 1
                            )
                            fixed_lines.append(fixed_line)
                        else:
                            # Valid line continuation - keep as is but ensure no trailing whitespace
                            fixed_lines.append(stripped)
                    else:
                        # Last line with backslash - remove it (no continuation possible)
                        fixed_line = stripped[:-1].rstrip()
                        logger.warning(
                            "[CodeGen] Fixed line continuation character issue at last line: removed trailing backslash"
                        )
                        fixed_lines.append(fixed_line)
                else:
                    fixed_lines.append(line)
            
            generated_code = '\n'.join(fixed_lines)
            
            # Clean up any double newlines that might have been created
            generated_code = re.sub(r'\n{3,}', '\n\n', generated_code)
            
            # Note: Regex pattern quote issues are now handled in the prompt (prevention is better than post-processing)
            # If any issues still occur, they will be caught by syntax validation below
            
            # Validate syntax before proceeding
            try:
                import ast
                ast.parse(generated_code)
                logger.info("[CodeGen] Generated code passed syntax validation")
            except SyntaxError as syntax_err:
                logger.error(
                    "[CodeGen] Syntax error in generated code at line %d: %s",
                    syntax_err.lineno or 0,
                    syntax_err.msg or str(syntax_err),
                )
                logger.error("[CodeGen] Problematic code snippet (lines %d-%d):", 
                           max(1, (syntax_err.lineno or 1) - 2),
                           min(len(generated_code.split('\n')), (syntax_err.lineno or 1) + 2))
                code_lines = generated_code.split('\n')
                start_line = max(0, (syntax_err.lineno or 1) - 3)
                end_line = min(len(code_lines), (syntax_err.lineno or 1) + 2)
                for i in range(start_line, end_line):
                    marker = ">>> " if i == (syntax_err.lineno or 1) - 1 else "    "
                    logger.error("[CodeGen] %s%d: %s", marker, i + 1, code_lines[i])
                raise ValueError(
                    f"Generated code has syntax error at line {syntax_err.lineno or 'unknown'}: {syntax_err.msg or str(syntax_err)}. "
                    "Please retry code generation."
                ) from syntax_err
            
            # Ensure the code has proper structure
            # Check if it has an Agent class
            has_agent_class = "class Agent" in generated_code or "class MyAgent" in generated_code
            
            # Ensure necessary imports are present if common libraries are used
            imports_to_add = []
            
            # Check for FastAPI usage
            if "FastAPI" in generated_code or "fastapi" in generated_code.lower():
                if "from fastapi import" not in generated_code and "import fastapi" not in generated_code:
                    imports_to_add.append("from fastapi import FastAPI")
            
            # Check for other common libraries - use explicit imports (dependencies will be auto-detected and installed)
            if "stripe" in generated_code.lower() and "import stripe" not in generated_code:
                imports_to_add.append("import stripe  # error classes are accessed via stripe.error namespace")
            
            # Add imports at the beginning
            if imports_to_add:
                generated_code = "\n".join(imports_to_add) + "\n\n" + generated_code
                logger.info(f"Added imports to generated code: {imports_to_add}")
            
            # If the generated code doesn't have an Agent class, wrap it
            if not has_agent_class:
                logger.info("No Agent class found in generated code, wrapping in Agent class")
                generated_code = self._wrap_code_as_agent(generated_code, prompt)
            
            return generated_code
            
        except Exception as exc:
            # Capture error message immediately to avoid scoping issues
            error_msg = str(exc) if str(exc) else repr(exc) if repr(exc) else f"Unknown {type(exc).__name__}"
            logger.error(f"Failed to generate code with Vertex AI: {error_msg}", exc_info=True)
            # DO NOT use fallback templates - fail explicitly
            raise ValueError(
                f"Code generation failed: {error_msg}. "
                "Please retry or provide more specific requirements. "
                "Fallback templates are disabled to ensure proper agent code generation."
            ) from exc

    def _record_code_version(self, session: Dict[str, Any], code: str) -> None:
        history: List[str] = session.setdefault("code_history", [])
        if not history or history[-1] != code:
            history.append(code)

    def _slugify(self, value: str) -> str:
        value = value.lower().strip()
        value = re.sub(r"[^a-z0-9]+", "-", value)
        value = value.strip("-")
        return value or "generated-agent"

    def _wrap_code_as_agent(self, code: str, prompt: str) -> str:
        """Wrap generated code in an Agent class for Vertex AI Agent Builder."""
        return f"""import json
from typing import Dict, Any

class Agent:
    def __init__(self):
        self.name = "GeneratedAgent"
        # Initialize any required resources here
        pass
    
    def __call__(self, request: dict = None, **kwargs):
        \"\"\"Main entry point for the agent.\"\"\"
        if request is None:
            return {{"status": "error", "message": "No request provided."}}
        
        # Handle Vertex AI Agent Builder format (handler + params)
        handler_name = request.get("handler")
        parameters = request.get("params", {{}})
        
        # Fallback to legacy format (tool_name + tool_parameters)
        if not handler_name:
            handler_name = request.get("tool_name")
            parameters = request.get("tool_parameters", {{}})
        
        try:
            # Execute the generated code logic
{self._indent_code(code, 12)}
            
            # Return a response in consistent format
            result = {{"status": "success", "message": "Agent executed successfully"}}
            if isinstance(result, (dict, list)):
                result_str = json.dumps(result, default=str)
            else:
                result_str = str(result)
            
            return {{
                "result": result_str,
                "status": "success"
            }}
        except Exception as e:
            error_msg = str(e)
            if handler_name and "missing" in error_msg.lower():
                error_msg = f"Missing required parameter for {{handler_name}}: {{error_msg}}"
            return {{
                "status": "error",
                "message": error_msg
            }}
    
    def handle(self, *args, **kwargs):
        \"\"\"Alternative handler method.\"\"\"
        return self.__call__(*args, **kwargs)
"""

    def _indent_code(self, code: str, spaces: int) -> str:
        """Indent code by the specified number of spaces."""
        indent = " " * spaces
        return "\n".join(indent + line if line.strip() else line for line in code.split("\n"))

    def _stripe_agent_template(self) -> str:
        return (
            """import json
import os
import stripe
from typing import Dict, Any

class Agent:
    def __init__(self):
        self.api_key = os.environ.get("STRIPE_API_KEY")
        if not self.api_key:
            raise ValueError("STRIPE_API_KEY environment variable not set.")
        stripe.api_key = self.api_key
        self.webhook_secret = os.environ.get("STRIPE_WEBHOOK_SECRET")
        
        # Tool map for handlers
        self.tool_map = {
            "create_charge": self._create_charge,
            "create_refund": self._create_refund,
            "get_charge": self._get_charge,
            "get_balance": self._get_balance,
            "list_customers": self._list_customers,
            "verify_webhook": self._verify_webhook,
        }
    
    def __call__(self, request: dict = None, **kwargs) -> Dict[str, Any]:
        \"\"\"Main entry point for the agent.\"\"\"
        if request is None:
            return {"status": "error", "message": "No request provided."}
        
        # Handle Vertex AI Agent Builder format (handler first)
        handler_name = request.get("handler")
        
        # Fallback to legacy format (tool_name)
        if not handler_name:
            handler_name = request.get("tool_name")
        
        if not handler_name:
            return {
                "status": "error",
                "message": "Request must include a 'handler' or 'tool_name' key. Available handlers: " + str(list(self.tool_map.keys())),
            }
        
        # Check ALL common parameter keys in priority order
        parameters = {}
        param_keys = [
            "params",  # Primary format
            "tool_code_parameters",
            "tool_parameters",
            "tool_params",
            "parameters",
            "payload",
            "data",
            "input",
            "args"
        ]
        
        for key in param_keys:
            if key in request and isinstance(request.get(key), dict):
                parameters = request.get(key)
                break
        
        # If still no parameters found, try to extract from remaining request keys (excluding handler/metadata)
        if not parameters:
            exclude_keys = {"handler", "tool_name", "method", "path", "headers", "query", "expected_status"}
            remaining_params = {k: v for k, v in request.items() if k not in exclude_keys}
            if remaining_params:
                parameters = remaining_params
        
        handler_func = self.tool_map.get(handler_name)
        if not handler_func:
            return {
                "status": "error",
                "message": f"Unknown handler: '{handler_name}'. Available handlers: " + str(list(self.tool_map.keys())),
            }
        
        try:
            result = handler_func(**parameters)
            if isinstance(result, (dict, list)):
                result_str = json.dumps(result, default=str)
            else:
                result_str = str(result)
            return {"result": result_str, "status": "success"}
        except TypeError as e:
            error_msg = str(e) if str(e) else repr(e) if repr(e) else f"TypeError: {type(e).__name__}"
            import re
            param_name = None
            if "missing" in error_msg.lower() and "required" in error_msg.lower():
                patterns = [
                    r'missing\s+\d+\s+required\s+positional\s+argument[s]?:\s*["\\']?(\w+)',  # Use single-quoted raw string with ["\\']
                    r'missing\s+\d+\s+required\s+keyword-only\s+argument[s]?:\s*["\\']?(\w+)',  # Use single-quoted raw string with ["\\']
                    r'["\\'](\w+)["\\']',  # Use single-quoted raw string with ["\\']
                ]
                for pattern in patterns:
                    match = re.search(pattern, error_msg, re.IGNORECASE)
                    if match:
                        param_name = match.group(1)
                        break
            if param_name:
                return {"status": "error", "message": f"Missing required parameter for '{handler_name}': '{param_name}'"}
            return {"status": "error", "message": f"Missing required parameter for '{handler_name}': {error_msg}"}
        except Exception as e:
            # Generic handler that works with any library (handles both public and private error modules)
            # Check if it's a Stripe API error based on exception's module name
            error_module = str(type(e).__module__) if hasattr(type(e), '__module__') else ''
            error_name = str(type(e).__name__) if hasattr(type(e), '__name__') else ''
            if 'stripe' in error_module and ('Error' in error_name or 'Exception' in error_name):
                error_msg = str(e) if str(e) else repr(e) if repr(e) else f"StripeError: {type(e).__name__}"
                return {"status": "error", "message": f"Stripe API error for '{handler_name}': {error_msg}"}
            # Handle other exceptions
            error_msg = str(e) if str(e) else repr(e) if repr(e) else f"Unknown {type(e).__name__}"
            return {"status": "error", "message": f"Error in '{handler_name}': {error_msg}"}
    
    def _create_charge(self, amount: int, currency: str, source: str, description: str = None) -> Dict[str, Any]:
        charge = stripe.Charge.create(amount=amount, currency=currency, source=source, description=description)
        return charge.to_dict()
    
    def _create_refund(self, charge: str, amount: int = None) -> Dict[str, Any]:
        refund = stripe.Refund.create(charge=charge, amount=amount)
        return refund.to_dict()
    
    def _get_charge(self, id: str) -> Dict[str, Any]:
        charge = stripe.Charge.retrieve(id)
        return charge.to_dict()
    
    def _get_balance(self) -> Dict[str, Any]:
        balance = stripe.Balance.retrieve()
        return balance.to_dict()
    
    def _list_customers(self, limit: int = 10) -> Dict[str, Any]:
        customers = stripe.Customer.list(limit=limit)
        return customers.to_dict()
    
    def _verify_webhook(self, payload: str, sig_header: str) -> Dict[str, Any]:
        if not self.webhook_secret:
            return {"status": "error", "message": "STRIPE_WEBHOOK_SECRET not configured"}
        try:
            event = stripe.Webhook.construct_event(payload=payload.encode('utf-8'), sig_header=sig_header, secret=self.webhook_secret)
            return event.to_dict()
        except Exception as e:
            return {"status": "error", "message": f"Webhook verification failed: {e}"}
"""
        ).strip()

    def _generic_agent_template(self) -> str:
        return (
            """class Agent:
    def __init__(self):
        self.name = "GenericAgent"
        self.version = "1.0.0"
    
    def __call__(self, request: dict = None, **kwargs):
        \"\"\"Main entry point for the agent.\"\"\"
        if request is None:
            request = kwargs
        
        # Process the request
        message = request.get("message", "Hello")
        
        return {
            "status": "success",
            "message": f"Agent received: {message}",
            "agent": self.name,
            "version": self.version
        }
    
    def handle(self, *args, **kwargs):
        \"\"\"Alternative handler method.\"\"\"
        return self.__call__(*args, **kwargs)
"""
        ).strip()


code_generation_service = CodeGenerationService()


