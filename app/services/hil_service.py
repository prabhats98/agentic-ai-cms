from app.models import get_firestore_client
from typing import Dict, Any, Optional, List
from app.logger import get_logger
from datetime import datetime

logger = get_logger("hil_service")

class HILService:
    def __init__(self):
        self.db = get_firestore_client()
    
    def get_hil_review(self, contract_id: str) -> Optional[Dict[str, Any]]:
        """Get HIL review data for a contract"""
        try:
            hil_ref = self.db.collection('hil_reviews').document(contract_id)
            hil_doc = hil_ref.get()
            
            if not hil_doc.exists:
                return None
            
            return hil_doc.to_dict()
        except Exception as e:
            logger.error(f"Error getting HIL review for {contract_id}: {e}")
            return None
    
    def save_hil_review(self, contract_id: str, agent_comments: str, connector_mappings: Dict[str, str] = None, connector_recommendations: Dict[str, Any] = None) -> bool:
        """Save HIL review with agent comments and optional connector mappings"""
        try:
            hil_data = {
                "contract_id": contract_id,
                "agent_comments": agent_comments,
                "timestamp": datetime.utcnow().isoformat(),
                "status": "ready_for_resume"  # Immediate resume trigger
            }
            
            # Add connector mappings if provided
            if connector_mappings:
                hil_data["connector_mappings"] = connector_mappings
                logger.info(f"Saved {len(connector_mappings)} connector mappings for contract {contract_id}")
            
            # Add connector recommendations if provided (for reference)
            # Firestore has limitations on nested data, so we'll store it as a JSON string if it's too complex
            if connector_recommendations:
                try:
                    # Try to store directly first
                    hil_data["connector_recommendations"] = connector_recommendations
                except Exception as e:
                    logger.warning(f"Could not store connector_recommendations directly, converting to JSON string: {e}")
                    import json
                    hil_data["connector_recommendations_json"] = json.dumps(connector_recommendations)
            
            hil_ref = self.db.collection('hil_reviews').document(contract_id)
            hil_ref.set(hil_data)
            logger.info(f"Successfully saved HIL review for contract {contract_id}")
            return True
        except Exception as e:
            import traceback
            error_trace = traceback.format_exc()
            logger.error(f"Error saving HIL review for {contract_id}: {e}")
            logger.error(f"Traceback: {error_trace}")
            return False
    
    def update_hil_status(self, contract_id: str, status: str, additional_data: Dict[str, Any] = None) -> bool:
        """Update HIL review status"""
        try:
            hil_ref = self.db.collection('hil_reviews').document(contract_id)
            hil_doc = hil_ref.get()
            
            if not hil_doc.exists:
                return False
            
            hil_data = hil_doc.to_dict()
            hil_data["status"] = status
            hil_data["updated_timestamp"] = datetime.utcnow().isoformat()
            
            if additional_data:
                hil_data.update(additional_data)
            
            hil_ref.set(hil_data)
            return True
        except Exception as e:
            logger.error(f"Error updating HIL status for {contract_id}: {e}")
            return False
    
    def is_hil_ready_for_resume(self, contract_id: str) -> bool:
        """Check if HIL is ready to resume workflow"""
        try:
            hil_data = self.get_hil_review(contract_id)
            return hil_data is not None and hil_data.get("status") == "ready_for_resume"
        except Exception as e:
            logger.error(f"Error checking HIL resume readiness for {contract_id}: {e}")
            return False
    
    def create_enhanced_llm_prompt(self, base_prompt: str, contract_id: str, clause_id: str = None) -> str:
        """Create enhanced LLM prompt with HIL agent comments"""
        try:
            hil_data = self.get_hil_review(contract_id)
            if not hil_data:
                return base_prompt
            
            agent_comments = hil_data.get("agent_comments", "")
            if not agent_comments:
                return base_prompt
            
            # Simple enhancement with agent comments
            enhanced_prompt = f"{base_prompt}\n\nHUMAN AGENT COMMENTS:\n{agent_comments}\n\nUse these human insights to improve your analysis and decision-making."
            
            return enhanced_prompt
        except Exception as e:
            logger.error(f"Error creating enhanced LLM prompt: {e}")
            return base_prompt
    
    def mark_hil_applied(self, contract_id: str, agent_name: str) -> bool:
        """Mark HIL as applied and ready for next step"""
        try:
            hil_data = self.get_hil_review(contract_id)
            if not hil_data:
                return False
            
            hil_data["status"] = "applied"
            hil_data["applied_by_agent"] = agent_name
            hil_data["applied_timestamp"] = datetime.utcnow().isoformat()
            
            hil_ref = self.db.collection('hil_reviews').document(contract_id)
            hil_ref.set(hil_data)
            return True
        except Exception as e:
            logger.error(f"Error marking HIL as applied for {contract_id}: {e}")
            return False
    
    def reset_hil_for_next_agent(self, contract_id: str) -> bool:
        """Reset HIL status for the next agent in workflow"""
        try:
            hil_data = self.get_hil_review(contract_id)
            if not hil_data:
                return False
            
            hil_data["status"] = "ready_for_resume"
            hil_data["reset_timestamp"] = datetime.utcnow().isoformat()
            
            hil_ref = self.db.collection('hil_reviews').document(contract_id)
            hil_ref.set(hil_data)
            return True
        except Exception as e:
            logger.error(f"Error resetting HIL for next agent for {contract_id}: {e}")
            return False

# Global HIL service instance
hil_service = HILService() 