"""
Multi-LLM Code Validation Service

This service validates generated code using multiple LLMs as judges:
1. DeepSeek R1 (http://35.225.162.233:8001)
2. Gemini (via Vertex AI)

Each LLM provides:
- Correctness assessment
- Suggestions for improvement
- Optimizations
- Security considerations
"""

import asyncio
import httpx
import json
from typing import Dict, Any, List, Optional
from dataclasses import dataclass, asdict
from enum import Enum

from app.logger import get_logger
from app.services.vertexai_service import vertexai_service

logger = get_logger("code_validation_service")

# DeepSeek R1 endpoint
DEEPSEEK_R1_URL = "http://35.225.162.233:8001"


class ValidationStatus(str, Enum):
    CORRECT = "correct"
    NEEDS_IMPROVEMENT = "needs_improvement"
    HAS_ERRORS = "has_errors"
    UNKNOWN = "unknown"


@dataclass
class CodeSuggestion:
    """A single code improvement suggestion"""
    type: str  # "optimization", "security", "style", "bug_fix", "enhancement"
    severity: str  # "low", "medium", "high", "critical"
    description: str
    original_code: Optional[str] = None
    suggested_code: Optional[str] = None
    line_numbers: Optional[List[int]] = None


@dataclass
class ModelValidationResult:
    """Validation result from a single LLM"""
    model_name: str
    model_provider: str
    status: ValidationStatus
    is_correct: bool
    correctness_score: float  # 0.0 to 1.0
    summary: str
    suggestions: List[CodeSuggestion]
    optimized_code: Optional[str] = None
    reasoning: Optional[str] = None
    error: Optional[str] = None


@dataclass
class MultiModelValidationResult:
    """Combined validation results from all LLMs"""
    overall_status: ValidationStatus
    consensus_correct: bool
    models: List[ModelValidationResult]
    combined_suggestions: List[CodeSuggestion]
    best_optimized_code: Optional[str] = None


