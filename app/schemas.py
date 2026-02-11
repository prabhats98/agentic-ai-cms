from pydantic import BaseModel
from typing import Optional, List, Dict, Any, Union
from fastapi import UploadFile

# Enhanced field definition schema
class FieldDefinition(BaseModel):
    type: str
    description: str
    nullable: Optional[bool] = None
    default: Optional[Any] = None

# Enhanced operation schema
class OperationSchema(BaseModel):
    llm_prompt: Optional[str] = None
    content_type: Optional[str] = None
    required_fields: Optional[List[str]] = None
    available_fields: Optional[Dict[str, FieldDefinition]] = None
    available_handlers: Optional[List[str]] = None  # For Vertex AI Agent Builder connectors
    input_schema: Optional[Dict[str, Any]] = None  # For detailed input schema
    output_schema: Optional[Dict[str, Any]] = None  # For detailed output schema
    example_payload: Optional[Dict[str, Any]] = None
    transformation_rules: Optional[Dict[str, str]] = None

# Enhanced connector schema
class Connector(BaseModel):
    id: Optional[str] = None
    name: str
    description: Optional[str] = None
    type: Optional[str] = None
    endpoint: str
    connection_id: Optional[str] = None
    headers: Optional[Dict[str, str]] = None
    operations: Optional[List[str]] = None
    field_mappings: Optional[Dict[str, str]] = None
    schemas: Optional[Dict[str, OperationSchema]] = None
    available_handlers: Optional[List[str]] = None  # For Vertex AI Agent Builder connectors
    status: Optional[str] = "active"

# Enhanced clause schema
class MappingRules(BaseModel):
    operation: Optional[str] = None
    field_mapping: Optional[Dict[str, str]] = None

class Clause(BaseModel):
    id: Optional[str] = None
    name: str
    description: Optional[str] = None
    connector_id: Optional[str] = None
    redirect_to_system: Optional[bool] = False
    content_type: Optional[str] = None
    is_signature_clause: Optional[bool] = False
    mapping_rules: Optional[MappingRules] = None

# Enhanced taxonomy schema
class Taxonomy(BaseModel):
    id: Optional[str] = None
    name: str
    description: Optional[str] = None
    clause_ids: List[str] = []

# Extracted clause schema (unchanged)
class ExtractedClause(BaseModel):
    clause_name: str
    clause_value: str
    connector_id: Optional[str] = None
    redirect_to_system: bool = True

# Contract status schema
class ContractStatus(BaseModel):
    status: str  # active, archived, pending, completed, etc.

# Contract schema
class Contract(BaseModel):
    id: Optional[str] = None
    name: str
    description: Optional[str] = None
    filename: Optional[str] = None
    gcs_uri: Optional[str] = None
    taxonomy_id: Optional[str] = None
    taxonomy_name: Optional[str] = None
    status: Optional[str] = "active"
    uploaded_at: Optional[str] = None
    processed_at: Optional[str] = None
    file_size: Optional[int] = None
    content_type: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None
    # Renewal fields
    renewal_enabled: Optional[bool] = False
    renewal_date: Optional[str] = None
    renewal_frequency: Optional[str] = None  # monthly, quarterly, yearly, custom
    renewal_terms: Optional[Dict[str, Any]] = None
    parent_contract_id: Optional[str] = None  # For tracking renewal lineage
    renewal_count: Optional[int] = 0  # Number of times renewed

# Contract Renewal Schemas
class ContractRenewalRequest(BaseModel):
    contract_id: str
    renewal_type: str  # "renewal", "amendment", "extension"
    renewal_date: str
    renewal_frequency: Optional[str] = None
    renewal_terms: Optional[Dict[str, Any]] = None
    user_id: str
    reason: Optional[str] = None
    changes: Optional[Dict[str, Any]] = None  # Any modifications to terms

class ContractRenewalResponse(BaseModel):
    renewal_id: str
    contract_id: str
    new_contract_id: Optional[str] = None
    status: str  # "pending", "approved", "rejected", "completed"
    message: str
    renewal_date: str
    renewal_terms: Optional[Dict[str, Any]] = None

class ContractRenewalHistory(BaseModel):
    id: str
    contract_id: str
    renewal_type: str
    renewal_date: str
    renewal_frequency: Optional[str] = None
    renewal_terms: Optional[Dict[str, Any]] = None
    status: str
    user_id: str
    reason: Optional[str] = None
    changes: Optional[Dict[str, Any]] = None
    created_at: str
    updated_at: str
    new_contract_id: Optional[str] = None
    parent_contract_id: Optional[str] = None

class ContractRenewalSettings(BaseModel):
    contract_id: str
    renewal_enabled: bool = False
    renewal_frequency: Optional[str] = None
    renewal_terms: Optional[Dict[str, Any]] = None
    auto_renewal: bool = False
    notification_days: int = 30  # Days before renewal to send notification
    renewal_template: Optional[str] = None  # Custom renewal terms template

# Contract extracted clauses schema (unchanged)
class ContractExtractedClauses(BaseModel):
    id: Optional[str] = None
    contract_id: str
    clauses: List[ExtractedClause] = []
    created_at: Optional[str] = None
    updated_at: Optional[str] = None

# Creation schemas (without ID field for POST requests)
class ConnectorCreate(BaseModel):
    name: str
    description: Optional[str] = None
    type: Optional[str] = None
    endpoint: str
    connection_id: Optional[str] = None
    headers: Optional[Dict[str, str]] = None
    operations: Optional[List[str]] = None
    field_mappings: Optional[Dict[str, str]] = None
    schemas: Optional[Dict[str, OperationSchema]] = None
    available_handlers: Optional[List[str]] = None  # For Vertex AI Agent Builder connectors
    status: Optional[str] = "active"
    
    class Config:
        extra = "allow"  # Allow extra fields not defined in the model

