from .base_agent import BaseAgent
from app.crud import list_entities
from app.services.vertexai_service import vertexai_service
from app.services.hil_service import hil_service


class CustomValidatorAgent(BaseAgent):
    def __init__(self):
        super().__init__("custom_validator")
        self.success_criteria = {
            "compliance_verified": True,
            "issues_identified": True,
            "validation_complete": True
        }

    def create_llm_validation_prompt(self, matched_clauses, connectors, custom_rules, contract_id=None):
        """Create LLM prompt for data-driven validation using custom rules"""
        base_prompt = f"""
You are a contract validation specialist using CUSTOM VALIDATION RULES. Your task is to validate whether the EXTRACTED DATA from each clause can satisfy the connector's schema requirements using custom business rules.

CONTRACT CLAUSES TO VALIDATE:
{self._format_clauses_for_validation(matched_clauses)}

AVAILABLE CONNECTORS:
{self._format_connectors_for_validation(connectors)}

CUSTOM VALIDATION RULES:
{self._format_custom_rules_for_validation(custom_rules)}

VALIDATION TASK:
1. For each clause, check if the EXTRACTED DATA can populate the connector's required fields
2. Validate that the actual clause content contains the data needed for connector operations
3. Check if required fields can be extracted or derived from the clause text
4. Identify specific missing data points that would cause connector failures
5. Determine if the clause can be successfully processed by the assigned connector
6. Apply custom business rules specific to this organization

VALIDATION CRITERIA:
- Focus on ACTUAL EXTRACTED DATA, not semantic assumptions
- Check if clause content contains the data needed for connector operations
- Validate that required fields can be populated from the clause text
- Identify specific missing data points that would cause failures
- Apply custom business rules and organizational policies

SPECIAL VALIDATION FOR INTERNAL CONNECTORS:
- For internal connectors (endpoint starting with "internal://"): Validate that the service-specific requirements are met
- Internal connector failures are CRITICAL and should cause overall validation failure

CUSTOM RULE VALIDATION:
- Apply each custom rule based on its conditions and severity
- Critical rules that fail should mark the clause as invalid
- Warning rules should add recommendations but not fail validation
- Consider rule applicability based on connector_id, taxonomy_type, etc.

IMPORTANT: Do NOT make assumptions about whether a clause "should" work with a connector. 
Instead, validate if the ACTUAL EXTRACTED DATA can satisfy the connector's requirements AND custom rules.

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
                "recommendations": ["string (how to extract missing data)"],
                "custom_rule_violations": ["string (custom rules that failed)"]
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

    def _format_custom_rules_for_validation(self, custom_rules):
        """Format custom rules for LLM validation"""
        formatted_rules = []
        for rule in custom_rules:
            if not rule.get("enabled", True):
                continue
                
            formatted_rule = {
                "rule_id": rule.get("id", "Unknown"),
                "rule_name": rule.get("name", "Unknown"),
                "description": rule.get("description", ""),
                "severity": rule.get("severity", "warning"),
                "applies_to": rule.get("applies_to", {}),
                "conditions": rule.get("conditions", [])
            }
            formatted_rules.append(formatted_rule)
        
        return formatted_rules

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
        """Execute validation using custom rules from database"""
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
        
        # Get custom validation rules
        custom_rules = list_entities('validation_rules') or []
        if not custom_rules:
            self.logger.warning("No custom validation rules found, falling back to basic validation")
            validation_result = self._fallback_validation(matched_clauses, connectors)
        else:
            # Create LLM validation prompt with custom rules
            validation_prompt = self.create_llm_validation_prompt(
                matched_clauses, 
                connectors, 
                custom_rules,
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
            
            # Apply custom validation rules (post-processing)
            validation_result = self._apply_custom_rules(validation_result, matched_clauses, custom_rules)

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
            if analysis.get("custom_rule_violations"):
                error_msg += f" | Custom Rule Violations: {', '.join(analysis['custom_rule_violations'])}"
            specific_errors.append(error_msg)
        
        # Add non-critical failures as warnings
        warnings = []
        for analysis in non_critical_failures:
            warning_msg = f"Clause '{analysis.get('clause_name', 'Unknown')}': {analysis.get('reason', 'No connector assigned')}"
            if analysis.get("recommendations"):
                warning_msg += f" | Recommendations: {', '.join(analysis['recommendations'])}"
            if analysis.get("custom_rule_violations"):
                warning_msg += f" | Custom Rule Violations: {', '.join(analysis['custom_rule_violations'])}"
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
            "validator_type": "custom_rules",
            "custom_rules_applied": len(custom_rules)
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

    def _apply_custom_rules(self, validation_result, matched_clauses, rules):
        """Apply custom rules defined via CRUD to adjust validation_result."""
        try:
            detailed = validation_result.get("detailed_analysis", [])
            # Map clauses by id and by name for quick access
            clause_by_id = {}
            clause_by_name = {}
            for clause in matched_clauses:
                cid = clause.get("clause_id") or clause.get("id") or clause.get("name")
                if cid:
                    clause_by_id[str(cid)] = clause
                cname = clause.get("clause_name") or clause.get("name")
                if cname:
                    clause_by_name[str(cname).lower()] = clause

            for rule in rules:
                if not rule.get("enabled", True):
                    continue
                severity = rule.get("severity", "warning")
                applies_to = rule.get("applies_to", {}) or {}
                conditions = rule.get("conditions", []) or []

                for analysis in detailed:
                    cid = analysis.get("clause_id")
                    cname = (analysis.get("clause_name") or "").lower()
                    clause = clause_by_id.get(str(cid)) or clause_by_name.get(cname) or {}

                    # Filter: applies_to taxonomy_type / connector_id if provided
                    if applies_to.get("connector_id") and applies_to["connector_id"] != analysis.get("connector_id"):
                        continue
                    # Additional filters can be added here, e.g., taxonomy_type via state if available

                    # Evaluate conditions
                    if self._all_conditions_pass(clause, analysis, conditions):
                        # If rule triggers, mark as invalid (for critical) or add warning (for warning)
                        if severity == "critical":
                            analysis["is_valid"] = False
                            reason = analysis.get("reason", "")
                            analysis["reason"] = (reason + "; " if reason else "") + f"Rule '{rule.get('name')}' violation"
                            issues = analysis.get("issues", [])
                            issues.append(rule.get("description", "Custom rule violation"))
                            analysis["issues"] = issues
                            
                            # Add custom rule violation tracking
                            violations = analysis.get("custom_rule_violations", [])
                            violations.append(f"{rule.get('name')}: {rule.get('description', 'Custom rule violation')}")
                            analysis["custom_rule_violations"] = violations
                        else:
                            recs = analysis.get("recommendations", [])
                            recs.append(rule.get("description", "Custom rule advisory"))
                            analysis["recommendations"] = recs
                            
                            # Add custom rule violation tracking for warnings too
                            violations = analysis.get("custom_rule_violations", [])
                            violations.append(f"{rule.get('name')}: {rule.get('description', 'Custom rule advisory')}")
                            analysis["custom_rule_violations"] = violations

            # Recompute overall validity
            total = len(detailed)
            invalid = len([a for a in detailed if not a.get("is_valid", True)])
            validation_result["overall_valid"] = invalid == 0 and validation_result.get("overall_valid", False)
            validation_result["invalid_clauses"] = invalid
            validation_result["total_clauses"] = total
            return validation_result
        except Exception as e:
            self.logger.error(f"Error applying custom rules: {e}")
            return validation_result

    def _all_conditions_pass(self, clause, analysis, conditions):
        """Evaluate rule conditions for a clause/analysis."""
        try:
            for cond in conditions:
                ctype = cond.get("type")
                field = cond.get("field")
                value = cond.get("value") or ""

                # Resolve field value
                field_value = ""
                if field == "clause_text":
                    # Prefer concatenated matches text, else clause_value
                    if clause.get("matches") and isinstance(clause.get("matches"), list):
                        try:
                            field_value = " ".join([str(m.get("value", "")) for m in clause.get("matches", [])])
                        except Exception:
                            field_value = ""
                    if not field_value:
                        field_value = (clause.get("clause_value") or "")
                elif field.startswith("extracted_data."):
                    key = field.split(".", 1)[1]
                    data = clause.get("extracted_data") or clause.get("clause_value") or {}
                    if isinstance(data, dict):
                        field_value = str(data.get(key, ""))
                    else:
                        field_value = str(data)

                # Condition checks
                if ctype == "contains_text":
                    if value.lower() not in str(field_value).lower():
                        return False
                elif ctype == "regex_match":
                    import re
                    if not re.search(value, str(field_value)):
                        return False
                elif ctype == "required_field_present":
                    if not field_value:
                        return False

            return True
        except Exception as e:
            self.logger.error(f"Error evaluating rule conditions: {e}")
            return False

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
                "recommendations": [],
                "custom_rule_violations": []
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
