from typing import List, Dict, Any, Optional
from app.crud import list_entities, get_entity, update_entity
from app.logger import get_logger, time_step
from app.services.vertexai_service import vertexai_service
import json
import time

logger = get_logger("service.pipeline_recommendation")

class PipelineRecommendationService:
    def __init__(self):
        # Cache for recommendations to avoid LLM calls
        self._recommendation_cache = {}
        self._connectors_cache = None
        self._cache_ttl = 300  # 5 minutes cache
        self._last_cache_update = 0
        
        self.available_agents = [
            {
                "id": "document_ai",
                "name": "Document AI Agent",
                "type": "document_processing",
                "description": "Extracts text and layout from documents using Google Document AI",
                "category": "extraction",
                "inputs": [{"name": "gcs_uri", "type": "string", "required": True}],
                "outputs": [{"name": "extracted_text", "type": "string"}, {"name": "layout_json", "type": "object"}],
                "configurable": False,
                "priority": 1
            },
            {
                "id": "clause_extraction",
                "name": "Clause Extraction Agent",
                "type": "clause_processing",
                "description": "Extracts specific clauses from contract text",
                "category": "extraction",
                "inputs": [{"name": "extracted_text", "type": "string", "required": True}],
                "outputs": [{"name": "matched_clauses", "type": "array"}],
                "configurable": True,
                "parameters": [
                    {"name": "clause_types", "type": "multiselect", "label": "Clause Types", "required": True},
                    {"name": "confidence_threshold", "type": "number", "label": "Confidence Threshold", "default_value": 0.8}
                ],
                "priority": 2
            },
            {
                "id": "validator",
                "name": "Validation Agent",
                "type": "validation",
                "description": "Validates extracted data against connector requirements",
                "category": "validation",
                "inputs": [{"name": "matched_clauses", "type": "array", "required": True}],
                "outputs": [{"name": "validation_results", "type": "object"}],
                "configurable": True,
                "parameters": [
                    {"name": "validation_rules", "type": "multiselect", "label": "Validation Rules", "required": False},
                    {"name": "strict_mode", "type": "boolean", "label": "Strict Mode", "default_value": False}
                ],
                "priority": 3
            },
            {
                "id": "orchestrator",
                "name": "Orchestrator Agent",
                "type": "orchestration",
                "description": "Orchestrates workflow execution and routing decisions",
                "category": "orchestration",
                "inputs": [{"name": "matched_clauses", "type": "array", "required": True}],
                "outputs": [{"name": "orchestration_decisions", "type": "object"}],
                "configurable": True,
                "parameters": [
                    {"name": "routing_strategy", "type": "select", "label": "Routing Strategy", "options": [
                        {"label": "Sequential", "value": "sequential"},
                        {"label": "Parallel", "value": "parallel"},
                        {"label": "Conditional", "value": "conditional"}
                    ]},
                    {"name": "timeout_seconds", "type": "number", "label": "Timeout (seconds)", "default_value": 300}
                ],
                "priority": 4
            },
            {
                "id": "contract_renewal",
                "name": "Contract Renewal Agent",
                "type": "renewal_processing",
                "description": "Handles contract renewal analysis and automation",
                "category": "renewal",
                "inputs": [{"name": "contract_data", "type": "object", "required": True}],
                "outputs": [{"name": "renewal_analysis", "type": "object"}],
                "configurable": True,
                "parameters": [
                    {"name": "auto_renewal", "type": "boolean", "label": "Auto Renewal", "default_value": False},
                    {"name": "notification_days", "type": "number", "label": "Notification Days", "default_value": 30}
                ],
                "priority": 5
            },
            {
                "id": "training",
                "name": "Training Agent",
                "type": "training",
                "description": "Trains models with validated contract data",
                "category": "ml",
                "inputs": [{"name": "validated_data", "type": "object", "required": True}],
                "outputs": [{"name": "training_results", "type": "object"}],
                "configurable": True,
                "parameters": [
                    {"name": "model_type", "type": "select", "label": "Model Type", "options": [
                        {"label": "Standard", "value": "standard"},
                        {"label": "Enhanced", "value": "enhanced"},
                        {"label": "Custom", "value": "custom"}
                    ]},
                    {"name": "epochs", "type": "number", "label": "Training Epochs", "default_value": 10}
                ],
                "priority": 7
            },
            {
                "id": "connector_mapper",
                "name": "Connector Mapper Agent",
                "type": "mapping",
                "description": "Maps extracted data to external system connectors",
                "category": "integration",
                "inputs": [{"name": "extracted_data", "type": "object", "required": True}],
                "outputs": [{"name": "mapped_connectors", "type": "array"}],
                "configurable": True,
                "parameters": [
                    {"name": "target_systems", "type": "multiselect", "label": "Target Systems", "required": True},
                    {"name": "mapping_strategy", "type": "select", "label": "Mapping Strategy", "options": [
                        {"label": "Automatic", "value": "automatic"},
                        {"label": "Manual", "value": "manual"},
                        {"label": "Hybrid", "value": "hybrid"}
                    ]}
                ],
                "priority": 6
            }
        ]

    def get_available_agents(self) -> List[Dict[str, Any]]:
        """Get list of available agents for pipeline building"""
        return self.available_agents

    def _get_connectors_cached(self) -> List[Dict[str, Any]]:
        """Get connectors with caching to avoid repeated DB calls"""
        current_time = time.time()
        
        # Refresh cache if it's too old
        if not self._connectors_cache or (current_time - self._last_cache_update) > self._cache_ttl:
            self._connectors_cache = list_entities("connectors") or []
            self._last_cache_update = current_time
        
        return self._connectors_cache

    def recommend_pipeline(self, contract_type: str, taxonomy_id: Optional[str] = None, 
                          contract_metadata: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """
        Recommend a pipeline based on contract type and taxonomy
        """
        try:
            with time_step(
                "pipeline_recommendation",
                "recommend_pipeline",
                logger=logger,
                extra={
                    "contract_type": contract_type,
                    "taxonomy_id": taxonomy_id,
                },
            ):
                # Create cache key
                cache_key = f"{contract_type}_{taxonomy_id}"

                # Check cache first
                if cache_key in self._recommendation_cache:
                    cached_result, cached_time = self._recommendation_cache[cache_key]
                    if time.time() - cached_time < self._cache_ttl:
                        logger.info("Returning cached recommendation for %s", cache_key)
                        return cached_result

                # Get taxonomy information if provided
                taxonomy_info = {}
                if taxonomy_id:
                    taxonomy = get_entity("taxonomies", taxonomy_id)
                    if taxonomy:
                        taxonomy_info = {
                            "name": taxonomy.get("name", ""),
                            "description": taxonomy.get("description", ""),
                            "clause_ids": taxonomy.get("clause_ids", []),
                        }

                # Use cached connectors (kept for potential future use, not used in current fast path)
                _ = self._get_connectors_cached()

                # SKIP LLM call for performance - use intelligent default based on contract type and taxonomy
                # This reduces latency from 7+ seconds to <100ms
                recommendation = self._get_default_pipeline(contract_type)

                # Enhance with taxonomy-specific adjustments
                if taxonomy_info:
                    taxonomy_name = taxonomy_info.get("name", "").lower()
                    if "service" in taxonomy_name or "maintenance" in taxonomy_name:
                        # Add renewal agent for service contracts
                        if not any(
                            agent["agent_id"] == "contract_renewal"
                            for agent in recommendation["recommended_agents"]
                        ):
                            recommendation["recommended_agents"].append(
                                {
                                    "agent_id": "contract_renewal",
                                    "agent_name": "Contract Renewal Agent",
                                    "sequence_order": len(recommendation["recommended_agents"]) + 1,
                                    "configuration": {
                                        "auto_renewal": False,
                                        "notification_days": 30,
                                    },
                                    "reasoning": "Service contracts typically require renewal tracking",
                                }
                            )

                # Cache the result
                self._recommendation_cache[cache_key] = (recommendation, time.time())

                return recommendation

        except Exception as e:
            logger.error(f"Pipeline recommendation failed: {e}")
            return self._get_default_pipeline(contract_type)

    def _build_recommendation_prompt(self, contract_type: str, taxonomy_info: Dict[str, Any], 
                                   contract_metadata: Dict[str, Any], connectors: List[Dict[str, Any]]) -> str:
        """Build LLM prompt for pipeline recommendation"""
        
        available_agents_info = json.dumps(self.available_agents, indent=2)
        connectors_info = json.dumps(connectors[:5], indent=2) if connectors else "[]"
        
        prompt = f"""
You are an AI pipeline recommendation specialist. Your task is to recommend an optimal agent pipeline for processing a {contract_type} contract.

CONTRACT INFORMATION:
- Type: {contract_type}
- Taxonomy: {taxonomy_info.get('name', 'Not specified')}
- Taxonomy Description: {taxonomy_info.get('description', 'Not specified')}
- Available Clauses: {len(taxonomy_info.get('clause_ids', []))} clauses
- Contract Metadata: {json.dumps(contract_metadata or {}, indent=2)}

AVAILABLE AGENTS:
{available_agents_info}

AVAILABLE CONNECTORS:
{connectors_info}

RECOMMENDATION CRITERIA:
1. Select agents that are most relevant for the contract type
2. Ensure proper sequence (extraction → processing → validation → orchestration)
3. Include renewal agent if contract type suggests renewal capabilities
4. Consider taxonomy-specific requirements
5. Optimize for the specific contract characteristics

OUTPUT FORMAT:
Return a JSON object with this structure:
{{
    "recommended_agents": [
        {{
            "agent_id": "string",
            "agent_name": "string",
            "sequence_order": number,
            "configuration": {{
                "parameter_name": "value"
            }},
            "reasoning": "string"
        }}
    ],
    "pipeline_name": "string",
    "pipeline_description": "string",
    "estimated_duration": "string",
    "confidence_score": number,
    "alternative_agents": [
        {{
            "agent_id": "string",
            "agent_name": "string",
            "reason": "string"
        }}
    ]
}}

IMPORTANT:
- Always start with document_ai agent
- Include clause_extraction for most contract types
- Add validator for quality assurance
- Include orchestrator for workflow management
- Only include contract_renewal for renewable contract types
- Set sequence_order starting from 1
- Provide clear reasoning for each agent selection
"""

        return prompt

    def _parse_recommendation_response(self, response: str) -> Optional[Dict[str, Any]]:
        """Parse LLM recommendation response"""
        try:
            # Extract JSON from response
            start_idx = response.find('{')
            end_idx = response.rfind('}') + 1
            
            if start_idx == -1 or end_idx == 0:
                return None
                
            json_str = response[start_idx:end_idx]
            recommendation = json.loads(json_str)
            
            # Validate required fields
            if "recommended_agents" not in recommendation:
                return None
                
            return recommendation
            
        except Exception as e:
            logger.error(f"Failed to parse recommendation response: {e}")
            return None

    def _get_default_pipeline(self, contract_type: str) -> Dict[str, Any]:
        """Get default pipeline for contract type"""
        default_agents = [
            {
                "agent_id": "document_ai",
                "agent_name": "Document AI Agent",
                "sequence_order": 1,
                "configuration": {},
                "reasoning": "Essential for document processing and text extraction"
            },
            {
                "agent_id": "clause_extraction",
                "agent_name": "Clause Extraction Agent",
                "sequence_order": 2,
                "configuration": {
                    "confidence_threshold": 0.8
                },
                "reasoning": "Extracts relevant clauses from contract text"
            },
            {
                "agent_id": "validator",
                "agent_name": "Validation Agent",
                "sequence_order": 3,
                "configuration": {
                    "strict_mode": False
                },
                "reasoning": "Validates extracted data quality"
            },
            {
                "agent_id": "orchestrator",
                "agent_name": "Orchestrator Agent",
                "sequence_order": 4,
                "configuration": {
                    "routing_strategy": "sequential"
                },
                "reasoning": "Orchestrates workflow execution"
            }
        ]
        
        # Add renewal agent for certain contract types
        if contract_type.lower() in ['service', 'maintenance', 'subscription', 'license']:
            default_agents.append({
                "agent_id": "contract_renewal",
                "agent_name": "Contract Renewal Agent",
                "sequence_order": 5,
                "configuration": {
                    "auto_renewal": False,
                    "notification_days": 30
                },
                "reasoning": "Handles renewal analysis for renewable contracts"
            })
        
        return {
            "recommended_agents": default_agents,
            "pipeline_name": f"{contract_type.title()} Processing Pipeline",
            "pipeline_description": f"Standard pipeline for processing {contract_type} contracts",
            "estimated_duration": "5-10 minutes",
            "confidence_score": 0.8,
            "alternative_agents": []
        }

    def create_custom_agent(self, agent_definition: Dict[str, Any]) -> Dict[str, Any]:
        """Create a new custom agent"""
        try:
            # Validate agent definition
            required_fields = ["name", "type", "description", "category", "inputs", "outputs"]
            for field in required_fields:
                if field not in agent_definition:
                    raise ValueError(f"Missing required field: {field}")
            
            # Generate unique ID
            agent_id = f"custom_{agent_definition['name'].lower().replace(' ', '_')}_{len(self.available_agents)}"
            
            # Check for duplicates by name (case-insensitive)
            name_lower = agent_definition['name'].lower().strip()
            for existing_agent in self.available_agents:
                if existing_agent.get('name', '').lower().strip() == name_lower:
                    raise ValueError(f"Agent with name '{agent_definition['name']}' already exists in the agent pool. No duplicates allowed.")
            
            # Also check by ID if provided
            if "id" in agent_definition:
                for existing_agent in self.available_agents:
                    if existing_agent.get('id') == agent_definition["id"]:
                        raise ValueError(f"Agent with ID '{agent_definition['id']}' already exists in the agent pool. No duplicates allowed.")
            
            agent_definition["id"] = agent_id
            agent_definition["configurable"] = agent_definition.get("configurable", True)
            agent_definition["priority"] = agent_definition.get("priority", 10)
            
            # Add to available agents
            self.available_agents.append(agent_definition)
            
            logger.info(f"Created custom agent: {agent_id}")
            return agent_definition
            
        except Exception as e:
            logger.error(f"Failed to create custom agent: {e}")
            raise

    def get_agent_templates(self) -> List[Dict[str, Any]]:
        """Get templates for creating new agents"""
        return [
            {
                "name": "Data Extraction Agent",
                "type": "data_extraction",
                "description": "Extracts specific data fields from documents",
                "category": "extraction",
                "inputs": [{"name": "document", "type": "string", "required": True}],
                "outputs": [{"name": "extracted_data", "type": "object"}],
                "parameters": [
                    {"name": "extraction_fields", "type": "multiselect", "label": "Fields to Extract", "required": True},
                    {"name": "confidence_threshold", "type": "number", "label": "Confidence Threshold", "default_value": 0.8}
                ]
            },
            {
                "name": "Compliance Checker Agent",
                "type": "compliance",
                "description": "Checks contract compliance against regulations",
                "category": "validation",
                "inputs": [{"name": "contract_data", "type": "object", "required": True}],
                "outputs": [{"name": "compliance_report", "type": "object"}],
                "parameters": [
                    {"name": "regulations", "type": "multiselect", "label": "Regulations to Check", "required": True},
                    {"name": "strict_mode", "type": "boolean", "label": "Strict Mode", "default_value": True}
                ]
            },
            {
                "name": "Risk Assessment Agent",
                "type": "risk_assessment",
                "description": "Assesses contract risk factors",
                "category": "analysis",
                "inputs": [{"name": "contract_data", "type": "object", "required": True}],
                "outputs": [{"name": "risk_assessment", "type": "object"}],
                "parameters": [
                    {"name": "risk_factors", "type": "multiselect", "label": "Risk Factors", "required": True},
                    {"name": "risk_threshold", "type": "number", "label": "Risk Threshold", "default_value": 0.7}
                ]
            }
        ]

    def recommend_connector_for_clause(self, clause: Dict[str, Any]) -> Dict[str, Any]:
        """
        Backwards‑compatible wrapper around the new batch API.
        Uses the first (and only) element in the batch result.
        """
        results = self.recommend_connectors_for_clauses([clause])
        return results.get(str(clause.get("id")) or clause.get("id") or clause.get("name")) or {
            "clause_id": clause.get("id"),
            "clause_name": clause.get("name"),
            "recommendations": [],
        }

    def recommend_connectors_for_clauses(self, clauses: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        AI-based connector recommendation for **multiple** clauses at once.
        Bundles all clauses and connectors into a single LLM call for performance.

        Returns a mapping:
        {
          "<clause_id>": { ...single-clause recommendation structure... },
          ...
        }
        """
        try:
            if not clauses:
                return {}

            # Get all available connectors once
            connectors = list_entities("connectors") or []
            active_connectors = [c for c in connectors if c.get("status", "active") == "active"]
            
            # Exclude DocuSign from recommendations (it's mandatory, not recommended)
            active_connectors = [c for c in active_connectors if c.get("id", "").lower() not in ["docusign_connector", "docusign"]]

            if not active_connectors:
                return {
                    str(clause.get("id")): {
                        "clause_id": clause.get("id"),
                        "clause_name": clause.get("name"),
                        "recommendations": [],
                        "message": "No active connectors available for recommendation",
                    }
                    for clause in clauses
                }

            # Prepare compact views of clauses and connectors
            clauses_info = []
            for clause in clauses:
                clauses_info.append(
                    {
                        "id": clause.get("id"),
                        "name": clause.get("name"),
                        "description": clause.get("description", ""),
                        "content_type": clause.get("content_type", ""),
                    }
                )

            connectors_info = []
            for conn in active_connectors:
                connectors_info.append(
                    {
                        "id": conn.get("id"),
                        "name": conn.get("name"),
                        "description": conn.get("description", ""),
                        "type": conn.get("type", ""),
                        "operations": conn.get("operations", []),
                        "endpoint": conn.get("endpoint", ""),
                    }
                )

            prompt = f"""You are an AI system integration expert. Analyze the following clauses and recommend the best matching connectors from the available options.

CLAUSES:
{json.dumps(clauses_info, indent=2)}

AVAILABLE CONNECTORS:
{json.dumps(connectors_info, indent=2)}

TASK:
1. For EACH clause, match it to the most appropriate connector(s) based on:
   - Semantic similarity
   - Functional compatibility
   - Operation capabilities
   - Integration requirements
2. Rank recommendations by relevance and confidence
3. Provide concise reasoning for each recommendation

OUTPUT FORMAT:
Return a JSON object with this structure:
{{
  "per_clause_recommendations": [
    {{
      "clause_id": "<id from input>",
      "clause_name": "string",
      "recommendations": [
        {{
          "connector_id": "string",
          "connector_name": "string",
          "confidence_score": 0.0-1.0,
          "match_reason": "string",
          "compatibility_analysis": "string",
          "suggested_operation": "string",
          "field_mapping_suggestions": {{"clause_field": "connector_field"}}
        }}
      ]
    }}
  ]
}}

Return ONLY valid JSON, no additional text.
"""
            logger.info(
                f"Generating batched connector recommendations for {len(clauses)} clause(s)"
            )
            response_text = vertexai_service.generate_text(prompt)

            # Parse JSON response
            try:
                if "```json" in response_text:
                    start = response_text.find("```json") + 7
                    end = response_text.find("```", start)
                    response_text = response_text[start:end].strip()
                elif "```" in response_text:
                    start = response_text.find("```") + 3
                    end = response_text.find("```", start)
                    response_text = response_text[start:end].strip()

                if "{" in response_text:
                    start = response_text.find("{")
                    end = response_text.rfind("}") + 1
                    response_text = response_text[start:end]

                parsed = json.loads(response_text)
                per_clause = parsed.get("per_clause_recommendations", [])

                valid_connector_ids = {c.get("id") for c in active_connectors}
                result: Dict[str, Any] = {}
                for clause_rec in per_clause:
                    cid = clause_rec.get("clause_id")
                    if not cid:
                        continue
                    recs = clause_rec.get("recommendations", [])
                    # Filter out DocuSign from recommendations (it's mandatory, not recommended)
                    filtered_recs = [
                        rec for rec in recs 
                        if rec.get("connector_id") in valid_connector_ids 
                        and rec.get("connector_id", "").lower() not in ["docusign_connector", "docusign"]
                    ]
                    clause_rec["recommendations"] = filtered_recs
                    result[str(cid)] = clause_rec

                logger.info(
                    f"Generated batched connector recommendations for {len(result)} clause(s)"
                )
                return result

            except json.JSONDecodeError as e:
                logger.error(f"Failed to parse AI batch recommendation response: {e}")
                logger.error(f"Response text: {response_text[:500]}")
                # Fallback: empty recommendations for all clauses
                return {
                    str(clause.get("id")): {
                        "clause_id": clause.get("id"),
                        "clause_name": clause.get("name"),
                        "recommendations": [],
                        "error": f"Failed to parse AI recommendation: {str(e)}",
                    }
                    for clause in clauses
                }

        except Exception as e:
            logger.error(
                f"Error generating batched connector recommendations: {e}", exc_info=True
            )
            return {
                str(clause.get("id")): {
                    "clause_id": clause.get("id"),
                    "clause_name": clause.get("name"),
                    "recommendations": [],
                    "error": str(e),
                }
                for clause in clauses
            }

    async def approve_connector_mapping(self, clause_id: str, connector_id: str, mapping_config: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Approve and establish connector mapping for a clause"""
        try:
            # Get clause and connector
            clause = get_entity("clauses", clause_id)
            if not clause:
                raise ValueError(f"Clause {clause_id} not found")
            
            connector = get_entity("connectors", connector_id)
            if not connector:
                raise ValueError(f"Connector {connector_id} not found")
            
            # Update clause with connector mapping
            clause["connector_id"] = connector_id
            clause["redirect_to_system"] = True
            
            # Apply mapping configuration if provided
            if mapping_config:
                if "field_mappings" in mapping_config:
                    if "mapping_rules" not in clause:
                        clause["mapping_rules"] = {}
                    clause["mapping_rules"]["field_mapping"] = mapping_config["field_mappings"]
                
                if "operation" in mapping_config:
                    if "mapping_rules" not in clause:
                        clause["mapping_rules"] = {}
                    clause["mapping_rules"]["operation"] = mapping_config["operation"]
            
            # Save updated clause
            await update_entity("clauses", clause_id, clause)
            
            logger.info(f"Established connector mapping: clause {clause_id} -> connector {connector_id}")
            
            return {
                "success": True,
                "clause_id": clause_id,
                "connector_id": connector_id,
                "message": f"Connector mapping established: {clause.get('name')} -> {connector.get('name')}"
            }
            
        except Exception as e:
            logger.error(f"Error approving connector mapping: {e}", exc_info=True)
            raise

# Global service instance
pipeline_recommendation_service = PipelineRecommendationService()
