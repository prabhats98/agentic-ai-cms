from pydantic import BaseModel
from typing import List, Dict, Any, Optional

# Renewal Automation Schemas

class RenewalAutomationSettings(BaseModel):
    """Settings for renewal automation"""
    enabled: bool = True
    ai_analysis_enabled: bool = True
    auto_send_reminders: bool = True
    custom_reminder_template: Optional[str] = None
    notification_emails: List[str] = []
    escalation_enabled: bool = False
    escalation_days: int = 7

class RenewalTrackingStatus(BaseModel):
    """Status of renewal tracking for a contract"""
    contract_id: str
    status: str  # "scheduled", "awaiting_signatures", "in_progress", "completed", "failed"
    docusign_envelope_id: Optional[str] = None
    created_at: str
    updated_at: str
    next_reminder_date: Optional[str] = None
    completion_percentage: float = 0.0
    ai_confidence: Optional[float] = None

class AIContractAnalysis(BaseModel):
    """AI analysis results for contract renewal"""
    contract_id: str
    has_renewal_clause: bool
    expiration_date: Optional[str] = None
    notice_period_days: Optional[int] = None
    renewal_frequency: Optional[str] = None
    auto_renewal: bool = False
    parties: List[Dict[str, Any]] = []
    renewal_terms: Dict[str, Any] = {}
    required_signatures: List[str] = []
    confidence_score: float = 0.0
    analysis_date: str
    error: Optional[str] = None

class RenewalReminderSchedule(BaseModel):
    """Schedule for renewal reminders"""
    type: str  # "primary_notice", "follow_up", "final_check"
    date: str
    description: str
    executed: bool = False
    executed_at: Optional[str] = None

class RenewalDocumentRequest(BaseModel):
    """Request to generate renewal document"""
    contract_id: str
    renewal_terms: Optional[Dict[str, Any]] = None
    custom_template: Optional[str] = None
    parties: List[Dict[str, Any]] = []

class RenewalStatusResponse(BaseModel):
    """Response for renewal status check"""
    status: str
    contract_id: str
    renewal_data: Optional[Dict[str, Any]] = None
    docusign_status: Optional[Dict[str, Any]] = None
    message: Optional[str] = None

class RenewalExecutionRequest(BaseModel):
    """Request to execute renewal reminder"""
    contract_id: str
    reminder_type: str
    reminder_data: Dict[str, Any]

class RenewalBatchCheckResponse(BaseModel):
    """Response for batch renewal status check"""
    results: List[Dict[str, Any]]
    total_checked: int
    successful: int
    failed: int
