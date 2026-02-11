import ast
import json
import os
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Set
from urllib.parse import parse_qsl, urljoin, urlparse

import httpx
import re

from app.logger import get_logger

try:
    from vertexai import init as vertexai_init  # type: ignore
    from vertexai.generative_models import (  # type: ignore
        GenerationConfig,
        GenerativeModel,
    )
except ImportError:  # pragma: no cover
    vertexai_init = None  # type: ignore
    GenerativeModel = None  # type: ignore
    GenerationConfig = None  # type: ignore


AI_SYSTEM_PROMPT = """You are an expert software deployment planner.
Given a description of an agent being built, produce a JSON object with keys:
- summary: short paragraph about the deployment vision.
- prerequisites: list of credential or configuration items the user must provide.
  Each prerequisite must include keys: key (snake_case identifier), label, description,
  required (boolean), field_type (one of text,url,secret,select,boolean),
  example (optional string), options (for select, list of {label,value}).
- test_scenarios: list of HTTP smoke tests. Each entry should include name, description,
  method, path, expected_status, and optional body (JSON object).
- notes: list of additional bullet-point tips.

Always return valid JSON. Prefer industry best-practices (e.g., require API keys as secrets,
include webhook secrets when webhooks are mentioned, etc.)."""


logger = get_logger("agent_planner_service")


