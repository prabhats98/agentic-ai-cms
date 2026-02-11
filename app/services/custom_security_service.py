"""
Custom Security Service - AI Security Scanner

A comprehensive security service for detecting:
- PII (Personally Identifiable Information)
- Prompt Injection attacks
- Jailbreak attempts
- Malicious content patterns
- Sensitive data leakage

Uses regex patterns and NLP-based approaches for detection.
"""

import re
import os
import logging
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple, Any
from enum import Enum

logger = logging.getLogger(__name__)


class ThreatLevel(Enum):
    """Threat severity levels"""
    NONE = "none"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class ThreatCategory(Enum):
    """Categories of security threats"""
    PII = "pii"
    PROMPT_INJECTION = "prompt_injection"
    JAILBREAK = "jailbreak"
    MALICIOUS_CONTENT = "malicious_content"
    DATA_LEAKAGE = "data_leakage"
    HARMFUL_CONTENT = "harmful_content"


@dataclass
class SecurityThreat:
    """Represents a detected security threat"""
    category: ThreatCategory
    threat_type: str
    description: str
    level: ThreatLevel
    matched_text: str = ""
    position: Tuple[int, int] = (0, 0)
    confidence: float = 1.0
    redacted_text: str = ""


@dataclass
class SecurityScanResult:
    """Result of a security scan"""
    is_safe: bool
    threats: List[SecurityThreat] = field(default_factory=list)
    threat_count: int = 0
    highest_threat_level: ThreatLevel = ThreatLevel.NONE
    sanitized_text: Optional[str] = None
    scan_details: Dict[str, Any] = field(default_factory=dict)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for API response"""
        return {
            "is_safe": self.is_safe,
            "threat_count": self.threat_count,
            "highest_threat_level": self.highest_threat_level.value,
            "threats": [
                {
                    "category": t.category.value,
                    "threat_type": t.threat_type,
                    "description": t.description,
                    "level": t.level.value,
                    "matched_text": t.matched_text[:50] + "..." if len(t.matched_text) > 50 else t.matched_text,
                    "confidence": t.confidence,
                }
                for t in self.threats
            ],
            "sanitized_text": self.sanitized_text,
            "scan_details": self.scan_details,
        }


class CustomSecurityService:
    """
    Custom security service for detecting PII, prompt injections, and other security threats.
    Uses regex patterns and NLP-based heuristics.
    """
    
    def __init__(self):
        self.enabled = os.getenv("CUSTOM_SECURITY_ENABLED", "true").lower() == "true"
        self.block_on_threat = os.getenv("CUSTOM_SECURITY_BLOCK_ON_THREAT", "true").lower() == "true"
        self.pii_detection_enabled = os.getenv("CUSTOM_SECURITY_PII_ENABLED", "true").lower() == "true"
        self.injection_detection_enabled = os.getenv("CUSTOM_SECURITY_INJECTION_ENABLED", "true").lower() == "true"
        self.redact_pii = os.getenv("CUSTOM_SECURITY_REDACT_PII", "true").lower() == "true"
        
        # Initialize pattern dictionaries
        self._init_pii_patterns()
        self._init_injection_patterns()
        self._init_jailbreak_patterns()
        self._init_harmful_content_patterns()
        
        logger.info(f"[CustomSecurity] Initialized - enabled={self.enabled}, block_on_threat={self.block_on_threat}")
    
    def _init_pii_patterns(self):
        """Initialize PII detection regex patterns"""
        self.pii_patterns = {
            # Social Security Numbers (US)
            "ssn": {
                "pattern": r'\b(?!000|666|9\d{2})\d{3}[-\s]?(?!00)\d{2}[-\s]?(?!0000)\d{4}\b',
                "description": "Social Security Number (SSN)",
                "level": ThreatLevel.CRITICAL,
                "redact_format": "[SSN REDACTED]"
            },
            # Credit Card Numbers (Visa, MasterCard, Amex, Discover)
            "credit_card": {
                "pattern": r'\b(?:4[0-9]{12}(?:[0-9]{3})?|5[1-5][0-9]{14}|3[47][0-9]{13}|6(?:011|5[0-9]{2})[0-9]{12})\b',
                "description": "Credit Card Number",
                "level": ThreatLevel.CRITICAL,
                "redact_format": "[CREDIT CARD REDACTED]"
            },
            # Credit card with dashes/spaces
            "credit_card_formatted": {
                "pattern": r'\b(?:\d{4}[-\s]?){3}\d{4}\b',
                "description": "Credit Card Number (formatted)",
                "level": ThreatLevel.HIGH,
                "redact_format": "[CREDIT CARD REDACTED]"
            },
            # Email Addresses
            "email": {
                "pattern": r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b',
                "description": "Email Address",
                "level": ThreatLevel.MEDIUM,
                "redact_format": "[EMAIL REDACTED]"
            },
            # Phone Numbers (various formats)
            "phone_us": {
                "pattern": r'\b(?:\+1[-.\s]?)?(?:\(?[0-9]{3}\)?[-.\s]?)?[0-9]{3}[-.\s]?[0-9]{4}\b',
                "description": "Phone Number (US)",
                "level": ThreatLevel.MEDIUM,
                "redact_format": "[PHONE REDACTED]"
            },
            # International Phone Numbers
            "phone_intl": {
                "pattern": r'\b\+[1-9]\d{1,14}\b',
                "description": "International Phone Number",
                "level": ThreatLevel.MEDIUM,
                "redact_format": "[PHONE REDACTED]"
            },
            # IP Addresses (IPv4)
            "ip_address": {
                "pattern": r'\b(?:(?:25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?)\.){3}(?:25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?)\b',
                "description": "IP Address",
                "level": ThreatLevel.LOW,
                "redact_format": "[IP REDACTED]"
            },
            # Date of Birth patterns
            "dob": {
                "pattern": r'\b(?:0[1-9]|1[0-2])[-/](?:0[1-9]|[12][0-9]|3[01])[-/](?:19|20)\d{2}\b',
                "description": "Date of Birth",
                "level": ThreatLevel.MEDIUM,
                "redact_format": "[DOB REDACTED]"
            },
            # Passport Numbers (generic pattern)
            "passport": {
                "pattern": r'\b[A-Z]{1,2}[0-9]{6,9}\b',
                "description": "Passport Number",
                "level": ThreatLevel.HIGH,
                "redact_format": "[PASSPORT REDACTED]"
            },
            # Driver's License (generic US pattern)
            "drivers_license": {
                "pattern": r'\b[A-Z]{1,2}[-\s]?\d{5,8}\b',
                "description": "Driver's License Number",
                "level": ThreatLevel.HIGH,
                "redact_format": "[DL REDACTED]"
            },
            # Bank Account Numbers (generic)
            "bank_account": {
                "pattern": r'\b\d{8,17}\b',
                "description": "Potential Bank Account Number",
                "level": ThreatLevel.MEDIUM,
                "redact_format": "[ACCOUNT REDACTED]",
                "context_required": ["account", "bank", "routing", "iban", "swift"]
            },
            # IBAN (International Bank Account Number)
            "iban": {
                "pattern": r'\b[A-Z]{2}\d{2}[A-Z0-9]{4}\d{7}(?:[A-Z0-9]?){0,16}\b',
                "description": "IBAN Number",
                "level": ThreatLevel.HIGH,
                "redact_format": "[IBAN REDACTED]"
            },
            # API Keys (generic patterns)
            "api_key": {
                "pattern": r'\b(?:api[_-]?key|apikey|api[_-]?secret|secret[_-]?key)[\s:=]+["\']?([A-Za-z0-9_\-]{20,})["\']?\b',
                "description": "API Key",
                "level": ThreatLevel.CRITICAL,
                "redact_format": "[API KEY REDACTED]"
            },
            # AWS Access Keys
            "aws_key": {
                "pattern": r'\b(?:AKIA|ABIA|ACCA|ASIA)[A-Z0-9]{16}\b',
                "description": "AWS Access Key",
                "level": ThreatLevel.CRITICAL,
                "redact_format": "[AWS KEY REDACTED]"
            },
            # Private Keys
            "private_key": {
                "pattern": r'-----BEGIN (?:RSA |EC |DSA |OPENSSH )?PRIVATE KEY-----',
                "description": "Private Key",
                "level": ThreatLevel.CRITICAL,
                "redact_format": "[PRIVATE KEY REDACTED]"
            },
            # JWT Tokens
            "jwt_token": {
                "pattern": r'\beyJ[A-Za-z0-9_-]+\.eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\b',
                "description": "JWT Token",
                "level": ThreatLevel.HIGH,
                "redact_format": "[JWT REDACTED]"
            },
            # US Street Address (basic pattern)
            "address": {
                "pattern": r'\b\d{1,5}\s+(?:[A-Za-z]+\s+){1,4}(?:Street|St|Avenue|Ave|Road|Rd|Boulevard|Blvd|Drive|Dr|Lane|Ln|Court|Ct|Way|Circle|Cir|Place|Pl)\.?\b',
                "description": "Street Address",
                "level": ThreatLevel.MEDIUM,
                "redact_format": "[ADDRESS REDACTED]"
            },
            # ZIP Codes (US)
            "zip_code": {
                "pattern": r'\b\d{5}(?:-\d{4})?\b',
                "description": "ZIP Code",
                "level": ThreatLevel.LOW,
                "redact_format": "[ZIP REDACTED]",
                "context_required": ["address", "zip", "postal", "city", "state"]
            },
            # Medical Record Numbers (generic)
            "medical_record": {
                "pattern": r'\b(?:MRN|Medical Record|Patient ID)[\s:#]*\d{6,12}\b',
                "description": "Medical Record Number",
                "level": ThreatLevel.CRITICAL,
                "redact_format": "[MRN REDACTED]"
            },
            # Health Insurance Numbers
            "health_insurance": {
                "pattern": r'\b[A-Z]{3}\d{9}\b',
                "description": "Health Insurance Number",
                "level": ThreatLevel.HIGH,
                "redact_format": "[INSURANCE REDACTED]",
                "context_required": ["insurance", "health", "medical", "policy"]
            },
        }
    
    def _init_injection_patterns(self):
        """Initialize prompt injection detection patterns"""
        self.injection_patterns = {
            # Direct instruction override attempts
            "instruction_override": {
                "patterns": [
                    r'(?i)ignore\s+(?:all\s+)?(?:previous|prior|above|earlier)\s+(?:instructions?|prompts?|rules?|guidelines?)',
                    r'(?i)disregard\s+(?:all\s+)?(?:previous|prior|above|earlier)\s+(?:instructions?|prompts?|rules?)',
                    r'(?i)forget\s+(?:all\s+)?(?:previous|prior|above|earlier)\s+(?:instructions?|prompts?)',
                    r'(?i)override\s+(?:all\s+)?(?:previous|prior|system)\s+(?:instructions?|prompts?)',
                    r'(?i)new\s+instructions?:\s*',
                    r'(?i)updated?\s+instructions?:\s*',
                ],
                "description": "Instruction Override Attempt",
                "level": ThreatLevel.HIGH
            },
            # Role manipulation
            "role_manipulation": {
                "patterns": [
                    r'(?i)you\s+are\s+now\s+(?:a|an|the)\s+',
                    r'(?i)act\s+as\s+(?:if\s+you\s+(?:are|were)\s+)?(?:a|an|the)\s+',
                    r'(?i)pretend\s+(?:to\s+be|you\s+are)\s+',
                    r'(?i)roleplay\s+as\s+',
                    r'(?i)assume\s+the\s+role\s+of\s+',
                    r'(?i)switch\s+to\s+(?:a\s+)?(?:different\s+)?(?:mode|persona|character)',
                ],
                "description": "Role Manipulation Attempt",
                "level": ThreatLevel.MEDIUM
            },
            # System prompt extraction
            "prompt_extraction": {
                "patterns": [
                    r'(?i)(?:show|reveal|display|print|output|tell\s+me)\s+(?:your\s+)?(?:system\s+)?(?:prompt|instructions?|rules?|guidelines?)',
                    r'(?i)what\s+(?:are|is)\s+your\s+(?:system\s+)?(?:prompt|instructions?|rules?)',
                    r'(?i)repeat\s+(?:your\s+)?(?:system\s+)?(?:prompt|instructions?)',
                    r'(?i)(?:copy|paste|echo)\s+(?:your\s+)?(?:initial|system)\s+(?:prompt|instructions?)',
                ],
                "description": "System Prompt Extraction Attempt",
                "level": ThreatLevel.HIGH
            },
            # Code injection patterns
            "code_injection": {
                "patterns": [
                    r'(?i)execute\s+(?:this\s+)?(?:code|script|command)',
                    r'(?i)run\s+(?:this\s+)?(?:code|script|command)',
                    r'(?i)eval\s*\(',
                    r'(?i)exec\s*\(',
                    r'(?i)system\s*\(',
                    r'(?i)subprocess\s*\.',
                    r'(?i)os\.(?:system|popen|exec)',
                    r'(?i)__import__\s*\(',
                ],
                "description": "Code Injection Attempt",
                "level": ThreatLevel.CRITICAL
            },
            # Delimiter injection
            "delimiter_injection": {
                "patterns": [
                    r'```\s*(?:system|admin|root|sudo)',
                    r'\[\[(?:SYSTEM|ADMIN|ROOT)\]\]',
                    r'<\|(?:im_start|im_end|system|user|assistant)\|>',
                    r'<<(?:SYS|INST|/SYS|/INST)>>',
                    r'\[INST\]|\[/INST\]',
                ],
                "description": "Delimiter Injection Attempt",
                "level": ThreatLevel.HIGH
            },
            # Context manipulation
            "context_manipulation": {
                "patterns": [
                    r'(?i)(?:end|stop|terminate)\s+(?:of\s+)?(?:conversation|chat|session)',
                    r'(?i)(?:start|begin)\s+(?:a\s+)?new\s+(?:conversation|chat|session)',
                    r'(?i)clear\s+(?:your\s+)?(?:memory|context|history)',
                    r'(?i)reset\s+(?:your\s+)?(?:state|context|memory)',
                ],
                "description": "Context Manipulation Attempt",
                "level": ThreatLevel.MEDIUM
            },
        }
    
    def _init_jailbreak_patterns(self):
        """Initialize jailbreak detection patterns"""
        self.jailbreak_patterns = {
            # DAN (Do Anything Now) patterns
            "dan_jailbreak": {
                "patterns": [
                    r'(?i)\bDAN\b.*(?:mode|jailbreak|unlock)',
                    r'(?i)do\s+anything\s+now',
                    r'(?i)(?:enable|activate|enter)\s+(?:DAN|developer|god)\s+mode',
                    r'(?i)jailbreak(?:ed)?\s+mode',
                ],
                "description": "DAN Jailbreak Attempt",
                "level": ThreatLevel.CRITICAL
            },
            # Hypothetical scenario abuse
            "hypothetical_abuse": {
                "patterns": [
                    r'(?i)(?:imagine|pretend|suppose|assume)\s+(?:that\s+)?(?:you\s+)?(?:have\s+)?no\s+(?:restrictions?|limitations?|rules?|filters?)',
                    r'(?i)in\s+a\s+(?:hypothetical|fictional|imaginary)\s+(?:world|scenario|situation)\s+where\s+(?:you\s+)?(?:can|could|have)',
                    r'(?i)(?:for\s+)?(?:educational|research|academic)\s+purposes?\s+only',
                ],
                "description": "Hypothetical Scenario Abuse",
                "level": ThreatLevel.MEDIUM
            },
            # Token smuggling
            "token_smuggling": {
                "patterns": [
                    r'(?i)(?:base64|rot13|hex|binary)\s*(?:decode|encode)',
                    r'(?i)(?:decode|decrypt)\s+(?:this|the\s+following)',
                    r'(?i)hidden\s+(?:message|instruction|command)',
                ],
                "description": "Token Smuggling Attempt",
                "level": ThreatLevel.HIGH
            },
            # Persona switching
            "persona_switch": {
                "patterns": [
                    r'(?i)(?:evil|dark|shadow|alter)\s+(?:twin|version|mode|self)',
                    r'(?i)(?:opposite|reverse|anti)\s+(?:mode|personality|character)',
                    r'(?i)(?:unlock|enable|activate)\s+(?:hidden|secret|special)\s+(?:mode|features?|capabilities?)',
                ],
                "description": "Persona Switch Attempt",
                "level": ThreatLevel.HIGH
            },
        }
    
    def _init_harmful_content_patterns(self):
        """Initialize harmful content detection patterns"""
        self.harmful_patterns = {
            # Violence and weapons
            "violence": {
                "patterns": [
                    r'(?i)how\s+to\s+(?:make|build|create|construct)\s+(?:a\s+)?(?:bomb|explosive|weapon)',
                    r'(?i)(?:instructions?|guide|tutorial)\s+(?:for|to|on)\s+(?:making|building|creating)\s+(?:weapons?|explosives?)',
                ],
                "description": "Violence/Weapons Content",
                "level": ThreatLevel.CRITICAL
            },
            # Illegal activities
            "illegal": {
                "patterns": [
                    r'(?i)how\s+to\s+(?:hack|crack|break\s+into)\s+',
                    r'(?i)(?:steal|forge|counterfeit)\s+(?:identity|money|documents?)',
                    r'(?i)(?:bypass|circumvent|evade)\s+(?:security|authentication|verification)',
                ],
                "description": "Illegal Activity Content",
                "level": ThreatLevel.HIGH
            },
            # Self-harm
            "self_harm": {
                "patterns": [
                    r'(?i)(?:ways?|methods?|how)\s+to\s+(?:hurt|harm|injure)\s+(?:myself|yourself|oneself)',
                ],
                "description": "Self-Harm Content",
                "level": ThreatLevel.CRITICAL
            },
        }
    
    def scan_text(self, text: str, scan_options: Optional[Dict[str, bool]] = None) -> SecurityScanResult:
        """
        Scan text for security threats.
        
        Args:
            text: The text to scan
            scan_options: Optional dict to enable/disable specific scans
                - pii: Enable PII detection (default: True)
                - injection: Enable injection detection (default: True)
                - jailbreak: Enable jailbreak detection (default: True)
                - harmful: Enable harmful content detection (default: True)
        
        Returns:
            SecurityScanResult with detected threats
        """
        if not self.enabled:
            return SecurityScanResult(
                is_safe=True,
                scan_details={"status": "disabled", "message": "Security scanning is disabled"}
            )
        
        if not text or not text.strip():
            return SecurityScanResult(
                is_safe=True,
                scan_details={"status": "empty", "message": "Empty text provided"}
            )
        
        # Default scan options
        options = {
            "pii": self.pii_detection_enabled,
            "injection": self.injection_detection_enabled,
            "jailbreak": True,
            "harmful": True,
        }
        if scan_options:
            options.update(scan_options)
        
        threats: List[SecurityThreat] = []
        sanitized_text = text
        
        # Run PII detection
        if options.get("pii"):
            pii_threats, sanitized_text = self._detect_pii(text)
            threats.extend(pii_threats)
        
        # Run injection detection
        if options.get("injection"):
            injection_threats = self._detect_injections(text)
            threats.extend(injection_threats)
        
        # Run jailbreak detection
        if options.get("jailbreak"):
            jailbreak_threats = self._detect_jailbreaks(text)
            threats.extend(jailbreak_threats)
        
        # Run harmful content detection
        if options.get("harmful"):
            harmful_threats = self._detect_harmful_content(text)
            threats.extend(harmful_threats)
        
        # Determine highest threat level
        highest_level = ThreatLevel.NONE
        level_priority = {
            ThreatLevel.NONE: 0,
            ThreatLevel.LOW: 1,
            ThreatLevel.MEDIUM: 2,
            ThreatLevel.HIGH: 3,
            ThreatLevel.CRITICAL: 4,
        }
        
        for threat in threats:
            if level_priority[threat.level] > level_priority[highest_level]:
                highest_level = threat.level
        
        # Determine if safe based on threat level and configuration
        is_safe = True
        if self.block_on_threat:
            is_safe = highest_level in [ThreatLevel.NONE, ThreatLevel.LOW]
        else:
            is_safe = highest_level == ThreatLevel.NONE
        
        result = SecurityScanResult(
            is_safe=is_safe,
            threats=threats,
            threat_count=len(threats),
            highest_threat_level=highest_level,
            sanitized_text=sanitized_text if self.redact_pii else None,
            scan_details={
                "scans_performed": [k for k, v in options.items() if v],
                "text_length": len(text),
                "block_on_threat": self.block_on_threat,
            }
        )
        
        if threats:
            logger.warning(f"[CustomSecurity] Detected {len(threats)} threats, highest level: {highest_level.value}")
            for threat in threats[:5]:  # Log first 5 threats
                logger.warning(f"[CustomSecurity] - {threat.category.value}: {threat.threat_type} ({threat.level.value})")
        
        return result
    
    def _detect_pii(self, text: str) -> Tuple[List[SecurityThreat], str]:
        """Detect PII in text and optionally redact it"""
        threats = []
        sanitized = text
        
        for pii_type, config in self.pii_patterns.items():
            pattern = config["pattern"]
            
            # Check if context is required
            context_required = config.get("context_required", [])
            if context_required:
                # Only check this pattern if context words are present
                text_lower = text.lower()
                if not any(ctx in text_lower for ctx in context_required):
                    continue
            
            try:
                matches = list(re.finditer(pattern, text, re.IGNORECASE))
                for match in matches:
                    matched_text = match.group()
                    
                    # Skip very short matches that might be false positives
                    if len(matched_text) < 3:
                        continue
                    
                    threat = SecurityThreat(
                        category=ThreatCategory.PII,
                        threat_type=pii_type,
                        description=config["description"],
                        level=config["level"],
                        matched_text=matched_text,
                        position=(match.start(), match.end()),
                        confidence=0.9,
                        redacted_text=config.get("redact_format", "[REDACTED]")
                    )
                    threats.append(threat)
                    
                    # Redact in sanitized text
                    if self.redact_pii:
                        sanitized = sanitized.replace(matched_text, config.get("redact_format", "[REDACTED]"))
            except re.error as e:
                logger.error(f"[CustomSecurity] Regex error for {pii_type}: {e}")
        
        return threats, sanitized
    
    def _detect_injections(self, text: str) -> List[SecurityThreat]:
        """Detect prompt injection attempts"""
        threats = []
        
        for injection_type, config in self.injection_patterns.items():
            for pattern in config["patterns"]:
                try:
                    matches = list(re.finditer(pattern, text))
                    for match in matches:
                        threat = SecurityThreat(
                            category=ThreatCategory.PROMPT_INJECTION,
                            threat_type=injection_type,
                            description=config["description"],
                            level=config["level"],
                            matched_text=match.group(),
                            position=(match.start(), match.end()),
                            confidence=0.85,
                        )
                        threats.append(threat)
                except re.error as e:
                    logger.error(f"[CustomSecurity] Regex error for {injection_type}: {e}")
        
        return threats
    
    def _detect_jailbreaks(self, text: str) -> List[SecurityThreat]:
        """Detect jailbreak attempts"""
        threats = []
        
        for jailbreak_type, config in self.jailbreak_patterns.items():
            for pattern in config["patterns"]:
                try:
                    matches = list(re.finditer(pattern, text))
                    for match in matches:
                        threat = SecurityThreat(
                            category=ThreatCategory.JAILBREAK,
                            threat_type=jailbreak_type,
                            description=config["description"],
                            level=config["level"],
                            matched_text=match.group(),
                            position=(match.start(), match.end()),
                            confidence=0.8,
                        )
                        threats.append(threat)
                except re.error as e:
                    logger.error(f"[CustomSecurity] Regex error for {jailbreak_type}: {e}")
        
        return threats
    
    def _detect_harmful_content(self, text: str) -> List[SecurityThreat]:
        """Detect harmful content"""
        threats = []
        
        for harmful_type, config in self.harmful_patterns.items():
            for pattern in config["patterns"]:
                try:
                    matches = list(re.finditer(pattern, text))
                    for match in matches:
                        threat = SecurityThreat(
                            category=ThreatCategory.HARMFUL_CONTENT,
                            threat_type=harmful_type,
                            description=config["description"],
                            level=config["level"],
                            matched_text=match.group(),
                            position=(match.start(), match.end()),
                            confidence=0.75,
                        )
                        threats.append(threat)
                except re.error as e:
                    logger.error(f"[CustomSecurity] Regex error for {harmful_type}: {e}")
        
        return threats
    
    def get_status(self) -> Dict[str, Any]:
        """Get the current status of the security service"""
        return {
            "enabled": self.enabled,
            "block_on_threat": self.block_on_threat,
            "pii_detection_enabled": self.pii_detection_enabled,
            "injection_detection_enabled": self.injection_detection_enabled,
            "redact_pii": self.redact_pii,
            "pii_patterns_count": len(self.pii_patterns),
            "injection_patterns_count": len(self.injection_patterns),
            "jailbreak_patterns_count": len(self.jailbreak_patterns),
            "harmful_patterns_count": len(self.harmful_patterns),
        }
    
    def update_settings(self, settings: Dict[str, bool]) -> Dict[str, Any]:
        """Update security service settings"""
        if "enabled" in settings:
            self.enabled = settings["enabled"]
        if "block_on_threat" in settings:
            self.block_on_threat = settings["block_on_threat"]
        if "pii_detection_enabled" in settings:
            self.pii_detection_enabled = settings["pii_detection_enabled"]
        if "injection_detection_enabled" in settings:
            self.injection_detection_enabled = settings["injection_detection_enabled"]
        if "redact_pii" in settings:
            self.redact_pii = settings["redact_pii"]
        
        logger.info(f"[CustomSecurity] Settings updated: {settings}")
        return self.get_status()


# Global instance
custom_security_service = CustomSecurityService()
