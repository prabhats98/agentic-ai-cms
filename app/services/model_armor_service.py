"""
Model Armor Service - Centralized AI Security

This service provides centralized security for all AI/LLM interactions using
Google Cloud Model Armor. It sanitizes user prompts before sending to LLMs
and optionally sanitizes model responses.

Features:
- Prompt injection detection
- Jailbreak attempt detection
- Harmful content filtering
- Sensitive data protection
- Malicious URI detection

Integration: This service is integrated into vertexai_service.py to automatically
protect all AI calls without modifying individual services.
"""

import os
import logging
from typing import Optional, Dict, Any, Tuple
from dataclasses import dataclass
from enum import Enum

logger = logging.getLogger("model_armor_service")


class SanitizationResult(str, Enum):
    """Result of sanitization check"""
    SAFE = "safe"
    BLOCKED = "blocked"
    WARNING = "warning"
    ERROR = "error"


@dataclass
class ModelArmorResponse:
    """Response from Model Armor sanitization"""
    result: SanitizationResult
    is_safe: bool
    original_text: str
    sanitized_text: Optional[str] = None
    threats_detected: Optional[Dict[str, Any]] = None
    error_message: Optional[str] = None


class ModelArmorService:
    """
    Centralized Model Armor service for AI security.
    
    This service wraps Google Cloud Model Armor API to provide:
    1. User prompt sanitization (before sending to LLM)
    2. Model response sanitization (after receiving from LLM)
    
    Configuration via environment variables:
    - MODEL_ARMOR_ENABLED: Enable/disable Model Armor (default: true)
    - MODEL_ARMOR_PROJECT_ID: GCP project ID
    - MODEL_ARMOR_LOCATION: GCP location (default: us-central1)
    - MODEL_ARMOR_TEMPLATE_ID: Model Armor template ID
    - MODEL_ARMOR_BLOCK_ON_THREAT: Block requests on threat detection (default: true)
    """
    
    def __init__(self):
        self.enabled = os.getenv("MODEL_ARMOR_ENABLED", "true").lower() == "true"
        self.project_id = os.getenv("MODEL_ARMOR_PROJECT_ID") or os.getenv("PROJECT_ID")
        self.location = os.getenv("MODEL_ARMOR_LOCATION", "us-central1")
        self.template_id = os.getenv("MODEL_ARMOR_TEMPLATE_ID")
        self.block_on_threat = os.getenv("MODEL_ARMOR_BLOCK_ON_THREAT", "true").lower() == "true"
        
        self._client = None
        self._initialized = False
        
        if self.enabled and not self.template_id:
            logger.warning(
                "[ModelArmor] MODEL_ARMOR_TEMPLATE_ID not set. "
                "Model Armor will be disabled until a template is configured."
            )
            self.enabled = False
    
    def _get_client(self):
        """Lazy initialization of Model Armor client"""
        if self._client is not None:
            return self._client
        
        if not self.enabled:
            return None
        
        try:
            from google.api_core.client_options import ClientOptions
            from google.cloud import modelarmor_v1
            
            self._client = modelarmor_v1.ModelArmorClient(
                transport="rest",
                client_options=ClientOptions(
                    api_endpoint=f"modelarmor.{self.location}.rep.googleapis.com"
                )
            )
            self._initialized = True
            logger.info(
                "[ModelArmor] Client initialized successfully. "
                f"Project: {self.project_id}, Location: {self.location}, Template: {self.template_id}"
            )
            return self._client
            
        except ImportError:
            logger.error(
                "[ModelArmor] google-cloud-modelarmor package not installed. "
                "Install with: pip install google-cloud-modelarmor"
            )
            self.enabled = False
            return None
        except Exception as e:
            logger.error(f"[ModelArmor] Failed to initialize client: {e}")
            self.enabled = False
            return None
    
    def sanitize_user_prompt(
        self,
        prompt: str,
        context: Optional[str] = None
    ) -> ModelArmorResponse:
        """
        Sanitize user prompt before sending to LLM.
        
        Args:
            prompt: The user's input prompt
            context: Optional context about the request (for logging)
        
        Returns:
            ModelArmorResponse with sanitization result
        """
        if not self.enabled:
            return ModelArmorResponse(
                result=SanitizationResult.SAFE,
                is_safe=True,
                original_text=prompt,
                sanitized_text=prompt
            )
        
        client = self._get_client()
        if client is None:
            return ModelArmorResponse(
                result=SanitizationResult.SAFE,
                is_safe=True,
                original_text=prompt,
                sanitized_text=prompt
            )
        
        try:
            from google.cloud import modelarmor_v1
            
            # Create the sanitization request
            user_prompt_data = modelarmor_v1.DataItem(text=prompt)
            
            request = modelarmor_v1.SanitizeUserPromptRequest(
                name=f"projects/{self.project_id}/locations/{self.location}/templates/{self.template_id}",
                user_prompt_data=user_prompt_data,
            )
            
            # Execute sanitization
            response = client.sanitize_user_prompt(request=request)
            
            # Log the raw response for debugging
            logger.info(f"[ModelArmor] Raw API response: {response}")
            
            # Parse the response
            return self._parse_sanitization_response(prompt, response, "prompt")
            
        except Exception as e:
            logger.error(f"[ModelArmor] Error sanitizing prompt: {e}")
            # On error, allow the request to proceed (fail-open)
            return ModelArmorResponse(
                result=SanitizationResult.ERROR,
                is_safe=True,  # Fail-open: allow on error
                original_text=prompt,
                sanitized_text=prompt,
                error_message=str(e)
            )
    
    def sanitize_model_response(
        self,
        response_text: str,
        context: Optional[str] = None
    ) -> ModelArmorResponse:
        """
        Sanitize model response before returning to user.
        
        Args:
            response_text: The LLM's response
            context: Optional context about the request (for logging)
        
        Returns:
            ModelArmorResponse with sanitization result
        """
        if not self.enabled:
            return ModelArmorResponse(
                result=SanitizationResult.SAFE,
                is_safe=True,
                original_text=response_text,
                sanitized_text=response_text
            )
        
        client = self._get_client()
        if client is None:
            return ModelArmorResponse(
                result=SanitizationResult.SAFE,
                is_safe=True,
                original_text=response_text,
                sanitized_text=response_text
            )
        
        try:
            from google.cloud import modelarmor_v1
            
            # Create the sanitization request
            model_response_data = modelarmor_v1.DataItem(text=response_text)
            
            request = modelarmor_v1.SanitizeModelResponseRequest(
                name=f"projects/{self.project_id}/locations/{self.location}/templates/{self.template_id}",
                model_response_data=model_response_data,
            )
            
            # Execute sanitization
            response = client.sanitize_model_response(request=request)
            
            # Parse the response
            return self._parse_sanitization_response(response_text, response, "response")
            
        except Exception as e:
            logger.error(f"[ModelArmor] Error sanitizing response: {e}")
            # On error, allow the response to proceed (fail-open)
            return ModelArmorResponse(
                result=SanitizationResult.ERROR,
                is_safe=True,  # Fail-open: allow on error
                original_text=response_text,
                sanitized_text=response_text,
                error_message=str(e)
            )
    
    def _parse_sanitization_response(
        self,
        original_text: str,
        response: Any,
        request_type: str
    ) -> ModelArmorResponse:
        """Parse Model Armor API response"""
        try:
            sanitization_result = response.sanitization_result
            
            # Check if any threats were detected
            threats_detected = {}
            match_found = False
            
            # Log the overall filter_match_state for debugging
            # Note: We don't rely solely on this - we check individual filters for specific threats
            if hasattr(sanitization_result, 'filter_match_state'):
                overall_state = sanitization_result.filter_match_state
                overall_state_name = overall_state.name if hasattr(overall_state, 'name') else str(overall_state)
                print(f"[ModelArmor] Overall filter_match_state: {overall_state} (name: {overall_state_name})")
            
            if hasattr(sanitization_result, 'filter_results'):
                for filter_name, filter_result in sanitization_result.filter_results.items():
                    logger.debug(f"[ModelArmor] Processing filter: {filter_name}")
                    
                    # Check for RAI filter
                    rai = getattr(filter_result, 'rai_filter_result', None)
                    if rai:
                        rai_match_state = getattr(rai, 'match_state', None)
                        rai_match_name = rai_match_state.name if hasattr(rai_match_state, 'name') else str(rai_match_state)
                        # Only trigger on exact MATCH_FOUND (not NO_MATCH_FOUND)
                        if rai_match_name == "MATCH_FOUND":
                            match_found = True
                            threats_detected['rai'] = {'match_state': rai_match_name, 'types': {}}
                            rai_type_results = getattr(rai, 'rai_filter_type_results', {})
                            if rai_type_results:
                                for rai_type, rai_result in rai_type_results.items():
                                    rt_match = getattr(rai_result, 'match_state', None)
                                    rt_name = rt_match.name if hasattr(rt_match, 'name') else str(rt_match)
                                    if rt_name == "MATCH_FOUND":
                                        conf = getattr(rai_result, 'confidence_level', None)
                                        conf_name = conf.name if hasattr(conf, 'name') else str(conf)
                                        threats_detected['rai']['types'][rai_type] = {'confidence': conf_name}
                    
                    # Check for Prompt Injection / Jailbreak filter
                    pij = getattr(filter_result, 'pi_and_jailbreak_filter_result', None)
                    if pij:
                        pij_match_state = getattr(pij, 'match_state', None)
                        pij_match_name = pij_match_state.name if hasattr(pij_match_state, 'name') else str(pij_match_state)
                        # Only trigger on exact MATCH_FOUND (not NO_MATCH_FOUND)
                        if pij_match_name == "MATCH_FOUND":
                            conf = getattr(pij, 'confidence_level', None)
                            conf_name = conf.name if hasattr(conf, 'name') else str(conf)
                            match_found = True
                            threats_detected['prompt_injection'] = {
                                'match_state': pij_match_name,
                                'confidence': conf_name
                            }
                            print(f"[ModelArmor] Prompt injection detected! Confidence: {conf_name}")
                    
                    # Check for Malicious URI filter
                    uri = getattr(filter_result, 'malicious_uri_filter_result', None)
                    if uri:
                        uri_match = getattr(uri, 'match_state', None)
                        uri_name = uri_match.name if hasattr(uri_match, 'name') else str(uri_match)
                        if uri_name == "MATCH_FOUND":
                            match_found = True
                            threats_detected['malicious_uri'] = {'match_state': uri_name}
                    
                    # Check for CSAM filter
                    csam = getattr(filter_result, 'csam_filter_filter_result', None)
                    if csam:
                        csam_match = getattr(csam, 'match_state', None)
                        csam_name = csam_match.name if hasattr(csam_match, 'name') else str(csam_match)
                        if csam_name == "MATCH_FOUND":
                            match_found = True
                            threats_detected['csam'] = {'match_state': csam_name}
                    
                    # Check for SDP filter
                    sdp = getattr(filter_result, 'sdp_filter_result', None)
                    if sdp:
                        inspect_result = getattr(sdp, 'inspect_result', None)
                        if inspect_result:
                            sdp_match = getattr(inspect_result, 'match_state', None)
                            sdp_name = sdp_match.name if hasattr(sdp_match, 'name') else str(sdp_match)
                            if sdp_name == "MATCH_FOUND":
                                match_found = True
                                threats_detected['sensitive_data'] = {'match_state': sdp_name}
            
            logger.info(f"[ModelArmor] Final match_found: {match_found}, threats: {threats_detected}")
            
            # Determine result
            if match_found:
                if self.block_on_threat:
                    logger.warning(
                        f"[ModelArmor] BLOCKED {request_type}: Threats detected - {list(threats_detected.keys())}"
                    )
                    return ModelArmorResponse(
                        result=SanitizationResult.BLOCKED,
                        is_safe=False,
                        original_text=original_text,
                        sanitized_text=None,
                        threats_detected=threats_detected
                    )
                else:
                    logger.warning(
                        f"[ModelArmor] WARNING {request_type}: Threats detected but not blocking - {list(threats_detected.keys())}"
                    )
                    return ModelArmorResponse(
                        result=SanitizationResult.WARNING,
                        is_safe=True,
                        original_text=original_text,
                        sanitized_text=original_text,
                        threats_detected=threats_detected
                    )
            
            # No threats detected
            logger.debug(f"[ModelArmor] {request_type} sanitization passed")
            return ModelArmorResponse(
                result=SanitizationResult.SAFE,
                is_safe=True,
                original_text=original_text,
                sanitized_text=original_text
            )
            
        except Exception as e:
            logger.error(f"[ModelArmor] Error parsing response: {e}")
            return ModelArmorResponse(
                result=SanitizationResult.ERROR,
                is_safe=True,  # Fail-open
                original_text=original_text,
                sanitized_text=original_text,
                error_message=str(e)
            )
    
    def check_prompt_safety(self, prompt: str) -> Tuple[bool, Optional[str]]:
        """
        Simple interface to check if a prompt is safe.
        
        Args:
            prompt: The user's input prompt
        
        Returns:
            Tuple of (is_safe, error_message)
        """
        result = self.sanitize_user_prompt(prompt)
        
        if not result.is_safe:
            threat_types = list(result.threats_detected.keys()) if result.threats_detected else ["unknown"]
            return False, f"Blocked due to detected threats: {', '.join(threat_types)}"
        
        return True, None
    
    def get_status(self) -> Dict[str, Any]:
        """Get the current status of Model Armor service"""
        return {
            "enabled": self.enabled,
            "initialized": self._initialized,
            "project_id": self.project_id,
            "location": self.location,
            "template_id": self.template_id,
            "block_on_threat": self.block_on_threat
        }


# Singleton instance
model_armor_service = ModelArmorService()
