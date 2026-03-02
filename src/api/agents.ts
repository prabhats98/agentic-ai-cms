import api from './index';

export interface Agent {
  id: string;
  name: string;
  description?: string;
  prompt?: string;
  goal?: string;
  status: string;
  provider?: string;
  externalAgentId?: string;
  deploymentInfo?: {
    url?: string;
    deploymentId?: string;
    status?: string;
  };
  deployment?: {
    url?: string;
    deploymentId?: string;
    status?: string;
  };
  endpoints?: {
    http_base_url?: string;
  };
}

export interface CreateAgentRequest {
  prompt: string;
  name?: string;
  description?: string;
  goal?: string;
  config?: Record<string, any>;
}

export interface CreateBasicAgentRequest {
  name: string;
  description?: string;
  purpose?: string;
}

export interface AgentSuggestion {
  id: string;
  name: string;
  description: string;
  prompt_template: string;
  category?: string;
  use_case?: string;
}

export interface SecurityThreat {
  category: string;
  threat_type: string;
  description: string;
  level: string;
  matched_text: string;
  confidence: number;
}

export interface SecurityScanResult {
  is_safe: boolean;
  threat_count: number;
  highest_threat_level: string;
  threats: SecurityThreat[];
  sanitized_text?: string;
  scan_details: Record<string, any>;
}

export interface SecurityStatus {
  enabled: boolean;
  block_on_threat: boolean;
  pii_detection_enabled: boolean;
  injection_detection_enabled: boolean;
  redact_pii: boolean;
  pii_patterns_count: number;
  injection_patterns_count: number;
  jailbreak_patterns_count: number;
  harmful_patterns_count: number;
}

export interface OrchestratorRecommendation {
  model_id: string;
  model_name: string;
  score: number;
  rank: number;
  reasons: string[];
  warnings: string[];
  is_recommended: boolean;
}

export interface OrchestratorResult {
  selected_model_id: string;
  selected_model_name: string;
  selection_reason: string;
  task_type: string;
  complexity: string;
  recommendations: OrchestratorRecommendation[];
  user_can_override: boolean;
}

export interface GenSessionResponse {
  sessionId: string | null;
  assistant: string | null;
  model?: string;
  blocked?: boolean;
  security_result?: SecurityScanResult;
  message?: string;
  orchestrator?: OrchestratorResult;
}

export interface LLMModel {
  id: string;
  name: string;
  description: string;
  category: 'production' | 'preview';
  speed: 'fastest' | 'fast' | 'moderate';
  capabilities: string[];
  recommended_for: string[];
  is_default?: boolean;
}

export interface GenMessageResponse {
  assistant: string | null;
  blocked?: boolean;
  security_result?: SecurityScanResult;
  message?: string;
}

export type PlanFieldType = 'text' | 'url' | 'secret' | 'select' | 'boolean';

export interface PlanPrerequisite {
  key: string;
  label: string;
  description?: string;
  required: boolean;
  field_type: PlanFieldType;
  options?: { label: string; value: string }[];
  example?: string;
}

export interface PlanTestScenario {
  name: string;
  description?: string;
  method: string;
  path: string;
  headers?: Record<string, string>;
  query?: Record<string, string>;
  body?: unknown;
  expected_status?: number;
}

export interface AgentPlan {
  summary: string;
  prerequisites: PlanPrerequisite[];
  test_scenarios: PlanTestScenario[];
  notes: string[];
  generated_at: string;
}

export interface GenCodeResponse {
  code: string;
  plan?: AgentPlan;
  historyLength?: number;
  projectFiles?: Record<string, string>;
}

export interface GenerateAndDeployAgentRequest {
  prompt: string;
  agentName: string;
  description?: string;
  requirements?: string[];
  envVars?: Record<string, string>;
}

export interface GenerateAndDeployAgentResponse {
  success: boolean;
  sessionId?: string;
  agent: {
    id: string;
    name: string;
    description?: string;
    status: string;
    provider: string;
  };
  deployment: {
    deploymentId: string;
    agentResourceName?: string;
    provider: string;
    displayName: string;
    status: string;
    location?: string;
    projectId?: string;
    deploymentMethod?: string;
    message?: string;
    nextSteps?: string[];
  };
  codeGenerated: boolean;
  message: string;
  plan?: AgentPlan;
  testScenarios?: PlanTestScenario[];
}

export interface GenPlanRequest {
  sessionId: string;
  agentName?: string;
  description?: string;
}

export interface GenPlanResponse {
  plan: AgentPlan;
}

export interface GenHttpTestRequest {
  sessionId: string;
  method?: string;
  path?: string;
  headers?: Record<string, string>;
  query?: Record<string, string>;
  body?: unknown;
  includeAuth?: boolean;
  timeout?: number;
  config?: Record<string, any>;
}

export interface HttpTestResponse {
  success: boolean;
  status_code?: number;
  headers: Record<string, string>;
  body?: unknown;
  duration_ms: number;
  error?: string | null;
}

export interface UpdateCodeResponse {
  code: string;
  historyLength: number;
}

// Code Validation Types
export interface CodeSuggestion {
  type: 'optimization' | 'security' | 'style' | 'bug_fix' | 'enhancement';
  severity: 'low' | 'medium' | 'high' | 'critical';
  description: string;
  original_code?: string;
  suggested_code?: string;
  line_numbers?: number[];
}

export interface ModelValidationResult {
  model_name: string;
  model_provider: string;
  status: 'correct' | 'needs_improvement' | 'has_errors' | 'unknown';
  is_correct: boolean;
  correctness_score: number;
  summary: string;
  reasoning?: string;
  suggestions: CodeSuggestion[];
  optimized_code?: string;
  error?: string;
}

export interface CodeValidationResult {
  overall_status: 'correct' | 'needs_improvement' | 'has_errors' | 'unknown';
  consensus_correct: boolean;
  models: ModelValidationResult[];
  combined_suggestions: CodeSuggestion[];
  best_optimized_code?: string;
}

export interface ValidateCodeRequest {
  sessionId?: string;
  code?: string;
  context?: string;
  requirements?: string;
  models?: string[];  // ["deepseek-r1", "gemini"]
}

export interface ApplyValidationRequest {
  sessionId: string;
  optimizedCode: string;
}

// Demo mode flag - set to false to use real GCP Vertex AI backend
const DEMO_MODE = false;

// Simulated delay for realistic feel
const simulateDelay = (ms: number = 800) => new Promise(resolve => setTimeout(resolve, ms));

// Store conversation context for code generation
const demoConversationStore: Record<string, { messages: string[]; agentType: string }> = {};

// Dynamic code generation functions based on agent type
const generateAPIAgentCode = (context: string): string => {
  const hasStripe = context.includes('stripe');
  const hasSalesforce = context.includes('salesforce');
  const hasOAuth = context.includes('oauth');

  return `"""
KRE Agent Studio - API Integration Agent
Generated based on your requirements: ${hasStripe ? 'Stripe' : hasSalesforce ? 'Salesforce' : 'REST API'} integration
"""

import os
import requests
from typing import Dict, Any, Optional, List
from datetime import datetime
import json
import time

class Agent:
    """
    API Integration Agent - Connects to external APIs with authentication,
    retry logic, and comprehensive error handling.
    """
    
    def __init__(self):
        self.name = "API Integration Agent"
        self.version = "1.0.0"
        self.api_base_url = os.environ.get("API_BASE_URL", "")
        self.api_key = os.environ.get("API_KEY", "")
        self.timeout = int(os.environ.get("TIMEOUT", "30"))
        self.max_retries = 3
        
        self.tool_map = {
            "test_connection": self._test_connection,
            "fetch_data": self._fetch_data,
            "post_data": self._post_data,
            "update_data": self._update_data,
            "delete_data": self._delete_data,
        }
    
    def __call__(self, request: Dict[str, Any] = None, **kwargs) -> Dict[str, Any]:
        if request is None:
            return {"status": "error", "message": "No request provided", "available_handlers": list(self.tool_map.keys())}
        
        handler_name = request.get("handler") or request.get("tool_name")
        params = request.get("params") or request.get("tool_parameters") or {}
        
        if not handler_name:
            return {"status": "error", "message": "No handler specified", "available_handlers": list(self.tool_map.keys())}
        
        handler = self.tool_map.get(handler_name)
        if not handler:
            return {"status": "error", "message": f"Unknown handler: {handler_name}", "available_handlers": list(self.tool_map.keys())}
        
        try:
            result = handler(params)
            return {"status": "success", "result": result, "handler": handler_name}
        except Exception as e:
            return {"status": "error", "message": str(e), "handler": handler_name}
    
    def _get_headers(self) -> Dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "User-Agent": "KRE-Agent-Studio/1.0"
        }
    
    def _make_request(self, method: str, endpoint: str, data: Any = None, retries: int = 0) -> Dict[str, Any]:
        url = f"{self.api_base_url}{endpoint}"
        try:
            response = requests.request(
                method=method,
                url=url,
                headers=self._get_headers(),
                json=data,
                timeout=self.timeout
            )
            response.raise_for_status()
            return {"success": True, "data": response.json(), "status_code": response.status_code}
        except requests.exceptions.RequestException as e:
            if retries < self.max_retries:
                time.sleep(2 ** retries)
                return self._make_request(method, endpoint, data, retries + 1)
            return {"success": False, "error": str(e), "status_code": getattr(e.response, 'status_code', None)}
    
    def _test_connection(self, params: Dict[str, Any]) -> Dict[str, Any]:
        result = self._make_request("GET", "/health")
        return {"connected": result.get("success", False), "details": result}
    
    def _fetch_data(self, params: Dict[str, Any]) -> Dict[str, Any]:
        endpoint = params.get("endpoint", "/")
        return self._make_request("GET", endpoint)
    
    def _post_data(self, params: Dict[str, Any]) -> Dict[str, Any]:
        endpoint = params.get("endpoint", "/")
        data = params.get("data", {})
        return self._make_request("POST", endpoint, data)
    
    def _update_data(self, params: Dict[str, Any]) -> Dict[str, Any]:
        endpoint = params.get("endpoint", "/")
        data = params.get("data", {})
        return self._make_request("PUT", endpoint, data)
    
    def _delete_data(self, params: Dict[str, Any]) -> Dict[str, Any]:
        endpoint = params.get("endpoint", "/")
        return self._make_request("DELETE", endpoint)

agent = Agent()
`;
};