class CodeValidationService:
    """Service for validating code using multiple LLMs"""
    
    def __init__(self):
        self.deepseek_url = DEEPSEEK_R1_URL
        self.timeout = 120.0  # 2 minutes timeout for LLM calls
    
    async def validate_code(
        self,
        code: str,
        context: Optional[str] = None,
        requirements: Optional[str] = None,
        models: Optional[List[str]] = None
    ) -> MultiModelValidationResult:
        """
        Validate code using multiple LLMs
        
        Args:
            code: The generated code to validate
            context: Optional context about what the code should do
            requirements: Optional specific requirements to check
            models: List of models to use (default: all available)
        
        Returns:
            MultiModelValidationResult with all model assessments
        """
        if models is None:
            models = ["gemini"]  # Default to Gemini only (DeepSeek R1 may not be accessible from Cloud Run)
        
        logger.info(f"[CodeValidation] Starting validation with models: {models}")
        
        # Run validations in parallel
        tasks = []
        if "deepseek-r1" in models:
            tasks.append(self._validate_with_deepseek(code, context, requirements))
        if "gemini" in models:
            tasks.append(self._validate_with_gemini(code, context, requirements))
        
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Process results
        model_results: List[ModelValidationResult] = []
        for result in results:
            if isinstance(result, Exception):
                logger.error(f"[CodeValidation] Model validation failed: {result}")
                continue
            if result:
                model_results.append(result)
        
        # Combine results
        return self._combine_results(model_results)
    
    async def _validate_with_deepseek(
        self,
        code: str,
        context: Optional[str],
        requirements: Optional[str]
    ) -> Optional[ModelValidationResult]:
        """Validate code using DeepSeek R1"""
        logger.info("[CodeValidation] Validating with DeepSeek R1...")
        
        prompt = self._build_validation_prompt(code, context, requirements)
        
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                # DeepSeek R1 OpenAI-compatible API
                response = await client.post(
                    f"{self.deepseek_url}/v1/chat/completions",
                    json={
                        "model": "deepseek-r1",
                        "messages": [
                            {
                                "role": "system",
                                "content": self._get_system_prompt()
                            },
                            {
                                "role": "user",
                                "content": prompt
                            }
                        ],
                        "temperature": 0.1,
                        "max_tokens": 4096
                    },
                    headers={"Content-Type": "application/json"}
                )
                
                if response.status_code != 200:
                    logger.error(f"[CodeValidation] DeepSeek R1 error: {response.status_code} - {response.text}")
                    return ModelValidationResult(
                        model_name="DeepSeek R1",
                        model_provider="DeepSeek",
                        status=ValidationStatus.UNKNOWN,
                        is_correct=False,
                        correctness_score=0.0,
                        summary="Failed to get response from DeepSeek R1",
                        suggestions=[],
                        error=f"HTTP {response.status_code}: {response.text[:200]}"
                    )
                
                data = response.json()
                logger.info(f"[CodeValidation] DeepSeek R1 raw response: {str(data)[:500]}")
                content = data.get("choices", [{}])[0].get("message", {}).get("content", "")
                
                if not content or not content.strip():
                    logger.warning("[CodeValidation] DeepSeek R1 returned empty content")
                    return ModelValidationResult(
                        model_name="DeepSeek R1",
                        model_provider="DeepSeek",
                        status=ValidationStatus.UNKNOWN,
                        is_correct=False,
                        correctness_score=0.0,
                        summary="DeepSeek R1 returned empty response",
                        suggestions=[],
                        error="Empty response from model"
                    )
                
                logger.info(f"[CodeValidation] DeepSeek R1 content: {content[:500]}")
                return self._parse_validation_response(content, "DeepSeek R1", "DeepSeek")
                
        except Exception as e:
            logger.error(f"[CodeValidation] DeepSeek R1 exception: {e}")
            return ModelValidationResult(
                model_name="DeepSeek R1",
                model_provider="DeepSeek",
                status=ValidationStatus.UNKNOWN,
                is_correct=False,
                correctness_score=0.0,
                summary="Failed to connect to DeepSeek R1",
                suggestions=[],
                error=str(e)
            )
    
    async def _validate_with_gemini(
        self,
        code: str,
        context: Optional[str],
        requirements: Optional[str]
    ) -> Optional[ModelValidationResult]:
        """Validate code using Gemini via Vertex AI"""
        logger.info("[CodeValidation] Validating with Gemini...")
        
        prompt = self._build_validation_prompt(code, context, requirements)
        system_prompt = self._get_system_prompt()
        
        try:
            # Use the existing vertexai_service
            response = vertexai_service.generate_text(
                prompt=prompt,
                system_instruction=system_prompt,
                temperature=0.1,
                max_output_tokens=4096,
                use_fast_model=False  # Use the better model for validation
            )
            
            return self._parse_validation_response(response, "Gemini 2.0 Flash", "Google Vertex AI")
            
        except Exception as e:
            logger.error(f"[CodeValidation] Gemini exception: {e}")
            return ModelValidationResult(
                model_name="Gemini 2.0 Flash",
                model_provider="Google Vertex AI",
                status=ValidationStatus.UNKNOWN,
                is_correct=False,
                correctness_score=0.0,
                summary="Failed to get response from Gemini",
                suggestions=[],
                error=str(e)
            )
    
    def _get_system_prompt(self) -> str:
        """Get the system prompt for code validation"""
        return """You are an expert code reviewer and validator. Your task is to analyze Python code for:
1. Correctness - Does the code work as intended?
2. Best Practices - Does it follow Python best practices?
3. Security - Are there any security vulnerabilities?
4. Performance - Can it be optimized?
5. Maintainability - Is it clean and readable?

You MUST respond in valid JSON format with this exact structure:
{
    "is_correct": true/false,
    "correctness_score": 0.0-1.0,
    "status": "correct" | "needs_improvement" | "has_errors",
    "summary": "Brief summary of the code quality",
    "reasoning": "Detailed explanation of your assessment",
    "suggestions": [
        {
            "type": "optimization" | "security" | "style" | "bug_fix" | "enhancement",
            "severity": "low" | "medium" | "high" | "critical",
            "description": "What should be changed",
            "original_code": "The problematic code snippet (if applicable)",
            "suggested_code": "The improved code snippet (if applicable)"
        }
    ],
    "optimized_code": "REQUIRED: Always provide the FULL optimized version of the code with ALL your suggested improvements applied. This should be the complete, runnable code - not just snippets. Even if changes are minor, provide the entire improved code."
}

IMPORTANT: 
- You MUST always provide the "optimized_code" field with the complete improved code.
- Apply ALL your suggestions to create the optimized version.
- The optimized_code should be production-ready and include all improvements.
- Be thorough but practical. Focus on real issues, not nitpicks."""
    
    def _build_validation_prompt(
        self,
        code: str,
        context: Optional[str],
        requirements: Optional[str]
    ) -> str:
        """Build the validation prompt"""
        prompt_parts = ["Please validate the following Python code:\n"]
        
        if context:
            prompt_parts.append(f"\n**Context:** {context}\n")
        
        if requirements:
            prompt_parts.append(f"\n**Requirements:** {requirements}\n")
        
        prompt_parts.append(f"\n**Code to validate:**\n```python\n{code}\n```\n")
        prompt_parts.append("\nProvide your assessment in the specified JSON format.")
        
        return "".join(prompt_parts)
    
    def _parse_validation_response(
        self,
        response: str,
        model_name: str,
        model_provider: str
    ) -> ModelValidationResult:
        """Parse the LLM response into a structured result"""
        try:
            # Try to extract JSON from the response
            json_str = response.strip()
            
            logger.info(f"[CodeValidation] Raw response from {model_name}: {response[:500]}...")
            
            # Handle markdown code blocks - more robust extraction
            if "```json" in json_str:
                start = json_str.find("```json") + 7
                end = json_str.find("```", start)
                if end > start:
                    json_str = json_str[start:end].strip()
            elif "```" in json_str:
                # Find the first ``` and extract content until next ```
                start = json_str.find("```") + 3
                # Skip any language identifier on the same line
                newline_pos = json_str.find("\n", start)
                if newline_pos != -1 and newline_pos < start + 20:
                    start = newline_pos + 1
                end = json_str.find("```", start)
                if end > start:
                    json_str = json_str[start:end].strip()
            
            # Try to find JSON object - handle nested braces properly
            if "{" in json_str:
                start = json_str.find("{")
                # Find matching closing brace
                brace_count = 0
                end = start
                for i, char in enumerate(json_str[start:], start):
                    if char == '{':
                        brace_count += 1
                    elif char == '}':
                        brace_count -= 1
                        if brace_count == 0:
                            end = i + 1
                            break
                json_str = json_str[start:end]
            
            logger.info(f"[CodeValidation] Extracted JSON: {json_str[:300]}...")
            
            # Fix common escape character issues in JSON
            # Replace invalid escapes that LLMs sometimes produce
            json_str = json_str.replace('\\_', '_')
            json_str = json_str.replace('\\n', '\\\\n')  # Escape newlines properly
            json_str = json_str.replace('\\"', '"')  # Fix double-escaped quotes
            
            # Try to parse, if fails try with more aggressive cleaning
            try:
                data = json.loads(json_str)
            except json.JSONDecodeError:
                # More aggressive cleaning - remove problematic escape sequences
                import re
                # Replace any invalid escape sequences
                json_str = re.sub(r'\\(?!["\\/bfnrtu])', r'\\\\', json_str)
                data = json.loads(json_str)
            
            # Parse suggestions
            suggestions = []
            for s in data.get("suggestions", []):
                if isinstance(s, dict):
                    suggestions.append(CodeSuggestion(
                        type=s.get("type", "enhancement"),
                        severity=s.get("severity", "medium"),
                        description=s.get("description", ""),
                        original_code=s.get("original_code"),
                        suggested_code=s.get("suggested_code"),
                        line_numbers=s.get("line_numbers")
                    ))
            
            status_str = str(data.get("status", "unknown")).lower()
            status = ValidationStatus.CORRECT
            if "needs_improvement" in status_str or "improvement" in status_str:
                status = ValidationStatus.NEEDS_IMPROVEMENT
            elif "has_errors" in status_str or "error" in status_str:
                status = ValidationStatus.HAS_ERRORS
            elif "unknown" in status_str:
                status = ValidationStatus.UNKNOWN
            
            # Extract summary - ensure it's a clean string
            summary = data.get("summary", "")
            if not summary or not isinstance(summary, str):
                summary = "Code validation completed"
            
            # Get correctness score
            score = data.get("correctness_score", 0.0)
            if isinstance(score, str):
                try:
                    score = float(score)
                except:
                    score = 0.7
            
            return ModelValidationResult(
                model_name=model_name,
                model_provider=model_provider,
                status=status,
                is_correct=bool(data.get("is_correct", False)),
                correctness_score=float(score),
                summary=summary,
                suggestions=suggestions,
                optimized_code=data.get("optimized_code"),
                reasoning=data.get("reasoning")
            )
            
        except json.JSONDecodeError as e:
            logger.warning(f"[CodeValidation] Failed to parse JSON from {model_name}: {e}")
            logger.warning(f"[CodeValidation] Response was: {response[:500]}")
            
            # Try to extract useful info from non-JSON response
            # Look for key indicators in the text
            is_correct = "correct" in response.lower() and "incorrect" not in response.lower()
            has_errors = "error" in response.lower() or "bug" in response.lower()
            
            return ModelValidationResult(
                model_name=model_name,
                model_provider=model_provider,
                status=ValidationStatus.HAS_ERRORS if has_errors else ValidationStatus.NEEDS_IMPROVEMENT,
                is_correct=is_correct,
                correctness_score=0.7 if is_correct else 0.5,
                summary="Code review completed. See reasoning for details.",
                suggestions=[],
                reasoning=response[:1000] if response else "Unable to parse response"
            )
        except Exception as e:
            logger.error(f"[CodeValidation] Unexpected error parsing {model_name} response: {e}")
            return ModelValidationResult(
                model_name=model_name,
                model_provider=model_provider,
                status=ValidationStatus.UNKNOWN,
                is_correct=False,
                correctness_score=0.0,
                summary=f"Error parsing response: {str(e)[:100]}",
                suggestions=[],
                error=str(e)
            )
    
    def _combine_results(
        self,
        model_results: List[ModelValidationResult]
    ) -> MultiModelValidationResult:
        """Combine results from multiple models"""
        if not model_results:
            return MultiModelValidationResult(
                overall_status=ValidationStatus.UNKNOWN,
                consensus_correct=False,
                models=[],
                combined_suggestions=[],
                best_optimized_code=None
            )
        
        # Calculate consensus
        correct_votes = sum(1 for r in model_results if r.is_correct)
        consensus_correct = correct_votes > len(model_results) / 2
        
        # Determine overall status
        statuses = [r.status for r in model_results]
        if ValidationStatus.HAS_ERRORS in statuses:
            overall_status = ValidationStatus.HAS_ERRORS
        elif ValidationStatus.NEEDS_IMPROVEMENT in statuses:
            overall_status = ValidationStatus.NEEDS_IMPROVEMENT
        elif all(s == ValidationStatus.CORRECT for s in statuses):
            overall_status = ValidationStatus.CORRECT
        else:
            overall_status = ValidationStatus.UNKNOWN
        
        # Combine suggestions (deduplicate by description)
        seen_descriptions = set()
        combined_suggestions = []
        for result in model_results:
            for suggestion in result.suggestions:
                if suggestion.description not in seen_descriptions:
                    seen_descriptions.add(suggestion.description)
                    combined_suggestions.append(suggestion)
        
        # Sort by severity
        severity_order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
        combined_suggestions.sort(key=lambda s: severity_order.get(s.severity, 4))
        
        # Pick best optimized code (from highest scoring model)
        best_optimized_code = None
        best_score = 0.0
        for result in model_results:
            if result.optimized_code and result.correctness_score > best_score:
                best_optimized_code = result.optimized_code
                best_score = result.correctness_score
        
        return MultiModelValidationResult(
            overall_status=overall_status,
            consensus_correct=consensus_correct,
            models=model_results,
            combined_suggestions=combined_suggestions,
            best_optimized_code=best_optimized_code
        )
    
    def result_to_dict(self, result: MultiModelValidationResult) -> Dict[str, Any]:
        """Convert result to dictionary for JSON serialization"""
        return {
            "overall_status": result.overall_status.value,
            "consensus_correct": result.consensus_correct,
            "models": [
                {
                    "model_name": m.model_name,
                    "model_provider": m.model_provider,
                    "status": m.status.value,
                    "is_correct": m.is_correct,
                    "correctness_score": m.correctness_score,
                    "summary": m.summary,
                    "reasoning": m.reasoning,
                    "suggestions": [asdict(s) for s in m.suggestions],
                    "optimized_code": m.optimized_code,
                    "error": m.error
                }
                for m in result.models
            ],
            "combined_suggestions": [asdict(s) for s in result.combined_suggestions],
            "best_optimized_code": result.best_optimized_code
        }


# Singleton instance
code_validation_service = CodeValidationService()
