from .base_agent import BaseAgent
from app.crud import list_entities
from app.services.vertexai_service import vertexai_service
from app.services.hil_service import hil_service


class ExistingValidatorAgent(BaseAgent):
    def __init__(self):
        super().__init__("existing_validator")
        self.success_criteria = {
            "compliance_verified": True,
            "issues_identified": True,
            "validation_complete": True
        }

    def create_llm_validation_prompt(self, matched_clauses, connectors, contract_id=None):
        """Create LLM prompt for data-driven validation using existing built-in rules"""
        base_prompt = f"""
You are a contract validation specialist using EXISTING VALIDATION RULES. Your task is to validate whether the EXTRACTED DATA from each clause can satisfy the connector's schema requirements using standard validation criteria.

CONTRACT CLAUSES TO VALIDATE:
{self._format_clauses_for_validation(matched_clauses)}

AVAILABLE CONNECTORS:
{self._format_connectors_for_validation(connectors)}

EXISTING VALIDATION RULES:
1. Required Field Validation: All required fields must be present and non-empty
2. Data Type Validation: Extracted data must match expected data types
3. Format Validation: Data must conform to expected formats (dates, numbers, etc.)
4. Business Logic Validation: Data must make business sense (e.g., end date after start date)
5. Connector Compatibility: Data must be compatible with assigned connector operations
6. Internal Service Validation: Internal connectors must have all required service data

VALIDATION TASK:
1. For each clause, check if the EXTRACTED DATA can populate the connector's required fields
2. Validate that the actual clause content contains the data needed for connector operations
3. Check if required fields can be extracted or derived from the clause text
4. Identify specific missing data points that would cause connector failures
5. Determine if the clause can be successfully processed by the assigned connector

VALIDATION CRITERIA:
- Focus on ACTUAL EXTRACTED DATA, not semantic assumptions
- Check if clause content contains the data needed for connector operations
- Validate that required fields can be populated from the clause text
- Identify specific missing data points that would cause failures

SPECIAL VALIDATION FOR INTERNAL CONNECTORS:
- For internal connectors (endpoint starting with "internal://"): Validate that the service-specific requirements are met
- Internal connector failures are CRITICAL and should cause overall validation failure

IMPORTANT: Do NOT make assumptions about whether a clause "should" work with a connector. 
Instead, validate if the ACTUAL EXTRACTED DATA can satisfy the connector's requirements.

Note: For Signature Clauses or Termination and Dispute Resolution, Ignore/Skip the Validation.

OUTPUT FORMAT:
Return a JSON object with this structure:
{{
    "validation_result": {{
        "overall_valid": true/false,
        "total_clauses": number,
        "valid_clauses": number,
        "invalid_clauses": number,
        "detailed_analysis": [
            {{
                "clause_id": "string",
                "clause_name": "string",
                "connector_id": "string",
                "is_valid": true/false,
                "reason": "string (explain what data is available vs what is needed)",
                "issues": ["string (specific missing data points)"],
                "recommendations": ["string (how to extract missing data)"]
            }}
        ]
    }}
}}
"""
        
        # Enhance prompt with HIL context
        enhanced_prompt = hil_service.create_enhanced_llm_prompt(
            base_prompt, 
            contract_id
        )
        
        return enhanced_prompt

    def _format_clauses_for_validation(self, matched_clauses):
        """Format clauses for LLM validation with detailed extracted data"""
        formatted_clauses = []
        for clause in matched_clauses:
            # Extract the actual clause text from matches
            clause_text = ""
            if clause.get("matches"):
                for match in clause["matches"]:
                    clause_text += match.get("value", "") + " "
            
            formatted_clause = {
                "clause_id": clause.get("clause_id", "Unknown"),
                "clause_name": clause.get("clause_name", "Unknown"),
                "connector_id": clause.get("connector_id", "None"),
                "extracted_data": clause.get("clause_value", {}),
                "clause_text": clause_text.strip(),
                "matches_count": len(clause.get("matches", [])),
                "is_signature_clause": clause.get("is_signature_clause", False),
                "redirect_to_system": clause.get("redirect_to_system", True)
            }
            formatted_clauses.append(formatted_clause)
        
        return formatted_clauses

    def _format_connectors_for_validation(self, connectors):
        """Format connectors for LLM validation with detailed schema requirements"""
        formatted_connectors = []
        for connector in connectors:
            # Extract detailed schema information for each operation
            detailed_schemas = {}
            schemas = connector.get("schemas", {})
            for operation, schema in schemas.items():
                detailed_schemas[operation] = {
                    "required_fields": schema.get("required_fields", []),
                    "available_fields": schema.get("available_fields", {}),
                    "llm_prompt": schema.get("llm_prompt", ""),
                    "example_payload": schema.get("example_payload", {})
                }
            
            formatted_connector = {
                "connector_id": connector.get("id", "Unknown"),
                "connector_name": connector.get("name", "Unknown"),
                "connector_type": connector.get("type", "Unknown"),
                "operations": connector.get("operations", []),
                "schemas": detailed_schemas
            }
            formatted_connectors.append(formatted_connector)
        
        return formatted_connectors

    def _parse_llm_validation_response(self, response):
        """Parse LLM validation response"""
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
                self.logger.warning("Could not parse LLM validation response as JSON")
                return None

            import json
            validation_result = json.loads(json_str)
            
            # Validate response structure
            if "validation_result" not in validation_result:
                self.logger.error("Invalid validation response structure")
                return None
                
            return validation_result["validation_result"]
            
        except Exception as e:
            self.logger.error(f"Failed to parse LLM validation response: {e}")
            return None

    def execute(self, state):
        """Execute validation using existing built-in rules"""
        # Load matched clauses from GCS URI
        matched_clauses = self._load_matched_clauses(state)
        
        # Check if HIL corrections are available
        hil_available = hil_service.is_hil_ready_for_resume(state.contract_id)
        if hil_available:
            self.logger.info(f"HIL corrections available for contract {state.contract_id}")
            # Mark HIL as applied for this agent
            hil_service.mark_hil_applied(state.contract_id, self.name)
        
        # Get connectors
        connectors = list_entities('connectors')
        
        # Create LLM validation prompt
        validation_prompt = self.create_llm_validation_prompt(
            matched_clauses, 
            connectors, 
            state.contract_id
        )
        
        # Get LLM validation response
        llm_response = vertexai_service.generate_text(validation_prompt)
        
        # Parse LLM validation result
        validation_result = self._parse_llm_validation_response(llm_response)
        
        if validation_result is None:
            # Fallback to basic validation if LLM parsing fails
            self.logger.warning("LLM validation parsing failed, using fallback validation")
            validation_result = self._fallback_validation(matched_clauses, connectors)
        
        # Apply existing validation rules (built-in post-processing)
        validation_result = self._apply_existing_rules(validation_result, matched_clauses)

        # Prepare result
        all_valid = validation_result.get("overall_valid", False)
        detailed_analysis = validation_result.get("detailed_analysis", [])
        
        # Filter out clauses without connectors as non-critical validation failures
        # BUT treat internal connectors (like renewal_automation) as critical
        critical_validation_failures = []
        non_critical_failures = []
        
        for analysis in detailed_analysis:
            if not analysis.get("is_valid", True):
                connector_id = analysis.get("connector_id", "")
                
                # Check if this is a connector assignment issue (non-critical)
                if "no assigned connector" in analysis.get("reason", "").lower() or "no connector_id assigned" in analysis.get("reason", "").lower():
                    non_critical_failures.append(analysis)
                    self.logger.info(f"Non-critical validation failure for clause '{analysis.get('clause_name', 'Unknown')}': {analysis.get('reason', '')}")
                # Special handling for internal connectors - these are critical
                elif connector_id and ("internal://" in connector_id or connector_id in ["renewal_automation"]):
                    critical_validation_failures.append(analysis)
                    self.logger.warning(f"Critical validation failure for internal connector '{connector_id}': {analysis.get('reason', '')}")
                else:
                    critical_validation_failures.append(analysis)
        
        # Only consider critical failures for overall validation
        has_critical_failures = len(critical_validation_failures) > 0
        overall_valid = all_valid or (not has_critical_failures and len(non_critical_failures) > 0)
        
        # Aggregate specific error messages (only critical ones)
        specific_errors = []
        for analysis in critical_validation_failures:
            error_msg = f"Clause '{analysis.get('clause_name', 'Unknown')}': {analysis.get('reason', 'Validation failed')}"
            if analysis.get("issues"):
                error_msg += f" | Issues: {', '.join(analysis['issues'])}"
            if analysis.get("recommendations"):
                error_msg += f" | Recommendations: {', '.join(analysis['recommendations'])}"
            specific_errors.append(error_msg)
        
        # Add non-critical failures as warnings
        warnings = []
        for analysis in non_critical_failures:
            warning_msg = f"Clause '{analysis.get('clause_name', 'Unknown')}': {analysis.get('reason', 'No connector assigned')}"
            if analysis.get("recommendations"):
                warning_msg += f" | Recommendations: {', '.join(analysis['recommendations'])}"
            warnings.append(warning_msg)
        
        result = {
            "compliance_verified": overall_valid,
            "issues_identified": has_critical_failures,
            "validation_complete": True,
            "validation_result": validation_result,
            "specific_errors": specific_errors,
            "warnings": warnings,
            "critical_failures": len(critical_validation_failures),
            "non_critical_failures": len(non_critical_failures),
            "hil_used": hil_available,
            "llm_driven": True,
            "validator_type": "existing_rules"
        }
        
        agent_events = list(getattr(state, "agent_events", []))
        agent_status = "completed" if overall_valid else "failed"
        
        if agent_status == "failed":
            result["status"] = "failed"
            if specific_errors:
                result["error_message"] = f"Validation failed: {len(specific_errors)} clauses have critical issues. " + "; ".join(specific_errors[:3]) + ("..." if len(specific_errors) > 3 else "")
            else:
                result["error_message"] = "Validation failed: One or more clauses cannot be mapped to connector schema."
        else:
            result["status"] = "completed"
            if warnings:
                result["message"] = f"Validation completed with {len(warnings)} non-critical warnings: " + "; ".join(warnings[:2]) + ("..." if len(warnings) > 2 else "")
            
        agent_events.append({
            "agent": self.__class__.__name__,
            "status": agent_status,
            "result": result
        })
        
        self.log_execution(state, result)
        self.persist_state(state.contract_id, self.name, agent_status, {**result}, agent_events)
        return state.copy(update={**result, "clause_extraction_gcs_uri": getattr(state, "clause_extraction_gcs_uri", None), "agent_events": agent_events})

    def _apply_existing_rules(self, validation_result, matched_clauses):
        """Apply existing built-in validation rules"""
        try:
            detailed = validation_result.get("detailed_analysis", [])
            
            for analysis in detailed:
                clause_id = analysis.get("clause_id")
                clause_name = analysis.get("clause_name", "")
                connector_id = analysis.get("connector_id", "")
                
                # Existing rule 1: Required field validation
                if connector_id and connector_id != "None":
                    # Check if connector exists and has required fields
                    connectors = list_entities('connectors')
                    connector = next((c for c in connectors if c.get("id") == connector_id), None)
                    
                    if connector:
                        schemas = connector.get("schemas", {})
                        for operation, schema in schemas.items():
                            required_fields = schema.get("required_fields", [])
                            if required_fields:
                                # Check if extracted data has required fields
                                extracted_data = analysis.get("extracted_data", {})
                                missing_fields = []
                                for field in required_fields:
                                    if field not in extracted_data or not extracted_data[field]:
                                        missing_fields.append(field)
                                
                                if missing_fields:
                                    analysis["is_valid"] = False
                                    reason = analysis.get("reason", "")
                                    analysis["reason"] = (reason + "; " if reason else "") + f"Missing required fields: {', '.join(missing_fields)}"
                                    issues = analysis.get("issues", [])
                                    issues.extend([f"Missing field: {field}" for field in missing_fields])
                                    analysis["issues"] = issues
                
                # Existing rule 2: Business logic validation for renewal clauses
                if "renewal" in clause_name.lower() or connector_id == "renewal_automation":
                    clause_text = analysis.get("clause_text", "").lower()
                    renewal_keywords = ["renewal", "renew", "extend", "extension", "expiration", "expire", "term", "notice period"]
                    
                    if not any(keyword in clause_text for keyword in renewal_keywords):
                        analysis["is_valid"] = False
                        reason = analysis.get("reason", "")
                        analysis["reason"] = (reason + "; " if reason else "") + "Renewal clause lacks renewal-related content"
                        issues = analysis.get("issues", [])
                        issues.append("No renewal terms, expiration dates, or notice periods found")
                        analysis["issues"] = issues
                
                # Existing rule 3: Data completeness validation
                if not analysis.get("clause_text", "").strip():
                    analysis["is_valid"] = False
                    reason = analysis.get("reason", "")
                    analysis["reason"] = (reason + "; " if reason else "") + "No clause text extracted"
                    issues = analysis.get("issues", [])
                    issues.append("Empty clause text")
                    analysis["issues"] = issues

            # Recompute overall validity
            total = len(detailed)
            invalid = len([a for a in detailed if not a.get("is_valid", True)])
            validation_result["overall_valid"] = invalid == 0
            validation_result["invalid_clauses"] = invalid
            validation_result["total_clauses"] = total
            return validation_result
        except Exception as e:
            self.logger.error(f"Error applying existing rules: {e}")
            return validation_result

    def _fallback_validation(self, matched_clauses, connectors):
        """Fallback validation if LLM parsing fails - data-driven approach"""
        total_clauses = len(matched_clauses)
        valid_clauses = 0
        detailed_analysis = []
        
        for clause in matched_clauses:
            clause_analysis = {
                "clause_id": clause.get("clause_id", "Unknown"),
                "clause_name": clause.get("clause_name", "Unknown"),
                "connector_id": clause.get("connector_id", "None"),
                "is_valid": True,  # Default to valid in fallback
                "reason": "Fallback validation - basic checks passed",
                "issues": [],
                "recommendations": []
            }
            
            # Basic validation checks based on actual data
            if not clause.get("connector_id"):
                clause_analysis["is_valid"] = False
                clause_analysis["reason"] = "No connector assigned"
                clause_analysis["issues"].append("Missing connector_id")
                clause_analysis["recommendations"].append("Assign a connector to this clause")
            elif not clause.get("matches") or len(clause.get("matches", [])) == 0:
                clause_analysis["is_valid"] = False
                clause_analysis["reason"] = "No extracted data available"
                clause_analysis["issues"].append("No clause text extracted")
                clause_analysis["recommendations"].append("Improve clause extraction to capture actual text")
            else:
                # Check if connector exists
                connector_id = clause.get("connector_id")
                connector = next((c for c in connectors if c.get("id") == connector_id), None)
                if not connector:
                    clause_analysis["is_valid"] = False
                    clause_analysis["reason"] = "Assigned connector not found"
                    clause_analysis["issues"].append(f"Connector {connector_id} not found")
                    clause_analysis["recommendations"].append("Verify connector configuration")
                else:
                    valid_clauses += 1
                
            detailed_analysis.append(clause_analysis)
        
        return {
            "overall_valid": valid_clauses == total_clauses,
            "total_clauses": total_clauses,
            "valid_clauses": valid_clauses,
            "invalid_clauses": total_clauses - valid_clauses,
            "detailed_analysis": detailed_analysis
        }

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
            
            # Extract matched_clauses from the uploaded structure
            if isinstance(downloaded_data, dict):
                matched_clauses = downloaded_data.get("matched_clauses", [])
                self.logger.info(f"Extracted {len(matched_clauses)} matched clauses from uploaded data")
            elif isinstance(downloaded_data, list):
                matched_clauses = downloaded_data
                self.logger.info(f"Using direct list of {len(matched_clauses)} matched clauses")
            else:
                self.logger.error(f"Unexpected data format: {type(downloaded_data)}")
                return []
            
            # Ensure it's a list
            if not isinstance(matched_clauses, list):
                self.logger.error(f"Expected list but got {type(matched_clauses)}: {matched_clauses}")
                return []
            
            self.logger.info(f"Successfully loaded {len(matched_clauses)} matched clauses from GCS")
            return matched_clauses
            
        except Exception as e:
            self.logger.error(f"Error loading matched clauses: {e}")
            return []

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
            
            from app.services.storage_service import StorageService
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
            import json
            parsed_data = json.loads(data)
            self.logger.info(f"Successfully parsed JSON from GCS")
            
            return parsed_data
            
        except Exception as e:
            self.logger.error(f"Error downloading from GCS {gcs_url}: {e}")
            return None