const generateDataAgentCode = (context: string): string => {
  return `"""
KRE Agent Studio - Data Processing Agent
Handles data transformation, validation, and processing pipelines.
"""

import os
import json
from typing import Dict, Any, List, Optional
from datetime import datetime
import re

class Agent:
    """
    Data Processing Agent - Transforms, validates, and processes data
    from multiple sources with configurable pipelines.
    """
    
    def __init__(self):
        self.name = "Data Processing Agent"
        self.version = "1.0.0"
        self.input_source = os.environ.get("INPUT_SOURCE", "")
        self.output_destination = os.environ.get("OUTPUT_DESTINATION", "")
        
        self.tool_map = {
            "process_data": self._process_data,
            "validate": self._validate_data,
            "transform": self._transform_data,
            "aggregate": self._aggregate_data,
            "filter": self._filter_data,
        }
    
    def __call__(self, request: Dict[str, Any] = None, **kwargs) -> Dict[str, Any]:
        if request is None:
            return {"status": "error", "message": "No request provided", "available_handlers": list(self.tool_map.keys())}
        
        handler_name = request.get("handler") or request.get("tool_name")
        params = request.get("params") or request.get("tool_parameters") or {}
        
        handler = self.tool_map.get(handler_name)
        if not handler:
            return {"status": "error", "message": f"Unknown handler: {handler_name}", "available_handlers": list(self.tool_map.keys())}
        
        try:
            result = handler(params)
            return {"status": "success", "result": result, "handler": handler_name, "processed_at": datetime.utcnow().isoformat()}
        except Exception as e:
            return {"status": "error", "message": str(e), "handler": handler_name}
    
    def _process_data(self, params: Dict[str, Any]) -> Dict[str, Any]:
        data = params.get("data", [])
        operations = params.get("operations", ["clean", "normalize"])
        
        processed = data
        for op in operations:
            if op == "clean":
                processed = [item for item in processed if item is not None]
            elif op == "normalize":
                if processed and isinstance(processed[0], (int, float)):
                    max_val = max(processed) if processed else 1
                    processed = [x / max_val for x in processed] if max_val else processed
        
        return {"original_count": len(data), "processed_count": len(processed), "data": processed}
    
    def _validate_data(self, params: Dict[str, Any]) -> Dict[str, Any]:
        data = params.get("data", {})
        schema = params.get("schema", {})
        errors = []
        
        for field, rules in schema.items():
            if rules.get("required") and field not in data:
                errors.append(f"Missing required field: {field}")
            if field in data and rules.get("type"):
                expected_type = rules["type"]
                if expected_type == "string" and not isinstance(data[field], str):
                    errors.append(f"Field {field} should be string")
                elif expected_type == "number" and not isinstance(data[field], (int, float)):
                    errors.append(f"Field {field} should be number")
        
        return {"valid": len(errors) == 0, "errors": errors, "fields_checked": len(schema)}
    
    def _transform_data(self, params: Dict[str, Any]) -> Dict[str, Any]:
        data = params.get("data", {})
        mappings = params.get("mappings", {})
        
        transformed = {}
        for new_key, old_key in mappings.items():
            if old_key in data:
                transformed[new_key] = data[old_key]
        
        return {"transformed": transformed, "mappings_applied": len(mappings)}
    
    def _aggregate_data(self, params: Dict[str, Any]) -> Dict[str, Any]:
        data = params.get("data", [])
        group_by = params.get("group_by", None)
        
        if not data:
            return {"aggregated": {}, "count": 0}
        
        if group_by and isinstance(data[0], dict):
            groups = {}
            for item in data:
                key = item.get(group_by, "unknown")
                if key not in groups:
                    groups[key] = []
                groups[key].append(item)
            return {"aggregated": {k: len(v) for k, v in groups.items()}, "groups": len(groups)}
        
        return {"count": len(data), "sum": sum(data) if all(isinstance(x, (int, float)) for x in data) else None}
    
    def _filter_data(self, params: Dict[str, Any]) -> Dict[str, Any]:
        data = params.get("data", [])
        conditions = params.get("conditions", {})
        
        filtered = data
        for field, value in conditions.items():
            if isinstance(data[0], dict) if data else False:
                filtered = [item for item in filtered if item.get(field) == value]
        
        return {"original_count": len(data), "filtered_count": len(filtered), "data": filtered}

agent = Agent()
`;
};

