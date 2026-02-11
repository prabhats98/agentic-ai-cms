from .base_agent import BaseAgent
from app.crud import get_contract_extracted_clauses
from app.services.vertexai_service import vertexai_service
from app.services.rag_service import rag_service
import logging
import json
from datetime import datetime

logger = logging.getLogger("TrainingAgent")

class TrainingAgent(BaseAgent):
    def __init__(self):
        super().__init__("training")
        self.success_criteria = {"clauses_vectorized": True}

    def execute(self, state):
        logger.info(f"[TrainingAgent] Starting training for contract {state.contract_id}")
        try:
            # 1. Get extracted clauses from the contract
            contract_clauses = get_contract_extracted_clauses(state.contract_id)
            if not contract_clauses:
                logger.warning(f"[TrainingAgent] No extracted clauses found for contract {state.contract_id}")
                result = self._create_result(
                    status="skipped",
                    message="No extracted clauses found for training",
                    contract_id=state.contract_id
                )
                # Persist as a completed step (skipped but not an error)
                agent_events = list(getattr(state, "agent_events", []))
                agent_events.append({
                    "agent": self.__class__.__name__,
                    "status": "completed",
                    "result": result
                })
                self.log_execution(state, result)
                self.persist_state(state.contract_id, self.name, "completed", {**result}, agent_events)
                return state.copy(update={**result, "agent_events": agent_events})

            clauses = contract_clauses.get("clauses", [])
            logger.info(f"[TrainingAgent] Found {len(clauses)} clauses to add to global FAISS index")

            # 2. Add contract clauses to global FAISS index
            success = rag_service.add_contract_to_global_index(state.contract_id)
            
            if not success:
                logger.error("[TrainingAgent] Failed to add contract to global FAISS index")
                return self._create_result(
                    status="failed",
                    message="Failed to add contract to global FAISS index",
                    contract_id=state.contract_id
                )

            # 3. Get global index stats
            stats = rag_service.get_global_index_stats()
            
            logger.info(f"[TrainingAgent] Successfully added {len(clauses)} clauses to global FAISS index")
            logger.info(f"[TrainingAgent] Global index stats: {stats}")

            result = self._create_result(
                status="success",
                message=f"Successfully added {len(clauses)} clauses to global FAISS index",
                contract_id=state.contract_id,
                clauses_vectorized=len(clauses),
                global_index_stats=stats
            )
            agent_events = list(getattr(state, "agent_events", []))
            agent_events.append({
                "agent": self.__class__.__name__,
                "status": "completed",
                "result": result
            })
            self.log_execution(state, result)
            self.persist_state(state.contract_id, self.name, "completed", {**result}, agent_events)
            return state.copy(update={**result, "agent_events": agent_events})

        except Exception as e:
            logger.error(f"[TrainingAgent] Error during training: {e}", exc_info=True)
            result = self._create_result(
                status="failed",
                message=f"Training failed: {str(e)}",
                contract_id=state.contract_id
            )
            agent_events = list(getattr(state, "agent_events", []))
            agent_events.append({
                "agent": self.__class__.__name__,
                "status": "failed",
                "result": result
            })
            self.log_execution(state, result)
            self.persist_state(state.contract_id, self.name, "failed", {**result}, agent_events)
            return state.copy(update={**result, "agent_events": agent_events})

    def _create_result(self, status, message, contract_id, **kwargs):
        """Create a standardized result object"""
        result = {
            "status": status,
            "message": message,
            "contract_id": contract_id,
            "agent": "training",
            "timestamp": datetime.utcnow().isoformat()
        }
        result.update(kwargs)
        return result 