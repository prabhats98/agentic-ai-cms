from datetime import datetime
from typing import Any, Dict, Optional

from app.services.websocket_service import websocket_service
from app.logger import get_logger
from app.models import get_firestore_client

logger = get_logger("agent_progress_service")


def _build_progress_payload(
    contract_id: str,
    agent: str,
    stage: str,
    message: str,
    progress: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Internal helper to standardise the progress event payload."""
    return {
        "type": "agent_progress",
        "data": {
            "contract_id": contract_id,
            "agent": agent,
            "stage": stage,
            "message": message,
            "progress": progress or {},
            "timestamp": datetime.utcnow().isoformat(),
        },
    }


def _persist_progress_event(contract_id: str, event_data: Dict[str, Any]) -> None:
    """
    Persist granular agent progress to the same contract_state_history document
    used for agent_events so the UI can reconstruct sub‑steps even after reload.

    Stored shape on the document:
    {
        ...existing fields...,
        "progress_events": [ { contract_id, agent, stage, message, progress, timestamp }, ... ]
    }
    """
    try:
        db = get_firestore_client()
        doc_ref = db.collection("contract_state_history").document(contract_id)
        doc = doc_ref.get()
        existing = doc.to_dict() if doc.exists else {}
        events = list(existing.get("progress_events", []))
        events.append(event_data)
        existing["progress_events"] = events
        # Merge to avoid overwriting other fields like agent_events
        doc_ref.set(existing, merge=True)
        logger.info(
            f"[AgentProgress] Persisted progress event for contract={contract_id}, "
            f"agent={event_data.get('agent')}, stage={event_data.get('stage')} "
            f"(total stored events: {len(events)})"
        )
    except Exception as exc:
        # Persistence is best-effort; don't break workflow on errors.
        logger.error(
            f"[AgentProgress] Failed to persist progress event for contract={contract_id}: {exc}"
        )


def send_agent_progress(
    contract_id: str,
    agent: str,
    stage: str,
    message: str,
    progress: Optional[Dict[str, Any]] = None,
) -> None:
    """
    Broadcast a lightweight, real‑time progress event for a specific agent
    on the contract_history channel so the UI can show granular updates while
    the workflow is running. Also persists progress to Firestore so the
    current status and sub‑steps can be reconstructed later.
    """
    if not contract_id or not agent:
        logger.warning(
            f"[AgentProgress] Missing contract_id/agent. "
            f"contract_id={contract_id!r}, agent={agent!r}, stage={stage!r}"
        )
        return

    try:
        payload = _build_progress_payload(contract_id, agent, stage, message, progress)
        channel = f"contract_history:{contract_id}"
        websocket_service.broadcast_threadsafe(channel, payload)
        _persist_progress_event(contract_id, payload["data"])
        logger.info(
            f"[AgentProgress] Sent + stored progress for contract={contract_id}, "
            f"agent={agent}, stage={stage}"
        )
    except Exception as exc:
        # Never break the main agent flow because of progress telemetry.
        logger.error(
            f"[AgentProgress] Failed to send/persist progress event for contract={contract_id}, "
            f"agent={agent}, stage={stage}: {exc}"
        )