const generateSupportAgentCode = (context: string): string => {
  return `"""
KRE Agent Studio - Customer Support Agent
Intelligent support agent with FAQ handling, sentiment analysis, and escalation.
"""

import os
from typing import Dict, Any, List, Optional
from datetime import datetime
import re

class Agent:
    """
    Customer Support Agent - Handles customer inquiries, FAQs,
    sentiment analysis, and escalation to human agents.
    """
    
    def __init__(self):
        self.name = "Customer Support Agent"
        self.version = "1.0.0"
        self.knowledge_base_url = os.environ.get("KNOWLEDGE_BASE_URL", "")
        self.escalation_email = os.environ.get("ESCALATION_EMAIL", "")
        
        # Sample FAQ database
        self.faq_db = {
            "password": "To reset your password, go to Settings > Security > Reset Password, or click 'Forgot Password' on the login page.",
            "billing": "For billing inquiries, please visit your Account > Billing section or contact billing@company.com.",
            "refund": "Refunds are processed within 5-7 business days. Please provide your order number for faster processing.",
            "shipping": "Standard shipping takes 3-5 business days. Express shipping is available for 1-2 day delivery.",
            "account": "To manage your account, log in and navigate to Settings. You can update profile, preferences, and security options.",
        }
        
        self.tool_map = {
            "answer_question": self._answer_question,
            "analyze_sentiment": self._analyze_sentiment,
            "escalate": self._escalate_to_human,
            "get_faq": self._get_faq,
            "log_interaction": self._log_interaction,
        }
    
    def __call__(self, request: Dict[str, Any] = None, **kwargs) -> Dict[str, Any]:
        if request is None:
            return {"status": "error", "message": "No request provided", "available_handlers": list(self.tool_map.keys())}
        
        handler_name = request.get("handler") or request.get("tool_name")
        params = request.get("params") or request.get("tool_parameters") or {}
        
        handler = self.tool_map.get(handler_name)
        if not handler:
            return {"status": "error", "message": f"Unknown handler: {handler_name}", "available_handlers": list(self.tool_map.keys())}
        
        try:
            result = handler(params)
            return {"status": "success", "result": result, "handler": handler_name}
        except Exception as e:
            return {"status": "error", "message": str(e), "handler": handler_name}
    
    def _answer_question(self, params: Dict[str, Any]) -> Dict[str, Any]:
        question = params.get("question", "").lower()
        
        # Find matching FAQ
        for keyword, answer in self.faq_db.items():
            if keyword in question:
                return {"answered": True, "answer": answer, "source": "faq", "confidence": 0.9}
        
        return {
            "answered": False,
            "answer": "I couldn't find a specific answer. Would you like me to connect you with a support agent?",
            "source": "fallback",
            "confidence": 0.3,
            "suggest_escalation": True
        }
    
    def _analyze_sentiment(self, params: Dict[str, Any]) -> Dict[str, Any]:
        text = params.get("text", "").lower()
        
        positive_words = ["thank", "great", "excellent", "happy", "love", "amazing", "helpful"]
        negative_words = ["angry", "frustrated", "terrible", "awful", "hate", "worst", "disappointed"]
        
        positive_count = sum(1 for word in positive_words if word in text)
        negative_count = sum(1 for word in negative_words if word in text)
        
        if positive_count > negative_count:
            sentiment = "positive"
            score = min(1.0, 0.5 + positive_count * 0.1)
        elif negative_count > positive_count:
            sentiment = "negative"
            score = max(0.0, 0.5 - negative_count * 0.1)
        else:
            sentiment = "neutral"
            score = 0.5
        
        return {"sentiment": sentiment, "score": score, "requires_attention": sentiment == "negative"}
    
    def _escalate_to_human(self, params: Dict[str, Any]) -> Dict[str, Any]:
        issue = params.get("issue", "")
        priority = params.get("priority", "normal")
        customer_id = params.get("customer_id", "unknown")
        
        ticket_id = f"TKT-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}"
        
        return {
            "escalated": True,
            "ticket_id": ticket_id,
            "priority": priority,
            "message": f"Your issue has been escalated to our support team. Ticket ID: {ticket_id}",
            "estimated_response": "24 hours" if priority == "normal" else "4 hours"
        }
    
    def _get_faq(self, params: Dict[str, Any]) -> Dict[str, Any]:
        category = params.get("category", None)
        if category and category in self.faq_db:
            return {"faq": {category: self.faq_db[category]}}
        return {"faq": self.faq_db, "categories": list(self.faq_db.keys())}
    
    def _log_interaction(self, params: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "logged": True,
            "interaction_id": f"INT-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}",
            "timestamp": datetime.utcnow().isoformat()
        }

agent = Agent()
`;
};

const generateEmailAgentCode = (context: string): string => {
  return `"""
KRE Agent Studio - Email Automation Agent
Handles email sending, templates, and delivery tracking.
"""

import os
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from typing import Dict, Any, List, Optional
from datetime import datetime
import re

class Agent:
    """
    Email Automation Agent - Sends emails with templates,
    scheduling, and delivery tracking capabilities.
    """
    
    def __init__(self):
        self.name = "Email Automation Agent"
        self.version = "1.0.0"
        self.smtp_host = os.environ.get("SMTP_HOST", "smtp.gmail.com")
        self.smtp_port = int(os.environ.get("SMTP_PORT", "587"))
        self.smtp_user = os.environ.get("SMTP_USER", "")
        self.smtp_password = os.environ.get("SMTP_PASSWORD", "")
        
        self.templates = {
            "welcome": {
                "subject": "Welcome to {company_name}!",
                "body": "Hi {name},\\n\\nWelcome to {company_name}! We're excited to have you on board.\\n\\nBest regards,\\nThe Team"
            },
            "notification": {
                "subject": "Notification: {title}",
                "body": "Hi {name},\\n\\n{message}\\n\\nBest regards,\\nThe Team"
            },
            "reminder": {
                "subject": "Reminder: {title}",
                "body": "Hi {name},\\n\\nThis is a reminder about: {message}\\n\\nBest regards,\\nThe Team"
            }
        }
        
        self.tool_map = {
            "send_email": self._send_email,
            "send_template": self._send_template_email,
            "validate_email": self._validate_email,
            "list_templates": self._list_templates,
        }
    
    def __call__(self, request: Dict[str, Any] = None, **kwargs) -> Dict[str, Any]:
        if request is None:
            return {"status": "error", "message": "No request provided", "available_handlers": list(self.tool_map.keys())}
        
        handler_name = request.get("handler") or request.get("tool_name")
        params = request.get("params") or request.get("tool_parameters") or {}
        
        handler = self.tool_map.get(handler_name)
        if not handler:
            return {"status": "error", "message": f"Unknown handler: {handler_name}", "available_handlers": list(self.tool_map.keys())}
        
        try:
            result = handler(params)
            return {"status": "success", "result": result, "handler": handler_name}
        except Exception as e:
            return {"status": "error", "message": str(e), "handler": handler_name}
    
    def _validate_email(self, params: Dict[str, Any]) -> Dict[str, Any]:
        email = params.get("email", "")
        pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\\.[a-zA-Z]{2,}$'
        is_valid = bool(re.match(pattern, email))
        return {"email": email, "valid": is_valid}
    
    def _send_email(self, params: Dict[str, Any]) -> Dict[str, Any]:
        to_email = params.get("to", "")
        subject = params.get("subject", "")
        body = params.get("body", "")
        
        if not all([to_email, subject, body]):
            return {"sent": False, "error": "Missing required fields: to, subject, body"}
        
        # In demo mode, simulate sending
        email_id = f"EMAIL-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}"
        return {
            "sent": True,
            "email_id": email_id,
            "to": to_email,
            "subject": subject,
            "timestamp": datetime.utcnow().isoformat()
        }
    
    def _send_template_email(self, params: Dict[str, Any]) -> Dict[str, Any]:
        template_name = params.get("template", "")
        to_email = params.get("to", "")
        variables = params.get("variables", {})
        
        if template_name not in self.templates:
            return {"sent": False, "error": f"Template not found: {template_name}", "available": list(self.templates.keys())}
        
        template = self.templates[template_name]
        subject = template["subject"].format(**variables) if variables else template["subject"]
        body = template["body"].format(**variables) if variables else template["body"]
        
        return self._send_email({"to": to_email, "subject": subject, "body": body})
    
    def _list_templates(self, params: Dict[str, Any]) -> Dict[str, Any]:
        return {"templates": list(self.templates.keys()), "details": self.templates}

agent = Agent()
`;
};

const generateSearchAgentCode = (context: string): string => {
  return `"""
KRE Agent Studio - Search & Retrieval Agent
Semantic search and document retrieval with embedding support.
"""

import os
from typing import Dict, Any, List, Optional
from datetime import datetime
import re
import hashlib

class Agent:
    """
    Search & Retrieval Agent - Performs semantic and keyword search
    across documents with indexing and retrieval capabilities.
    """
    
    def __init__(self):
        self.name = "Search & Retrieval Agent"
        self.version = "1.0.0"
        self.index_path = os.environ.get("INDEX_PATH", "./index")
        self.embedding_model = os.environ.get("EMBEDDING_MODEL", "text-embedding-005")
        
        # In-memory document store for demo
        self.documents: Dict[str, Dict[str, Any]] = {}
        self.index: Dict[str, List[str]] = {}  # keyword -> doc_ids
        
        self.tool_map = {
            "search": self._search,
            "semantic_search": self._semantic_search,
            "index_document": self._index_document,
            "get_document": self._get_document,
            "delete_document": self._delete_document,
        }
    
    def __call__(self, request: Dict[str, Any] = None, **kwargs) -> Dict[str, Any]:
        if request is None:
            return {"status": "error", "message": "No request provided", "available_handlers": list(self.tool_map.keys())}
        
        handler_name = request.get("handler") or request.get("tool_name")
        params = request.get("params") or request.get("tool_parameters") or {}
        
        handler = self.tool_map.get(handler_name)
        if not handler:
            return {"status": "error", "message": f"Unknown handler: {handler_name}", "available_handlers": list(self.tool_map.keys())}
        
        try:
            result = handler(params)
            return {"status": "success", "result": result, "handler": handler_name}
        except Exception as e:
            return {"status": "error", "message": str(e), "handler": handler_name}
    
    def _generate_doc_id(self, content: str) -> str:
        return hashlib.md5(content.encode()).hexdigest()[:12]
    
    def _tokenize(self, text: str) -> List[str]:
        return re.findall(r'\\b\\w+\\b', text.lower())
    
    def _index_document(self, params: Dict[str, Any]) -> Dict[str, Any]:
        content = params.get("content", "")
        metadata = params.get("metadata", {})
        doc_id = params.get("doc_id") or self._generate_doc_id(content)
        
        self.documents[doc_id] = {
            "content": content,
            "metadata": metadata,
            "indexed_at": datetime.utcnow().isoformat()
        }
        
        # Build keyword index
        tokens = self._tokenize(content)
        for token in set(tokens):
            if token not in self.index:
                self.index[token] = []
            if doc_id not in self.index[token]:
                self.index[token].append(doc_id)
        
        return {"indexed": True, "doc_id": doc_id, "tokens": len(tokens)}
    
    def _search(self, params: Dict[str, Any]) -> Dict[str, Any]:
        query = params.get("query", "")
        limit = params.get("limit", 10)
        
        query_tokens = self._tokenize(query)
        doc_scores: Dict[str, int] = {}
        
        for token in query_tokens:
            if token in self.index:
                for doc_id in self.index[token]:
                    doc_scores[doc_id] = doc_scores.get(doc_id, 0) + 1
        
        sorted_docs = sorted(doc_scores.items(), key=lambda x: x[1], reverse=True)[:limit]
        
        results = []
        for doc_id, score in sorted_docs:
            doc = self.documents.get(doc_id, {})
            results.append({
                "doc_id": doc_id,
                "score": score / len(query_tokens) if query_tokens else 0,
                "content": doc.get("content", "")[:200] + "...",
                "metadata": doc.get("metadata", {})
            })
        
        return {"query": query, "results": results, "total": len(results)}
    
    def _semantic_search(self, params: Dict[str, Any]) -> Dict[str, Any]:
        # In demo mode, fall back to keyword search
        # In production, this would use embeddings
        return self._search(params)
    
    def _get_document(self, params: Dict[str, Any]) -> Dict[str, Any]:
        doc_id = params.get("doc_id", "")
        if doc_id in self.documents:
            return {"found": True, "document": self.documents[doc_id]}
        return {"found": False, "doc_id": doc_id}
    
    def _delete_document(self, params: Dict[str, Any]) -> Dict[str, Any]:
        doc_id = params.get("doc_id", "")
        if doc_id in self.documents:
            del self.documents[doc_id]
            # Clean up index
            for token in list(self.index.keys()):
                if doc_id in self.index[token]:
                    self.index[token].remove(doc_id)
            return {"deleted": True, "doc_id": doc_id}
        return {"deleted": False, "doc_id": doc_id, "error": "Document not found"}

agent = Agent()
`;
};

