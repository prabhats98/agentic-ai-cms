from abc import ABC, abstractmethod
from typing import Dict, Any
from app.logger import get_logger
from app.crud import save_state_history

class BaseAgent(ABC):
    def __init__(self, name: str):
        self.name = name
        self.logger = get_logger(f"agent.{name}")
        self.success_criteria = {}

    @abstractmethod
    def execute(self, state: Dict[str, Any]) -> Dict[str, Any]:
        pass

    def validate_success(self, result: Dict[str, Any]) -> bool:
        return all(result.get(key, False) for key in self.success_criteria.keys())

    def log_execution(self, state: Dict[str, Any], result: Dict[str, Any]):
        self.logger.info(f"Agent {self.name} executed with result: {result}")

    def persist_state(self, contract_id: str, phase: str, status: str, data: dict, agent_events: list = None):
        # Persist and broadcast history step-wise
        save_state_history(contract_id, phase, status, data, agent_events)
        self.logger.info(f"Persisted state for contract {contract_id} at phase {phase} with status {status}") 