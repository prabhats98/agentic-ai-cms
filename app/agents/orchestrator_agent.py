from .base_agent import BaseAgent
from app.crud import list_entities, save_state_history
from app.services.vertexai_service import vertexai_service
from app.services.storage_service import StorageService
from app.services.hil_service import hil_service
from app.logger import get_logger
import requests
import json
import logging
import urllib3
import time
import os

# Suppress SSL warnings for local testing
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# Use shared logger so logs also go to app.log when file logging is enabled
logger = get_logger("agent.orchestrator")

class OrchestratorAgent(BaseAgent):
    def __init__(self):
        super().__init__("orchestrator")
        self.success_criteria = {
            "workflow_orchestrated": True
        }
        
    def _sanitize_payload_for_logging(self, payload):
        """Sanitize payload for logging by removing sensitive data like base64 content"""
        if not isinstance(payload, dict):
            return payload
        
        sanitized = payload.copy()
        
        # Remove base64 content fields
        sensitive_fields = ['pdf_base64', 'Content', 'ContentBytes', 'base64', 'file_content', 'document_content']
        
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

    def _download_json_from_gcs(self, gcs_url):
        """Download JSON data from GCS URL"""
        try:
            if not gcs_url or not gcs_url.startswith("gs://"):
                self.logger.warning(f"Invalid GCS URL: {gcs_url}")
                return None
            
            # Parse the GCS URL
            path = gcs_url[5:]  # Remove "gs://"
            bucket_name, blob_name = path.split("/", 1)
            
            self.logger.info(f"Downloading from GCS: bucket={bucket_name}, blob={blob_name}")
            
            storage_service = StorageService()
            client = storage_service.client
            bucket = client.bucket(bucket_name)
            blob = bucket.blob(blob_name)
            
            # Check if blob exists
            if not blob.exists():
                self.logger.error(f"Blob does not exist: {gcs_url}")
                return None
            
            self.logger.info(f"Blob exists, downloading...")
            data = blob.download_as_text()
            self.logger.info(f"Downloaded {len(data)} characters from GCS")
            
            # Parse JSON
            parsed_data = json.loads(data)
            self.logger.info(f"Successfully parsed JSON from GCS")
            
            return parsed_data
            
        except Exception as e:
            self.logger.error(f"Error downloading from GCS {gcs_url}: {e}")
            return None

    def _get_original_pdf_base64(self, state):
        """Get the original PDF file and convert to base64 for file content injection"""
        try:
            import base64
            
            # Get the original PDF GCS URI from state
            gcs_uri = getattr(state, 'gcs_uri', None)
            if not gcs_uri:
                self.logger.error("No gcs_uri found in state for original PDF")
                return None, None
            
            self.logger.info(f"Processing GCS URI: {gcs_uri}")
            
            # Parse the GCS URL
            path = gcs_uri[5:]  # Remove "gs://"
            bucket_name, blob_name = path.split("/", 1)
            
            self.logger.info(f"Parsed bucket: {bucket_name}, blob: {blob_name}")
            
            # Download the PDF file
            storage_service = StorageService()
            client = storage_service.client
            bucket = client.bucket(bucket_name)
            blob = bucket.blob(blob_name)
            
            # Check if blob exists and get metadata
            if not blob.exists():
                self.logger.error(f"Blob does not exist: {gcs_uri}")
                return None, None
            
            # Get blob metadata
            blob.reload()
            size = blob.size
            content_type = blob.content_type
            self.logger.info(f"Blob metadata - Size: {size} bytes, Content-Type: {content_type}")
            
            if size < 1000:
                self.logger.warning(f"File is very small ({size} bytes). This might indicate an issue with the uploaded file.")
            
            # Download as bytes
            pdf_bytes = blob.download_as_bytes()
            self.logger.info(f"Downloaded {len(pdf_bytes)} bytes from GCS")
            
            # Check if the content looks like a PDF
            if len(pdf_bytes) > 4:
                header = pdf_bytes[:4]
                if header == b'%PDF':
                    self.logger.info("File appears to be a valid PDF (starts with %PDF)")
                else:
                    self.logger.warning(f"File does not appear to be a PDF. Header: {header}")
            
            # Convert to base64
            pdf_base64 = base64.b64encode(pdf_bytes).decode('utf-8')
            
            # Get filename from blob name
            filename = blob_name.split('/')[-1] if '/' in blob_name else blob_name
            
            self.logger.info(f"Successfully converted PDF to base64: {filename} ({len(pdf_base64)} chars)")
            return filename, pdf_base64
            
        except Exception as e:
            self.logger.error(f"Error getting original PDF base64: {e}")
            return None, None

    def execute(self, state):
        """Execute the orchestrator agent with LLM-powered routing"""
        try:
            # Load matched clauses from GCS URL
            matched_clauses = self._load_matched_clauses(state)
            sanitized_clauses = self._sanitize_payload_for_logging(matched_clauses)
            self.logger.info(f"Matched clauses: {json.dumps(sanitized_clauses)}")
            if not matched_clauses:
                self.logger.warning("No matched clauses found in state")
                result = {
                    "orchestrator_results": [],
                    "workflow_orchestrated": True,
                    "orchestrator_analysis": {
                        "status": "no_clauses_found",
                        "message": "No matched clauses found to process",
                        "recommendations": ["Review clause extraction process", "Check document content for relevant clauses"]
                    }
                }
                agent_events = list(getattr(state, "agent_events", []))
                agent_status = "completed" if self.validate_success(result) else "failed"
                if agent_status == "failed":
                    result["status"] = "failed"
                    result["error_message"] = "Orchestrator failed: No matched clauses found to process."
                else:
                    result["status"] = "completed"
                agent_events.append({
                    "agent": self.__class__.__name__,
                    "status": agent_status,
                    "result": result
                })
                self.log_execution(state, result)
                self.persist_state(state.contract_id, self.name, agent_status, {**result}, agent_events)
                return state.copy(update={**result, "agent_events": agent_events})

            # Check HIL availability
            hil_available = hil_service.is_hil_ready_for_resume(state.contract_id)
            if hil_available:
                self.logger.info(f"HIL corrections available for contract {state.contract_id}")
                hil_service.mark_hil_applied(state.contract_id, self.name)

            # Fetch all connector schemas from Firestore
            connectors = list_entities("connectors")
            
            # Add cold start detection and handling
            import time
            start_time = time.time()
            
            # Add GCP Bearer token to all connectors
            gcp_token = self._get_fresh_gcp_token()
            token_acquisition_time = time.time() - start_time
            
            if gcp_token:
                self.logger.info(f"GCP token obtained successfully in {token_acquisition_time:.2f}s")
                for connector in connectors:
                    if "headers" not in connector:
                        connector["headers"] = {}
                    connector["headers"]["Authorization"] = f"Bearer {gcp_token}"
            else:
                self.logger.warning(f"GCP token not available after {token_acquisition_time:.2f}s - connectors may not work without proper authentication")
                self.logger.info("Continuing without GCP token - some integrations may fail but workflow will proceed")
                
                # If token acquisition took too long, log it as a potential cold start issue
                if token_acquisition_time > 10:
                    self.logger.warning(f"Token acquisition took {token_acquisition_time:.2f}s - this may indicate a cold start scenario")
            if not connectors:
                self.logger.error("No connectors found in Firestore")
                result = {
                    "orchestrator_error": "No connectors found in Firestore",
                    "orchestrator_analysis": {
                        "status": "no_connectors_found",
                        "message": "No connectors configured in the system",
                        "recommendations": ["Set up connectors in Firestore", "Verify connector configuration"]
                    }
                }
                agent_events = list(getattr(state, "agent_events", []))
                agent_status = "completed" if self.validate_success(result) else "failed"
                if agent_status == "failed":
                    result["status"] = "failed"
                    result["error_message"] = "Orchestrator failed: No connectors found in Firestore."
                else:
                    result["status"] = "completed"
                agent_events.append({
                    "agent": self.__class__.__name__,
                    "status": agent_status,
                    "result": result
                })
                self.log_execution(state, result)
                self.persist_state(state.contract_id, self.name, agent_status, {**result}, agent_events)
                return state.copy(update={**result, "agent_events": agent_events})

            # Use LLM to orchestrate all clauses and connectors
            orchestration_result = self._llm_orchestrate_workflow(matched_clauses, connectors, state)

            # Log orchestration decisions for debugging
            decisions = orchestration_result.get('decisions', [])
            self.logger.info(
                f"🔍 Orchestrator generated {len(decisions)} decisions for {len(matched_clauses)} clauses"
            )
            for idx, decision in enumerate(decisions):
                self.logger.info(
                    f"🔍 Decision {idx + 1}/{len(decisions)}: clause_id={decision.get('clause_id')}, "
                    f"connector_id={decision.get('connector_id')}, operation={decision.get('operation')}, "
                    f"priority={decision.get('priority')}, reasoning={decision.get('reasoning', '')[:100]}"
                )

            # Execute the orchestration decisions
            results = []
            successful_invocations = 0
            failed_invocations = 0

            for decision in decisions:
                try:
                    # Add clause data to decision for parameter extraction
                    clause_id = decision.get('clause_id')
                    if clause_id:
                        # Find the matching clause from matched_clauses
                        matching_clause = next((c for c in matched_clauses if c.get('clause_id') == clause_id), None)
                        if matching_clause:
                            decision['clause'] = matching_clause
                    
                    # Handle file download for any connector that requires file content
                    if decision.get('requires_file_content'):
                        decision = self._prepare_file_content_decision(decision, state)
                    
                    # Log before invoking connector
                    self.logger.info(
                        f"🚀 Invoking connector - Decision: clause_id={decision.get('clause_id')}, "
                        f"connector_id={decision.get('connector_id')}, operation={decision.get('operation')}"
                    )
                    
                    result = self._invoke_connector(decision, connectors)
                    results.append(result)
                    
                    # Enhanced logging for connector invocation results
                    if result.get('status') == 'success':
                        successful_invocations += 1
                        self.logger.info(
                            f"✅ Successfully invoked connector: {decision.get('connector_id')} "
                            f"(operation: {decision.get('operation')}, clause: {decision.get('clause_id')})"
                        )
                    else:
                        failed_invocations += 1
                        self.logger.warning(
                            f"❌ Failed to invoke connector: {decision.get('connector_id')} "
                            f"(operation: {decision.get('operation')}, clause: {decision.get('clause_id')}, "
                            f"error: {result.get('error', 'Unknown error')})"
                        )
                except Exception as e:
                    self.logger.error(f"Failed to invoke connector {decision.get('connector_id')}: {e}")
                    failed_invocations += 1
                    results.append({"error": str(e), "connector_id": decision.get('connector_id')})

            # Update state with results and analysis
            orchestrator_analysis = {
                "total_clauses_processed": len(matched_clauses),
                "routing_decisions_generated": len(orchestration_result.get('decisions', [])),
                "successful_invocations": successful_invocations,
                "failed_invocations": failed_invocations,
                "llm_analysis": orchestration_result.get('analysis', {})
            }
            
            result = {
                "orchestrator_results": results,
                "orchestrator_analysis": orchestrator_analysis,
                "workflow_orchestrated": True
            }
            
            agent_events = list(getattr(state, "agent_events", []))
            agent_status = "completed" if self.validate_success(result) else "failed"
            if agent_status == "failed":
                result["status"] = "failed"
                result["error_message"] = f"Orchestrator failed: {failed_invocations} invocations failed out of {len(orchestration_result.get('decisions', []))} total decisions."
            else:
                result["status"] = "completed"
            agent_events.append({
                "agent": self.__class__.__name__,
                "status": agent_status,
                "result": result
            })
            self.log_execution(state, result)
            self.persist_state(state.contract_id, self.name, agent_status, {**result}, agent_events)
            return state.copy(update={**result, "agent_events": agent_events})

        except Exception as e:
            self.logger.error(f"Orchestrator execution failed: {e}")
            result = {
                "orchestrator_error": str(e),
                "status": "failed",
                "error_message": f"Orchestrator execution failed: {str(e)}"
            }
            agent_events = list(getattr(state, "agent_events", []))
            agent_events.append({
                "agent": self.__class__.__name__,
                "status": "failed",
                "result": result
            })
            self.log_execution(state, result)
            self.persist_state(state.contract_id, self.name, "failed", {**result}, agent_events)
            return state.copy(update={**result, "agent_events": agent_events})

    def _load_matched_clauses(self, state):
        """Load matched clauses from GCS URL in state"""
        try:
            # Get the GCS URL for matched clauses
            clause_extraction_gcs_uri = getattr(state, "clause_extraction_gcs_uri", None)
            
            if not clause_extraction_gcs_uri:
                self.logger.warning("No clause_extraction_gcs_uri found in state")
                return []
            
            # Download and parse the matched clauses from GCS
            downloaded_data = self._download_json_from_gcs(clause_extraction_gcs_uri)
            
            if downloaded_data is None:
                self.logger.error("Failed to download matched clauses from GCS")
                return []
            
            # Debug: Check the type and structure of downloaded data
            self.logger.info(f"Downloaded data type: {type(downloaded_data)}")
            self.logger.info(f"Downloaded data keys: {list(downloaded_data.keys()) if isinstance(downloaded_data, dict) else 'Not a dict'}")
            
            # Handle different possible formats
            if isinstance(downloaded_data, str):
                # If it's a string, try to parse it as JSON
                try:
                    downloaded_data = json.loads(downloaded_data)
                    self.logger.info("Successfully parsed string as JSON")
                except json.JSONDecodeError:
                    self.logger.error("Failed to parse string as JSON")
                    return []
            
            # Extract matched_clauses from the uploaded structure
            if isinstance(downloaded_data, dict):
                # The uploaded data has structure: {"contract_id": "...", "matched_clauses": [...]}
                matched_clauses = downloaded_data.get("matched_clauses", [])
                self.logger.info(f"Extracted {len(matched_clauses)} matched clauses from uploaded data")
            elif isinstance(downloaded_data, list):
                # Direct list of clauses (fallback)
                matched_clauses = downloaded_data
                self.logger.info(f"Using direct list of {len(matched_clauses)} matched clauses")
            else:
                self.logger.error(f"Unexpected data format: {type(downloaded_data)}")
                return []
            
            # Ensure it's a list
            if not isinstance(matched_clauses, list):
                self.logger.error(f"Expected list but got {type(matched_clauses)}: {matched_clauses}")
                return []
            
            # Validate that each item is a dictionary
            for i, clause in enumerate(matched_clauses):
                if not isinstance(clause, dict):
                    self.logger.error(f"Clause {i} is not a dictionary: {clause}")
                    return []
            
            self.logger.info(f"Successfully loaded {len(matched_clauses)} matched clauses from GCS")
            return matched_clauses
            
        except Exception as e:
            self.logger.error(f"Error loading matched clauses: {e}")
            return []

    def _llm_orchestrate_workflow(self, matched_clauses, connectors, state):
        """Use LLM to orchestrate the entire workflow"""
        try:
            # Build comprehensive prompt for LLM orchestration
            prompt = self._build_orchestration_prompt(matched_clauses, connectors, state)
            
            # Log input to LLM
            self.logger.info(
                f"🤖 LLM Orchestration - Input: {len(matched_clauses)} clauses, {len(connectors)} connectors"
            )
            for idx, clause in enumerate(matched_clauses[:5]):  # Log first 5 clauses
                self.logger.debug(
                    f"  Clause {idx + 1}: id={clause.get('id')}, name={clause.get('name', 'N/A')[:50]}"
                )
            
            # Get LLM response
            response = vertexai_service.generate_text(prompt)
            self.logger.info(f"🤖 LLM orchestration response length: {len(response)} chars")
            self.logger.debug(f"LLM orchestration response (first 1000 chars): {response[:1000]}...")
            
            # Parse LLM response
            orchestration_result = self._parse_llm_orchestration_response(response)
            
            # Log parsed result
            decisions_count = len(orchestration_result.get('decisions', []))
            self.logger.info(
                f"🤖 LLM Orchestration Result: {decisions_count} decisions generated from {len(matched_clauses)} clauses"
            )
            if decisions_count > len(matched_clauses):
                self.logger.warning(
                    f"⚠️ LLM generated {decisions_count} decisions for {len(matched_clauses)} clauses - "
                    f"this may indicate multiple actions per clause or duplicate decisions"
                )
            
            return orchestration_result
            
        except Exception as e:
            self.logger.error(f"LLM orchestration failed: {e}", exc_info=True)
            return {"decisions": [], "analysis": {"error": str(e)}}

    def _build_orchestration_prompt(self, matched_clauses, connectors, state):
        """Build comprehensive LLM prompt for workflow orchestration"""
        base_prompt = f"""
You are an AI contract workflow orchestrator. Your task is to analyze contract clauses and determine the optimal routing and execution strategy for each clause.

CONTRACT CLAUSES TO PROCESS:
{json.dumps(matched_clauses, indent=2)}

AVAILABLE CONNECTORS:
{json.dumps(connectors, indent=2)}

CONNECTOR TYPES:
- GCP Integration Connectors: endpoints contain "/integrations/" and ":execute" - use GCP Integration API
- Custom Connectors: endpoints start with "internal://agent/" OR type is "custom" - execute via Agent Factory Service or HTTP
- REST API Connectors: regular HTTP endpoints - call directly via HTTP POST

WORKFLOW REQUIREMENTS:
1. Analyze each clause's content and determine the appropriate connector operation
2. Map clause data to connector-specific payloads using connector schemas
3. Handle special cases like clauses that require file content
4. Ensure all required fields are populated for each connector operation
5. Provide detailed analysis of routing decisions
6. For Custom Connectors: ensure handler and params are included in the payload
7. For GCP Integration Connectors: use the Integration's expected input variable name

CONNECTOR SCHEMA GUIDANCE:
- Use connector schemas to understand available operations and field requirements
- Follow connector-specific LLM prompts for field mapping instructions
- Each connector has specific field names and validation rules
- File content requirements are specified in connector operation schemas
- Custom Connectors: use "handler" for the tool/handler name and "params" for parameters
- GCP Integration Connectors: DO NOT wrap the payload with "Task_1_connectorInputPayload" - provide the payload fields directly. The orchestrator will handle the wrapping automatically.

VERTEX AI AGENT BUILDER CONNECTORS (CRITICAL):
- For Vertex AI Agent Builder connectors (type: "vertex_ai_agent_builder" or endpoint contains "reasoningEngines"), you MUST use ONLY the handlers listed in the connector's "available_handlers" field or "schemas.execute.available_handlers"
- If available_handlers is not provided, check the connector schema for handler information
- NEVER invent handler names - only use handlers that are explicitly documented as available
- If the connector schema shows available handlers like ["create_payment_intent"], use EXACTLY that handler name, not variations like "create_payment_schedule"
- The payload must include: {{"handler": "<exact_handler_name>", "params": {{...}}}}

REQUIRED PARAMETERS (CRITICAL):
- For each handler, you MUST extract ALL required parameters from the connector schema
- Check the connector schema's "required_fields", "schemas.execute.required_fields", or "input_schema.required" to identify required parameters
- Review the connector schema's "available_fields" or "input_schema.properties" to understand parameter names, types, and expected formats
- Analyze the clause content thoroughly to extract parameter values that match the required parameter names
- Extract parameter values directly from the clause text, clause name, or related clause data
- If a required parameter cannot be found in the clause, infer a reasonable value based on the clause context and parameter type
- For Vertex AI Agent Builder connectors, ensure the payload structure is: {{"handler": "<handler_name>", "params": {{"param1": "value1", "param2": "value2", ...}}}}
- The "params" object MUST contain ALL required parameters as specified in the connector schema
- Pay close attention to parameter types (string, number, boolean, etc.) and format values accordingly

OUTPUT FORMAT:
Return a JSON object with this structure:
{{
    "analysis": {{
        "total_clauses": number,
        "routing_strategy": "string",
        "special_handling_required": ["string"],
        "estimated_success_rate": "percentage"
    }},
    "decisions": [
        {{
            "clause_id": "string",
            "connector_id": "string", 
            "operation": "string",
            "payload": {{
                "field1": "value1",
                "field2": "value2"
            }},
            "requires_file_content": boolean,
            "priority": "high|medium|low",
            "reasoning": "string"
        }}
    ]
}}

IMPORTANT: 
- Only include fields that are explicitly documented in the connector schemas
- Use connector operation schemas to determine field names and requirements
- Set requires_file_content: true for operations that need the original PDF file
- Follow connector-specific LLM prompts for field mapping guidance

"""
        
        # Enhance prompt with HIL context
        enhanced_prompt = hil_service.create_enhanced_llm_prompt(
            base_prompt, 
            state.contract_id
        )
        
        return enhanced_prompt

    def _parse_llm_orchestration_response(self, response):
        """Parse LLM orchestration response"""
        try:
            # Try to extract JSON from response
            if "```json" in response:
                json_start = response.find("```json") + 7
                json_end = response.find("```", json_start)
                json_str = response[json_start:json_end].strip()
            elif "{" in response and "}" in response:
                start = response.find("{")
                end = response.rfind("}") + 1
                json_str = response[start:end]
            else:
                self.logger.warning("Could not parse LLM orchestration response as JSON")
                return {"decisions": [], "analysis": {"error": "Failed to parse LLM response"}}

            orchestration_result = json.loads(json_str)
            
            # Validate response structure
            if "decisions" not in orchestration_result:
                self.logger.error("Invalid orchestration response structure - missing 'decisions' key")
                self.logger.error(f"Response keys: {list(orchestration_result.keys())}")
                return {"decisions": [], "analysis": {"error": "Invalid response structure"}}
            
            # Log decision details for debugging
            decisions = orchestration_result.get("decisions", [])
            self.logger.info(f"📋 Parsed {len(decisions)} decisions from LLM response")
            
            # Group decisions by clause_id to detect multiple actions per clause
            clause_decision_map = {}
            for decision in decisions:
                clause_id = decision.get("clause_id", "unknown")
                if clause_id not in clause_decision_map:
                    clause_decision_map[clause_id] = []
                clause_decision_map[clause_id].append(decision)
            
            # Log if any clause has multiple decisions
            for clause_id, clause_decisions in clause_decision_map.items():
                if len(clause_decisions) > 1:
                    self.logger.warning(
                        f"⚠️ Clause '{clause_id}' has {len(clause_decisions)} decisions: "
                        f"{[d.get('operation') for d in clause_decisions]}"
                    )
                else:
                    self.logger.debug(
                        f"  Clause '{clause_id}': {clause_decisions[0].get('operation')} "
                        f"via {clause_decisions[0].get('connector_id')}"
                    )
                
            return orchestration_result
            
        except Exception as e:
            self.logger.error(f"Failed to parse LLM orchestration response: {e}", exc_info=True)
            return {"decisions": [], "analysis": {"error": str(e)}}

    def _prepare_file_content_decision(self, decision, state):
        """Prepare decision by injecting file content based on connector requirements"""
        try:
            # Get original PDF filename and base64 data
            filename, pdf_base64 = self._get_original_pdf_base64(state)
            
            if not filename or not pdf_base64:
                self.logger.error("Failed to get original PDF data for file content injection")
                return decision
            
            # Inject file data into the payload based on connector requirements
            if "payload" in decision:
                # Use connector-specific field names from the decision
                if "ContentBytes" in decision["payload"]:
                    decision["payload"]["ContentBytes"] = pdf_base64
                    decision["payload"]["HasBytes"] = True
                if "FileName" in decision["payload"]:
                    decision["payload"]["FileName"] = filename
                if "HasBytes" in decision["payload"]:
                    decision["payload"]["HasBytes"] = True
                if "Content" in decision["payload"]:
                    decision["payload"]["Content"] = pdf_base64
                if "FileContent" in decision["payload"]:
                    decision["payload"]["FileContent"] = pdf_base64
                
                self.logger.info(f"Injected file data into {decision.get('connector_id')} payload: {filename} ({len(pdf_base64)} chars)")
            else:
                # Fallback payload structure
                decision["payload"] = {
                    "ContentBytes": pdf_base64,
                    "FileName": filename,
                    "HasBytes": True
                }
            
            # Log sanitized payload for debugging
            sanitized_decision = self._sanitize_payload_for_logging(decision)
            self.logger.info(f"File content decision payload structure: {json.dumps(sanitized_decision, indent=2)}")
            
            return decision
            
        except Exception as e:
            self.logger.error(f"Error preparing file content decision: {e}")
            return decision

    def _prepare_contract_text_decision(self, decision, contract_text):
        """Prepare decision by injecting contract text content for DocuSign operations"""
        try:
            import base64
            
            # Convert contract text to PDF-like base64 content
            # For now, we'll use the text directly encoded as base64
            contract_bytes = contract_text.encode('utf-8')
            contract_base64 = base64.b64encode(contract_bytes).decode('utf-8')
            
            # Get filename from decision payload
            filename = decision.get("payload", {}).get("FileName", "contract_agreement.txt")
            
            # Inject contract content into the payload
            if "payload" in decision:
                # Use connector-specific field names from the decision
                if "ContentBytes" in decision["payload"]:
                    decision["payload"]["ContentBytes"] = contract_base64
                    decision["payload"]["HasBytes"] = True
                if "FileName" in decision["payload"]:
                    decision["payload"]["FileName"] = filename
                if "HasBytes" in decision["payload"]:
                    decision["payload"]["HasBytes"] = True
                if "Content" in decision["payload"]:
                    decision["payload"]["Content"] = contract_base64
                if "FileContent" in decision["payload"]:
                    decision["payload"]["FileContent"] = contract_base64
                
                self.logger.info(f"Injected contract text into {decision.get('connector_id')} payload: {filename} ({len(contract_base64)} chars)")
            else:
                # Fallback payload structure
                decision["payload"] = {
                    "ContentBytes": contract_base64,
                    "FileName": filename,
                    "HasBytes": True
                }
            
            # Log sanitized payload for debugging
            sanitized_decision = self._sanitize_payload_for_logging(decision)
            self.logger.info(f"Contract text decision payload structure: {json.dumps(sanitized_decision, indent=2)}")
            
            return decision
            
        except Exception as e:
            self.logger.error(f"Error preparing contract text decision: {e}")
            return decision

    def _extract_available_handlers(self, connector):
        """Extract available handlers from connector schema"""
        available_handlers = []
        
        # Check for available_handlers field
        if "available_handlers" in connector:
            available_handlers = connector["available_handlers"]
            if isinstance(available_handlers, list):
                return available_handlers
        
        # Check schemas for available handlers
        schemas = connector.get("schemas", {})
        if "execute" in schemas:
            execute_schema = schemas["execute"]
            if "available_handlers" in execute_schema:
                handlers = execute_schema["available_handlers"]
                if isinstance(handlers, list):
                    return handlers
        
        # Check for handler information in llm_prompt
        if "execute" in schemas:
            llm_prompt = schemas["execute"].get("llm_prompt", "")
            if "Available handlers:" in llm_prompt or "available handlers" in llm_prompt.lower():
                # Try to extract from prompt text
                import re
                matches = re.findall(r'\[([^\]]+)\]', llm_prompt)
                if matches:
                    # Extract handler names from list format
                    for match in matches:
                        handlers = [h.strip().strip("'\"") for h in match.split(",")]
                        if handlers:
                            return handlers
        
        return available_handlers
    
    def _parse_available_handlers_from_error(self, error_message):
        """Parse available handlers from error message"""
        import re
        # Pattern: "Available handlers: ['handler1', 'handler2']"
        patterns = [
            r"Available handlers:\s*\[([^\]]+)\]",
            r"available handlers:\s*\[([^\]]+)\]",
            r"Available handlers:\s*([^\n]+)",
        ]
        
        for pattern in patterns:
            match = re.search(pattern, error_message, re.IGNORECASE)
            if match:
                handlers_str = match.group(1)
                # Extract handler names
                handlers = re.findall(r"['\"]([^'\"]+)['\"]", handlers_str)
                if handlers:
                    return handlers
        
        return []
    
    def _map_handler_to_available(self, requested_handler, available_handlers):
        """Map requested handler to an available handler using semantic matching"""
        if not available_handlers:
            return None
        
        # Exact match
        if requested_handler in available_handlers:
            return requested_handler
        
        # Try semantic matching (e.g., "create_payment_schedule" -> "create_payment_intent")
        requested_lower = requested_handler.lower()
        for available in available_handlers:
            available_lower = available.lower()
            # Check if they share common words
            requested_words = set(requested_lower.split("_"))
            available_words = set(available_lower.split("_"))
            common_words = requested_words.intersection(available_words)
            
            # If they share significant words (like "payment", "create"), use the available one
            if len(common_words) >= 2 or (len(common_words) >= 1 and len(common_words) >= min(len(requested_words), len(available_words)) * 0.5):
                return available
        
        # Fallback: return first available handler
        return available_handlers[0] if available_handlers else None
    
    def _extract_required_parameters(self, connector, handler_name=None):
        """Extract required parameters from connector schema for a specific handler"""
        required_params = []
        
        # Check schemas for required fields
        schemas = connector.get("schemas", {})
        if "execute" in schemas:
            execute_schema = schemas["execute"]
            
            # Check required_fields
            if "required_fields" in execute_schema:
                required_fields = execute_schema["required_fields"]
                if isinstance(required_fields, list):
                    required_params.extend(required_fields)
            
            # Check input_schema.required
            input_schema = execute_schema.get("input_schema", {})
            if "required" in input_schema:
                required_list = input_schema["required"]
                if isinstance(required_list, list):
                    required_params.extend(required_list)
            
            # Check input_schema.properties for required fields
            properties = input_schema.get("properties", {})
            if isinstance(properties, dict):
                # Check if params property has required fields
                params_schema = properties.get("params", {})
                if isinstance(params_schema, dict):
                    if "required" in params_schema:
                        required_list = params_schema["required"]
                        if isinstance(required_list, list):
                            required_params.extend(required_list)
                    
                    # Check params.properties for nested required fields
                    params_properties = params_schema.get("properties", {})
                    if isinstance(params_properties, dict):
                        for param_name, param_schema in params_properties.items():
                            if isinstance(param_schema, dict):
                                # Check if this param is required (no default, not optional)
                                if param_schema.get("required", False) or (param_schema.get("default") is None and "optional" not in str(param_schema).lower()):
                                    if param_name not in required_params:
                                        required_params.append(param_name)
        
        # Remove duplicates and return
        return list(set(required_params))
    
    def _parse_missing_parameter_from_error(self, error_message):
        """Parse missing parameter name from error message"""
        import re
        patterns = [
            r"Missing or invalid parameter for '[^']+':\s*['\"]?(\w+)['\"]?",
            r"missing.*parameter.*['\"]?(\w+)['\"]?",
            r"required.*parameter.*['\"]?(\w+)['\"]?",
            r"parameter.*['\"]?(\w+)['\"]?.*required",
            r"['\"]?(\w+)['\"]?.*is required",
        ]
        
        for pattern in patterns:
            match = re.search(pattern, error_message, re.IGNORECASE)
            if match:
                return match.group(1)
        
        return None
    
    def _extract_parameter_from_clause_llm(self, clause, parameter_name, connector_schema):
        """Use LLM to extract parameter value from clause content"""
        try:
            from app.services.vertexai_service import vertexai_service
            
            clause_text = clause.get("clause_text", "")
            clause_name = clause.get("clause_name", "")
            
            # Get parameter schema if available
            param_schema = {}
            schemas = connector_schema.get("schemas", {})
            if "execute" in schemas:
                input_schema = schemas["execute"].get("input_schema", {})
                properties = input_schema.get("properties", {})
                params_schema = properties.get("params", {})
                if isinstance(params_schema, dict):
                    params_properties = params_schema.get("properties", {})
                    if isinstance(params_properties, dict):
                        param_schema = params_properties.get(parameter_name, {})
            
            param_type = param_schema.get("type", "string")
            param_description = param_schema.get("description", "")
            
            prompt = f"""Extract the value for parameter "{parameter_name}" from the following clause content.

Parameter Details:
- Name: {parameter_name}
- Type: {param_type}
- Description: {param_description or "Not specified"}

Clause Information:
- Clause Name: {clause_name}
- Clause Text: {clause_text[:1000]}

Instructions:
1. Analyze the clause content to find a value that matches the parameter name and type
2. Extract the value directly from the clause text if present
3. If the parameter is not explicitly mentioned, infer a reasonable value based on the clause context
4. Return ONLY the extracted value, without any explanation or additional text
5. If no value can be determined, return "null"

Extracted value:"""

            response = vertexai_service.generate_text(prompt, max_tokens=100, temperature=0.1)
            if response and response.strip().lower() != "null":
                # Try to convert to appropriate type
                value = response.strip().strip('"').strip("'")
                if param_type == "number" or param_type == "integer":
                    try:
                        return float(value) if param_type == "number" else int(value)
                    except:
                        return value
                elif param_type == "boolean":
                    return value.lower() in ["true", "1", "yes", "on"]
                return value
            
            return None
        except Exception as e:
            self.logger.warning(f"Error using LLM to extract parameter {parameter_name}: {e}")
            return None

    def _invoke_connector(self, decision, connectors):
        """Invoke the appropriate connector"""
        connector_id = decision["connector_id"]
        operation = decision["operation"]
        payload = decision["payload"]
        
        # Find the connector
        connector = next((c for c in connectors if c["id"] == connector_id), None)
        if not connector:
            raise Exception(f"Connector {connector_id} not found")
        
        # Get connector details
        endpoint = connector["endpoint"]
        headers = connector.get("headers", {})
        connector_type = connector.get("type", "rest")
        
        # Extract available handlers for Vertex AI Agent Builder connectors
        available_handlers = []
        handler_name = None
        if connector_type and connector_type.lower() in ["vertex", "vertex_ai", "vertex_ai_agent_builder"]:
            available_handlers = self._extract_available_handlers(connector)
            if available_handlers:
                self.logger.info(f"📋 Found available handlers for {connector_id}: {available_handlers}")
                # Validate and map handler in payload
                if "handler" in payload:
                    requested_handler = payload["handler"]
                    mapped_handler = self._map_handler_to_available(requested_handler, available_handlers)
                    if mapped_handler != requested_handler:
                        self.logger.warning(f"⚠️ Mapping handler '{requested_handler}' to '{mapped_handler}' based on available handlers")
                        payload["handler"] = mapped_handler
                    handler_name = payload["handler"]
            
            # Extract and validate required parameters
            required_params = self._extract_required_parameters(connector, handler_name)
            if required_params:
                self.logger.info(f"📋 Required parameters for {handler_name or 'handler'}: {required_params}")
                
                # Ensure params object exists
                if "params" not in payload:
                    payload["params"] = {}
                
                params = payload["params"]
                if not isinstance(params, dict):
                    params = {}
                    payload["params"] = params
                
                # Check for missing required parameters
                missing_params = [p for p in required_params if p not in params or params[p] is None]
                if missing_params:
                    self.logger.warning(f"⚠️ Missing required parameters: {missing_params}")
                    # Try to extract from clause using LLM if available
                    clause = decision.get("clause") or {}
                    if clause:
                        for param_name in missing_params:
                            extracted_value = self._extract_parameter_from_clause_llm(clause, param_name, connector)
                            if extracted_value is not None:
                                self.logger.info(f"✅ Extracted '{param_name}' from clause using LLM: {extracted_value}")
                                params[param_name] = extracted_value
                            else:
                                self.logger.warning(f"⚠️ Could not extract '{param_name}' from clause using LLM")
                    
                    # Check again for still missing params
                    still_missing = [p for p in required_params if p not in params or params[p] is None]
                    if still_missing:
                        self.logger.error(f"❌ Still missing required parameters after extraction: {still_missing}")
        
        # Debug: Log the connector details
        self.logger.info(f"🔍 DEBUG: Invoking connector {connector_id}")
        self.logger.info(f"🔍 DEBUG: Endpoint: {endpoint}")
        self.logger.info(f"🔍 DEBUG: Operation: {operation}")
        self.logger.info(f"🔍 DEBUG: Connector type: {connector_type}")
        if available_handlers:
            self.logger.info(f"🔍 DEBUG: Available handlers: {available_handlers}")
        
        # Use unified connector invocation
        result = self._invoke_unified_connector(endpoint, headers, operation, payload, connector_type, connector)
        
        # If handler error, try to retry with correct handler
        error_msg = str(result.get("error", ""))
        response_body = result.get("response", {}).get("body", {})
        if isinstance(response_body, dict):
            response_message = response_body.get("message", "")
            if response_message:
                error_msg += " " + response_message
        
        if not result.get("success"):
            # Handle handler errors
            if "Unknown handler" in error_msg or "available handlers" in error_msg.lower():
                available_from_error = self._parse_available_handlers_from_error(error_msg)
                if not available_from_error and isinstance(response_body, dict):
                    # Also check response body message
                    response_message = response_body.get("message", "")
                    if response_message:
                        available_from_error = self._parse_available_handlers_from_error(response_message)
                
                if available_from_error:
                    self.logger.warning(f"⚠️ Handler error detected. Available handlers from error: {available_from_error}")
                    # Update payload with correct handler
                    current_handler = payload.get("handler") or operation
                    mapped_handler = self._map_handler_to_available(current_handler, available_from_error)
                    if mapped_handler and mapped_handler != current_handler:
                        self.logger.info(f"🔄 Retrying with correct handler: {mapped_handler} (was: {current_handler})")
                        payload["handler"] = mapped_handler
                        # Retry invocation
                        return self._invoke_unified_connector(endpoint, headers, operation, payload, connector_type, connector)
            
            # Handle missing parameter errors
            elif "missing" in error_msg.lower() and "parameter" in error_msg.lower():
                missing_param = self._parse_missing_parameter_from_error(error_msg)
                if missing_param:
                    self.logger.warning(f"⚠️ Missing parameter error detected: {missing_param}")
                    # Try to extract from clause using LLM
                    clause = decision.get("clause") or {}
                    
                    # Ensure params object exists
                    if "params" not in payload:
                        payload["params"] = {}
                    params = payload["params"]
                    if not isinstance(params, dict):
                        params = {}
                        payload["params"] = params
                    
                    if clause:
                        extracted_value = self._extract_parameter_from_clause_llm(clause, missing_param, connector)
                        if extracted_value is not None:
                            self.logger.info(f"✅ Extracted '{missing_param}' from clause using LLM: {extracted_value}")
                            params[missing_param] = extracted_value
                            # Retry invocation
                            return self._invoke_unified_connector(endpoint, headers, operation, payload, connector_type, connector)
                        else:
                            self.logger.error(f"❌ Could not extract missing parameter '{missing_param}' from clause using LLM")
                    else:
                        self.logger.error(f"❌ No clause data available to extract parameter '{missing_param}'")
        
        return result

    def _invoke_unified_connector(self, endpoint, headers, operation, payload, connector_type, connector=None):
        """Unified connector invocation method"""
        import json
        try:
            # Add detailed logging
            self.logger.info(f"🔍 DEBUG: Received {connector_type} endpoint: {endpoint}")
            self.logger.info(f"🔍 DEBUG: {connector_type} operation: {operation}")
            sanitized_payload = self._sanitize_payload_for_logging(payload)
            self.logger.info(f"🔍 DEBUG: {connector_type} original payload: {json.dumps(sanitized_payload)}")
            
            # Check if this is a Vertex AI Agent Builder endpoint (Custom Connector)
            # Vertex AI Agent Builder endpoints typically have patterns like:
            # - reasoning engine resource names (projects/.../locations/.../reasoningEngines/...)
            # - Vertex AI deployment URLs
            is_vertex_agent_builder = False
            if endpoint.startswith("projects/") and "/reasoningEngines/" in endpoint:
                is_vertex_agent_builder = True
            elif "aiplatform.googleapis.com" in endpoint or "vertex-ai" in endpoint.lower():
                is_vertex_agent_builder = True
            elif connector_type and connector_type.lower() in ["vertex", "vertex_ai", "vertex_ai_agent_builder"]:
                is_vertex_agent_builder = True
            
            # Check if this is a Custom Connector (internal agent endpoint)
            # Custom Connectors can have:
            # 1. internal://agent/{agent_id} - execute via Agent Factory Service
            # 2. Vertex AI Agent Builder endpoints - execute via Vertex AI Reasoning Engine API
            # 3. HTTP endpoints - call directly via HTTP (handled in else block)
            # 4. type == "custom" with internal://agent/ endpoint - execute via Agent Factory Service
            if is_vertex_agent_builder:
                # This is a Vertex AI Agent Builder (Custom Connector) - execute via Reasoning Engine API
                self.logger.info(f"✅ Using Vertex AI Agent Builder (Custom Connector): {endpoint}")
                
                try:
                    from app.services.code_generation_service import CodeGenerationService
                    code_gen_service = CodeGenerationService()
                    
                    # Extract location and resource name from endpoint
                    location = None
                    resource_name = endpoint
                    
                    # Convert URL to resource name if needed
                    # URL format: https://{location}-aiplatform.googleapis.com/v1/{resource_name}:query
                    if "aiplatform.googleapis.com" in endpoint:
                        try:
                            # Extract resource name from URL
                            if "/v1/" in endpoint:
                                url_parts = endpoint.split("/v1/")
                                if len(url_parts) > 1:
                                    resource_part = url_parts[1]
                                    # Remove :query or other suffixes
                                    if ":" in resource_part:
                                        resource_part = resource_part.split(":")[0]
                                    resource_name = resource_part
                                    self.logger.info(f"🔧 Converted URL to resource name: {resource_name}")
                        except Exception as e:
                            self.logger.warning(f"⚠️ Failed to extract resource name from URL: {e}")
                    
                    # Validate and parse resource name format
                    # Expected format: projects/{project}/locations/{location}/reasoningEngines/{engine_id}
                    if "/locations/" in resource_name:
                        try:
                            parts = resource_name.split("/locations/")
                            if len(parts) > 1:
                                location_part = parts[1].split("/")[0]
                                location = location_part
                                
                                # Validate resource name format
                                if not resource_name.startswith("projects/"):
                                    self.logger.error(f"❌ Invalid Vertex AI resource name format: {resource_name}. Expected format: projects/{{project}}/locations/{{location}}/reasoningEngines/{{engine_id}}")
                                    return {
                                        "success": False,
                                        "connector_type": "vertex_ai_agent_builder",
                                        "operation": operation,
                                        "status": "error",
                                        "error": f"Invalid resource name format. Expected: projects/{{project}}/locations/{{location}}/reasoningEngines/{{engine_id}}, got: {resource_name}",
                                    }
                                
                                # Check if it's a reasoning engine resource
                                if "/reasoningEngines/" not in resource_name:
                                    self.logger.warning(f"⚠️ Resource name doesn't contain '/reasoningEngines/' - this might not be a valid reasoning engine resource: {resource_name}")
                        except Exception as e:
                            self.logger.error(f"❌ Error parsing endpoint: {e}")
                            return {
                                "success": False,
                                "connector_type": "vertex_ai_agent_builder",
                                "operation": operation,
                                "status": "error",
                                "error": f"Error parsing endpoint: {str(e)}",
                            }
                    else:
                        # Resource name doesn't have location, might be invalid
                        self.logger.warning(f"⚠️ Resource name doesn't contain '/locations/' - might be invalid: {resource_name}")
                    
                    # Build deployment_info for Vertex AI Agent Builder
                    deployment_info = {
                        "agentResourceName": resource_name,
                        "location": location or os.getenv("VERTEX_LOCATION", "us-central1"),
                        "provider": "vertex_ai_agent_builder"
                    }
                    
                    # Validate deployment_info
                    if not deployment_info.get("agentResourceName"):
                        return {
                            "success": False,
                            "connector_type": "vertex_ai_agent_builder",
                            "operation": operation,
                            "status": "error",
                            "error": "Missing agentResourceName in deployment_info",
                        }
                    
                    # Prepare config (empty for now, can be extended)
                    config = {}
                    
                    # Prepare body for Vertex AI Agent Builder
                    # Vertex AI Agent Builder expects handler and params in the body
                    handler = payload.get("handler") or operation
                    params = payload.get("params") or payload
                    
                    # Remove handler and params from params if they exist (avoid duplication)
                    if isinstance(params, dict):
                        params = {k: v for k, v in params.items() if k not in ["handler", "params"]}
                    
                    vertex_body = {
                        "handler": handler,
                        "params": params
                    }
                    
                    # Validate handler is provided
                    if not handler:
                        return {
                            "success": False,
                            "connector_type": "vertex_ai_agent_builder",
                            "operation": operation,
                            "status": "error",
                            "error": "Handler is required for Vertex AI Agent Builder. Provide 'handler' in payload or set operation.",
                        }
                    
                    # Execute via Vertex AI Reasoning Engine
                    self.logger.info(f"🔧 Executing Vertex AI Agent Builder: {resource_name} with handler: {handler}")
                    self.logger.info(f"🔧 Location: {deployment_info['location']}, Params keys: {list(params.keys()) if isinstance(params, dict) else 'N/A'}")
                    vertex_result = code_gen_service._vertex_http_test(
                        deployment_info=deployment_info,
                        config=config,
                        method="POST",
                        path="/execute",
                        headers=headers,
                        body=vertex_body,
                        timeout=60.0
                    )
                    
                    if not vertex_result.get("success", False):
                        error_msg = vertex_result.get("error", "Vertex AI Agent Builder execution failed")
                        # Provide more detailed error information
                        if "400" in str(error_msg) or "invalid argument" in str(error_msg).lower():
                            detailed_error = (
                                f"Vertex AI Agent Builder returned 400 Invalid Argument. "
                                f"This usually means: (1) Invalid resource name format - expected: projects/{{project}}/locations/{{location}}/reasoningEngines/{{engine_id}}, "
                                f"got: {resource_name}, (2) Resource doesn't exist, or (3) Missing required fields in request. "
                                f"Handler: {handler}, Params keys: {list(params.keys()) if isinstance(params, dict) else 'N/A'}"
                            )
                            self.logger.error(f"❌ {detailed_error}")
                            return {
                                "success": False,
                                "connector_type": "vertex_ai_agent_builder",
                                "operation": operation,
                                "status": "error",
                                "error": detailed_error,
                                "response": vertex_result,
                                "resource_name": resource_name,
                                "location": deployment_info.get("location"),
                                "handler": handler
                            }
                        return {
                            "success": False,
                            "connector_type": "vertex_ai_agent_builder",
                            "operation": operation,
                            "status": "error",
                            "error": error_msg,
                            "response": vertex_result
                        }
                    
                    self.logger.info(f"✅ Vertex AI Agent Builder executed successfully: {endpoint}")
                    return {
                        "success": True,
                        "connector_type": "vertex_ai_agent_builder",
                        "operation": operation,
                        "status": "success",
                        "response": vertex_result.get("body", {}),
                        "vertex_result": vertex_result
                    }
                    
                except Exception as e:
                    self.logger.error(f"Error executing Vertex AI Agent Builder {endpoint}: {e}", exc_info=True)
                    return {
                        "success": False,
                        "connector_type": "vertex_ai_agent_builder",
                        "operation": operation,
                        "status": "error",
                        "error": str(e)
                    }
            
            elif endpoint.startswith("internal://agent/"):
                # This is a Custom Connector with internal agent endpoint - execute via Agent Factory Service
                self.logger.info(f"✅ Using Custom Connector (internal agent): {endpoint}")
                
                # Extract agent ID from endpoint (format: internal://agent/{agent_id})
                agent_id = endpoint.replace("internal://agent/", "").strip()
                
                try:
                    from app.services.agent_factory_service import agent_factory_service
                    
                    # Prepare request payload for agent execution
                    # Custom connectors expect handler and params in the payload
                    agent_request = {
                        "handler": payload.get("handler") or operation,
                        "params": payload.get("params") or payload
                    }
                    
                    # Execute agent via Agent Factory Service
                    self.logger.info(f"🔧 Executing Custom Connector agent: {agent_id} with handler: {agent_request.get('handler')}")
                    agent_result = agent_factory_service.execute_agent(agent_id, agent_request)
                    
                    if agent_result.get("status") == "failed":
                        return {
                            "success": False,
                            "connector_type": "custom",
                            "operation": operation,
                            "status": "error",
                            "error": agent_result.get("error", "Agent execution failed"),
                            "agent_result": agent_result
                        }
                    
                    self.logger.info(f"✅ Custom Connector agent executed successfully: {agent_id}")
                    return {
                        "success": True,
                        "connector_type": "custom",
                        "operation": operation,
                        "status": "success",
                        "response": agent_result.get("result", {}),
                        "agent_result": agent_result
                    }
                    
                except ValueError as e:
                    # Agent not found in factory - log error and return failure
                    self.logger.error(f"Custom Connector agent {agent_id} not found in factory: {str(e)}")
                    return {
                        "success": False,
                        "connector_type": "custom",
                        "operation": operation,
                        "status": "error",
                        "error": f"Agent {agent_id} not found in Agent Factory Service: {str(e)}"
                    }
                    
                except Exception as e:
                    self.logger.error(f"Error executing Custom Connector agent {agent_id}: {e}", exc_info=True)
                    return {
                        "success": False,
                        "connector_type": "custom",
                        "operation": operation,
                        "status": "error",
                        "error": str(e)
                    }
            
            # Check if this is a GCP Integration Connector endpoint
            if "/integrations/" in endpoint and ":execute" in endpoint:
                # This is a GCP Integration Connector endpoint
                self.logger.info(f"✅ Using GCP Integration Connector endpoint: {endpoint}")
                
                # For Integration Connectors, use service account credentials directly
                try:
                    from app.auth_service import auth_service
                    
                    # Debug: Log current auth state
                    self.logger.info(f"🔍 Auth service credentials valid: {auth_service.credentials.valid if auth_service.credentials else 'None'}")
                    
                    # Get fresh credentials and token
                    if not auth_service.credentials or not auth_service.credentials.valid:
                        self.logger.info(f"🔄 Reinitializing credentials...")
                        auth_service._initialize_credentials()
                    
                    if not auth_service.credentials.valid:
                        self.logger.info(f"🔄 Refreshing credentials...")
                        from google.auth.transport.requests import Request
                        auth_service.credentials.refresh(Request())
                    
                    access_token = auth_service.credentials.token
                    
                    if not access_token:
                        raise Exception("Failed to get valid access token for Integration Connectors")
                    
                    # Debug: Log token info and credentials type
                    self.logger.info(f"🔐 Got Integration Connectors access token: {access_token[:20]}... (length: {len(access_token)})")
                    self.logger.info(f"🔐 Credentials type: {type(auth_service.credentials)}")
                    self.logger.info(f"🔐 Credentials scopes: {getattr(auth_service.credentials, 'scopes', 'No scopes attribute')}")
                    
                except Exception as e:
                    self.logger.error(f"Failed to get Integration Connectors credentials: {e}")
                    raise Exception(f"Integration Connectors authentication failed: {e}")
                
                # Add authentication headers
                auth_headers = {
                    "Authorization": f"Bearer {access_token}",
                    "Content-Type": "application/json"
                }
                # Merge with existing headers
                auth_headers.update(headers)
                
                # Debug: Log headers (without token for security)
                self.logger.info(f"🔐 Auth headers: {dict(auth_headers)}")
                
                # Use the payload as provided by LLM routing decision
                mapped_payload = payload
                
                # Check if payload is already wrapped with Task_1_connectorInputPayload
                # (LLM might have already wrapped it based on the prompt instructions)
                input_key = "`Task_1_connectorInputPayload`"
                if isinstance(mapped_payload, dict) and input_key in mapped_payload:
                    # Payload is already wrapped, use it as-is
                    self.logger.info(f"📤 Payload already wrapped with {input_key}, using as-is")
                    integration_payload = mapped_payload
                elif isinstance(mapped_payload, dict) and "Task_1_connectorInputPayload" in mapped_payload:
                    # Payload wrapped without backticks, extract and re-wrap correctly
                    self.logger.info(f"📤 Payload wrapped without backticks, extracting and re-wrapping")
                    actual_payload = mapped_payload["Task_1_connectorInputPayload"]
                    integration_payload = { input_key: actual_payload }
                else:
                    # Payload is not wrapped, wrap it now
                    if "docusign" in endpoint.lower():
                        # DocuSign specific: always use the Integration's expected input variable name
                        self.logger.info(f"📤 Using DocuSign Integration payload key: {input_key}")
                    else:
                        # Default integration payload structure
                        self.logger.info(f"📤 Wrapping payload with integration key: {input_key}")
                    integration_payload = { input_key: mapped_payload }
                
                self.logger.info(f"📤 Calling {connector_type} application integration: {endpoint}")
                sanitized_integration_payload = self._sanitize_payload_for_logging(integration_payload)
                self.logger.info(f"📤 Final payload: {json.dumps(sanitized_integration_payload, indent=2)}")
                
                # Add additional debugging for authentication
                self.logger.info(f"🔍 Request details:")
                self.logger.info(f"  URL: {endpoint}")
                self.logger.info(f"  Method: POST")
                self.logger.info(f"  Headers: Authorization=Bearer {access_token[:20]}..., Content-Type=application/json")

                from app.logger import time_step

                with time_step(
                    "orchestrator_connector",
                    "invoke_integration",
                    logger=self.logger,
                    extra={"endpoint": endpoint, "connector_type": connector_type},
                ):
                    response = requests.post(endpoint, headers=auth_headers, json=integration_payload, verify=False)
            else:
                # Handle Custom Connector HTTP endpoints or regular REST API endpoints
                # Custom connectors with HTTP endpoints should be called directly
                if connector_type and connector_type.lower() == "custom":
                    self.logger.info(f"📤 Using Custom Connector HTTP endpoint: {endpoint}")
                else:
                    self.logger.info(f"📤 Using REST API connector endpoint: {endpoint}")
                
                # Use the endpoint as provided by the connector schema
                sanitized_payload = self._sanitize_payload_for_logging(payload)
                self.logger.info(f"📤 Payload: {json.dumps(sanitized_payload)}")

                # Ensure headers are set for Custom Connectors
                request_headers = headers.copy() if headers else {}
                if "Content-Type" not in request_headers:
                    request_headers["Content-Type"] = "application/json"

                from app.logger import time_step

                with time_step(
                    "orchestrator_connector",
                    "invoke_http_endpoint",
                    logger=self.logger,
                    extra={"endpoint": endpoint, "connector_type": connector_type},
                ):
                    response = requests.post(endpoint, headers=request_headers, json=payload, verify=False)
                
            # Log response details for debugging
            self.logger.info(f"🔍 Response status: {response.status_code}")
            self.logger.info(f"🔍 Response headers: {dict(response.headers)}")
            
            try:
                response.raise_for_status()
                
                # Try to parse JSON response
                try:
                    response_json = response.json()
                    self.logger.info(f"✅ {connector_type} connector success")
                    return {
                        "success": True,
                        "connector_type": connector_type,
                        "operation": operation,
                        "status": "success",
                        "response": response_json,
                        "envelope_id": response_json.get("envelope_id") or response_json.get("envelopeId") or f"integration_{int(time.time())}"
                    }
                except json.JSONDecodeError:
                    # Handle non-JSON response
                    self.logger.info(f"✅ {connector_type} connector success (non-JSON response)")
                    return {
                        "success": True,
                        "connector_type": connector_type,
                        "operation": operation,
                        "status": "success",
                        "response": response.text,
                        "envelope_id": f"integration_{int(time.time())}"
                    }
                    
            except Exception as e:
                error_detail = f"{connector_type} connector error: {e}"
                if hasattr(response, 'text') and response.text:
                    error_detail += f"\nResponse: {response.text[:1000]}"
                
                self.logger.error(error_detail)
                return {
                    "success": False,
                    "connector_type": connector_type,
                    "operation": operation,
                    "status": "error",
                    "error": str(e),
                    "response_text": response.text if hasattr(response, 'text') else None
                }
        except Exception as e:
            self.logger.error(f"{connector_type} connector error: {e}")
            return {
                "connector_type": connector_type,
                "operation": operation,
                "status": "error",
                "error": str(e)
            } 