const generateWebhookAgentCode = (context: string): string => {
  return `"""
KRE Agent Studio - Webhook Handler Agent
Processes incoming webhooks with signature verification and event routing.
"""

import os
import hmac
import hashlib
from typing import Dict, Any, List, Optional, Callable
from datetime import datetime
import json

class Agent:
    """
    Webhook Handler Agent - Receives and processes webhooks
    with signature verification and event-based routing.
    """
    
    def __init__(self):
        self.name = "Webhook Handler Agent"
        self.version = "1.0.0"
        self.webhook_secret = os.environ.get("WEBHOOK_SECRET", "")
        self.allowed_sources = os.environ.get("ALLOWED_SOURCES", "").split(",")
        
        # Event handlers registry
        self.event_handlers: Dict[str, Callable] = {
            "payment.completed": self._handle_payment_completed,
            "user.created": self._handle_user_created,
            "order.updated": self._handle_order_updated,
            "subscription.cancelled": self._handle_subscription_cancelled,
        }
        
        self.tool_map = {
            "process_webhook": self._process_webhook,
            "verify_signature": self._verify_signature,
            "list_events": self._list_supported_events,
            "get_event_log": self._get_event_log,
        }
        
        self.event_log: List[Dict[str, Any]] = []
    
    def __call__(self, request: Dict[str, Any] = None, **kwargs) -> Dict[str, Any]:
        if request is None:
            return {"status": "error", "message": "No request provided", "available_handlers": list(self.tool_map.keys())}
        
        handler_name = request.get("handler") or request.get("tool_name")
        params = request.get("params") or request.get("tool_parameters") or {}
        
        handler = self.tool_map.get(handler_name)
        if not handler:
            return {"status": "error", "message": f"Unknown handler: {handler_name}", "available_handlers": list(self.tool_map.keys())}
        
        try:
            result = handler(params)
            return {"status": "success", "result": result, "handler": handler_name}
        except Exception as e:
            return {"status": "error", "message": str(e), "handler": handler_name}
    
    def _verify_signature(self, params: Dict[str, Any]) -> Dict[str, Any]:
        payload = params.get("payload", "")
        signature = params.get("signature", "")
        
        if not self.webhook_secret:
            return {"verified": False, "error": "Webhook secret not configured"}
        
        expected = hmac.new(
            self.webhook_secret.encode(),
            payload.encode() if isinstance(payload, str) else json.dumps(payload).encode(),
            hashlib.sha256
        ).hexdigest()
        
        is_valid = hmac.compare_digest(signature, expected)
        return {"verified": is_valid, "signature_provided": signature[:20] + "..." if signature else None}
    
    def _process_webhook(self, params: Dict[str, Any]) -> Dict[str, Any]:
        event_type = params.get("event") or params.get("type", "unknown")
        data = params.get("data", {})
        source_ip = params.get("source_ip", "")
        
        # Log the event
        event_record = {
            "event_id": f"EVT-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}",
            "event_type": event_type,
            "received_at": datetime.utcnow().isoformat(),
            "source_ip": source_ip,
            "data_keys": list(data.keys()) if isinstance(data, dict) else []
        }
        self.event_log.append(event_record)
        
        # Route to appropriate handler
        if event_type in self.event_handlers:
            handler_result = self.event_handlers[event_type](data)
            return {
                "processed": True,
                "event_id": event_record["event_id"],
                "event_type": event_type,
                "handler_result": handler_result
            }
        
        return {
            "processed": False,
            "event_id": event_record["event_id"],
            "event_type": event_type,
            "message": f"No handler registered for event type: {event_type}",
            "supported_events": list(self.event_handlers.keys())
        }
    
    def _handle_payment_completed(self, data: Dict[str, Any]) -> Dict[str, Any]:
        return {"action": "payment_processed", "amount": data.get("amount"), "currency": data.get("currency")}
    
    def _handle_user_created(self, data: Dict[str, Any]) -> Dict[str, Any]:
        return {"action": "user_onboarded", "user_id": data.get("user_id"), "email": data.get("email")}
    
    def _handle_order_updated(self, data: Dict[str, Any]) -> Dict[str, Any]:
        return {"action": "order_status_updated", "order_id": data.get("order_id"), "status": data.get("status")}
    
    def _handle_subscription_cancelled(self, data: Dict[str, Any]) -> Dict[str, Any]:
        return {"action": "subscription_ended", "subscription_id": data.get("subscription_id")}
    
    def _list_supported_events(self, params: Dict[str, Any]) -> Dict[str, Any]:
        return {"supported_events": list(self.event_handlers.keys())}
    
    def _get_event_log(self, params: Dict[str, Any]) -> Dict[str, Any]:
        limit = params.get("limit", 50)
        return {"events": self.event_log[-limit:], "total": len(self.event_log)}

agent = Agent()
`;
};

const generateGeneralAgentCode = (context: string): string => {
  return `"""
KRE Agent Studio - Custom Agent
A flexible agent template for general-purpose tasks.
"""

import os
from typing import Dict, Any, List, Optional
from datetime import datetime

class Agent:
    """
    Custom Agent - A flexible template that can be extended
    for various use cases and integrations.
    """
    
    def __init__(self):
        self.name = "Custom Agent"
        self.version = "1.0.0"
        self.created_at = datetime.utcnow().isoformat()
        self.config_path = os.environ.get("CONFIG_PATH", "")
        
        self.tool_map = {
            "execute": self._execute_task,
            "process": self._process_input,
            "query": self._query_data,
            "health": self._health_check,
        }
    
    def __call__(self, request: Dict[str, Any] = None, **kwargs) -> Dict[str, Any]:
        if request is None:
            return {
                "status": "error",
                "message": "No request provided",
                "available_handlers": list(self.tool_map.keys())
            }
        
        handler_name = request.get("handler") or request.get("tool_name")
        params = request.get("params") or request.get("tool_parameters") or {}
        
        if not handler_name:
            return {
                "status": "error",
                "message": "No handler specified",
                "available_handlers": list(self.tool_map.keys())
            }
        
        handler = self.tool_map.get(handler_name)
        if not handler:
            return {
                "status": "error",
                "message": f"Unknown handler: {handler_name}",
                "available_handlers": list(self.tool_map.keys())
            }
        
        try:
            result = handler(params)
            return {
                "status": "success",
                "result": result,
                "handler": handler_name,
                "timestamp": datetime.utcnow().isoformat()
            }
        except Exception as e:
            return {
                "status": "error",
                "message": str(e),
                "handler": handler_name
            }
    
    def _execute_task(self, params: Dict[str, Any]) -> Dict[str, Any]:
        task = params.get("task", "default")
        return {
            "task": task,
            "executed": True,
            "timestamp": datetime.utcnow().isoformat()
        }
    
    def _process_input(self, params: Dict[str, Any]) -> Dict[str, Any]:
        data = params.get("data", {})
        return {
            "processed": True,
            "input_keys": list(data.keys()) if isinstance(data, dict) else [],
            "timestamp": datetime.utcnow().isoformat()
        }
    
    def _query_data(self, params: Dict[str, Any]) -> Dict[str, Any]:
        query = params.get("query", "")
        return {
            "query": query,
            "results": [],
            "count": 0
        }
    
    def _health_check(self, params: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "healthy": True,
            "agent_name": self.name,
            "version": self.version,
            "uptime": "running",
            "timestamp": datetime.utcnow().isoformat()
        }

agent = Agent()
`;
};

