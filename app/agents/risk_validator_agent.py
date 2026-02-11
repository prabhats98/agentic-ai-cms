"""
Risk Validator Agent - Created dynamically from prompts
Validates contracts against risk policies
"""
from .base_agent import BaseAgent
from app.services.vertexai_service import vertexai_service
from app.services.rag_service import rag_service
from app.crud import get_contract_extracted_clauses
from typing import Dict, Any, List


class RiskValidatorAgent(BaseAgent):
    """Agent that validates contracts for risk factors"""
    
    def __init__(self, config: Dict[str, Any] = None):
        super().__init__("risk_validator")
        self.config = config or {}
        self.success_criteria = {
            "risk_assessed": True,
            "validation_complete": True
        }
    
    def execute(self, state: Dict[str, Any]) -> Dict[str, Any]:
        """Execute risk validation"""
        contract_id = state.get("contract_id")
        if not contract_id:
            return {
                "status": "failed",
                "error": "contract_id required",
                "risk_assessed": False,
                "validation_complete": False
            }
        
        # Get contract clauses
        extracted_clauses = get_contract_extracted_clauses(contract_id)
        
        # Build risk assessment prompt
        risk_prompt = self._build_risk_prompt(state, extracted_clauses)
        
        # Use LLM for risk analysis
        llm_response = vertexai_service.generate_text(risk_prompt)
        
        # Parse and structure response
        risk_result = self._parse_risk_response(llm_response)
        
        # Use RAG to find similar risky contracts
        if self.config.get("use_rag", True):
            similar_risks = self._find_similar_risks(risk_result)
            risk_result["similar_contracts"] = similar_risks
        
        result = {
            "risk_assessed": True,
            "validation_complete": True,
            "risk_score": risk_result.get("risk_score", 0.5),
            "risk_level": risk_result.get("risk_level", "medium"),
            "flagged_clauses": risk_result.get("flagged_clauses", []),
            "recommendations": risk_result.get("recommendations", []),
            "status": "completed" if risk_result.get("risk_score", 0.5) < 0.7 else "warning"
        }
        
        agent_events = list(getattr(state, "agent_events", []))
        agent_events.append({
            "agent": self.name,
            "status": result["status"],
            "result": result
        })
        
        self.log_execution(state, result)
        self.persist_state(contract_id, self.name, result["status"], result, agent_events)
        
        return state.copy(update={**result, "agent_events": agent_events})
    
    def _build_risk_prompt(self, state: Dict[str, Any], clauses: Any) -> str:
        """Build LLM prompt for risk assessment"""
        return f"""
Analyze this contract for risk factors and provide a risk assessment.

CONTRACT ID: {state.get("contract_id")}
CONTRACT TYPE: {state.get("taxonomy_type", "Unknown")}

CLauses to analyze:
{self._format_clauses_for_risk(clauses)}

RISK ASSESSMENT TASK:
1. Score overall contract risk (0-1, where 1 is highest risk)
2. Identify high-risk clauses
3. Flag policy deviations
4. Provide recommendations

OUTPUT FORMAT:
{{
    "risk_score": 0.0-1.0,
    "risk_level": "low|medium|high|critical",
    "flagged_clauses": [
        {{
            "clause_id": "string",
            "reason": "string",
            "severity": "low|medium|high"
        }}
    ],
    "recommendations": ["string"]
}}
"""
    
    def _format_clauses_for_risk(self, clauses: Any) -> str:
        """Format clauses for risk analysis"""
        if not clauses:
            return "No clauses available"
        
        formatted = []
        if isinstance(clauses, dict) and "clauses" in clauses:
            clause_list = clauses["clauses"]
        elif isinstance(clauses, list):
            clause_list = clauses
        else:
            return "Invalid clause format"
        
        for clause in clause_list[:10]:  # Limit to first 10
            formatted.append(f"- {clause.get('clause_name', 'Unknown')}: {clause.get('clause_value', '')[:200]}")
        
        return "\n".join(formatted)
    
    def _parse_risk_response(self, response: str) -> Dict[str, Any]:
        """Parse LLM risk assessment response"""
        try:
            import json
            if "```json" in response:
                json_start = response.find("```json") + 7
                json_end = response.find("```", json_start)
                json_str = response[json_start:json_end].strip()
            elif "{" in response and "}" in response:
                start = response.find("{")
                end = response.rfind("}") + 1
                json_str = response[start:end]
            else:
                # Fallback
                return {
                    "risk_score": 0.5,
                    "risk_level": "medium",
                    "flagged_clauses": [],
                    "recommendations": ["Manual review recommended"]
                }
            
            return json.loads(json_str)
        except Exception as e:
            self.logger.error(f"Failed to parse risk response: {e}")
            return {
                "risk_score": 0.5,
                "risk_level": "medium",
                "flagged_clauses": [],
                "recommendations": ["Parse error - manual review needed"]
            }
    
    def _find_similar_risks(self, risk_result: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Use RAG to find similar risky contracts"""
        try:
            query = f"high risk contracts with {risk_result.get('risk_level', 'medium')} risk score"
            results = rag_service.search_global_index(query, top_k=3)
            return results if results else []
        except Exception as e:
            self.logger.warning(f"RAG search failed: {e}")
            return []