class ClauseCreate(BaseModel):
    name: str
    description: Optional[str] = None
    connector_id: Optional[str] = None
    redirect_to_system: Optional[bool] = False
    content_type: Optional[str] = None
    is_signature_clause: Optional[bool] = False
    mapping_rules: Optional[MappingRules] = None

class TaxonomyCreate(BaseModel):
    name: str
    description: Optional[str] = None
    clause_ids: List[str] = []

class ContractCreate(BaseModel):
    name: str
    description: Optional[str] = None
    filename: Optional[str] = None
    gcs_uri: Optional[str] = None
    taxonomy_id: Optional[str] = None
    taxonomy_name: Optional[str] = None
    status: Optional[str] = "active"
    uploaded_at: Optional[str] = None
    processed_at: Optional[str] = None
    file_size: Optional[int] = None
    content_type: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None 

# Contract Creation Chat Schemas
class ContractCreationSession(BaseModel):
    id: str
    user_id: str
    status: str = "active"  # active, completed, cancelled
    contract_type: str
    current_step: int = 0
    total_steps: int
    created_at: str
    updated_at: str
    contract_data: Dict[str, Any] = {}
    final_contract_text: Optional[str] = None
    uploaded_contract_id: Optional[str] = None

class ChatMessage(BaseModel):
    id: str
    session_id: str
    role: str  # user, assistant, system
    content: str
    timestamp: str
    metadata: Optional[Dict[str, Any]] = None

class ContractTemplate(BaseModel):
    id: str
    name: str
    description: str
    contract_type: str
    questions: List[Dict[str, Any]]  # List of questions to ask user
    template_text: str  # Template with placeholders
    required_fields: List[str]
    optional_fields: List[str]
    created_at: str
    updated_at: str

class ContractCreationRequest(BaseModel):
    contract_type: str
    user_id: str
    initial_context: Optional[str] = None

class ContractCreationResponse(BaseModel):
    session_id: str
    message: str
    current_question: Optional[Dict[str, Any]] = None
    progress: float
    is_complete: bool = False

class ContractReviewRequest(BaseModel):
    session_id: str
    action: str  # approve, reject, modify
    feedback: Optional[str] = None
    modifications: Optional[Dict[str, Any]] = None

class ContractUploadRequest(BaseModel):
    session_id: str
    file: UploadFile
    taxonomy_id: str
    name: Optional[str] = None

# Import renewal automation schemas
from .schemas_renewal import (
    RenewalAutomationSettings,
    RenewalTrackingStatus,
    AIContractAnalysis,
    RenewalReminderSchedule,
    RenewalDocumentRequest,
    RenewalStatusResponse,
    RenewalExecutionRequest,
    RenewalBatchCheckResponse
)

# --- Validation Rules ---
class ValidationRuleCondition(BaseModel):
    type: str  # contains_text, regex_match, required_field_present
    field: str  # clause_text, extracted_data.<key>
    value: Optional[str] = None  # text or regex or field key

class ValidationRule(BaseModel):
    id: Optional[str] = None
    name: str
    description: Optional[str] = None
    applies_to: Optional[Dict[str, Any]] = None  # e.g., {"taxonomy_type": "nda"} or {"connector_id": "renewal_automation"}
    severity: str = "warning"  # warning | critical
    conditions: List[ValidationRuleCondition] = []
    enabled: bool = True
    created_at: Optional[str] = None
    updated_at: Optional[str] = None

class ValidationRuleCreate(BaseModel):
    name: str
    description: Optional[str] = None
    applies_to: Optional[Dict[str, Any]] = None
    severity: str = "warning"
    conditions: List[ValidationRuleCondition] = []
    enabled: bool = True

# --- Pipeline Builder Schemas ---
class AgentParameter(BaseModel):
    name: str
    type: str  # string, number, boolean, select, multiselect
    label: str
    default_value: Optional[Any] = None
    options: Optional[List[Dict[str, Any]]] = None
    required: Optional[bool] = False
    description: Optional[str] = None

class AgentInput(BaseModel):
    name: str
    type: str
    required: bool
    description: Optional[str] = None

class AgentOutput(BaseModel):
    name: str
    type: str
    description: Optional[str] = None

class AgentDefinition(BaseModel):
    id: str
    name: str
    type: str
    description: str
    category: str
    icon: Optional[str] = None
    inputs: List[AgentInput]
    outputs: List[AgentOutput]
    configurable: bool
    parameters: Optional[List[AgentParameter]] = []

class PipelineNode(BaseModel):
    id: str
    type: str
    position: Dict[str, float]
    data: Dict[str, Any]

class PipelineEdge(BaseModel):
    id: str
    source: str
    target: str
    type: Optional[str] = None
    animated: Optional[bool] = False

class Pipeline(BaseModel):
    id: Optional[str] = None
    name: str
    description: Optional[str] = None
    nodes: List[PipelineNode]
    edges: List[PipelineEdge]
    status: str = "draft"
    created_at: Optional[str] = None
    updated_at: Optional[str] = None
    created_by: Optional[str] = None

class PipelineCreate(BaseModel):
    name: str
    description: Optional[str] = None
    nodes: List[PipelineNode] = []
    edges: List[PipelineEdge] = []

class PipelineExecution(BaseModel):
    id: Optional[str] = None
    pipeline_id: str
    contract_id: Optional[str] = None
    status: str  # running, completed, failed, cancelled
    start_time: Optional[str] = None
    end_time: Optional[str] = None
    results: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    created_by: Optional[str] = None