// Generate project scaffolding files based on agent type
const generateProjectFiles = (agentType: string, agentCode: string): Record<string, string> => {
  // Extract agent name and imports from code
  const nameMatch = agentCode.match(/self\.name\s*=\s*"([^"]+)"/);
  const agentName = nameMatch ? nameMatch[1] : 'Custom Agent';
  const usesRequests = agentCode.includes('import requests');
  const usesSmtplib = agentCode.includes('import smtplib');
  const usesHashlib = agentCode.includes('import hashlib');
  const usesHmac = agentCode.includes('import hmac');

  // Build requirements based on actual imports
  const requirements: string[] = ['flask==3.0.0', 'gunicorn==21.2.0', 'python-dotenv==1.0.0'];
  if (usesRequests) requirements.push('requests==2.31.0');
  if (agentType === 'search') requirements.push('google-cloud-aiplatform==1.38.1');
  if (agentType === 'data') requirements.push('pandas==2.1.4', 'numpy==1.26.2');

  // Env vars from code
  const envMatches = agentCode.match(/os\.environ\.get\("([^"]+)"[^)]*\)/g) || [];
  const envVars = envMatches.map(m => {
    const key = m.match(/"([^"]+)"/)?.[1] || '';
    const defaultVal = m.match(/,\s*"([^"]*)"/)?.[1] || '';
    return `${key}=${defaultVal}`;
  });

  const files: Record<string, string> = {};

  // requirements.txt
  files['requirements.txt'] = requirements.join('\n') + '\n';

  // Dockerfile
  files['Dockerfile'] = `FROM python:3.11-slim

WORKDIR /app

# Install dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY . .

# Expose port
EXPOSE 8080

# Health check
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s \\
  CMD curl -f http://localhost:8080/health || exit 1

# Run the application
CMD ["gunicorn", "--bind", "0.0.0.0:8080", "--workers", "2", "--timeout", "120", "app:app"]
`;

  // README.md
  files['README.md'] = `# ${agentName}

> Auto-generated by KRE Agent Studio

## Overview

${agentType === 'api' ? 'REST API integration agent with retry logic, authentication, and error handling.' :
      agentType === 'data' ? 'Data processing agent with validation, transformation, and aggregation pipelines.' :
        agentType === 'support' ? 'Intelligent customer support agent with FAQ handling, sentiment analysis, and escalation.' :
          agentType === 'email' ? 'Email automation agent supporting templates, scheduling, and delivery tracking.' :
            agentType === 'search' ? 'Search & retrieval agent with semantic and keyword search capabilities.' :
              agentType === 'webhook' ? 'Webhook handler with signature verification and event-based routing.' :
                'Flexible agent template for general-purpose tasks.'}

## Quick Start

\`\`\`bash
# Install dependencies
pip install -r requirements.txt

# Set environment variables
cp .env.example .env
# Edit .env with your values

# Run locally
python app.py
\`\`\`

## Docker

\`\`\`bash
docker build -t ${agentName.toLowerCase().replace(/\s+/g, '-')} .
docker run -p 8080:8080 --env-file .env ${agentName.toLowerCase().replace(/\s+/g, '-')}
\`\`\`

## API Endpoints

| Method | Path      | Description         |
|--------|-----------|---------------------|
| GET    | /health   | Health check        |
| POST   | /         | Execute agent task  |

## Project Structure

\`\`\`
.
├── agent.py            # Agent logic
├── app.py              # Flask server entry point
├── requirements.txt    # Python dependencies
├── Dockerfile          # Container configuration
├── .env.example        # Environment variable template
├── .gitignore          # Git ignore rules
└── README.md           # This file
\`\`\`

## License

MIT
`;

  // .env.example
  files['.env.example'] = `# ${agentName} — Environment Variables\n# Copy this file to .env and fill in the values\n\n${envVars.length > 0 ? envVars.join('\n') : '# No environment variables required'}\n\n# Server configuration\nPORT=8080\nLOG_LEVEL=info\n`;

  // .gitignore
  files['.gitignore'] = `# Python
__pycache__/
*.py[cod]
*$py.class
*.egg-info/
dist/
build/
*.egg

# Virtual environments
venv/
.env

# IDE
.vscode/
.idea/
*.swp
*.swo

# OS
.DS_Store
Thumbs.db

# Docker
*.log
`;

  // app.py — Flask server wrapper
  files['app.py'] = `"""
Flask server entry point for ${agentName}.
Auto-generated by KRE Agent Studio.
"""

import os
import json
import logging
from flask import Flask, request, jsonify
from dotenv import load_dotenv
from agent import agent

load_dotenv()

app = Flask(__name__)
logging.basicConfig(level=os.environ.get("LOG_LEVEL", "info").upper())
logger = logging.getLogger(__name__)


@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "healthy", "agent": agent.name, "version": agent.version})


@app.route("/", methods=["POST"])
def run_agent():
    try:
        body = request.get_json(silent=True) or {}
        result = agent(body)
        return jsonify(result)
    except Exception as e:
        logger.exception("Agent execution failed")
        return jsonify({"status": "error", "message": str(e)}), 500


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8080))
    app.run(host="0.0.0.0", port=port, debug=True)
`;

  return files;
};

// Demo conversation responses
const getDemoResponse = (prompt: string, messageCount: number): string => {
  const promptLower = prompt.toLowerCase();

  if (messageCount === 0) {
    // First response - ask follow-up questions
    if (promptLower.includes('api') || promptLower.includes('integration') || promptLower.includes('rest')) {
      return `Great choice! 🔗 Building an API integration agent is a powerful way to connect systems.

To create the perfect agent for you, I'd like to understand a bit more:

1. **Which APIs** do you want to integrate with? (e.g., Stripe, Salesforce, custom REST APIs)
2. **What operations** should the agent perform? (e.g., fetch data, create records, sync information)
3. **Authentication method** - Do you need API keys, OAuth, or JWT tokens?

Share any details you have, and I'll help design your agent!`;
    }

    if (promptLower.includes('data') || promptLower.includes('process') || promptLower.includes('transform')) {
      return `Excellent! 📊 Data processing agents are incredibly useful for automation.

Let me understand your requirements better:

1. **Data sources** - Where will the data come from? (databases, files, APIs)
2. **Transformations** - What processing or validation is needed?
3. **Output destination** - Where should the processed data go?

Tell me more about your data workflow!`;
    }

    if (promptLower.includes('customer') || promptLower.includes('support') || promptLower.includes('chat')) {
      return `Awesome! 🤖 Customer support agents can really improve user experience.

To build an effective support agent, I need to know:

1. **Knowledge base** - What information should the agent have access to?
2. **Escalation rules** - When should it hand off to a human?
3. **Integration** - Should it connect to any ticketing systems?

What kind of support scenarios do you want to handle?`;
    }

    return `Thanks for sharing your idea! 🚀 I'd love to help you build this agent.

To create something that perfectly fits your needs, could you tell me more about:

1. **Primary goal** - What's the main task this agent should accomplish?
2. **Data & APIs** - What systems or data sources will it work with?
3. **Users** - Who will be using this agent and how?

The more details you share, the better I can design your agent!`;
  }

  // Follow-up responses
  if (promptLower.includes('generate') || promptLower.includes('create') || promptLower.includes('build') || promptLower.includes('ready')) {
    return `Perfect! ✨ I have enough information to create your agent.

Click the **Generate Code** button below, and I'll create a fully functional agent based on our conversation!`;
  }

  return `Thanks for the details! 👍 I'm getting a clearer picture of what you need.

**Here's what I understand so far:**
- Your agent will handle the tasks you described
- It will integrate with the systems you mentioned
- Proper error handling and logging will be included

Is there anything specific about the agent's behavior or capabilities you'd like to add? Otherwise, click **Generate Code** when you're ready!`;
};

