"""
LLM Orchestrator Service

A comprehensive orchestrator for automatic LLM selection based on:
- Task type (agent creation, contract creation, contract validation)
- Complexity analysis
- Accuracy requirements
- Cost and latency considerations

The orchestrator analyzes user input and recommends the most suitable LLM,
while allowing user override.
"""

import re
import os
import logging
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple, Any
from enum import Enum
from datetime import datetime

logger = logging.getLogger(__name__)


class TaskType(Enum):
    """Types of tasks the orchestrator can handle"""
    AGENT_CREATION = "agent_creation"
    CONTRACT_CREATION = "contract_creation"
    CONTRACT_VALIDATION = "contract_validation"
    CONTRACT_ANALYSIS = "contract_analysis"
    SIMPLE_QA = "simple_qa"
    CODE_GENERATION = "code_generation"
    CODE_REVIEW = "code_review"
    DOCUMENT_SUMMARIZATION = "document_summarization"
    DATA_EXTRACTION = "data_extraction"
    GENERAL = "general"


class ComplexityLevel(Enum):
    """Complexity levels for tasks"""
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    VERY_HIGH = "very_high"


class ModelTier(Enum):
    """Model capability tiers"""
    FAST = "fast"           # Quick responses, lower cost
    BALANCED = "balanced"   # Good balance of speed and quality
    POWERFUL = "powerful"   # Best quality, higher latency/cost
    SPECIALIZED = "specialized"  # Task-specific optimization


@dataclass
class ModelProfile:
    """Profile of an LLM model with its capabilities and characteristics"""
    id: str
    name: str
    description: str
    tier: ModelTier
    
    # Capability scores (0.0 to 1.0)
    code_quality: float = 0.5
    reasoning: float = 0.5
    accuracy: float = 0.5
    creativity: float = 0.5
    instruction_following: float = 0.5
    
    # Performance characteristics
    speed: float = 0.5  # Higher = faster
    cost_per_1k_tokens: float = 0.001
    max_context_length: int = 32000
    
    # Best use cases
    best_for: List[str] = field(default_factory=list)
    not_recommended_for: List[str] = field(default_factory=list)
    
    # Availability
    is_available: bool = True
    is_preview: bool = False
    
    def get_weighted_score(self, weights: Dict[str, float]) -> float:
        """Calculate weighted score based on given weights"""
        score = 0.0
        total_weight = 0.0
        
        capability_map = {
            "code_quality": self.code_quality,
            "reasoning": self.reasoning,
            "accuracy": self.accuracy,
            "creativity": self.creativity,
            "instruction_following": self.instruction_following,
            "speed": self.speed,
            "cost": 1.0 - min(self.cost_per_1k_tokens * 100, 1.0),  # Invert cost
        }
        
        for key, weight in weights.items():
            if key in capability_map:
                score += capability_map[key] * weight
                total_weight += weight
        
        return score / total_weight if total_weight > 0 else 0.0


@dataclass
class TaskProfile:
    """Profile of an analyzed task"""
    task_type: TaskType
    complexity: ComplexityLevel
    
    # Task characteristics
    requires_code_generation: bool = False
    requires_legal_analysis: bool = False
    requires_high_accuracy: bool = False
    requires_creativity: bool = False
    requires_fast_response: bool = False
    
    # Content analysis
    estimated_input_tokens: int = 0
    estimated_output_tokens: int = 0
    domain: str = "general"
    
    # Detected patterns
    detected_patterns: List[str] = field(default_factory=list)
    confidence: float = 0.0
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "task_type": self.task_type.value,
            "complexity": self.complexity.value,
            "requires_code_generation": self.requires_code_generation,
            "requires_legal_analysis": self.requires_legal_analysis,
            "requires_high_accuracy": self.requires_high_accuracy,
            "requires_creativity": self.requires_creativity,
            "requires_fast_response": self.requires_fast_response,
            "estimated_input_tokens": self.estimated_input_tokens,
            "estimated_output_tokens": self.estimated_output_tokens,
            "domain": self.domain,
            "detected_patterns": self.detected_patterns,
            "confidence": self.confidence,
        }


@dataclass
class ModelRecommendation:
    """A model recommendation with reasoning"""
    model_id: str
    model_name: str
    score: float
    rank: int
    reasons: List[str]
    warnings: List[str] = field(default_factory=list)
    is_recommended: bool = False
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "model_id": self.model_id,
            "model_name": self.model_name,
            "score": round(self.score, 3),
            "rank": self.rank,
            "reasons": self.reasons,
            "warnings": self.warnings,
            "is_recommended": self.is_recommended,
        }