class AgentPlannerService:
    def __init__(self) -> None:
        self._default_plan = self._build_default_plan("Generated Agent", None)

    def _build_default_plan(self, name: str, goal: Optional[str]) -> Dict[str, Any]:
        return {
            "summary": f"Deployment plan for {name} focusing on {goal or 'the proposed workflow'}.",
            "prerequisites": [
                {
                    "key": "api_url",
                    "label": "Base API URL",
                    "description": "Root endpoint for the target service (include protocol).",
                    "required": True,
                    "field_type": "url",
                    "example": "https://api.example.com",
                },
                {
                    "key": "api_key",
                    "label": "API Key or Token",
                    "description": "Secret token with sufficient permissions for the workflow.",
                    "required": True,
                    "field_type": "secret",
                    "example": "sk_live_************************",
                },
                {
                    "key": "verify_ssl",
                    "label": "Verify SSL Certificates",
                    "description": "Disable only for sandboxes with self-signed certificates.",
                    "required": False,
                    "field_type": "boolean",
                    "example": "true",
                },
            ],
            "test_scenarios": [],
            "notes": [
                "Rotate production credentials regularly and store them securely.",
                "Confirm the API key scopes align with the agent's operations before go-live.",
            ],
            "generated_at": datetime.utcnow().isoformat() + "Z",
        }

    def _parse_prerequisites(self, items: Any) -> List[Dict[str, Any]]:
        parsed: List[Dict[str, Any]] = []
        if not isinstance(items, list):
            return parsed
        for raw in items:
            if not isinstance(raw, dict):
                continue
            key = raw.get("key") or self._slugify(raw.get("label") or "value")
            entry = {
                "key": key,
                "label": raw.get("label") or key.replace("_", " ").title(),
                "description": raw.get("description"),
                "required": bool(raw.get("required", True)),
                "field_type": raw.get("field_type", "text"),
                "options": raw.get("options"),
                "example": raw.get("example"),
            }
            parsed.append(entry)
        return parsed

    def _parse_test_scenarios(self, items: Any) -> List[Dict[str, Any]]:
        parsed: List[Dict[str, Any]] = []
        if not isinstance(items, list):
            return parsed
        for raw in items:
            if not isinstance(raw, dict):
                continue
            headers = raw.get("headers") if isinstance(raw.get("headers"), dict) else None
            query = raw.get("query") if isinstance(raw.get("query"), dict) else None
            entry = {
                "name": raw.get("name") or "Connectivity check",
                "description": raw.get("description"),
                "method": (raw.get("method") or "GET").upper(),
                "path": raw.get("path") or "/status",
                "headers": headers,
                "query": query,
                "body": raw.get("body"),
                "expected_status": raw.get("expected_status", 200),
            }
            parsed.append(entry)
        return parsed

    def _slugify(self, value: str) -> str:
        return "_".join(value.lower().split())

    def _invoke_ai(self, prompt: str) -> Optional[str]:
        if vertexai_init is None or GenerativeModel is None:
            return None

        project = (
            os.getenv("VERTEX_PROJECT")
            or os.getenv("GOOGLE_CLOUD_PROJECT")
            or os.getenv("PROJECT_ID")
        )
        if not project:
            return None
        location = (
            os.getenv("VERTEX_LOCATION")
            or os.getenv("GOOGLE_CLOUD_REGION")
            or "us-central1"
        )
        # Use gemini-2.0-flash-001 for faster responses
        model_name = os.getenv("AI_PLANNER_MODEL", "gemini-2.0-flash-001")

        try:
            vertexai_init(project=project, location=location)
            model = GenerativeModel(model_name)
            generation_config = GenerationConfig(
                temperature=0.0,
                top_p=0.95,
                max_output_tokens=4096,
                response_mime_type="application/json",
            )
            text, finish_reason = self._generate_content_text(
                model,
                [prompt],
                generation_config=generation_config,
            )
            if finish_reason:
                logger.info("[AgentPlanner] Plan generation finish reason: %s", finish_reason)
            if text:
                return text
        except Exception:
            return None
        return None

    def generate_plan(
        self,
        name: str,
        description: Optional[str],
        goal: Optional[str],
        conversation_summary: Optional[str] = None,
    ) -> Dict[str, Any]:
        prompt_parts = [
            AI_SYSTEM_PROMPT,
            "",
            f"Agent name: {name}",
            f"Goal: {goal or 'N/A'}",
            f"Description: {description or 'N/A'}",
        ]
        if conversation_summary:
            prompt_parts.append(f"Conversation summary:\n{conversation_summary}")
        prompt_parts.append("Return JSON only.")
        prompt = "\n".join(prompt_parts)

        ai_result = self._invoke_ai(prompt)
        if not ai_result:
            return self._build_default_plan(name, goal)

        try:
            raw = json.loads(ai_result)
        except json.JSONDecodeError:
            return self._build_default_plan(name, goal)

        plan = {
            "summary": raw.get("summary") or f"Deployment plan for {name}.",
            "prerequisites": self._parse_prerequisites(raw.get("prerequisites")),
            "test_scenarios": self._parse_test_scenarios(raw.get("test_scenarios")),
            "notes": [str(n) for n in raw.get("notes", []) if n],
            "generated_at": datetime.utcnow().isoformat() + "Z",
        }

        if not plan["prerequisites"]:
            plan["prerequisites"] = self._build_default_plan(name, goal)["prerequisites"]
        if not plan["test_scenarios"]:
            plan["test_scenarios"] = self._build_default_plan(name, goal)["test_scenarios"]
        return plan

    def enrich_plan_with_code(
        self,
        plan: Dict[str, Any],
        code: str,
        agent_metadata: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        Inspect generated code to infer capability tests and append them to the plan.
        """
        if not code or not isinstance(plan, dict):
            return plan

        # Work on a shallow copy to avoid mutating the original reference unexpectedly
        updated = {
            "summary": plan.get("summary"),
            "prerequisites": list(plan.get("prerequisites", [])),
            "test_scenarios": [] if agent_metadata else list(plan.get("test_scenarios", [])),
            "notes": list(plan.get("notes", [])),
            "generated_at": plan.get("generated_at"),
        }

        capability_tests = self._extract_capability_tests(
            code,
            existing=updated["test_scenarios"],
            agent_metadata=agent_metadata,
        )
        if capability_tests:
            existing_keys = {
                (scenario.get("name"), scenario.get("method"), scenario.get("path"))
                for scenario in updated["test_scenarios"]
                if isinstance(scenario, dict)
            }
            for scenario in capability_tests:
                key = (scenario.get("name"), scenario.get("method"), scenario.get("path"))
                if key not in existing_keys:
                    updated["test_scenarios"].append(scenario)
                    existing_keys.add(key)

        return updated

    def validate_config(self, plan: Dict[str, Any], config: Dict[str, Any]) -> List[str]:
        missing: List[str] = []
        prereqs = plan.get("prerequisites") or []
        for item in prereqs:
            if not item.get("required", True):
                continue
            key = item.get("key")
            if not key:
                continue
            value = config.get(key)
            if value is None or (isinstance(value, str) and not value.strip()):
                missing.append(item.get("label") or key)
        return missing

    def perform_http_test(
        self,
        config: Dict[str, Any],
        *,
        method: str,
        path: str,
        headers: Optional[Dict[str, str]] = None,
        query: Optional[Dict[str, str]] = None,
        body: Any = None,
        include_auth: bool = True,
        timeout: float = 10.0,
    ) -> Dict[str, Any]:
        base_url = config.get("api_url")
        if not base_url:
            raise ValueError("api_url is required for HTTP testing")

        normalized_path, extracted_query = self._split_path_and_query(path)
        merged_query = dict(extracted_query)
        if isinstance(query, dict):
            merged_query.update(query)

        target_url = urljoin(base_url.rstrip("/") + "/", normalized_path.lstrip("/"))
        request_headers = dict(headers or {})
        if include_auth and "authorization" not in {k.lower(): v for k, v in request_headers.items()}:
            api_key = config.get("api_key")
            if api_key:
                request_headers["Authorization"] = f"Bearer {api_key}"

        verify_ssl = bool(config.get("verify_ssl", True))
        start = time.perf_counter()
        try:
            if isinstance(body, (dict, list)):
                response = httpx.request(
                    method,
                    target_url,
                    headers=request_headers,
                    params=merged_query,
                    json=body,
                    timeout=timeout,
                    verify=verify_ssl,
                )
            elif body is not None:
                response = httpx.request(
                    method,
                    target_url,
                    headers=request_headers,
                    params=merged_query,
                    content=str(body),
                    timeout=timeout,
                    verify=verify_ssl,
                )
            else:
                response = httpx.request(
                    method,
                    target_url,
                    headers=request_headers,
                    params=merged_query,
                    timeout=timeout,
                    verify=verify_ssl,
                )
        except Exception as exc:
            duration_ms = (time.perf_counter() - start) * 1000
            return {
                "success": False,
                "status_code": None,
                "headers": {},
                "body": None,
                "duration_ms": duration_ms,
                "error": str(exc),
            }

        duration_ms = (time.perf_counter() - start) * 1000
        try:
            body_content = response.json()
        except ValueError:
            body_content = response.text

        error_message = None
        if response.status_code >= 400:
            error_message = f"Received status {response.status_code}"

        # Enhanced logging for HTTP test responses
        is_success = response.status_code < 400
        logger.info("=" * 80)
        logger.info("[AgentPlanner] 📥 FULL HTTP TEST REQUEST")
        logger.info("=" * 80)
        logger.info("[AgentPlanner] Method: %s, Path: %s, URL: %s", method, path, target_url)
        logger.info("[AgentPlanner] Headers: %s", json.dumps(request_headers, indent=2, default=str))
        logger.info("[AgentPlanner] Query params: %s", json.dumps(merged_query, indent=2, default=str))
        logger.info("[AgentPlanner] FULL REQUEST BODY:")
        if isinstance(body, (dict, list)):
            logger.info(json.dumps(body, indent=2, default=str))
        else:
            logger.info(str(body) if body else "None")
        logger.info("=" * 80)
        
        logger.info("=" * 80)
        logger.info("[AgentPlanner] 📤 FULL HTTP TEST RESPONSE")
        logger.info("=" * 80)
        logger.info(
            "[AgentPlanner] Status Code: %d, Success: %s, Duration: %.2fms",
            response.status_code,
            is_success,
            duration_ms,
        )
        logger.info("[AgentPlanner] Response Headers: %s", json.dumps(dict(response.headers), indent=2, default=str))
        logger.info("[AgentPlanner] FULL RESPONSE BODY:")
        if isinstance(body_content, dict):
            logger.info(json.dumps(body_content, indent=2, default=str))
        elif isinstance(body_content, list):
            logger.info(json.dumps(body_content, indent=2, default=str))
        else:
            logger.info(str(body_content))
        logger.info("=" * 80)

        return {
            "success": is_success,
            "status_code": response.status_code,
            "headers": dict(response.headers),
            "body": body_content,
            "duration_ms": duration_ms,
            "error": error_message,
        }

    def _split_path_and_query(self, path: str) -> Tuple[str, Dict[str, str]]:
        parsed = urlparse(path)
        query = dict(parse_qsl(parsed.query, keep_blank_values=True))
        normalized_path = parsed.path or "/"
        if not normalized_path.startswith("/"):
            normalized_path = f"/{normalized_path}"
        return normalized_path, query

    def _extract_capability_tests(
        self,
        code: str,
        *,
        existing: Optional[List[Dict[str, Any]]] = None,
        agent_metadata: Optional[Dict[str, Any]] = None,
    ) -> List[Dict[str, Any]]:
        """
        Infer capability tests by analyzing the generated code and delegating to Vertex AI.
        """
        routes = self._detect_routes(code)
        actions = self._detect_actions(code)
        analyze_result = self._analyze_agent_code(code)
        execute_path = routes.get("execute") or routes.get("post_default") or "/"

        logger.info(
            "[AgentPlanner] Generating capability tests (tools=%d, actions=%d, routes=%d, existing=%d, code_hash=%s, agent=%s)",
            len(analyze_result.get("tools", {})),
            len(actions),
            len(routes.get("routes", [])),
            len(existing or []),
            hex(abs(hash(code)) % (1 << 32)),
            (agent_metadata or {}).get("name"),
        )

        # Share the complete source and agent metadata directly with Vertex AI.
        return self._ai_generate_tests(
            code=code,
            routes_context=routes,
            actions=actions,
            tools=analyze_result.get("tools", {}),
            handlers=analyze_result.get("handlers", {}),
            default_path=execute_path,
            existing=existing,
            agent_metadata=agent_metadata,
        )

    def _detect_routes(self, code: str) -> Dict[str, Any]:
        """
        Extract FastAPI-style routes to provide HTTP test scaffolding.
        """
        info: Dict[str, Any] = {"routes": []}
        route_pattern = re.compile(r"@app\.(get|post|put|patch|delete)\(\s*[\"']([^\"']*)[\"']\s*\)")
        for match in route_pattern.finditer(code):
            method = match.group(1).upper()
            path = match.group(2) or "/"
            normalized_path, _ = self._split_path_and_query(path)
            name = f"{method} {normalized_path} capability"
            scenario = {
                "name": name,
                "description": f"Ensure {method} {normalized_path} responds successfully.",
                "method": method,
                "path": normalized_path,
                "expected_status": 200,
            }
            if method == "POST":
                scenario["body"] = {"sample": "payload"}

            info["routes"].append(scenario)

            if normalized_path.lower().endswith("execute"):
                info["execute"] = normalized_path
            elif method == "POST" and "post_default" not in info:
                info["post_default"] = normalized_path

        return info

    def _detect_actions(self, code: str) -> List[str]:
        """
        Parse common action-switch patterns inside agent code.
        """
        actions = set()
        action_pattern = re.compile(r'action\s*==\s*["\']([\w\-\.:]+)["\']')
        for match in action_pattern.finditer(code):
            action = match.group(1).strip()
            if action:
                actions.add(action)

        # Detect dictionaries mapping actions to handlers (e.g., {"create": ...})
        dict_pattern = re.compile(r'["\']([\w\-\.:]+)["\']\s*:\s*lambda')
        for match in dict_pattern.finditer(code):
            actions.add(match.group(1).strip())

        return sorted(actions)

    def _analyze_agent_code(self, code: str) -> Dict[str, Any]:
        result: Dict[str, Any] = {"tools": {}}
        logger.info("[AgentPlanner] Starting agent code analysis")
        try:
            tree = ast.parse(code)
            logger.info("[AgentPlanner] Successfully parsed code AST")
        except SyntaxError as e:
            logger.error(f"[AgentPlanner] Syntax error parsing code: {e}")
            return result
        except Exception as e:
            logger.error(f"[AgentPlanner] Error parsing code: {e}", exc_info=True)
            return result

        agent_class = None
        for node in tree.body:
            if isinstance(node, ast.ClassDef) and node.name == "Agent":
                agent_class = node
                logger.info(f"[AgentPlanner] Found Agent class with {len(node.body)} body nodes")
                break
        if agent_class is None:
            logger.warning("[AgentPlanner] No Agent class found in code")
            return result

        methods: Dict[str, ast.FunctionDef] = {
            node.name: node
            for node in agent_class.body
            if isinstance(node, ast.FunctionDef)
        }
        logger.info(f"[AgentPlanner] Found methods: {list(methods.keys())}")

        # Extract handlers from tool_map in __init__
        init_method = methods.get("__init__")
        if init_method:
            logger.info("[AgentPlanner] Found __init__ method, extracting tool_map handlers...")
            tool_map_handlers = self._extract_tool_map_handlers(init_method)
            logger.info(f"[AgentPlanner] Extracted {len(tool_map_handlers)} handlers from tool_map: {tool_map_handlers}")
            for handler_name in tool_map_handlers:
                # Find the handler method (could be _handler_name or handler_name)
                handler = methods.get(handler_name) or methods.get(f"_{handler_name}")
                if handler:
                    logger.info(f"[AgentPlanner] Found handler method for '{handler_name}'")
                    meta: Dict[str, Any] = {
                        "params_key": "params",
                        "tool_key": "handler",
                    }
                    meta["docstring"] = ast.get_docstring(handler)
                    required = self._extract_required_params(handler)
                    optional = self._extract_optional_params(handler)
                    logger.info(f"[AgentPlanner] Handler '{handler_name}' - required: {required}, optional: {optional}")
                    if required:
                        meta["required_params"] = required
                    if optional:
                        meta["optional_params"] = [opt for opt in optional if opt not in required]
                    result["tools"][handler_name] = meta
                    logger.info(f"[AgentPlanner] Added '{handler_name}' to tools: {meta}")
                else:
                    logger.warning(f"[AgentPlanner] Handler method not found for '{handler_name}' (tried '{handler_name}' and '_{handler_name}')")
        else:
            logger.warning("[AgentPlanner] No __init__ method found")

        call_method = methods.get("__call__")
        if call_method:
            logger.info("[AgentPlanner] Found __call__ method, extracting tool cases...")
            cases = self._collect_tool_cases(call_method)
            logger.info(f"[AgentPlanner] Extracted {len(cases)} tool cases: {cases}")
            for case in cases:
                tool_name = case.get("tool_name")
                if not tool_name:
                    continue
                # Don't overwrite if already extracted from tool_map
                if tool_name not in result["tools"]:
                    logger.info(f"[AgentPlanner] Processing tool case '{tool_name}'")
                    meta: Dict[str, Any] = {
                        "params_key": case.get("params_key") or "params",
                        "tool_key": case.get("tool_key") or "tool_name",
                    }
                    handler_name = case.get("handler")
                    if handler_name:
                        handler = methods.get(handler_name) or methods.get(f"_{handler_name}")
                        if handler:
                            meta["docstring"] = ast.get_docstring(handler)
                            required = self._extract_required_params(handler)
                            optional = self._extract_optional_params(handler)
                            logger.info(f"[AgentPlanner] Tool '{tool_name}' handler '{handler_name}' - required: {required}, optional: {optional}")
                            if required:
                                meta["required_params"] = required
                            if optional:
                                meta["optional_params"] = [opt for opt in optional if opt not in required]
                    result["tools"][tool_name] = meta
                    logger.info(f"[AgentPlanner] Added '{tool_name}' to tools: {meta}")
        else:
            logger.warning("[AgentPlanner] No __call__ method found")

        handler_details: Dict[str, Any] = {}
        for method_name, func in methods.items():
            if not isinstance(func, ast.FunctionDef):
                continue
            if method_name in {"__call__", "__init__"}:
                continue
            doc = (ast.get_docstring(func) or "").strip()
            handler_details[method_name] = {
                "doc": doc,
                "required_params": self._extract_required_params(func),
                "optional_params": self._extract_optional_params(func),
            }
        if handler_details:
            logger.info(f"[AgentPlanner] Found {len(handler_details)} additional handlers: {list(handler_details.keys())}")
            result["handlers"] = handler_details
        else:
            logger.info("[AgentPlanner] No additional handlers found")

        logger.info(f"[AgentPlanner] Final analysis result - tools: {list(result.get('tools', {}).keys())}, handlers: {list(result.get('handlers', {}).keys())}")
        return result
    
    def _extract_tool_map_handlers(self, init_method: ast.FunctionDef) -> List[str]:
        """Extract handler names from self.tool_map in __init__ method"""
        handlers = []
        logger.info("[AgentPlanner] Extracting tool_map handlers from __init__ method")
        
        class ToolMapVisitor(ast.NodeVisitor):
            def visit_Assign(self, node: ast.Assign):
                if not node.targets:
                    return
                target = node.targets[0]
                # Look for self.tool_map = {...}
                if isinstance(target, ast.Attribute) and isinstance(target.value, ast.Name):
                    if target.value.id == "self" and target.attr == "tool_map":
                        logger.info("[AgentPlanner] Found self.tool_map assignment")
                        if isinstance(node.value, ast.Dict):
                            logger.info(f"[AgentPlanner] tool_map is a Dict with {len(node.value.keys)} keys")
                            # Extract keys from dictionary
                            for idx, key in enumerate(node.value.keys):
                                if isinstance(key, ast.Constant) and isinstance(key.value, str):
                                    handlers.append(key.value)
                                    logger.info(f"[AgentPlanner] Extracted handler key[{idx}]: '{key.value}'")
                                elif isinstance(key, ast.Str):  # Python < 3.8
                                    handlers.append(key.s)
                                    logger.info(f"[AgentPlanner] Extracted handler key[{idx}]: '{key.s}'")
                                else:
                                    logger.warning(f"[AgentPlanner] Key[{idx}] is not a string constant: {type(key)}")
                        else:
                            logger.warning(f"[AgentPlanner] tool_map value is not a Dict, it's: {type(node.value)}")
                self.generic_visit(node)
        
        ToolMapVisitor().visit(init_method)
        logger.info(f"[AgentPlanner] Extracted {len(handlers)} handlers from tool_map: {handlers}")
        return handlers

    def _collect_tool_cases(self, func: ast.FunctionDef) -> List[Dict[str, Any]]:
        mappings: Dict[str, str] = {}
        cases: List[Dict[str, Any]] = []

        class ToolVisitor(ast.NodeVisitor):
            def visit_Assign(self, node: ast.Assign):
                if not node.targets:
                    return
                target = node.targets[0]
                if isinstance(target, ast.Name) and isinstance(node.value, ast.Call):
                    call = node.value
                    if isinstance(call.func, ast.Attribute) and isinstance(call.func.value, ast.Name):
                        if call.func.value.id in {"request", "kwargs"} and call.func.attr == "get":
                            if call.args and isinstance(call.args[0], ast.Constant) and isinstance(call.args[0].value, str):
                                mappings[target.id] = call.args[0].value
                self.generic_visit(node)

            def visit_If(self, node: ast.If):
                comparisons: List[Tuple[str, str]] = []
                test = node.test
                if isinstance(test, ast.Compare) and test.ops:
                    left = test.left
                    for op, comparator in zip(test.ops, test.comparators):
                        if isinstance(op, ast.Eq):
                            key_name = None
                            if isinstance(left, ast.Name):
                                key_name = left.id
                            elif isinstance(left, ast.Attribute) and isinstance(left.value, ast.Name):
                                key_name = left.attr
                            if key_name and isinstance(comparator, ast.Constant) and isinstance(comparator.value, str):
                                comparisons.append((key_name, comparator.value))

                for key_name, value in comparisons:
                    case: Dict[str, Any] = {"tool_name": value}
                    if key_name in mappings:
                        case["tool_key"] = mappings[key_name]
                    handler_name = None
                    params_var = None
                    for stmt in node.body:
                        if isinstance(stmt, ast.Return) and isinstance(stmt.value, ast.Call):
                            call = stmt.value
                            func_node = call.func
                            if isinstance(func_node, ast.Attribute) and isinstance(func_node.value, ast.Name) and func_node.value.id == "self":
                                handler_name = func_node.attr
                            if call.args:
                                first_arg = call.args[0]
                                if isinstance(first_arg, ast.Name):
                                    params_var = first_arg.id
                            elif stmt.value.keywords:
                                for kw in stmt.value.keywords:
                                    if kw.arg in {"params", "payload"} and isinstance(kw.value, ast.Name):
                                        params_var = kw.value.id
                                        break
                    if params_var and params_var in mappings:
                        case["params_key"] = mappings[params_var]
                    elif params_var:
                        case["params_key"] = params_var
                    if handler_name:
                        case["handler"] = handler_name
                    cases.append(case)

                self.generic_visit(node)

        ToolVisitor().visit(func)
        return cases

    def _extract_required_params(self, func: ast.FunctionDef) -> List[str]:
        required: Set[str] = set()

        class RequiredVisitor(ast.NodeVisitor):
            def visit_Assign(self, node: ast.Assign):
                if not node.targets:
                    return
                target = node.targets[0]
                if isinstance(target, ast.Name) and "required" in target.id.lower():
                    if isinstance(node.value, (ast.List, ast.Tuple)):
                        for elem in node.value.elts:
                            if isinstance(elem, ast.Constant) and isinstance(elem.value, str):
                                required.add(elem.value)
                self.generic_visit(node)

            def visit_Compare(self, node: ast.Compare):
                if not node.ops:
                    return
                op = node.ops[0]
                if isinstance(op, ast.NotIn):
                    left = node.left
                    right = node.comparators[0] if node.comparators else None
                    if isinstance(left, ast.Constant) and isinstance(left.value, str):
                        if isinstance(right, ast.Name) and right.id in {"params", "payload", "data"}:
                            required.add(left.value)
                self.generic_visit(node)

        RequiredVisitor().visit(func)
        return sorted(required)

    def _extract_optional_params(self, func: ast.FunctionDef) -> List[str]:
        optional: Set[str] = set()

        class OptionalVisitor(ast.NodeVisitor):
            def visit_Call(self, node: ast.Call):
                if isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name):
                    if node.func.value.id in {"params", "payload", "data"} and node.func.attr == "get":
                        if node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
                            optional.add(node.args[0].value)
                self.generic_visit(node)

        OptionalVisitor().visit(func)
        return sorted(optional)

    def _ai_generate_tests(
        self,
        code: str,
        *,
        routes_context: Dict[str, Any],
        actions: List[str],
        tools: Dict[str, Any],
        handlers: Dict[str, Any],
        default_path: str,
        existing: Optional[List[Dict[str, Any]]] = None,
        agent_metadata: Optional[Dict[str, Any]] = None,
    ) -> List[Dict[str, Any]]:
        if vertexai_init is None or GenerativeModel is None:
            logger.warning(
                "[AgentPlanner] Vertex AI SDK unavailable; cannot generate capability tests."
            )
            return []

        project = (
            os.getenv("VERTEX_PROJECT")
            or os.getenv("GOOGLE_CLOUD_PROJECT")
            or os.getenv("PROJECT_ID")
        )
        if not project:
            logger.warning("[AgentPlanner] Missing project configuration for Vertex AI; skipping capability tests.")
            return []
        location = (
            os.getenv("VERTEX_LOCATION")
            or os.getenv("GOOGLE_CLOUD_REGION")
            or "us-central1"
        )
        # Use gemini-2.0-flash-001 for faster responses
        model_name = os.getenv("AI_PLANNER_MODEL", "gemini-2.0-flash-001")

        tools_summary = []
        for tool_name, meta in (tools or {}).items():
            if not tool_name:
                continue
            doc = (meta.get("docstring") or "").strip()
            caption = doc.splitlines()[0].strip() if doc else ""
            entry = {
                "tool_name": tool_name,
                "tool_key": meta.get("tool_key") or "tool_name",
                "params_key": meta.get("params_key") or "params",
                "required_params": meta.get("required_params") or [],
                "optional_params": meta.get("optional_params") or [],
                "description": caption,
            }
            tools_summary.append(entry)

        existing_names = []
        if existing:
            for scenario in existing:
                name = scenario.get("name")
                method = scenario.get("method")
                path = scenario.get("path")
                if name and method and path:
                    existing_names.append(f"{method} {path} :: {name}")

        agent_context = {}
        if agent_metadata:
            agent_context = {
                "name": agent_metadata.get("name"),
                "description": agent_metadata.get("description"),
                "goal": agent_metadata.get("goal"),
                "plan_summary": agent_metadata.get("plan_summary"),
                "prompt": agent_metadata.get("prompt"),
                "conversation_summary": agent_metadata.get("conversation_summary"),
                "deploymentInfo": agent_metadata.get("deploymentInfo") or agent_metadata.get("deployment"),
            }
            # Include any declared endpoints or deployment metadata if provided
            if agent_metadata.get("endpoints"):
                agent_context["endpoints"] = agent_metadata.get("endpoints")
            if agent_metadata.get("deployment"):
                agent_context["deployment"] = agent_metadata.get("deployment")
        else:
            agent_context = {}

        handler_candidates: List[Dict[str, Any]] = []
        for handler_name, meta in (handlers or {}).items():
            handler_candidates.append(
                {
                    "handler": handler_name,
                    "description": meta.get("doc"),
                    "required_params": meta.get("required_params", []),
                    "optional_params": meta.get("optional_params", []),
                }
            )

        min_required = max(
            1,
            len(tools_summary),
            len(actions),
            len(routes_context.get("routes", [])),
            len(handler_candidates),
        )

        if agent_context:
            logger.info("[AgentPlanner] Agent context for capability tests: %s", agent_context)
        if handler_candidates:
            logger.info(
                "[AgentPlanner] Handler candidates derived from code: %s",
                handler_candidates,
            )

        prompt_path = default_path or "/execute"
        if prompt_path in {"", "/"} and not routes_context.get("routes"):
            prompt_path = "/execute"

        shared_context = {
            "tools": tools_summary,
            "actions": actions,
            "routes": routes_context.get("routes", []),
            "default_path": prompt_path,
            "existing_tests": existing_names,
            "full_code": code,
            "minimum_tests": min_required,
            "agent": agent_context,
            "handler_candidates": handler_candidates,
        }

        logger.info(
            "[AgentPlanner] Requesting Vertex AI capability tests: project=%s model=%s tools=%d actions=%d routes=%d handlers=%d min_required=%d existing=%d agent=%s",
            project,
            model_name,
            len(tools_summary),
            len(actions),
            len(routes_context.get("routes", [])),
            len(handler_candidates),
            min_required,
            len(existing_names),
            agent_context.get("name"),
        )

        prompt_payloads = [
            {
                "role": "planner",
                "instructions": (
                    "You are designing automated capability tests for a generated agent. "
                    f"Return JSON with a top-level key 'tests' containing AT LEAST {min_required} unique scenarios (but no more than 6). "
                    "Each test must include: name, description, method, path, expected_status, and optional headers/query/body. "
                    "You MUST return strictly valid JSON: double-quoted keys/values, no comments, no markdown, no trailing commas, no ellipses, and no stray whitespace between numeric characters. "
                    "Produce MINIFIED JSON on a single line so the payload stays well under 4000 characters. "
                    "Before responding, perform a self-check to ensure the number of opening and closing brackets/braces matches and that the JSON parses successfully. "
                    "CRITICAL HANDLER NAME REQUIREMENTS (MANDATORY - VALIDATION STEP): "
                    "- STEP 1: Extract the EXACT list of available handler names from context.handler_candidates or context.full_code. "
                    "- STEP 2: Parse context.full_code to find self.tool_map dictionary and extract ALL keys (these are the handler names). "
                    "- STEP 3: Create a list of valid handler names (e.g., ['create_charge', 'create_customer', 'create_refund', 'create_payment_intent']). "
                    "- STEP 4: For EACH test you create, verify the handler name exists in your valid handler list. "
                    "- STEP 5: If a handler name doesn't exist in the valid list, DO NOT use it - find the correct name from the code. "
                    "- NEVER use generic handler names like 'http_request', 'default_handler', 'handler', 'retrieve_customer', 'get_customer', etc. "
                    "- NEVER infer handler names - ONLY use names that are explicitly found in context.handler_candidates or context.full_code self.tool_map. "
                    "- Each test body MUST use the 'handler' key (NOT 'tool_name') with an exact handler name from the generated code. "
                    "- Example validation: If code has 'create_customer', DO NOT use 'retrieve_customer' or 'get_customer' - use 'create_customer' exactly. "
                    "- Example: If context.handler_candidates shows handlers ['create_charge', 'create_customer', 'create_refund'], use ONLY these EXACT names: {{\"handler\": \"create_charge\", \"params\": {{...}}}} "
                    "- Before generating each test, cross-reference the handler name with your valid handler list to ensure it exists. "
                    "CRITICAL TEST SEQUENCING AND VALIDATION REQUIREMENTS: "
                    "- Tests MUST be sequenced logically: create operations before read operations, read operations before update operations, update operations before delete operations. "
                    "- Related tests MUST be ordered to ensure dependencies are met: if test B depends on data created by test A, test A must come before test B. "
                    "- Each test MUST use valid, non-conflicting test data that ensures the test will pass (e.g., use unique IDs, valid formats, required parameters). "
                    "- Tests that create resources should use identifiers that subsequent tests can reference (e.g., if test 1 creates a charge with ID 'ch_test_123', test 2 can use that ID). "
                    "- Tests MUST use realistic data that matches the API requirements (e.g., valid email formats, proper currency codes, valid date formats). "
                    "- CRITICAL STATUS CODE REQUIREMENTS: "
                    "- Success tests (tests with valid parameters that should succeed): expected_status = 200 "
                    "- Error tests (tests designed to validate error handling): "
                    "  * Missing required parameters → expected_status = 400 (Bad Request) "
                    "  * Invalid parameter values (wrong type, format, etc.) → expected_status = 400 (Bad Request) "
                    "  * Resource not found (invalid IDs, non-existent resources) → expected_status = 404 (Not Found) "
                    "  * Authentication/authorization errors → expected_status = 401 (Unauthorized) or 403 (Forbidden) "
                    "  * Server/internal errors → expected_status = 500 (Internal Server Error) "
                    "- For each test, determine if it's a SUCCESS test or an ERROR test: "
                    "  * If test name contains 'missing', 'invalid', 'error', 'fail', 'not_found' → it's an ERROR test "
                    "  * If test provides all valid required parameters → it's a SUCCESS test (expected_status = 200) "
                    "- Example: Test 'test_create_payment_intent_missing_amount' → expected_status = 400 (not 200) "
                    "- Example: Test 'test_create_payment_intent' with all valid params → expected_status = 200 "
                    "- All SUCCESS tests MUST be designed to pass - use valid credentials, valid data formats, and expected parameter values. "
                    "- ERROR tests are intentionally designed to test error handling - set appropriate expected_status based on error type. "
                    "CRITICAL DATA TYPE REQUIREMENTS: "
                    "- Inspect context.full_code to determine the correct data types for all parameters. "
                    "- Pay attention to function signatures, type hints, and API documentation in the code to identify required parameter types. "
                    "- Use integers for parameters that expect whole numbers (e.g., amounts in cents, counts, IDs). "
                    "- Use floats only when decimal precision is required or explicitly specified in the code. "
                    "- Match the exact data types expected by the API or function signatures in the code. "
                    "- If the code shows type conversions (e.g., int(amount)), use the input type that matches the conversion. "
                    "Leverage the provided tool metadata and routes. If a tool expects parameters, populate realistic sample values. "
                    "For each test, construct JSON body with 'handler' key (NOT 'tool_name') and 'params' key: {{\"handler\": \"exact_handler_name_from_code\", \"params\": {{...}}}}. "
                    "The field context.full_code contains the entire agent source; parse it to find self.tool_map keys which are the actual handler names. "
                    "The field context.agent carries structured metadata about the deployed agent including name, description, goal, endpoints, and deployment info. Incorporate these details to choose HTTP paths and realistic payloads. "
                    "Context.handler_candidates lists Agent methods with inferred required/optional parameters—USE THE EXACT 'handler' VALUES FROM THIS ARRAY in your test bodies. "
                    "You MUST return at least the requested number of scenarios using EXACT handler names from the code. If context.handler_candidates is empty, parse context.full_code to extract self.tool_map keys. "
                    "Avoid duplicating any existing test names or method/path combinations supplied. "
                    "If information is missing, parse context.full_code to extract handler names from self.tool_map rather than using generic names. "
                    "Remember: The goal is to create tests that validate functionality AND always pass when executed in sequence. Each test MUST use an actual handler name from the generated code."
                ),
                "context": shared_context,
            },
            {
                "role": "planner",
                "instructions": (
                    "Generate comprehensive REST capability tests for the agent. "
                    "Always respond with valid minified JSON matching this schema: "
                    "{\"tests\":[{\"name\":\"string\",\"description\":\"string\",\"method\":\"GET|POST|PUT|PATCH|DELETE\","
                    "\"path\":\"/example\",\"expected_status\":200,\"headers\":{},\"query\":{},\"body\":{}}]}. "
                    "Do not include markdown fences, comments, trailing commas, ellipses, or unescaped newlines inside strings. "
                    f"Produce at least {min_required} scenarios (maximum 6) and ensure every tool or action is covered. "
                    "Prefer POST requests using tool dispatch when applicable. "
                    "CRITICAL HANDLER NAME REQUIREMENTS (MANDATORY - VALIDATION STEP): "
                    "- STEP 1: Extract the EXACT list of available handler names from context.handler_candidates or context.full_code. "
                    "- STEP 2: Parse context.full_code to find self.tool_map dictionary and extract ALL keys (these are the handler names). "
                    "- STEP 3: Create a list of valid handler names (e.g., ['create_charge', 'create_customer', 'create_refund', 'create_payment_intent']). "
                    "- STEP 4: For EACH test you create, verify the handler name exists in your valid handler list. "
                    "- STEP 5: If a handler name doesn't exist in the valid list, DO NOT use it - find the correct name from the code. "
                    "- NEVER use generic handler names like 'http_request', 'default_handler', 'handler', 'retrieve_customer', 'get_customer', etc. "
                    "- NEVER infer handler names - ONLY use names that are explicitly found in context.handler_candidates or context.full_code self.tool_map. "
                    "- Each test body MUST use the 'handler' key (NOT 'tool_name') with an exact handler name from the generated code. "
                    "- Example validation: If code has 'create_customer', DO NOT use 'retrieve_customer' or 'get_customer' - use 'create_customer' exactly. "
                    "- Example: If context.handler_candidates shows handlers ['create_charge', 'create_customer', 'create_refund'], use ONLY these EXACT names: {{\"handler\": \"create_charge\", \"params\": {{...}}}} "
                    "- Before generating each test, cross-reference the handler name with your valid handler list to ensure it exists. "
                    "CRITICAL TEST SEQUENCING AND VALIDATION REQUIREMENTS: "
                    "- Order tests logically: create operations → read operations → update operations → delete operations. "
                    "- Sequence related tests to ensure dependencies: if test B needs data from test A, place test A first. "
                    "- Use consistent, valid test data across related tests (e.g., same IDs, same resource references). "
                    "- Each test MUST use valid data formats and values that ensure the test will pass (e.g., valid emails, proper currency codes, required fields populated). "
                    "- CRITICAL STATUS CODE REQUIREMENTS: "
                    "- Success tests (tests with valid parameters that should succeed): expected_status = 200 "
                    "- Error tests (tests designed to validate error handling): "
                    "  * Missing required parameters → expected_status = 400 (Bad Request) "
                    "  * Invalid parameter values (wrong type, format, etc.) → expected_status = 400 (Bad Request) "
                    "  * Resource not found (invalid IDs, non-existent resources) → expected_status = 404 (Not Found) "
                    "  * Authentication/authorization errors → expected_status = 401 (Unauthorized) or 403 (Forbidden) "
                    "  * Server/internal errors → expected_status = 500 (Internal Server Error) "
                    "- For each test, determine if it's a SUCCESS test or an ERROR test: "
                    "  * If test name contains 'missing', 'invalid', 'error', 'fail', 'not_found' → it's an ERROR test "
                    "  * If test provides all valid required parameters → it's a SUCCESS test (expected_status = 200) "
                    "- Example: Test 'test_create_payment_intent_missing_amount' → expected_status = 400 (not 200) "
                    "- Example: Test 'test_create_payment_intent_invalid_amount' → expected_status = 400 (not 200) "
                    "- Example: Test 'test_create_payment_intent' with all valid params → expected_status = 200 "
                    "- All SUCCESS tests MUST be designed to pass - use valid credentials, proper data formats, and expected parameter values. "
                    "- ERROR tests are intentionally designed to test error handling - set appropriate expected_status based on error type. "
                    "- When creating resources, use identifiers that can be referenced in subsequent tests (e.g., test charge ID 'ch_test_123' can be used in later refund test). "
                    "CRITICAL DATA TYPE REQUIREMENTS: "
                    "- Inspect context.full_code to determine the correct data types for all parameters. "
                    "- Pay attention to function signatures, type hints, API calls, and any type conversions in the code. "
                    "- Use integers for parameters that expect whole numbers (e.g., amounts in smallest currency unit, counts, IDs, quantities). "
                    "- Use floats only when decimal precision is required or explicitly specified in the code. "
                    "- Match the exact data types expected by the API or function signatures in the code. "
                    "- Example: If code shows 'amount: int' or 'int(amount)', use integer values like 2000 (not 2000.0). "
                    "- Example: If code shows 'price: float' or 'float(price)', use float values like 19.99. "
                    "You can inspect context.full_code for implementation details and parameter requirements. "
                    "Context.agent includes descriptive metadata (name, description, goal, endpoints, deployment info). Use it to determine URL paths, headers, and sample data consistent with the agent's scenario. "
                    "Context.handler_candidates enumerates callable methods with 'handler' field—USE THESE EXACT HANDLER VALUES in test bodies with 'handler' key (NOT 'tool_name'). "
                    "Always include headers when a JSON body is present (e.g., Content-Type: application/json). "
                    "You MUST respond with at least the requested number of scenarios using EXACT handler names from context.handler_candidates or parsed from context.full_code. If you cannot infer specifics, parse context.full_code to extract self.tool_map keys rather than using generic handler names. "
                    "Before sending your answer, verify the JSON is syntactically valid and closes every array/object. "
                    "Remember: Tests should validate functionality AND always pass when executed in sequence. Each test MUST use an actual handler name from the generated code, never generic names."
                ),
                "context": shared_context,
                "example": {
                    "tests": [
                        {
                            "name": "Create payment intent capability",
                            "description": "Invoke the create_payment_intent handler with sample parameters.",
                            "method": "POST",
                            "path": shared_context["default_path"] or "/",
                            "expected_status": 200,
                            "headers": {"Content-Type": "application/json"},
                            "body": {
                                "handler": "create_payment_intent",
                                "params": {
                                    "amount": 2000,
                                    "currency": "usd",
                                    "description": "Capability test transaction"
                                }
                            }
                        }
                    ]
                },
            },
        ]

        try:
            vertexai_init(project=project, location=location)
            model = GenerativeModel(model_name)
            generation_config = GenerationConfig(
                temperature=0.1,
                top_p=0.9,
                max_output_tokens=4096,
                response_mime_type="application/json",
            )
            for idx, payload in enumerate(prompt_payloads, start=1):
                logger.info(
                    "[AgentPlanner] Capability test request attempt %d with payload keys=%s",
                    idx,
                    list(payload.keys()),
                )
                try:
                    text, finish_reason = self._generate_content_text(
                        model,
                        [json.dumps(payload)],
                        generation_config=generation_config,
                    )
                    if finish_reason:
                        logger.info(
                            "[AgentPlanner] Attempt %d finish reason: %s",
                            idx,
                            finish_reason,
                        )
                    if not text:
                        logger.warning(
                            "[AgentPlanner] Capability test attempt %d returned empty text response.",
                            idx,
                        )
                        continue
                    self._log_capability_response(text, idx)
                    data = self._parse_json_response(text, idx)
                    if data is None:
                        continue
                except Exception:
                    logger.exception(
                        "[AgentPlanner] Capability test attempt %d failed during Vertex AI call.",
                        idx,
                    )
                    continue

                if isinstance(data, dict) and "tests" in data:
                    tests = data["tests"]
                else:
                    tests = data

                scenarios: List[Dict[str, Any]] = []
                if not isinstance(tests, list):
                    logger.warning(
                        "[AgentPlanner] Capability test attempt %d returned non-list response type=%s",
                        idx,
                        type(tests).__name__,
                    )
                    continue

                for raw in tests:
                    normalized = self._normalize_scenario(raw, prompt_path)
                    if normalized:
                        scenarios.append(normalized)

                if scenarios:
                    logger.info(
                        "[AgentPlanner] Capability tests generated on attempt %d: count=%d",
                        idx,
                        len(scenarios),
                    )
                    return scenarios
                logger.warning(
                    "[AgentPlanner] Capability test attempt %d produced zero normalized scenarios.",
                    idx,
                )
        except Exception:
            logger.exception("[AgentPlanner] Error while requesting capability tests from Vertex AI.")
            return []
        logger.warning(
            "[AgentPlanner] Vertex AI returned no capability tests after %d attempts.",
            len(prompt_payloads),
        )
        return []

    def _parse_json_response(self, text: str, attempt: int) -> Optional[Any]:
        stripped = (text or "").strip()
        if not stripped:
            logger.warning("[AgentPlanner] Attempt %d returned empty text after stripping.", attempt)
            return None

        candidates: List[str] = [stripped]

        start = stripped.find("{")
        end = stripped.rfind("}")
        if start != -1 and end != -1 and start < end:
            candidates.append(stripped[start : end + 1])

        sanitized = re.sub(r",(\s*[}\]])", r"\1", stripped)
        if sanitized not in candidates:
            candidates.append(sanitized)

        raw_for_dump: Optional[str] = None
        last_error: Optional[json.JSONDecodeError] = None

        for idx, candidate in enumerate(candidates, start=1):
            repaired = self._repair_json(candidate)
            try:
                return json.loads(repaired)
            except json.JSONDecodeError as err:
                context = self._extract_error_context(repaired, err.pos)
                logger.warning(
                    "[AgentPlanner] Attempt %d JSON parse try %d failed: %s (context=%r)",
                    attempt,
                    idx,
                    err,
                    context,
                )
                salvaged = self._salvage_json_payload(candidate)
                if salvaged and salvaged != candidate:
                    try:
                        parsed = json.loads(salvaged)
                        logger.warning(
                            "[AgentPlanner] Attempt %d JSON salvage succeeded after repair try %d; truncated payload recovered.",
                            attempt,
                            idx,
                        )
                        return parsed
                    except json.JSONDecodeError:
                        logger.debug(
                            "[AgentPlanner] Attempt %d salvage parse failed after repair try %d.",
                            attempt,
                            idx,
                        )
                if raw_for_dump is None:
                    raw_for_dump = candidate
                last_error = err

        if raw_for_dump:
            dump_path = self._dump_failed_json(attempt, raw_for_dump)
            if dump_path:
                logger.warning(
                    "[AgentPlanner] Attempt %d raw capability response saved to %s for analysis.",
                    attempt,
                    dump_path,
                )

        if last_error:
            logger.error(
                "[AgentPlanner] All JSON parse attempts failed for attempt %d (last error: %s).",
                attempt,
                last_error,
            )
        else:
            logger.error("[AgentPlanner] All JSON parse attempts failed for attempt %d.", attempt)
        return None

    def _repair_json(self, candidate: str) -> str:
        result: List[str] = []
        in_string = False
        escape = False
        length = len(candidate)

        for i, ch in enumerate(candidate):
            next_ch = candidate[i + 1] if i + 1 < length else ""

            if in_string:
                if ch == '"' and not escape:
                    in_string = False
                escape = ch == "\\" and not escape
                if ch == "\n":
                    result.append("\\n")
                else:
                    result.append(ch)
                continue

            if ch == '"':
                in_string = True
                result.append(ch)
                continue

            if ch in "\r\n\t ":
                prev_ch = result[-1] if result else ""
                if prev_ch.isdigit() and next_ch.isdigit():
                    continue
                if ch in "\r\n":
                    continue
                if ch == " ":
                    result.append(ch)
                continue

            result.append(ch)

        repaired = "".join(result)
        repaired = re.sub(r",\s*([\]}])", r"\1", repaired)
        repaired = re.sub(r"}\s*{(?=\s*\"[^\"]+\"\s*:)", "},{", repaired)
        return repaired

    def _salvage_json_payload(self, payload: str) -> Optional[str]:
        if not payload:
            return None

        trimmed = self._trim_to_last_structural_boundary(payload)
        if not trimmed:
            return None

        completed = self._close_unbalanced_brackets(trimmed)
        if not completed:
            return None

        completed = completed.rstrip(",")
        if not completed.endswith("}") and not completed.endswith("]"):
            completed += "}"

        return completed

    def _trim_to_last_structural_boundary(self, payload: str) -> str:
        in_string = False
        escape = False
        last_safe_index = 0

        for index, ch in enumerate(payload):
            if in_string:
                if ch == '"' and not escape:
                    in_string = False
                escape = ch == "\\" and not escape
                continue

            if ch == '"':
                in_string = True
                escape = False
                continue

            if ch in "{[":
                continue

            if ch in "}]":
                last_safe_index = index + 1
                continue

            if ch == ",":
                last_safe_index = index
                continue

        trimmed = payload[:last_safe_index].rstrip(", \n\r\t")
        return trimmed

    def _close_unbalanced_brackets(self, payload: str) -> str:
        if not payload:
            return payload

        stack: List[str] = []
        in_string = False
        escape = False

        for ch in payload:
            if in_string:
                if ch == '"' and not escape:
                    in_string = False
                escape = ch == "\\" and not escape
                continue

            if ch == '"':
                in_string = True
                escape = False
                continue

            if ch in "{[":
                stack.append(ch)
            elif ch in "}]":
                if stack:
                    stack.pop()

        closing_parts = []
        for opener in reversed(stack):
            closing_parts.append("}" if opener == "{" else "]")

        return payload + "".join(closing_parts)

    def _generate_content_text(
        self,
        model: "GenerativeModel",
        contents: List[str],
        *,
        generation_config: "GenerationConfig",
    ) -> Tuple[Optional[str], Optional[str]]:
        try:
            responses = model.generate_content(
                contents,
                generation_config=generation_config,
                stream=True,
            )
        except TypeError:
            response = model.generate_content(
                contents,
                generation_config=generation_config,
            )
            return self._extract_vertex_text(response), self._extract_finish_reason(response)

        fragments: List[str] = []
        finish_reason: Optional[str] = None

        for response in responses:
            candidate = self._first_candidate(response)
            if not candidate:
                continue
            if finish_reason is None:
                finish_reason = getattr(candidate, "finish_reason", None)
            content = getattr(candidate, "content", None)
            parts = getattr(content, "parts", None) or []
            for part in parts:
                part_text = getattr(part, "text", None)
                if part_text:
                    fragments.append(part_text)

        return ("".join(fragments) if fragments else None, finish_reason)

    def _first_candidate(self, response: Any) -> Optional[Any]:
        candidates = getattr(response, "candidates", None)
        if not candidates:
            return None
        return candidates[0]

    def _extract_finish_reason(self, response: Any) -> Optional[str]:
        candidate = self._first_candidate(response)
        if not candidate:
            return None
        return getattr(candidate, "finish_reason", None)

    def _extract_error_context(self, payload: str, pos: int, *, radius: int = 80) -> str:
        start = max(pos - radius, 0)
        end = min(pos + radius, len(payload))
        snippet = payload[start:end]
        return snippet.replace("\n", "\\n").replace("\r", "\\r")

    def _dump_failed_json(self, attempt: int, raw_payload: str) -> Optional[Path]:
        try:
            dump_root = os.getenv("AGENT_PLANNER_DEBUG_DIR")
            if dump_root:
                base_path = Path(dump_root)
            else:
                base_path = Path.cwd() / "logs" / "agent_planner"
            base_path.mkdir(parents=True, exist_ok=True)
            timestamp = int(time.time() * 1000)
            file_path = base_path / f"capability_response_attempt_{attempt}_{timestamp}.json"
            file_path.write_text(raw_payload, encoding="utf-8")
            return file_path
        except Exception:
            logger.exception("[AgentPlanner] Failed to persist raw capability response for attempt %d.", attempt)
            return None

    def _extract_vertex_text(self, response: Any) -> Optional[str]:
        text = getattr(response, "text", None)
        if text:
            return text

        candidates = getattr(response, "candidates", None) or []
        for candidate in candidates:
            content = getattr(candidate, "content", None)
            parts = getattr(content, "parts", None)
            if not parts:
                continue
            fragments: List[str] = []
            for part in parts:
                part_text = getattr(part, "text", None)
                if part_text:
                    fragments.append(part_text)
            if fragments:
                return "".join(fragments)

        return None

    def _log_capability_response(self, text: str, attempt: int, chunk_size: int = 1000) -> None:
        if not text:
            return

        total_length = len(text)
        total_chunks = max(1, (total_length + chunk_size - 1) // chunk_size)

        logger.info(
            "[AgentPlanner] Raw capability response length=%d chars attempt=%d chunks=%d",
            total_length,
            attempt,
            total_chunks,
        )

        for chunk_index in range(total_chunks):
            start = chunk_index * chunk_size
            end = min(start + chunk_size, total_length)
            chunk = text[start:end]
            logger.info(
                "[AgentPlanner] Raw capability response chunk %d/%d attempt %d: %s",
                chunk_index + 1,
                total_chunks,
                attempt,
                chunk,
            )

    def _normalize_scenario(self, raw: Any, default_path: str) -> Optional[Dict[str, Any]]:
        if not isinstance(raw, dict):
            return None
        name = raw.get("name")
        method = (raw.get("method") or "POST").upper()
        path = raw.get("path") or default_path or "/"
        if not isinstance(path, str):
            path = default_path or "/"
        if not path.startswith("/"):
            path = "/" + path.lstrip()
        scenario = {
            "name": name or f"{method} {path} capability",
            "description": raw.get("description") or "AI-generated capability test.",
            "method": method,
            "path": path,
            "expected_status": raw.get("expected_status", 200),
        }
        headers = raw.get("headers")
        if isinstance(headers, dict):
            scenario["headers"] = headers
        body = raw.get("body")
        if body is not None:
            scenario["body"] = body
        query = raw.get("query")
        if isinstance(query, dict):
            scenario["query"] = query
        return scenario


agent_planner_service = AgentPlannerService()