const agentsApi = {
  createFromPrompt: async (request: CreateAgentRequest): Promise<Agent> => {
    const { data } = await api.post('/agents/create-from-prompt', request);
    return data.agent;
  },

  getSuggestions: async (contractId?: string, context?: string): Promise<AgentSuggestion[]> => {
    const params = new URLSearchParams();
    if (contractId) params.append('contract_id', contractId);
    if (context) params.append('context', context);
    const { data } = await api.get(`/agents/suggest?${params.toString()}`);
    return data;
  },

  listAgents: async (): Promise<Agent[]> => {
    const { data } = await api.get('/agents');
    return data;
  },

  getAgent: async (agentId: string): Promise<Agent> => {
    const { data } = await api.get(`/agents/${agentId}`);
    return data;
  },

  executeAgent: async (agentId: string, contractId?: string, inputData?: Record<string, any>): Promise<any> => {
    const { data } = await api.post(`/agents/${agentId}/execute`, {
      agent_id: agentId,
      contract_id: contractId,
      input_data: inputData || {},
    });
    return data;
  },

  createBasic: async (request: CreateBasicAgentRequest): Promise<{ agentId: string; status: string }> => {
    const { data } = await api.post('/api/agents', request);
    return data;
  },

  previewChat: async (agentId: string, message: string): Promise<{ success: boolean; result: { text: string } }> => {
    const { data } = await api.post('/api/agents/preview/chat', { agentId, message });
    return data;
  },

  deploy: async (agentId: string): Promise<{ deploymentId: string; status: string; externalAgentId: string | null }> => {
    const { data } = await api.post(`/api/agents/${agentId}/deploy`);
    return data;
  },

  // Get available LLM models
  getLLMModels: async (): Promise<LLMModel[]> => {
    if (DEMO_MODE) {
      return [
        { id: 'gemini-2.0-flash-001', name: 'Gemini 2.0 Flash', description: 'Fast and efficient', category: 'production', speed: 'fast', capabilities: ['text', 'code'], recommended_for: ['Quick tasks'], is_default: true },
        { id: 'gemini-2.5-pro-preview-05-06', name: 'Gemini 2.5 Pro', description: 'Most capable', category: 'preview', speed: 'moderate', capabilities: ['text', 'code', 'reasoning'], recommended_for: ['Complex agents'] },
      ];
    }
    const { data } = await api.get('/api/llm-models');
    return data;
  },

  // Get orchestrator status
  getOrchestratorStatus: async (): Promise<{ enabled: boolean; allow_user_override: boolean; available_models: number }> => {
    if (DEMO_MODE) {
      return { enabled: true, allow_user_override: true, available_models: 6 };
    }
    const { data } = await api.get('/api/orchestrator/status');
    return data;
  },

  // Analyze prompt and get model recommendations
  analyzePrompt: async (prompt: string, context?: Record<string, any>): Promise<OrchestratorResult & { task_profile: any }> => {
    if (DEMO_MODE) {
      return {
        selected_model_id: 'gemini-2.5-pro-preview-05-06',
        selected_model_name: 'Gemini 2.5 Pro Preview',
        selection_reason: 'Recommended for agent creation - Excellent code generation capabilities',
        task_type: 'agent_creation',
        complexity: 'high',
        recommendations: [
          { model_id: 'gemini-2.5-pro-preview-05-06', model_name: 'Gemini 2.5 Pro Preview', score: 0.92, rank: 1, reasons: ['Excellent code generation'], warnings: ['Preview model'], is_recommended: true },
          { model_id: 'gemini-2.0-flash-001', model_name: 'Gemini 2.0 Flash', score: 0.75, rank: 2, reasons: ['Fast response times'], warnings: [], is_recommended: false },
        ],
        user_can_override: true,
        task_profile: { task_type: 'agent_creation', complexity: 'high' },
      };
    }
    const { data } = await api.post('/api/orchestrator/analyze', { prompt, context });
    return data;
  },

  // Get security service status
  getSecurityStatus: async (): Promise<SecurityStatus> => {
    if (DEMO_MODE) {
      return {
        enabled: true,
        block_on_threat: true,
        pii_detection_enabled: true,
        injection_detection_enabled: true,
        redact_pii: true,
        pii_patterns_count: 18,
        injection_patterns_count: 6,
        jailbreak_patterns_count: 4,
        harmful_patterns_count: 3,
      };
    }
    const { data } = await api.get('/api/security/status');
    return data;
  },

  // Scan text for security threats
  scanText: async (text: string, options?: Record<string, boolean>): Promise<SecurityScanResult> => {
    if (DEMO_MODE) {
      return {
        is_safe: true,
        threat_count: 0,
        highest_threat_level: 'none',
        threats: [],
        scan_details: { scans_performed: ['pii', 'injection', 'jailbreak', 'harmful'] },
      };
    }
    const { data } = await api.post('/api/security/scan', { text, options });
    return data;
  },

  // Update security settings
  updateSecuritySettings: async (settings: Partial<SecurityStatus>): Promise<SecurityStatus> => {
    const { data } = await api.post('/api/security/settings', settings);
    return data;
  },

  // Conversational code generation flow
  genStartSession: async (prompt: string, model?: string, securityScan: boolean = true, useOrchestrator: boolean = true): Promise<GenSessionResponse> => {
    if (DEMO_MODE) {
      await simulateDelay(1000);
      const sessionId = `demo-session-${Date.now()}`;

      // Detect agent type from prompt
      const promptLower = prompt.toLowerCase();
      let agentType = 'general';
      if (promptLower.includes('api') || promptLower.includes('integration') || promptLower.includes('rest') || promptLower.includes('stripe') || promptLower.includes('salesforce')) {
        agentType = 'api';
      } else if (promptLower.includes('data') || promptLower.includes('process') || promptLower.includes('transform') || promptLower.includes('etl')) {
        agentType = 'data';
      } else if (promptLower.includes('customer') || promptLower.includes('support') || promptLower.includes('chat') || promptLower.includes('faq')) {
        agentType = 'support';
      } else if (promptLower.includes('email') || promptLower.includes('notification') || promptLower.includes('alert')) {
        agentType = 'email';
      } else if (promptLower.includes('search') || promptLower.includes('retrieval') || promptLower.includes('document') || promptLower.includes('rag')) {
        agentType = 'search';
      } else if (promptLower.includes('webhook') || promptLower.includes('event') || promptLower.includes('trigger')) {
        agentType = 'webhook';
      }

      // Store conversation context
      demoConversationStore[sessionId] = {
        messages: [prompt],
        agentType,
      };

      // Demo orchestrator result
      const orchestratorResult = useOrchestrator && !model ? {
        selected_model_id: 'gemini-2.5-pro-preview-05-06',
        selected_model_name: 'Gemini 2.5 Pro Preview',
        selection_reason: 'Recommended for agent creation - Excellent code generation capabilities',
        task_type: 'agent_creation',
        complexity: 'high',
        recommendations: [
          { model_id: 'gemini-2.5-pro-preview-05-06', model_name: 'Gemini 2.5 Pro Preview', score: 0.92, rank: 1, reasons: ['Excellent code generation'], warnings: ['Preview model'], is_recommended: true },
        ],
        user_can_override: true,
      } : undefined;

      return {
        sessionId,
        assistant: getDemoResponse(prompt, 0),
        model: model || 'gemini-2.5-pro-preview-05-06',
        blocked: false,
        orchestrator: orchestratorResult,
      };
    }
    const { data } = await api.post('/api/agent-gen/session', { prompt, model, security_scan: securityScan, use_orchestrator: useOrchestrator });
    return data;
  },
  genMessage: async (sessionId: string, message: string, securityScan: boolean = true): Promise<GenMessageResponse> => {
    if (DEMO_MODE) {
      await simulateDelay(800);

      // Add message to conversation store
      if (demoConversationStore[sessionId]) {
        demoConversationStore[sessionId].messages.push(message);
      }

      return {
        assistant: getDemoResponse(message, 1),
      };
    }
    const { data } = await api.post('/api/agent-gen/message', { sessionId, message, security_scan: securityScan });
    return data;
  },
  genGenerate: async (sessionId: string): Promise<GenCodeResponse> => {
    if (DEMO_MODE) {
      await simulateDelay(1500);

      // Get conversation context
      const context = demoConversationStore[sessionId] || { messages: [], agentType: 'general' };
      const conversationSummary = context.messages.join(' ').toLowerCase();
      const agentType = context.agentType;

      // Generate dynamic code based on agent type
      const codeTemplates: Record<string, string> = {
        api: generateAPIAgentCode(conversationSummary),
        data: generateDataAgentCode(conversationSummary),
        support: generateSupportAgentCode(conversationSummary),
        email: generateEmailAgentCode(conversationSummary),
        search: generateSearchAgentCode(conversationSummary),
        webhook: generateWebhookAgentCode(conversationSummary),
        general: generateGeneralAgentCode(conversationSummary),
      };

      const demoCode = codeTemplates[agentType] || codeTemplates.general;

      // Generate dynamic plan based on agent type
      const planTemplates: Record<string, { prerequisites: PlanPrerequisite[]; scenarios: PlanTestScenario[]; notes: string[] }> = {
        api: {
          prerequisites: [
            { key: "api_base_url", label: "API Base URL", description: "Base URL of the external API", required: true, field_type: "url" as const, example: "https://api.example.com" },
            { key: "api_key", label: "API Key", description: "Authentication key for the API", required: true, field_type: "secret" as const },
            { key: "timeout", label: "Request Timeout", description: "Timeout in seconds", required: false, field_type: "text" as const, example: "30" },
          ],
          scenarios: [
            { name: "API Connection Test", description: "Verify API connectivity", method: "POST", path: "/", body: { handler: "test_connection", params: {} }, expected_status: 200 },
            { name: "Fetch Data", description: "Test data fetching", method: "POST", path: "/", body: { handler: "fetch_data", params: { endpoint: "/test" } }, expected_status: 200 },
          ],
          notes: ["API Integration Agent generated", "Includes retry logic and error handling", "Supports multiple authentication methods"],
        },
        data: {
          prerequisites: [
            { key: "input_source", label: "Input Data Source", description: "Source of input data (URL, file path, or database)", required: true, field_type: "text" as const },
            { key: "output_destination", label: "Output Destination", description: "Where to store processed data", required: true, field_type: "text" as const },
          ],
          scenarios: [
            { name: "Process Sample Data", description: "Test data processing", method: "POST", path: "/", body: { handler: "process_data", params: { data: [1, 2, 3] } }, expected_status: 200 },
            { name: "Validate Data", description: "Test data validation", method: "POST", path: "/", body: { handler: "validate", params: { schema: "default" } }, expected_status: 200 },
          ],
          notes: ["Data Processing Agent generated", "Supports multiple data formats", "Includes validation and transformation pipelines"],
        },
        support: {
          prerequisites: [
            { key: "knowledge_base_url", label: "Knowledge Base URL", description: "URL to FAQ or knowledge base", required: false, field_type: "url" as const },
            { key: "escalation_email", label: "Escalation Email", description: "Email for human escalation", required: false, field_type: "text" as const },
          ],
          scenarios: [
            { name: "Answer FAQ", description: "Test FAQ response", method: "POST", path: "/", body: { handler: "answer_question", params: { question: "How do I reset my password?" } }, expected_status: 200 },
            { name: "Escalate Issue", description: "Test escalation flow", method: "POST", path: "/", body: { handler: "escalate", params: { issue: "Complex problem" } }, expected_status: 200 },
          ],
          notes: ["Customer Support Agent generated", "Includes FAQ handling and escalation", "Supports sentiment analysis"],
        },
        email: {
          prerequisites: [
            { key: "smtp_host", label: "SMTP Host", description: "Email server host", required: true, field_type: "text" as const, example: "smtp.gmail.com" },
            { key: "smtp_user", label: "SMTP Username", description: "Email account username", required: true, field_type: "text" as const },
            { key: "smtp_password", label: "SMTP Password", description: "Email account password", required: true, field_type: "secret" as const },
          ],
          scenarios: [
            { name: "Send Test Email", description: "Test email sending", method: "POST", path: "/", body: { handler: "send_email", params: { to: "test@example.com", subject: "Test" } }, expected_status: 200 },
          ],
          notes: ["Email Automation Agent generated", "Supports templates and scheduling", "Includes delivery tracking"],
        },
        search: {
          prerequisites: [
            { key: "index_path", label: "Search Index Path", description: "Path to document index", required: true, field_type: "text" as const },
            { key: "embedding_model", label: "Embedding Model", description: "Model for semantic search", required: false, field_type: "text" as const, example: "text-embedding-005" },
          ],
          scenarios: [
            { name: "Semantic Search", description: "Test semantic search", method: "POST", path: "/", body: { handler: "search", params: { query: "test query" } }, expected_status: 200 },
            { name: "Index Document", description: "Test document indexing", method: "POST", path: "/", body: { handler: "index_document", params: { content: "Sample document" } }, expected_status: 200 },
          ],
          notes: ["Search & Retrieval Agent generated", "Supports semantic and keyword search", "Includes document chunking and indexing"],
        },
        webhook: {
          prerequisites: [
            { key: "webhook_secret", label: "Webhook Secret", description: "Secret for webhook verification", required: true, field_type: "secret" as const },
            { key: "allowed_sources", label: "Allowed Sources", description: "Comma-separated list of allowed IPs", required: false, field_type: "text" as const },
          ],
          scenarios: [
            { name: "Process Webhook", description: "Test webhook processing", method: "POST", path: "/webhook", body: { event: "test", data: {} }, expected_status: 200 },
            { name: "Verify Signature", description: "Test signature verification", method: "POST", path: "/", body: { handler: "verify_signature", params: { payload: "{}", signature: "test" } }, expected_status: 200 },
          ],
          notes: ["Webhook Handler Agent generated", "Includes signature verification", "Supports multiple event types"],
        },
        general: {
          prerequisites: [
            { key: "config_path", label: "Configuration Path", description: "Path to agent configuration", required: false, field_type: "text" as const },
          ],
          scenarios: [
            { name: "Health Check", description: "Verify agent is running", method: "GET", path: "/health", expected_status: 200 },
            { name: "Execute Task", description: "Test task execution", method: "POST", path: "/", body: { handler: "execute", params: {} }, expected_status: 200 },
          ],
          notes: ["Custom Agent generated", "Ready for deployment", "Configure as needed"],
        },
      };

      const planConfig = planTemplates[agentType] || planTemplates.general;

      return {
        code: demoCode,
        plan: {
          summary: `${agentType.charAt(0).toUpperCase() + agentType.slice(1)} Agent - Generated by KRE Agent Studio based on your requirements`,
          prerequisites: planConfig.prerequisites,
          test_scenarios: planConfig.scenarios,
          notes: planConfig.notes,
          generated_at: new Date().toISOString()
        },
        historyLength: 1,
        projectFiles: generateProjectFiles(agentType, demoCode),
      };
    }
    const { data } = await api.post('/api/agent-gen/generate', { sessionId });
    // Even in real mode, generate project files if not returned by backend
    if (!data.projectFiles && data.code) {
      data.projectFiles = generateProjectFiles('general', data.code);
    }
    return data;
  },
  genDeploy: async (
    sessionId: string,
    serviceName: string,
    config?: Record<string, any>
  ): Promise<{ deploymentId: string; status: string; serviceName: string }> => {
    const { data } = await api.post('/api/agent-gen/deploy', { sessionId, serviceName, config });
    return data;
  },
  genPlan: async (request: GenPlanRequest): Promise<AgentPlan> => {
    const { data } = await api.post('/api/agent-gen/plan', request);
    return data.plan;
  },
  genUpdateCode: async (sessionId: string, code: string): Promise<UpdateCodeResponse> => {
    const { data } = await api.post('/api/agent-gen/update-code', { sessionId, code });
    return data;
  },
  genHttpTest: async (request: GenHttpTestRequest): Promise<HttpTestResponse> => {
    const { data } = await api.post('/api/agent-gen/http-test', request);
    return data;
  },

  // Generate code and deploy directly to Vertex AI Agent Builder
  generateAndDeployToVertexAI: async (request: GenerateAndDeployAgentRequest): Promise<GenerateAndDeployAgentResponse> => {
    const { data } = await api.post('/api/agents/generate-and-deploy', request);
    return data;
  },

  // Commit agent code to git repository
  commitAgent: async (
    agentId: string,
    provider?: 'github' | 'gitlab',
    options?: {
      code?: string;
      agentName?: string;
      description?: string;
      requirements?: string[];
    }
  ): Promise<{
    success: boolean;
    agentId: string;
    repository: {
      repository_url: string;
      repository_name: string;
      provider: string;
      commit_sha: string;
      branch: string;
      clone_url?: string;
    };
    message: string;
  }> => {
    const { data } = await api.post(`/api/agents/${agentId}/commit`, {
      agentId,
      provider,
      ...(options || {}),
    });
    return data;
  },

  // Rollback (delete) agent from Vertex AI
  rollbackAgent: async (agentId: string): Promise<{
    success: boolean;
    agentId: string;
    deletion: {
      success: boolean;
      agentResourceName: string;
      message: string;
    };
    message: string;
  }> => {
    const { data } = await api.post(`/api/agents/${agentId}/rollback`, {
      agentId,
      confirm: true,
    });
    return data;
  },

  // Validate generated code using multiple LLMs
  validateCode: async (request: ValidateCodeRequest): Promise<CodeValidationResult> => {
    const { data } = await api.post('/api/agent-gen/validate', request);
    return data;
  },

  // Apply optimized code from validation
  applyValidation: async (request: ApplyValidationRequest): Promise<{
    success: boolean;
    message: string;
    code: string;
    historyLength: number;
  }> => {
    const { data } = await api.post('/api/agent-gen/apply-validation', request);
    return data;
  },

  // Update code in existing git repository
  updateRepo: async (agentId: string, commitMessage?: string, provider?: 'github' | 'gitlab'): Promise<{
    success: boolean;
    agentId: string;
    repository: {
      success: boolean;
      repository_url: string;
      repository_name: string;
      provider: string;
      commit_sha: string | null;
      branch: string;
      message: string;
      no_changes?: boolean;
    };
    message: string;
  }> => {
    const { data } = await api.post(`/api/agents/${agentId}/update-repo`, {
      agentId,
      commitMessage,
      provider,
    });
    return data;
  },

  // Rollback git repository to a specific commit
  gitRollback: async (agentId: string, commitSha: string, provider?: 'github' | 'gitlab'): Promise<{
    success: boolean;
    agentId: string;
    rollback: {
      success: boolean;
      repository_url: string;
      provider: string;
      rolled_back_to: string;
      new_commit_sha?: string;
      branch?: string;
      message: string;
      no_changes?: boolean;
    };
    message: string;
  }> => {
    const { data } = await api.post(`/api/agents/${agentId}/git-rollback`, {
      agentId,
      commitSha,
      provider,
    });
    return data;
  },

  // Get commit history for agent's git repository
  getCommitHistory: async (agentId: string, limit: number = 10): Promise<{
    success: boolean;
    agentId: string;
    repository_url: string;
    history: {
      success: boolean;
      repository_url: string;
      provider: string;
      commits: Array<{
        sha: string;
        short_sha: string;
        message: string;
        author: string;
        date: string;
        url: string;
      }>;
      total_count: number;
    };
  }> => {
    const { data } = await api.get(`/api/agents/${agentId}/commit-history`, {
      params: { limit },
    });
    return data;
  },

  // ==================== Memory API ====================

  // Get all memories for a session
  getSessionMemories: async (sessionId: string): Promise<{
    session_id: string;
    user_id: string;
    short_term: MemoryEntry[];
    long_term: MemoryEntry[];
    total_short_term: number;
    total_long_term: number;
  }> => {
    const { data } = await api.get(`/api/memory/${sessionId}`);
    return data;
  },

  // Get all memories for the current user
  getAllUserMemories: async (): Promise<{
    user_id: string;
    short_term: MemoryEntry[];
    long_term: MemoryEntry[];
    sessions: SessionHistoryEntry[];
  }> => {
    const { data } = await api.get('/api/memory/user/all');
    return data;
  },

  // Add short-term memory
  addShortTermMemory: async (sessionId: string, content: string, importance: number = 0.5, tags?: string[]): Promise<{
    status: string;
    memory_type: string;
    memory: MemoryEntry;
  }> => {
    const { data } = await api.post(`/api/memory/${sessionId}/short-term`, {
      content,
      importance,
      tags,
    });
    return data;
  },

  // Add long-term memory
  addLongTermMemory: async (sessionId: string, content: string, importance: number = 0.7, tags?: string[]): Promise<{
    status: string;
    memory_type: string;
    memory: MemoryEntry;
  }> => {
    const { data } = await api.post(`/api/memory/${sessionId}/long-term`, {
      content,
      importance,
      tags,
    });
    return data;
  },

  // Clear short-term memory for a session
  clearShortTermMemory: async (sessionId: string): Promise<{
    status: string;
    message: string;
  }> => {
    const { data } = await api.delete(`/api/memory/${sessionId}/short-term`);
    return data;
  },

  // Delete a specific long-term memory
  deleteLongTermMemory: async (memoryId: string, sessionId?: string): Promise<{
    status: string;
    message: string;
  }> => {
    const { data } = await api.delete(`/api/memory/long-term/${memoryId}`, {
      params: sessionId ? { session_id: sessionId } : undefined,
    });
    return data;
  },

  // Search memories
  searchMemories: async (query: string, sessionId?: string, includeShortTerm: boolean = true, includeLongTerm: boolean = true, limit: number = 10): Promise<{
    query: string;
    results: MemoryEntry[];
    count: number;
  }> => {
    const { data } = await api.post('/api/memory/search', {
      query,
      session_id: sessionId,
      include_short_term: includeShortTerm,
      include_long_term: includeLongTerm,
      limit,
    });
    return data;
  },

  // Consolidate session memories to long-term
  consolidateSessionMemory: async (sessionId: string, summary?: string): Promise<{
    status: string;
    consolidated_count: number;
    session_id: string;
    summary_added: boolean;
  }> => {
    const { data } = await api.post(`/api/memory/${sessionId}/consolidate`, null, {
      params: summary ? { summary } : undefined,
    });
    return data;
  },

  // Get memory context for agent prompts
  getMemoryContext: async (sessionId: string, maxTokens: number = 2000): Promise<{
    session_id: string;
    context: string;
    max_tokens: number;
  }> => {
    const { data } = await api.get(`/api/memory/${sessionId}/context`, {
      params: { max_tokens: maxTokens },
    });
    return data;
  },

  // Clear all user memories
  clearAllUserMemories: async (): Promise<{
    status: string;
    message: string;
  }> => {
    const { data } = await api.delete('/api/memory/user/all');
    return data;
  },

  // Promote a short-term memory to long-term
  promoteToLongTerm: async (memoryId: string): Promise<{
    status: string;
    message: string;
    memory: MemoryEntry;
  }> => {
    const { data } = await api.post(`/api/memory/promote/${memoryId}`);
    return data;
  },

  // ==================== Session History API ====================

  // Get session history for reopening past sessions
  getSessionHistory: async (limit: number = 20): Promise<{
    user_id: string;
    sessions: SessionHistoryEntry[];
    total: number;
  }> => {
    const { data } = await api.get('/api/memory/sessions', {
      params: { limit },
    });
    return data;
  },

  // Get full session data for reopening
  getSessionData: async (sessionId: string): Promise<SessionData | null> => {
    try {
      const { data } = await api.get(`/api/memory/sessions/${sessionId}`);
      return data;
    } catch (err: any) {
      if (err.response?.status === 404) {
        return null;
      }
      throw err;
    }
  },

  // Save session data for later reopening
  saveSessionData: async (
    sessionId: string,
    messages: Array<{ role: string; content: string }>,
    code?: string,
    plan?: Record<string, any>
  ): Promise<{ status: string; session_id: string }> => {
    const { data } = await api.post(`/api/memory/sessions/${sessionId}`, {
      messages,
      code,
      plan,
    });
    return data;
  },
};

// Memory Entry interface
export interface MemoryEntry {
  memory_id: string;
  content: string;
  memory_type: 'short_term' | 'long_term';
  metadata: Record<string, any>;
  created_at: string;
  importance: number;
  tags: string[];
  access_count: number;
  last_accessed: string;
  expires_at?: string;
  is_expired?: boolean;
}

// Session History Entry interface
export interface SessionHistoryEntry {
  session_id: string;
  created_at: string;
  last_activity: string;
  message_count: number;
  last_message: string;
  title: string;
}

// Session Data interface for reopening
export interface SessionData {
  user_id: string;
  session_id: string;
  updated_at: string;
  messages: Array<{ role: string; content: string }>;
  code?: string;
  plan?: Record<string, any>;
}

export default agentsApi;