@dataclass
class OrchestratorResult:
    """Result of orchestrator analysis"""
    task_profile: TaskProfile
    recommendations: List[ModelRecommendation]
    selected_model_id: str
    selected_model_name: str
    selection_reason: str
    user_can_override: bool = True
    analysis_timestamp: str = ""
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "task_profile": self.task_profile.to_dict(),
            "recommendations": [r.to_dict() for r in self.recommendations],
            "selected_model_id": self.selected_model_id,
            "selected_model_name": self.selected_model_name,
            "selection_reason": self.selection_reason,
            "user_can_override": self.user_can_override,
            "analysis_timestamp": self.analysis_timestamp,
        }


class LLMOrchestratorService:
    """
    LLM Orchestrator Service for automatic model selection.
    
    Analyzes tasks and recommends the most suitable LLM based on:
    - Task type and complexity
    - Required capabilities
    - Cost and latency constraints
    """
    
    def __init__(self):
        self.enabled = os.getenv("LLM_ORCHESTRATOR_ENABLED", "true").lower() == "true"
        self.allow_user_override = os.getenv("LLM_ORCHESTRATOR_ALLOW_OVERRIDE", "true").lower() == "true"
        self.cost_optimization = os.getenv("LLM_ORCHESTRATOR_COST_OPTIMIZE", "false").lower() == "true"
        
        # Initialize model registry
        self._init_model_registry()
        
        # Initialize task detection patterns
        self._init_task_patterns()
        
        # Initialize task-specific scoring weights
        self._init_scoring_weights()
        
        logger.info(f"[LLMOrchestrator] Initialized - enabled={self.enabled}, allow_override={self.allow_user_override}")
    
    def _init_model_registry(self):
        """Initialize the model registry with available models and their profiles"""
        self.model_registry: Dict[str, ModelProfile] = {
            "gemini-2.5-pro-preview-05-06": ModelProfile(
                id="gemini-2.5-pro-preview-05-06",
                name="Gemini 2.5 Pro Preview",
                description="Most capable model with advanced reasoning and code generation",
                tier=ModelTier.POWERFUL,
                code_quality=0.95,
                reasoning=0.95,
                accuracy=0.92,
                creativity=0.88,
                instruction_following=0.93,
                speed=0.55,
                cost_per_1k_tokens=0.00125,
                max_context_length=1000000,
                best_for=["complex_code", "agent_creation", "legal_analysis", "multi_step_reasoning", "contract_validation"],
                not_recommended_for=["simple_qa", "quick_responses"],
                is_preview=True,
            ),
            "gemini-2.5-flash-preview-04-17": ModelProfile(
                id="gemini-2.5-flash-preview-04-17",
                name="Gemini 2.5 Flash Preview",
                description="Fast model with good reasoning capabilities",
                tier=ModelTier.BALANCED,
                code_quality=0.85,
                reasoning=0.85,
                accuracy=0.85,
                creativity=0.80,
                instruction_following=0.88,
                speed=0.85,
                cost_per_1k_tokens=0.00015,
                max_context_length=1000000,
                best_for=["balanced_tasks", "contract_creation", "document_analysis", "code_review"],
                not_recommended_for=["very_complex_reasoning"],
                is_preview=True,
            ),
            "gemini-2.0-flash-001": ModelProfile(
                id="gemini-2.0-flash-001",
                name="Gemini 2.0 Flash",
                description="Fast and efficient for most tasks",
                tier=ModelTier.FAST,
                code_quality=0.78,
                reasoning=0.75,
                accuracy=0.80,
                creativity=0.75,
                instruction_following=0.85,
                speed=0.92,
                cost_per_1k_tokens=0.00010,
                max_context_length=1000000,
                best_for=["quick_tasks", "simple_generation", "chat", "summarization"],
                not_recommended_for=["complex_code", "legal_analysis"],
                is_preview=False,
            ),
            "gemini-2.0-flash-lite-001": ModelProfile(
                id="gemini-2.0-flash-lite-001",
                name="Gemini 2.0 Flash-Lite",
                description="Fastest and most cost-effective option",
                tier=ModelTier.FAST,
                code_quality=0.65,
                reasoning=0.60,
                accuracy=0.70,
                creativity=0.65,
                instruction_following=0.75,
                speed=0.98,
                cost_per_1k_tokens=0.00004,
                max_context_length=1000000,
                best_for=["simple_qa", "quick_responses", "basic_tasks"],
                not_recommended_for=["code_generation", "complex_analysis", "legal"],
                is_preview=False,
            ),
            "gemini-1.5-pro-002": ModelProfile(
                id="gemini-1.5-pro-002",
                name="Gemini 1.5 Pro",
                description="Stable production model with strong capabilities",
                tier=ModelTier.POWERFUL,
                code_quality=0.88,
                reasoning=0.88,
                accuracy=0.90,
                creativity=0.82,
                instruction_following=0.90,
                speed=0.65,
                cost_per_1k_tokens=0.00125,
                max_context_length=2000000,
                best_for=["long_documents", "contract_analysis", "stable_production"],
                not_recommended_for=["quick_responses"],
                is_preview=False,
            ),
            "gemini-1.5-flash-002": ModelProfile(
                id="gemini-1.5-flash-002",
                name="Gemini 1.5 Flash",
                description="Balanced speed and capability for production",
                tier=ModelTier.BALANCED,
                code_quality=0.75,
                reasoning=0.75,
                accuracy=0.78,
                creativity=0.72,
                instruction_following=0.82,
                speed=0.88,
                cost_per_1k_tokens=0.000075,
                max_context_length=1000000,
                best_for=["production_workloads", "moderate_complexity"],
                not_recommended_for=["very_complex_tasks"],
                is_preview=False,
            ),
        }
    
    def _init_task_patterns(self):
        """Initialize patterns for task type detection"""
        self.task_patterns = {
            TaskType.AGENT_CREATION: {
                "patterns": [
                    r'(?i)create\s+(?:an?\s+)?agent',
                    r'(?i)build\s+(?:an?\s+)?agent',
                    r'(?i)agent\s+(?:that|which|to)\s+',
                    r'(?i)(?:develop|design)\s+(?:an?\s+)?(?:ai\s+)?agent',
                    r'(?i)make\s+(?:an?\s+)?(?:ai\s+)?(?:assistant|bot|agent)',
                ],
                "keywords": ["agent", "bot", "assistant", "automation", "workflow"],
                "weight": 1.0,
            },
            TaskType.CODE_GENERATION: {
                "patterns": [
                    r'(?i)(?:write|generate|create)\s+(?:the\s+)?code',
                    r'(?i)implement\s+(?:a\s+)?(?:function|class|method)',
                    r'(?i)(?:python|javascript|java|typescript)\s+(?:code|script|function)',
                    r'(?i)code\s+(?:for|to)\s+',
                ],
                "keywords": ["code", "function", "class", "implement", "script", "programming"],
                "weight": 0.9,
            },
            TaskType.CONTRACT_CREATION: {
                "patterns": [
                    r'(?i)create\s+(?:a\s+)?contract',
                    r'(?i)draft\s+(?:a\s+)?(?:contract|agreement)',
                    r'(?i)generate\s+(?:a\s+)?(?:contract|agreement|document)',
                    r'(?i)(?:new|write)\s+(?:a\s+)?(?:contract|agreement)',
                ],
                "keywords": ["contract", "agreement", "draft", "terms", "clause"],
                "weight": 1.0,
            },
            TaskType.CONTRACT_VALIDATION: {
                "patterns": [
                    r'(?i)(?:validate|verify|check)\s+(?:the\s+)?contract',
                    r'(?i)(?:review|analyze)\s+(?:the\s+)?(?:contract|agreement)',
                    r'(?i)(?:legal|compliance)\s+(?:review|check|validation)',
                    r'(?i)(?:find|identify)\s+(?:issues?|problems?|risks?)\s+in',
                ],
                "keywords": ["validate", "verify", "review", "compliance", "legal", "risk", "issues"],
                "weight": 1.0,
            },
            TaskType.CONTRACT_ANALYSIS: {
                "patterns": [
                    r'(?i)(?:analyze|understand|explain)\s+(?:the\s+)?(?:contract|agreement|clause)',
                    r'(?i)(?:extract|identify)\s+(?:key\s+)?(?:terms|clauses|information)',
                    r'(?i)(?:summarize|breakdown)\s+(?:the\s+)?(?:contract|agreement)',
                ],
                "keywords": ["analyze", "extract", "summarize", "understand", "explain", "breakdown"],
                "weight": 0.9,
            },
            TaskType.DOCUMENT_SUMMARIZATION: {
                "patterns": [
                    r'(?i)(?:summarize|summary)\s+(?:the\s+)?(?:document|text|content)',
                    r'(?i)(?:give|provide)\s+(?:me\s+)?(?:a\s+)?summary',
                    r'(?i)(?:brief|short)\s+(?:overview|summary)',
                ],
                "keywords": ["summarize", "summary", "brief", "overview", "tldr"],
                "weight": 0.7,
            },
            TaskType.SIMPLE_QA: {
                "patterns": [
                    r'(?i)^(?:what|who|when|where|why|how)\s+(?:is|are|was|were|do|does|did)',
                    r'(?i)^(?:can|could|would|should)\s+you\s+(?:tell|explain)',
                    r'(?i)^(?:explain|describe)\s+(?:what|how)',
                ],
                "keywords": ["what", "how", "explain", "tell me", "describe"],
                "weight": 0.5,
            },
        }
        
        # Complexity indicators
        self.complexity_indicators = {
            ComplexityLevel.VERY_HIGH: {
                "patterns": [
                    r'(?i)(?:complex|sophisticated|advanced|comprehensive)',
                    r'(?i)(?:multiple|several|many)\s+(?:steps?|stages?|phases?)',
                    r'(?i)(?:integrate|integration)\s+(?:with|multiple)',
                    r'(?i)(?:enterprise|production|scalable)',
                ],
                "min_length": 500,
                "keywords": ["complex", "advanced", "enterprise", "integration", "multi-step"],
            },
            ComplexityLevel.HIGH: {
                "patterns": [
                    r'(?i)(?:detailed|thorough|complete)',
                    r'(?i)(?:api|database|authentication)',
                    r'(?i)(?:error\s+handling|validation|security)',
                ],
                "min_length": 200,
                "keywords": ["detailed", "api", "database", "security", "authentication"],
            },
            ComplexityLevel.MEDIUM: {
                "patterns": [
                    r'(?i)(?:basic|standard|typical)',
                    r'(?i)(?:simple|straightforward)\s+(?:but|with)',
                ],
                "min_length": 50,
                "keywords": ["basic", "standard", "simple"],
            },
            ComplexityLevel.LOW: {
                "patterns": [
                    r'(?i)(?:quick|simple|easy|basic)',
                    r'(?i)(?:just|only)\s+(?:need|want)',
                ],
                "min_length": 0,
                "keywords": ["quick", "simple", "easy", "just"],
            },
        }
    
    def _init_scoring_weights(self):
        """Initialize task-specific scoring weights for model selection"""
        self.scoring_weights = {
            TaskType.AGENT_CREATION: {
                "code_quality": 0.35,
                "reasoning": 0.25,
                "instruction_following": 0.20,
                "speed": 0.10,
                "cost": 0.10,
            },
            TaskType.CODE_GENERATION: {
                "code_quality": 0.40,
                "reasoning": 0.20,
                "instruction_following": 0.20,
                "speed": 0.10,
                "cost": 0.10,
            },
            TaskType.CONTRACT_CREATION: {
                "accuracy": 0.30,
                "instruction_following": 0.25,
                "creativity": 0.15,
                "speed": 0.15,
                "cost": 0.15,
            },
            TaskType.CONTRACT_VALIDATION: {
                "accuracy": 0.40,
                "reasoning": 0.30,
                "instruction_following": 0.15,
                "speed": 0.05,
                "cost": 0.10,
            },
            TaskType.CONTRACT_ANALYSIS: {
                "accuracy": 0.35,
                "reasoning": 0.30,
                "instruction_following": 0.15,
                "speed": 0.10,
                "cost": 0.10,
            },
            TaskType.DOCUMENT_SUMMARIZATION: {
                "accuracy": 0.25,
                "reasoning": 0.20,
                "instruction_following": 0.20,
                "speed": 0.20,
                "cost": 0.15,
            },
            TaskType.SIMPLE_QA: {
                "accuracy": 0.20,
                "instruction_following": 0.20,
                "speed": 0.35,
                "cost": 0.25,
            },
            TaskType.GENERAL: {
                "accuracy": 0.25,
                "reasoning": 0.20,
                "instruction_following": 0.20,
                "speed": 0.20,
                "cost": 0.15,
            },
        }
    
    def analyze_task(self, prompt: str, context: Optional[Dict[str, Any]] = None) -> TaskProfile:
        """
        Analyze the user's prompt to determine task type and characteristics.
        
        Args:
            prompt: The user's input prompt
            context: Optional context (e.g., current page, previous messages)
        
        Returns:
            TaskProfile with detected characteristics
        """
        context = context or {}
        detected_patterns = []
        task_scores: Dict[TaskType, float] = {}
        
        # Detect task type from patterns
        for task_type, config in self.task_patterns.items():
            score = 0.0
            
            # Check regex patterns
            for pattern in config["patterns"]:
                if re.search(pattern, prompt):
                    score += 0.4
                    detected_patterns.append(f"{task_type.value}:pattern_match")
            
            # Check keywords
            prompt_lower = prompt.lower()
            keyword_matches = sum(1 for kw in config["keywords"] if kw in prompt_lower)
            score += min(keyword_matches * 0.15, 0.6)
            
            if keyword_matches > 0:
                detected_patterns.append(f"{task_type.value}:keywords({keyword_matches})")
            
            # Apply weight
            task_scores[task_type] = score * config["weight"]
        
        # Consider context hints
        if context.get("page") == "agents":
            task_scores[TaskType.AGENT_CREATION] = task_scores.get(TaskType.AGENT_CREATION, 0) + 0.3
        elif context.get("page") == "contracts":
            task_scores[TaskType.CONTRACT_CREATION] = task_scores.get(TaskType.CONTRACT_CREATION, 0) + 0.2
            task_scores[TaskType.CONTRACT_VALIDATION] = task_scores.get(TaskType.CONTRACT_VALIDATION, 0) + 0.2
        
        # Determine primary task type
        if task_scores:
            primary_task = max(task_scores.items(), key=lambda x: x[1])
            task_type = primary_task[0] if primary_task[1] > 0.2 else TaskType.GENERAL
            confidence = min(primary_task[1], 1.0)
        else:
            task_type = TaskType.GENERAL
            confidence = 0.5
        
        # Detect complexity
        complexity = self._detect_complexity(prompt)
        
        # Detect specific requirements
        requires_code = bool(re.search(r'(?i)(?:code|function|class|implement|script|python|javascript)', prompt))
        requires_legal = bool(re.search(r'(?i)(?:legal|law|compliance|regulation|liability|contract|agreement)', prompt))
        requires_accuracy = task_type in [TaskType.CONTRACT_VALIDATION, TaskType.CONTRACT_ANALYSIS] or \
                           bool(re.search(r'(?i)(?:accurate|precise|exact|correct|verify)', prompt))
        requires_creativity = bool(re.search(r'(?i)(?:creative|innovative|unique|novel|brainstorm)', prompt))
        requires_fast = bool(re.search(r'(?i)(?:quick|fast|urgent|asap|immediately)', prompt))
        
        # Estimate tokens
        estimated_input = len(prompt.split()) * 1.3  # Rough estimate
        estimated_output = self._estimate_output_tokens(task_type, complexity)
        
        # Detect domain
        domain = "general"
        if requires_legal:
            domain = "legal"
        elif requires_code:
            domain = "technical"
        
        return TaskProfile(
            task_type=task_type,
            complexity=complexity,
            requires_code_generation=requires_code,
            requires_legal_analysis=requires_legal,
            requires_high_accuracy=requires_accuracy,
            requires_creativity=requires_creativity,
            requires_fast_response=requires_fast,
            estimated_input_tokens=int(estimated_input),
            estimated_output_tokens=estimated_output,
            domain=domain,
            detected_patterns=detected_patterns,
            confidence=confidence,
        )
    
    def _detect_complexity(self, prompt: str) -> ComplexityLevel:
        """Detect the complexity level of a task"""
        prompt_length = len(prompt)
        
        for level in [ComplexityLevel.VERY_HIGH, ComplexityLevel.HIGH, ComplexityLevel.MEDIUM, ComplexityLevel.LOW]:
            config = self.complexity_indicators[level]
            
            # Check patterns
            pattern_match = any(re.search(p, prompt) for p in config["patterns"])
            
            # Check length
            length_match = prompt_length >= config["min_length"]
            
            # Check keywords
            prompt_lower = prompt.lower()
            keyword_match = any(kw in prompt_lower for kw in config["keywords"])
            
            if pattern_match or (length_match and keyword_match):
                return level
        
        return ComplexityLevel.MEDIUM
    
    def _estimate_output_tokens(self, task_type: TaskType, complexity: ComplexityLevel) -> int:
        """Estimate expected output tokens based on task and complexity"""
        base_tokens = {
            TaskType.AGENT_CREATION: 2000,
            TaskType.CODE_GENERATION: 1500,
            TaskType.CONTRACT_CREATION: 1500,
            TaskType.CONTRACT_VALIDATION: 800,
            TaskType.CONTRACT_ANALYSIS: 600,
            TaskType.DOCUMENT_SUMMARIZATION: 400,
            TaskType.SIMPLE_QA: 200,
            TaskType.GENERAL: 500,
        }
        
        complexity_multiplier = {
            ComplexityLevel.LOW: 0.5,
            ComplexityLevel.MEDIUM: 1.0,
            ComplexityLevel.HIGH: 1.5,
            ComplexityLevel.VERY_HIGH: 2.5,
        }
        
        base = base_tokens.get(task_type, 500)
        multiplier = complexity_multiplier.get(complexity, 1.0)
        
        return int(base * multiplier)
    
    def recommend_models(self, task_profile: TaskProfile) -> List[ModelRecommendation]:
        """
        Generate model recommendations based on task profile.
        
        Args:
            task_profile: The analyzed task profile
        
        Returns:
            List of ModelRecommendation sorted by score (best first)
        """
        recommendations = []
        
        # Get scoring weights for this task type
        weights = self.scoring_weights.get(task_profile.task_type, self.scoring_weights[TaskType.GENERAL])
        
        # Adjust weights based on task requirements
        adjusted_weights = weights.copy()
        if task_profile.requires_code_generation:
            adjusted_weights["code_quality"] = adjusted_weights.get("code_quality", 0.2) + 0.15
        if task_profile.requires_high_accuracy:
            adjusted_weights["accuracy"] = adjusted_weights.get("accuracy", 0.2) + 0.15
        if task_profile.requires_fast_response:
            adjusted_weights["speed"] = adjusted_weights.get("speed", 0.2) + 0.20
        if self.cost_optimization:
            adjusted_weights["cost"] = adjusted_weights.get("cost", 0.1) + 0.15
        
        # Normalize weights
        total = sum(adjusted_weights.values())
        adjusted_weights = {k: v / total for k, v in adjusted_weights.items()}
        
        # Score each model
        for model_id, profile in self.model_registry.items():
            if not profile.is_available:
                continue
            
            score = profile.get_weighted_score(adjusted_weights)
            reasons = []
            warnings = []
            
            # Add reasons based on model strengths
            if task_profile.requires_code_generation and profile.code_quality >= 0.85:
                reasons.append("Excellent code generation capabilities")
            if task_profile.requires_high_accuracy and profile.accuracy >= 0.85:
                reasons.append("High accuracy for critical tasks")
            if task_profile.requires_legal_analysis and "legal_analysis" in profile.best_for:
                reasons.append("Optimized for legal document analysis")
            if task_profile.task_type.value in profile.best_for:
                reasons.append(f"Recommended for {task_profile.task_type.value.replace('_', ' ')}")
            if profile.speed >= 0.85:
                reasons.append("Fast response times")
            if profile.cost_per_1k_tokens <= 0.0002:
                reasons.append("Cost-effective option")
            
            # Add warnings
            if task_profile.task_type.value in profile.not_recommended_for:
                warnings.append(f"Not optimal for {task_profile.task_type.value.replace('_', ' ')}")
                score *= 0.7  # Penalize
            if task_profile.complexity in [ComplexityLevel.HIGH, ComplexityLevel.VERY_HIGH] and profile.tier == ModelTier.FAST:
                warnings.append("May struggle with high complexity tasks")
                score *= 0.8
            if profile.is_preview:
                warnings.append("Preview model - may have occasional issues")
            
            # Boost for exact task match
            if task_profile.task_type.value in profile.best_for:
                score *= 1.15
            
            if not reasons:
                reasons.append("General-purpose model suitable for various tasks")
            
            recommendations.append(ModelRecommendation(
                model_id=model_id,
                model_name=profile.name,
                score=score,
                rank=0,  # Will be set after sorting
                reasons=reasons,
                warnings=warnings,
            ))
        
        # Sort by score and assign ranks
        recommendations.sort(key=lambda x: x.score, reverse=True)
        for i, rec in enumerate(recommendations):
            rec.rank = i + 1
            if i == 0:
                rec.is_recommended = True
        
        return recommendations
    
    def orchestrate(
        self,
        prompt: str,
        context: Optional[Dict[str, Any]] = None,
        user_preference: Optional[str] = None
    ) -> OrchestratorResult:
        """
        Main orchestration method - analyzes task and recommends model.
        
        Args:
            prompt: User's input prompt
            context: Optional context (page, previous messages, etc.)
            user_preference: Optional user-specified model preference
        
        Returns:
            OrchestratorResult with analysis and recommendations
        """
        if not self.enabled:
            # Return default model if orchestrator is disabled
            default_model = self.model_registry.get("gemini-2.0-flash-001")
            return OrchestratorResult(
                task_profile=TaskProfile(task_type=TaskType.GENERAL, complexity=ComplexityLevel.MEDIUM),
                recommendations=[],
                selected_model_id=default_model.id if default_model else "gemini-2.0-flash-001",
                selected_model_name=default_model.name if default_model else "Gemini 2.0 Flash",
                selection_reason="Orchestrator disabled - using default model",
                user_can_override=True,
                analysis_timestamp=datetime.utcnow().isoformat(),
            )
        
        # Analyze the task
        task_profile = self.analyze_task(prompt, context)
        
        # Get model recommendations
        recommendations = self.recommend_models(task_profile)
        
        # Select the model
        if user_preference and user_preference in self.model_registry:
            # User has specified a preference
            selected = self.model_registry[user_preference]
            selection_reason = f"User selected {selected.name}"
        elif recommendations:
            # Use top recommendation
            top_rec = recommendations[0]
            selected = self.model_registry[top_rec.model_id]
            selection_reason = f"Recommended for {task_profile.task_type.value.replace('_', ' ')} - {top_rec.reasons[0] if top_rec.reasons else 'Best overall score'}"
        else:
            # Fallback to default
            selected = self.model_registry.get("gemini-2.0-flash-001")
            selection_reason = "Default model selection"
        
        logger.info(f"[LLMOrchestrator] Task: {task_profile.task_type.value}, Complexity: {task_profile.complexity.value}, Selected: {selected.name if selected else 'None'}")
        
        return OrchestratorResult(
            task_profile=task_profile,
            recommendations=recommendations,
            selected_model_id=selected.id if selected else "gemini-2.0-flash-001",
            selected_model_name=selected.name if selected else "Gemini 2.0 Flash",
            selection_reason=selection_reason,
            user_can_override=self.allow_user_override,
            analysis_timestamp=datetime.utcnow().isoformat(),
        )
    
    def get_model_info(self, model_id: str) -> Optional[Dict[str, Any]]:
        """Get detailed information about a specific model"""
        profile = self.model_registry.get(model_id)
        if not profile:
            return None
        
        return {
            "id": profile.id,
            "name": profile.name,
            "description": profile.description,
            "tier": profile.tier.value,
            "capabilities": {
                "code_quality": profile.code_quality,
                "reasoning": profile.reasoning,
                "accuracy": profile.accuracy,
                "creativity": profile.creativity,
                "instruction_following": profile.instruction_following,
            },
            "performance": {
                "speed": profile.speed,
                "cost_per_1k_tokens": profile.cost_per_1k_tokens,
                "max_context_length": profile.max_context_length,
            },
            "best_for": profile.best_for,
            "not_recommended_for": profile.not_recommended_for,
            "is_available": profile.is_available,
            "is_preview": profile.is_preview,
        }
    
    def list_models(self) -> List[Dict[str, Any]]:
        """List all available models with their profiles"""
        return [
            self.get_model_info(model_id)
            for model_id in self.model_registry
            if self.model_registry[model_id].is_available
        ]
    
    def get_status(self) -> Dict[str, Any]:
        """Get orchestrator status"""
        return {
            "enabled": self.enabled,
            "allow_user_override": self.allow_user_override,
            "cost_optimization": self.cost_optimization,
            "available_models": len([m for m in self.model_registry.values() if m.is_available]),
            "supported_task_types": [t.value for t in TaskType],
        }


# Global instance
llm_orchestrator_service = LLMOrchestratorService()
