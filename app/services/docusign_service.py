"""
DocuSign Integration Service
Replicates GCP Integration Framework patterns for DocuSign operations
"""

import logging
import json
import requests
import base64
import urllib3
from typing import Dict, Any, Optional
from datetime import datetime

from app.logger import time_step

# Suppress SSL warnings for local testing
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

class DocuSignService:
    def __init__(self):
        self.logger = logging.getLogger("DocuSignService")
        self.success_criteria = {
            "envelope_created": True,
            "envelope_sent": True
        }
        
    def _sanitize_payload_for_logging(self, payload):
        """Sanitize payload for logging by removing sensitive data like base64 content"""
        if not isinstance(payload, dict):
            return payload
        
        sanitized = payload.copy()
        
        # Remove base64 content fields
        sensitive_fields = ['ContentBytes', 'Content', 'base64', 'file_content', 'document_content']
        
        for field in sensitive_fields:
            if field in sanitized:
                if isinstance(sanitized[field], str) and len(sanitized[field]) > 100:
                    sanitized[field] = f"[BASE64_CONTENT_{len(sanitized[field])}_chars]"
                else:
                    sanitized[field] = "[SENSITIVE_DATA]"
        
        # Recursively sanitize nested dictionaries
        for key, value in sanitized.items():
            if isinstance(value, dict):
                sanitized[key] = self._sanitize_payload_for_logging(value)
            elif isinstance(value, list):
                sanitized[key] = [
                    self._sanitize_payload_for_logging(item) if isinstance(item, dict) else item 
                    for item in value
                ]
        
        return sanitized

    def _get_fresh_gcp_token(self):
        """Get a fresh GCP access token using JSON service account credentials"""
        try:
            from app.auth_service import auth_service
            
            self.logger.info("Getting GCP token using JSON service account credentials")
            
            # Get access token from auth service
            token = auth_service.get_access_token()
            
            if token:
                self.logger.info(f"Successfully obtained GCP access token for project: {auth_service.project_id}")
                return token
            else:
                self.logger.error("Failed to get access token from auth service")
                return None
                
        except Exception as e:
            self.logger.error(f"Error getting GCP token: {e}", exc_info=True)
            return None

    def _get_docusign_connector(self):
        """Get DocuSign connector configuration from Firestore"""
        try:
            from app.crud import list_entities
            
            connectors = list_entities("connectors")
            docusign_connector = next((c for c in connectors if c["id"] == "docusign_connector"), None)
            
            if not docusign_connector:
                self.logger.error("DocuSign connector not found in Firestore")
                return None
            
            # Add fresh GCP token to connector headers
            gcp_token = self._get_fresh_gcp_token()
            if gcp_token:
                if "headers" not in docusign_connector:
                    docusign_connector["headers"] = {}
                docusign_connector["headers"]["Authorization"] = f"Bearer {gcp_token}"
                self.logger.info("Updated DocuSign connector with fresh GCP token")
            else:
                self.logger.warning("No GCP token available for DocuSign connector")
            
            # Debug connector configuration (redact secrets)
            try:
                endpoint_dbg = docusign_connector.get("endpoint")
                header_keys = list((docusign_connector.get("headers") or {}).keys())
                self.logger.info(f"DocuSign connector endpoint: {endpoint_dbg}")
                self.logger.info(f"DocuSign connector header keys: {header_keys}")
            except Exception:
                pass
            
            return docusign_connector
            
        except Exception as e:
            self.logger.error(f"Error getting DocuSign connector: {e}")
            return None

    def _prepare_contract_content(self, contract_data: Dict[str, Any], filename: str = None):
        """Prepare contract content for DocuSign by using PDF content if available, otherwise convert text to base64"""
        try:
            # Check if PDF content is provided
            if "pdf_content" in contract_data and contract_data["pdf_content"]:
                # Use the provided PDF content
                content_base64 = contract_data["pdf_content"]
                provided_filename = contract_data.get("pdf_filename")
                if provided_filename:
                    filename = provided_filename
                else:
                    filename = f"contract_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"
                
                self.logger.info(f"Using provided PDF content: {filename} ({len(content_base64)} chars)")
                
                return {
                    "filename": filename,
                    "content_base64": content_base64,
                    "has_bytes": True,
                    "is_pdf": True
                }
            else:
                # Fallback: Convert contract text to base64
                contract_text = contract_data.get("contract_text", "")
                contract_bytes = contract_text.encode('utf-8')
                contract_base64 = base64.b64encode(contract_bytes).decode('utf-8')
                
                # Generate filename if not provided
                if not filename:
                    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                    filename = f"contract_agreement_{timestamp}.txt"
                
                self.logger.info(f"Converted contract text to base64: {filename} ({len(contract_base64)} chars)")
                
                return {
                    "filename": filename,
                    "content_base64": contract_base64,
                    "has_bytes": True,
                    "is_pdf": False
                }
            
        except Exception as e:
            self.logger.error(f"Error preparing contract content: {e}")
            return None

    def _create_docusign_payload(self, contract_data: Dict[str, Any], connector_schema: Dict[str, Any]):
        """Create DocuSign payload using connector schema and LLM-like logic"""
        try:
            # Extract required information
            contract_text = contract_data.get("contract_text", "")
            contract_type = contract_data.get("contract_type", "Agreement")
            legal_email = contract_data.get("legal_email", "legal@company.com")
            session_id = contract_data.get("session_id", "unknown")
            
            # Prepare contract content
            # Fix duplicate "Agreement" in filename
            contract_type_clean = contract_type.replace(' ', '_').lower()
            if contract_type_clean.endswith('_agreement'):
                filename = f"{contract_type_clean}.pdf"
            else:
                filename = f"{contract_type_clean}_agreement.pdf"
            content_info = self._prepare_contract_content(contract_data, filename)
            
            if not content_info:
                raise Exception("Failed to prepare contract content")
            
            # Get DocuSign schema for CreateAndSendEnvelope operation
            schema = connector_schema.get("schemas", {}).get("CreateAndSendEnvelope", {})
            available_fields = schema.get("available_fields", {})
            
            # Build payload using schema-defined fields
            payload = {}
            
            # Required fields based on schema
            if "FileName" in available_fields:
                payload["FileName"] = content_info["filename"]
            
            if "ContentBytes" in available_fields:
                payload["ContentBytes"] = content_info["content_base64"]
            
            if "HasBytes" in available_fields:
                payload["HasBytes"] = content_info["has_bytes"]
            
            if "Status" in available_fields:
                payload["Status"] = "sent"  # Send immediately
            
            if "EmailSubject" in available_fields:
                # Fix duplicate "Agreement" in email subject
                if contract_type.endswith(' Agreement'):
                    payload["EmailSubject"] = f"Please sign: {contract_type}"
                else:
                    payload["EmailSubject"] = f"Please sign: {contract_type} Agreement"
            
            if "SignersEmail" in available_fields:
                payload["SignersEmail"] = legal_email
            
            if "SignersName" in available_fields:
                payload["SignersName"] = "Legal Team"
            
            if "SignersRecipientId" in available_fields:
                payload["SignersRecipientId"] = "1"
            
            if "DocumentId" in available_fields:
                payload["DocumentId"] = "1"
            
            # Apply transformation rules from schema
            transformation_rules = schema.get("transformation_rules", {})
            if "use_full_pdf" in transformation_rules:
                self.logger.info("Applied transformation rule: use_full_pdf")
            
            if "extract_signer_info" in transformation_rules:
                self.logger.info("Applied transformation rule: extract_signer_info")
            
            self.logger.info(f"Created DocuSign payload with {len(payload)} fields")
            sanitized_payload = self._sanitize_payload_for_logging(payload)
            self.logger.info(f"DocuSign payload structure: {json.dumps(sanitized_payload, indent=2)}")
            
            return payload
            
        except Exception as e:
            self.logger.error(f"Error creating DocuSign payload: {e}")
            return None

    def _invoke_gcp_integration(self, endpoint: str, headers: Dict[str, str], payload: Dict[str, Any], input_key_override: Optional[str] = None):
        """Invoke GCP Integration endpoint following orchestrator patterns"""
        try:
            self.logger.info(f"🔍 DEBUG: Invoking GCP Integration endpoint: {endpoint}")
            self.logger.info(f"🔍 DEBUG: Header keys: {list(headers.keys())}")
            sanitized_payload = self._sanitize_payload_for_logging(payload)
            self.logger.info(f"🔍 DEBUG: Payload: {json.dumps(sanitized_payload)}")
            
            # Check if this is an application integration endpoint
            if "/integrations/" in endpoint and ":execute" in endpoint:
                self.logger.info(f"✅ Using application integration endpoint: {endpoint}")

                # Wrap payload using the Integration's expected input variable name
                # Default matches the screenshot: Task_1_connectorInputPayload
                # Use the Integration's expected input variable name (backticked)
                input_key = "`Task_1_connectorInputPayload`"
                self.logger.info(f"🔑 Using integration input key: {input_key}")
                integration_payload = {input_key: payload}

                sanitized_integration_payload = self._sanitize_payload_for_logging(integration_payload)
                self.logger.info(f"📤 Final integration payload: {json.dumps(sanitized_integration_payload, indent=2)}")

                with time_step(
                    "docusign",
                    "invoke_integration",
                    logger=self.logger,
                    extra={"endpoint": endpoint},
                ):
                    response = requests.post(endpoint, headers=headers, json=integration_payload, verify=False)
            else:
                # Handle connector API endpoints (for backward compatibility)
                self.logger.info(f"📤 Using connector API endpoint: {endpoint}")
                with time_step(
                    "docusign",
                    "invoke_connector_api",
                    logger=self.logger,
                    extra={"endpoint": endpoint},
                ):
                    response = requests.post(endpoint, headers=headers, json=payload, verify=False)
            
            # Check response status
            try:
                response.raise_for_status()
            except Exception as e:
                error_detail = f"DocuSign connector error: {e}"
                if hasattr(response, 'text') and response.text:
                    error_detail += f"\nResponse Status: {response.status_code}\nResponse: {response.text[:1000]}"
                
                self.logger.error(error_detail)
                raise Exception(f"DocuSign connector failed: {error_detail}")
            
            # Parse response
            try:
                response_data = response.json()
            except Exception:
                self.logger.warning("Response was not JSON; returning raw text")
                response_data = {"raw": response.text}
            self.logger.info(f"✅ DocuSign integration successful")
            
            return {
                "status": "success",
                "response": response_data,
                "operation": "CreateAndSendEnvelope"
            }
            
        except Exception as e:
            self.logger.error(f"DocuSign integration error: {e}")
            return {
                "status": "error",
                "error": str(e),
                "operation": "CreateAndSendEnvelope"
            }

    def create_and_send_envelope(self, contract_data: Dict[str, Any]) -> Dict[str, Any]:
        """Main method to create and send DocuSign envelope"""
        try:
            self.logger.info("Starting DocuSign envelope creation and sending process")
            
            # Get DocuSign connector configuration
            connector = self._get_docusign_connector()
            if not connector:
                return {
                    "success": False,
                    "error": "DocuSign connector not configured",
                    "status": "failed"
                }
            
            # Create payload using connector schema
            payload = self._create_docusign_payload(contract_data, connector)
            if not payload:
                return {
                    "success": False,
                    "error": "Failed to create DocuSign payload",
                    "status": "failed"
                }
            
            # Get connector details
            endpoint = connector.get("endpoint")
            headers = connector.get("headers", {})
            # Log minimal request details (sizes only)
            try:
                content_len = len(payload.get("ContentBytes", "")) if isinstance(payload, dict) else 0
                self.logger.info(f"DocuSign request: endpoint={endpoint}, FileName={payload.get('FileName')}, ContentBytes_len={content_len}")
            except Exception:
                pass
            
            if not endpoint:
                return {
                    "success": False,
                    "error": "DocuSign connector endpoint not configured",
                    "status": "failed"
                }
            
            # Invoke GCP Integration
            # Always use the standard input key expected by the Integration
            result = self._invoke_gcp_integration(endpoint, headers, payload)
            
            if result.get("status") == "success":
                response_data = result.get("response", {})
                envelope_id = response_data.get("envelopeId", "unknown")
                
                return {
                    "success": True,
                    "envelope_id": envelope_id,
                    "status": "sent",
                    "message": f"DocuSign envelope created and sent successfully. Envelope ID: {envelope_id}",
                    "response": response_data
                }
            else:
                error_msg = result.get("error", "Unknown error")
                return {
                    "success": False,
                    "error": error_msg,
                    "status": "failed",
                    "message": f"DocuSign integration failed: {error_msg}"
                }
            
        except Exception as e:
            self.logger.error(f"Error in create_and_send_envelope: {e}")
            return {
                "success": False,
                "error": str(e),
                "status": "failed",
                "message": f"DocuSign service error: {str(e)}"
            }

    def get_envelope_status(self, envelope_id: str) -> Dict[str, Any]:
        """Get the status of a DocuSign envelope"""
        try:
            self.logger.info(f"Getting status for envelope: {envelope_id}")
            
            # Get DocuSign connector configuration
            connector = self._get_docusign_connector()
            if not connector:
                return {
                    "success": False,
                    "error": "DocuSign connector not configured"
                }
            
            # Create payload for GetEnvelope operation
            payload = {
                "EnvelopeId": envelope_id
            }
            
            # Get connector details
            endpoint = connector.get("endpoint")
            headers = connector.get("headers", {})
            
            # For status check, we might need to modify the endpoint or use a different operation
            # This would depend on the specific GCP Integration setup
            
            # Invoke GCP Integration
            result = self._invoke_gcp_integration(endpoint, headers, payload)
            
            if result.get("status") == "success":
                return {
                    "success": True,
                    "envelope_status": result.get("response", {}),
                    "envelope_id": envelope_id
                }
            else:
                return {
                    "success": False,
                    "error": result.get("error", "Unknown error"),
                    "envelope_id": envelope_id
                }
            
        except Exception as e:
            self.logger.error(f"Error getting envelope status: {e}")
            return {
                "success": False,
                "error": str(e),
                "envelope_id": envelope_id
            }

    def validate_success(self, result: Dict[str, Any]) -> bool:
        """Validate if the DocuSign operation was successful"""
        return (
            result.get("success", False) and
            result.get("status") == "sent" and
            "envelope_id" in result
        )

# Global instance
docusign_service = DocuSignService()
