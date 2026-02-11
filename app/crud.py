import json

from .models import get_firestore_client
from datetime import datetime
from app.services.websocket_service import websocket_service

def save_state_history(contract_id: str, phase: str, status: str, data: dict, agent_events: list = None):
    db = get_firestore_client()
    timestamp = datetime.utcnow().isoformat()
    doc_data = {
        "contract_id": contract_id,
        "phase": phase,
        "status": status,
        "data": data,  # This can now include the full validator analysis structure
        "timestamp": timestamp
    }
    if agent_events is not None:
        doc_data["agent_events"] = agent_events
    # Only one document per contract
    doc_ref = db.collection("contract_state_history").document(contract_id)
    doc_ref.set(doc_data)

    # Broadcast incremental update to specific contract history channel
    try:
        # Compute next agent name for convenience on the client
        next_agent = None
        
        # Get custom pipeline order from contract metadata if available
        contract = get_entity("contracts", contract_id)
        pipeline_order = None
        if contract and contract.get("metadata", {}).get("pipeline_order"):
            pipeline_order = contract["metadata"]["pipeline_order"]
            # Convert agent IDs to UI format (e.g., "document_ai" -> "DocumentAIAgent")
            ordered_agents = []
            for agent_id in pipeline_order:
                parts = agent_id.split("_")
                capitalized = "".join(part.capitalize() for part in parts)
                ordered_agents.append(capitalized + "Agent")
        else:
            # Use default hardcoded order
            ordered_agents = [
                "ExtractionDecisionAgent",
                "DocumentAIAgent",
                "ClauseExtractionAgent",
                "ContractRenewalAgent",
                "TrainingAgent",
                "ValidatorAgent",
                "OrchestratorAgent"
            ]
        
        status_by_agent = {}
        for ev in (agent_events or []):
            if ev.get("agent") and ev.get("status"):
                status_by_agent[ev["agent"]] = ev["status"]
        current = None
        for name in ordered_agents:
            s = status_by_agent.get(name)
            if not s or s not in ["completed", "failed", "error"]:
                current = name
                break
        if current is None:
            current = ordered_agents[-1]
        idx = ordered_agents.index(current)
        next_agent = ordered_agents[idx + 1] if idx < len(ordered_agents) - 1 else None

        websocket_service.broadcast_threadsafe(
            f"contract_history:{contract_id}",
            {
                "type": "history_update",
                "data": { **doc_data, "next_agent": next_agent, "ordered_agents": ordered_agents }
            }
        )
    except Exception as e:
        # Do not fail core flow on broadcast errors
        print(f"WebSocket broadcast error: {e}")
        pass
    
    # Send in-app notifications for agent completions (with deduplication)
    if agent_events:
        try:
            print(f"DEBUG: Processing {len(agent_events)} agent events for contract {contract_id}")
            print(f"DEBUG: Agent events: {agent_events}")
            
            # Get contract name for notification
            contract = get_entity("contracts", contract_id)
            contract_name = contract.get("name", "Unknown Contract") if contract else "Unknown Contract"
            
            # Get existing state history to check for new events
            existing_history = get_state_history(contract_id)
            existing_events = []
            if existing_history and len(existing_history) > 0:
                existing_events = existing_history[0].get("agent_events", [])
            
            # Create a set of existing event keys for deduplication
            existing_event_keys = set()
            for event in existing_events:
                if event.get("agent") and event.get("status"):
                    existing_event_keys.add(f"{event['agent']}_{event['status']}")
            
            # Send notification only for new agent events
            for event in agent_events:
                if event.get("agent") and event.get("status") in ["completed", "error", "failed"]:
                    agent_name = event["agent"]
                    agent_status = event["status"]
                    event_key = f"{agent_name}_{agent_status}"
                    
                    # Format agent name for display
                    agent_display_name = agent_name.replace("Agent", "").strip()
                    agent_display_name = ''.join([' ' + c if c.isupper() else c for c in agent_display_name]).strip()
                    
                    # Determine notification type
                    notification_type = "success" if agent_status == "completed" else "error"
                    status_display = "completed" if agent_status == "completed" else agent_status
                    
                    # Broadcast in-app notification to all connected clients
                    websocket_service.broadcast_threadsafe(
                        "notifications",
                        {
                            "type": "app_notification",
                            "data": {
                                "id": f"agent_{agent_name}_{contract_id}_{event_key}_{timestamp}",
                                "message": f"{agent_display_name} has {status_display}.",
                                "type": notification_type,
                                "title": "Agent Update",
                                "contractId": contract_id,
                                "contractName": contract_name,
                                "action": "view_contract",
                                "timestamp": timestamp
                            }
                        }
                    )
                    
                    # Log the notification for debugging
                    print(f"DEBUG: Sent notification for {agent_name} {agent_status} on contract {contract_id}")
        except Exception as e:
            # Do not fail core flow on notification errors
            print(f"ERROR: Failed to send notification: {e}")
            pass

def get_state_history(contract_id: str):
    """
    Return persisted workflow history for a contract.

    Shape (single-element list to preserve legacy API):
    [{
        "contract_id": ...,
        "phase": ...,
        "status": ...,
        "data": {...},
        "timestamp": ...,
        "agent_events": [...],
        "progress_events": [...]    # optional, added for granular agent progress
    }]
    """
    db = get_firestore_client()
    doc = db.collection("contract_state_history").document(contract_id).get()
    if not doc.exists:
        return []
    data = doc.to_dict()
    # Ensure progress_events is always present for callers that expect it
    if "progress_events" not in data:
        data["progress_events"] = []
    return [data]

# CRUD for Contract Extracted Clauses (Single Record per Contract)
def save_contract_extracted_clauses(contract_id: str, clauses: list):
    """Save all extracted clauses for a contract as a single record"""
    db = get_firestore_client()
    timestamp = datetime.utcnow().isoformat()
    
    # Convert clauses to the format expected by ExtractedClause model
    formatted_clauses = []
    for clause in clauses:
        formatted_clause = {
            "clause_name": clause.get("clause_name", "Unknown"),
            "clause_value": clause.get("clause_value", ""),
            "connector_id": clause.get("connector_id"),
            "redirect_to_system": clause.get("redirect_to_system", True)
        }
        formatted_clauses.append(formatted_clause)
    
    doc_data = {
        "contract_id": contract_id,
        "clauses": formatted_clauses,
        "created_at": timestamp,
        "updated_at": timestamp
    }
    
    # Use contract_id as the document ID for easy retrieval
    doc_ref = db.collection("contract_extracted_clauses").document(contract_id)
    doc_data["id"] = contract_id
    doc_ref.set(doc_data)
    return doc_data

def get_contract_extracted_clauses(contract_id: str):
    """Get all extracted clauses for a specific contract"""
    db = get_firestore_client()
    doc = db.collection("contract_extracted_clauses").document(contract_id).get()
    return doc.to_dict() if doc.exists else None

def update_contract_extracted_clauses(contract_id: str, clauses: list):
    """Update extracted clauses for a contract"""
    db = get_firestore_client()
    doc_ref = db.collection("contract_extracted_clauses").document(contract_id)
    if not doc_ref.get().exists:
        return None
    
    # Convert clauses to the format expected by ExtractedClause model
    formatted_clauses = []
    for clause in clauses:
        formatted_clause = {
            "clause_name": clause.get("clause_name", "Unknown"),
            "clause_value": clause.get("clause_value", ""),
            "connector_id": clause.get("connector_id"),
            "redirect_to_system": clause.get("redirect_to_system", True)
        }
        formatted_clauses.append(formatted_clause)
    
    doc_data = {
        "contract_id": contract_id,
        "clauses": formatted_clauses,
        "updated_at": datetime.utcnow().isoformat()
    }
    doc_data["id"] = contract_id
    doc_ref.set(doc_data)
    return doc_data

def delete_contract_extracted_clauses(contract_id: str):
    """Delete extracted clauses for a contract"""
    db = get_firestore_client()
    db.collection("contract_extracted_clauses").document(contract_id).delete()
    return True

def add_clause_to_contract(contract_id: str, clause: dict):
    """Add a single clause to an existing contract's extracted clauses"""
    existing = get_contract_extracted_clauses(contract_id)
    if not existing:
        # Create new record if contract doesn't exist
        return save_contract_extracted_clauses(contract_id, [clause])
    
    # Add new clause to existing clauses
    existing_clauses = existing.get("clauses", [])
    formatted_clause = {
        "clause_name": clause.get("clause_name", "Unknown"),
        "clause_value": clause.get("clause_value", ""),
        "connector_id": clause.get("connector_id"),
        "redirect_to_system": clause.get("redirect_to_system", True)
    }
    existing_clauses.append(formatted_clause)
    
    return update_contract_extracted_clauses(contract_id, existing_clauses)

def remove_clause_from_contract(contract_id: str, clause_name: str):
    """Remove a specific clause from a contract's extracted clauses"""
    existing = get_contract_extracted_clauses(contract_id)
    if not existing:
        return None
    
    existing_clauses = existing.get("clauses", [])
    # Remove clause by name
    filtered_clauses = [c for c in existing_clauses if c.get("clause_name") != clause_name]
    
    return update_contract_extracted_clauses(contract_id, filtered_clauses)

# Legacy functions for backward compatibility (deprecated)
def save_extracted_clause(contract_id: str, clause_name: str, clause_value: str, connector_id: str = None, redirect_to_system: bool = True):
    """Legacy function - now adds clause to contract record instead of creating individual records"""
    clause = {
        "clause_name": clause_name,
        "clause_value": clause_value,
        "connector_id": connector_id,
        "redirect_to_system": redirect_to_system
    }
    return add_clause_to_contract(contract_id, clause)

def get_extracted_clauses_by_contract(contract_id: str):
    """Legacy function - now returns the contract record with all clauses"""
    contract_data = get_contract_extracted_clauses(contract_id)
    if not contract_data:
        return []
    return contract_data.get("clauses", [])

def get_extracted_clause(clause_id: str):
    """Legacy function - deprecated, use get_contract_extracted_clauses instead"""
    # This function is deprecated as clauses are now stored as part of contract records
    return None

def update_extracted_clause(clause_id: str, data: dict):
    """Legacy function - deprecated, use update_contract_extracted_clauses instead"""
    # This function is deprecated as clauses are now stored as part of contract records
    return None

def delete_extracted_clause(clause_id: str):
    """Legacy function - deprecated, use remove_clause_from_contract instead"""
    # This function is deprecated as clauses are now stored as part of contract records
    return True

def delete_extracted_clauses_by_contract(contract_id: str):
    """Legacy function - now deletes the entire contract record"""
    return delete_contract_extracted_clauses(contract_id)

# CRUD for Clause, Taxonomy, Connector

async def create_entity(collection: str, data: dict):
    from app.logger import get_logger
    logger = get_logger(__name__)
    
    logger.info(f"[CreateEntity] Creating entity in collection '{collection}'")
    logger.info(f"[CreateEntity] Data keys: {list(data.keys())}")
    if collection == "connectors":
        logger.info(f"[CreateEntity] Connector data: {json.dumps(data, indent=2, default=str)}")
        if "schemas" in data:
            logger.info(f"[CreateEntity] Schemas present: {json.dumps(data['schemas'], indent=2, default=str)}")
        if "available_handlers" in data:
            logger.info(f"[CreateEntity] available_handlers at top level: {data['available_handlers']}")
    
    db = get_firestore_client()
    if 'id' in data and data['id']:
        doc_ref = db.collection(collection).document(data['id'])
    else:
        doc_ref = db.collection(collection).document()
        data['id'] = doc_ref.id
    
    data['created_at'] = datetime.utcnow().isoformat()
    data['updated_at'] = datetime.utcnow().isoformat()
    
    logger.info(f"[CreateEntity] Saving to Firestore with document ID: {doc_ref.id}")
    logger.info(f"[CreateEntity] Final data being saved: {json.dumps(data, indent=2, default=str)}")
    
    doc_ref.set(data)
    result = data.copy()
    result['id'] = doc_ref.id
    
    logger.info(f"[CreateEntity] Successfully saved entity with ID: {doc_ref.id}")
    
    # Broadcast the new entity to the appropriate channel
    await websocket_service.broadcast_to_channel(collection, {
        "type": f"{collection[:-1]}_created",  # Remove 's' from collection name
        "data": result
    })
    
    return result

def get_entity(collection: str, entity_id: str):
    db = get_firestore_client()
    doc = db.collection(collection).document(entity_id).get()
    return doc.to_dict() if doc.exists else None

def get_entities_batch(collection: str, entity_ids: list):
    """Get multiple entities in a single batch query"""
    if not entity_ids:
        return []
    
    db = get_firestore_client()
    entities = []
    
    # Firestore batch get is limited to 500 documents per batch
    batch_size = 500
    for i in range(0, len(entity_ids), batch_size):
        batch_ids = entity_ids[i:i + batch_size]
        docs = db.collection(collection).where('__name__', 'in', batch_ids).stream()
        entities.extend([doc.to_dict() for doc in docs])
    
    return entities

def list_entities(collection: str):
    db = get_firestore_client()
    return [doc.to_dict() for doc in db.collection(collection).stream()]

async def update_entity(collection: str, entity_id: str, data: dict):
    db = get_firestore_client()
    doc_ref = db.collection(collection).document(entity_id)
    doc = doc_ref.get()
    
    if not doc.exists:
        return None
    
    data['updated_at'] = datetime.utcnow().isoformat()
    doc_ref.update(data)
    
    # Get updated document
    updated_doc = doc_ref.get()
    result = updated_doc.to_dict()
    result['id'] = entity_id
    
    # Broadcast the updated entity to the appropriate channel
    await websocket_service.broadcast_to_channel(collection, {
        "type": f"{collection[:-1]}_updated",  # Remove 's' from collection name
        "data": result
    })
    
    return result

def delete_entity(collection: str, entity_id: str):
    db = get_firestore_client()
    db.collection(collection).document(entity_id).delete()
    return True

def add_clause_to_taxonomy(taxonomy_id: str, clause_id: str):
    db = get_firestore_client()
    doc_ref = db.collection("taxonomies").document(taxonomy_id)
    doc = doc_ref.get()
    if not doc.exists:
        return None
    taxonomy = doc.to_dict()
    clause_ids = taxonomy.get("clause_ids", [])
    if clause_id not in clause_ids:
        clause_ids.append(clause_id)
        doc_ref.update({"clause_ids": clause_ids})
    return doc_ref.get().to_dict()

def remove_clause_from_taxonomy(taxonomy_id: str, clause_id: str):
    db = get_firestore_client()
    doc_ref = db.collection("taxonomies").document(taxonomy_id)
    doc = doc_ref.get()
    if not doc.exists:
        return None
    taxonomy = doc.to_dict()
    clause_ids = taxonomy.get("clause_ids", [])
    if clause_id in clause_ids:
        clause_ids.remove(clause_id)
        doc_ref.update({"clause_ids": clause_ids})
    return doc_ref.get().to_dict()

# Enhanced CRUD operations for new schemas

def get_connectors_by_type(connector_type: str):
    """Get all connectors of a specific type"""
    connectors = list_entities("connectors")
    return [connector for connector in connectors if connector.get("type") == connector_type]

def get_active_connectors():
    """Get all active connectors"""
    connectors = list_entities("connectors")
    return [connector for connector in connectors if connector.get("status") == "active"]

def get_connector_operations(connector_id: str):
    """Get available operations for a connector"""
    connector = get_entity("connectors", connector_id)
    if not connector:
        return None
    return connector.get("operations", [])

def get_connector_schemas(connector_id: str):
    """Get all operation schemas for a connector"""
    connector = get_entity("connectors", connector_id)
    if not connector:
        return None
    return connector.get("schemas", {})

def get_connector_operation_schema(connector_id: str, operation: str):
    """Get schema for a specific operation"""
    connector = get_entity("connectors", connector_id)
    if not connector:
        return None
    
    schemas = connector.get("schemas", {})
    return schemas.get(operation)

async def update_connector_operation_schema(connector_id: str, operation: str, schema: dict):
    """Update schema for a specific operation"""
    connector = get_entity("connectors", connector_id)
    if not connector:
        return None
    
    if "schemas" not in connector:
        connector["schemas"] = {}
    
    connector["schemas"][operation] = schema
    return await update_entity("connectors", connector_id, connector)

def get_clauses_by_connector(connector_id: str):
    """Get all clauses that use a specific connector"""
    clauses = list_entities("clauses")
    return [clause for clause in clauses if clause.get("connector_id") == connector_id]

def get_signature_clauses():
    """Get all signature clauses"""
    clauses = list_entities("clauses")
    return [clause for clause in clauses if clause.get("is_signature_clause", False)]

def get_clause_mapping_rules(clause_id: str):
    """Get mapping rules for a specific clause"""
    clause = get_entity("clauses", clause_id)
    if not clause:
        return None
    return clause.get("mapping_rules", {})

async def update_clause_mapping_rules(clause_id: str, mapping_rules: dict):
    """Update mapping rules for a specific clause"""
    clause = get_entity("clauses", clause_id)
    if not clause:
        return None
    
    clause["mapping_rules"] = mapping_rules
    return await update_entity("clauses", clause_id, clause)

def validate_connector_schema(connector_data: dict):
    """Validate a connector schema"""
    errors = []
    
    if not connector_data.get("name"):
        errors.append("Connector name is required")
    
    if not connector_data.get("endpoint"):
        errors.append("Connector endpoint is required")
    
    schemas = connector_data.get("schemas", {})
    for operation, schema in schemas.items():
        required_fields = schema.get("required_fields", [])
        available_fields = schema.get("available_fields", {})
        
        for field in required_fields:
            if field not in available_fields:
                errors.append(f"Required field '{field}' not found in available_fields for operation '{operation}'")
    
    return {"valid": len(errors) == 0, "errors": errors}

def validate_clause_schema(clause_data: dict):
    """Validate a clause schema"""
    errors = []
    
    if not clause_data.get("name"):
        errors.append("Clause name is required")
    
    connector_id = clause_data.get("connector_id")
    mapping_rules = clause_data.get("mapping_rules", {})
    
    if mapping_rules.get("operation") and not connector_id:
        errors.append("Operation specified but no connector_id provided")
    
    return {"valid": len(errors) == 0, "errors": errors}

async def bulk_create_entities(collection: str, entities: list):
    """Bulk create entities"""
    results = []
    for entity in entities:
        try:
            created = await create_entity(collection, entity)
            results.append({"id": created["id"], "status": "created"})
        except Exception as e:
            results.append({"id": entity.get("id", "unknown"), "status": "error", "error": str(e)})
    
    # Broadcast bulk creation to the appropriate channel
    await websocket_service.broadcast_to_channel(collection, {
        "type": f"{collection[:-1]}_bulk_created",
        "data": results
    })
    
    return results

def search_entities(collection: str, filters: dict):
    """Search entities with filters"""
    entities = list_entities(collection)
    filtered_entities = []
    
    for entity in entities:
        match = True
        for key, value in filters.items():
            if entity.get(key) != value:
                match = False
                break
        if match:
            filtered_entities.append(entity)
    
    return filtered_entities

def get_entity_statistics():
    """Get basic entity statistics"""
    try:
        connectors_count = len(list_entities("connectors"))
        clauses_count = len(list_entities("clauses"))
        taxonomies_count = len(list_entities("taxonomies"))
        contracts_count = len(list_entities("contracts"))
        
        active_connectors = [c for c in list_entities("connectors") if c.get("status") == "active"]
        
        return {
            "connectors": connectors_count,
            "clauses": clauses_count,
            "taxonomies": taxonomies_count,
            "contracts": contracts_count,
            "active_connectors": len(active_connectors)
        }
    except Exception as e:
        return {"error": str(e)}

# --- CONTRACT MANAGEMENT CRUD ---
async def create_contract(data: dict):
    """Create a new contract"""
    contract_data = await create_entity("contracts", data)
    
    # Broadcast the new contract to all contract channel subscribers
    await websocket_service.broadcast_to_channel("contracts", {
        "type": "contract_created",
        "data": contract_data
    })
    
    return contract_data

def get_contract(contract_id: str):
    """Get contract by ID"""
    return get_entity("contracts", contract_id)

def list_contracts(skip: int = 0, limit: int = 100, status: str = None, taxonomy_id: str = None, search: str = None):
    """List contracts with filtering and pagination, sorted by uploaded date in descending order"""
    db = get_firestore_client()
    query = db.collection("contracts")
    
    # Apply filters
    if status:
        query = query.where("status", "==", status)
    if taxonomy_id:
        query = query.where("taxonomy_id", "==", taxonomy_id)
    
    # Get all documents and apply search filter in memory
    docs = list(query.stream())
    
    # Apply search filter
    if search:
        search_lower = search.lower()
        docs = [doc for doc in docs if 
                search_lower in doc.get("name", "").lower() or 
                search_lower in doc.get("description", "").lower()]
    
    # Sort by uploaded date in descending order (newest first)
    docs.sort(key=lambda doc: doc.to_dict().get("uploaded_at", ""), reverse=True)
    
    # Apply pagination
    docs = docs[skip:skip + limit]
    return [doc.to_dict() for doc in docs]

async def update_contract(contract_id: str, data: dict):
    """Update contract"""
    updated_contract_data = await update_entity("contracts", contract_id, data)
    
    # Broadcast the updated contract
    await websocket_service.broadcast_to_channel("contracts", {
        "type": "contract_updated",
        "data": updated_contract_data
    })
    
    return updated_contract_data

async def delete_contract(contract_id: str):
    """Delete contract and associated files"""
    db = get_firestore_client()
    
    # Get contract before deletion for broadcasting
    contract = get_contract(contract_id)
    
    # Delete contract document
    db.collection("contracts").document(contract_id).delete()
    
    # Delete associated files from storage
    try:
        delete_contract_file(contract_id)
    except Exception as e:
        print(f"Warning: Could not delete contract file: {e}")
    
    # Delete state history
    db.collection("contract_state_history").document(contract_id).delete()
    
    # Broadcast the deletion
    await websocket_service.broadcast_to_channel("contracts", {
        "type": "contract_deleted",
        "data": {"id": contract_id}
    })
    
    return True

async def update_contract_status(contract_id: str, status: str):
    """Update contract status"""
    contract = get_contract(contract_id)
    if not contract:
        return None
    
    contract["status"] = status
    contract["updated_at"] = datetime.utcnow().isoformat()
    updated_contract_data = await update_contract(contract_id, contract)
    
    # Broadcast the updated contract
    await websocket_service.broadcast_to_channel("contracts", {
        "type": "contract_updated",
        "data": updated_contract_data
    })
    
    return updated_contract_data

async def execute_contract_action(contract_id: str, action: str, payload: dict = None):
    """Execute workflow action on contract"""
    contract = get_contract(contract_id)
    if not contract:
        return None
    
    # Update contract with action
    contract["last_action"] = action
    contract["action_payload"] = payload
    contract["updated_at"] = datetime.utcnow().isoformat()
    
    updated_contract_data = await update_contract(contract_id, contract)
    
    # Broadcast the updated contract
    await websocket_service.broadcast_to_channel("contracts", {
        "type": "contract_updated",
        "data": updated_contract_data
    })
    
    return updated_contract_data

def get_contract_file(contract_id: str):
    """Get contract file from GCS"""
    contract = get_contract(contract_id)
    if not contract or not contract.get("gcs_uri"):
        return None
    
    try:
        from google.cloud import storage
        from app.auth_service import auth_service
        client = auth_service.get_storage_client()
        
        # Parse GCS URI
        if contract["gcs_uri"].startswith("gs://"):
            bucket_name = contract["gcs_uri"].split("/")[2]
            blob_name = "/".join(contract["gcs_uri"].split("/")[3:])
        else:
            return None
        
        bucket = client.bucket(bucket_name)
        blob = bucket.blob(blob_name)
        
        if not blob.exists():
            return None
        
        content = blob.download_as_bytes()
        filename = contract.get("filename", "contract.pdf")
        
        return filename, content
    except Exception as e:
        print(f"Error downloading contract file: {e}")
        return None

def delete_contract_file(contract_id: str):
    """Delete contract file from GCS"""
    contract = get_contract(contract_id)
    if not contract or not contract.get("gcs_uri"):
        return None
    
    try:
        from google.cloud import storage
        from app.auth_service import auth_service
        client = auth_service.get_storage_client()
        
        # Parse GCS URI
        if contract["gcs_uri"].startswith("gs://"):
            bucket_name = contract["gcs_uri"].split("/")[2]
            blob_name = "/".join(contract["gcs_uri"].split("/")[3:])
        else:
            return None
        
        bucket = client.bucket(bucket_name)
        blob = bucket.blob(blob_name)
        
        if blob.exists():
            blob.delete()
        
        # Update contract metadata
        contract["gcs_uri"] = None
        contract["filename"] = None
        contract["file_size"] = None
        contract["content_type"] = None
        contract["updated_at"] = datetime.utcnow().isoformat()
        
        return update_contract(contract_id, contract)
    except Exception as e:
        print(f"Error deleting contract file: {e}")
        return None

# --- ENHANCED CLAUSE MANAGEMENT ---
def search_clauses(query: str, connector_id: str = None, content_type: str = None, skip: int = 0, limit: int = 100):
    """Search clauses with filters"""
    db = get_firestore_client()
    clauses = list(db.collection("clauses").stream())
    
    # Apply filters
    if connector_id:
        clauses = [c for c in clauses if c.get("connector_id") == connector_id]
    if content_type:
        clauses = [c for c in clauses if c.get("content_type") == content_type]
    
    # Apply search
    query_lower = query.lower()
    clauses = [c for c in clauses if 
               query_lower in c.get("name", "").lower() or 
               query_lower in c.get("description", "").lower()]
    
    # Apply pagination
    clauses = clauses[skip:skip + limit]
    return [c.to_dict() for c in clauses]

def bulk_delete_clauses(clause_ids: list):
    """Bulk delete clauses"""
    db = get_firestore_client()
    deleted_count = 0
    
    for clause_id in clause_ids:
        try:
            db.collection("clauses").document(clause_id).delete()
            deleted_count += 1
        except Exception as e:
            print(f"Error deleting clause {clause_id}: {e}")
    
    return deleted_count

def bulk_update_clauses(updates: list):
    """Bulk update clauses"""
    db = get_firestore_client()
    updated_count = 0
    
    for update in updates:
        try:
            clause_id = update.get("id")
            if clause_id:
                data = {k: v for k, v in update.items() if k != "id"}
                data["updated_at"] = datetime.utcnow().isoformat()
                db.collection("clauses").document(clause_id).set(data, merge=True)
                updated_count += 1
        except Exception as e:
            print(f"Error updating clause {update.get('id')}: {e}")
    
    return updated_count

# --- ENHANCED CONNECTOR MANAGEMENT ---
def test_connector(connector_id: str):
    """Test connector connection"""
    connector = get_entity("connectors", connector_id)
    if not connector:
        return None
    
    # Basic connectivity test
    try:
        import requests
        endpoint = connector.get("endpoint")
        headers = connector.get("headers", {})
        
        # Simple GET request to test connection
        response = requests.get(endpoint, headers=headers, timeout=10)
        
        return {
            "connector_id": connector_id,
            "status": "connected" if response.status_code < 400 else "failed",
            "response_code": response.status_code,
            "tested_at": datetime.utcnow().isoformat()
        }
    except Exception as e:
        return {
            "connector_id": connector_id,
            "status": "failed",
            "error": str(e),
            "tested_at": datetime.utcnow().isoformat()
        }

async def toggle_connector_status(connector_id: str, active: bool):
    """Toggle connector active/inactive status"""
    connector = get_entity("connectors", connector_id)
    if not connector:
        return None
    
    connector["status"] = "active" if active else "inactive"
    connector["updated_at"] = datetime.utcnow().isoformat()
    return await update_entity("connectors", connector_id, connector)

def bulk_delete_connectors(connector_ids: list):
    """Bulk delete connectors"""
    db = get_firestore_client()
    deleted_count = 0
    
    for connector_id in connector_ids:
        try:
            db.collection("connectors").document(connector_id).delete()
            deleted_count += 1
        except Exception as e:
            print(f"Error deleting connector {connector_id}: {e}")
    
    return deleted_count

def bulk_update_connectors(updates: list):
    """Bulk update connectors"""
    db = get_firestore_client()
    updated_count = 0
    
    for update in updates:
        try:
            connector_id = update.get("id")
            if connector_id:
                data = {k: v for k, v in update.items() if k != "id"}
                data["updated_at"] = datetime.utcnow().isoformat()
                db.collection("connectors").document(connector_id).set(data, merge=True)
                updated_count += 1
        except Exception as e:
            print(f"Error updating connector {update.get('id')}: {e}")
    
    return updated_count

# --- ENHANCED TAXONOMY MANAGEMENT ---
def search_taxonomies(query: str, skip: int = 0, limit: int = 100):
    """Search taxonomies with pagination"""
    db = get_firestore_client()
    taxonomies = list(db.collection("taxonomies").stream())
    
    # Apply search
    query_lower = query.lower()
    taxonomies = [t for t in taxonomies if 
                  query_lower in t.get("name", "").lower() or 
                  query_lower in t.get("description", "").lower()]
    
    # Apply pagination
    taxonomies = taxonomies[skip:skip + limit]
    return [t.to_dict() for t in taxonomies]

def bulk_delete_taxonomies(taxonomy_ids: list):
    """Bulk delete taxonomies"""
    db = get_firestore_client()
    deleted_count = 0
    
    for taxonomy_id in taxonomy_ids:
        try:
            db.collection("taxonomies").document(taxonomy_id).delete()
            deleted_count += 1
        except Exception as e:
            print(f"Error deleting taxonomy {taxonomy_id}: {e}")
    
    return deleted_count

def bulk_update_taxonomies(updates: list):
    """Bulk update taxonomies"""
    db = get_firestore_client()
    updated_count = 0
    
    for update in updates:
        try:
            taxonomy_id = update.get("id")
            if taxonomy_id:
                data = {k: v for k, v in update.items() if k != "id"}
                data["updated_at"] = datetime.utcnow().isoformat()
                db.collection("taxonomies").document(taxonomy_id).set(data, merge=True)
                updated_count += 1
        except Exception as e:
            print(f"Error updating taxonomy {update.get('id')}: {e}")
    
    return updated_count

# --- ENHANCED BULK OPERATIONS ---
def bulk_delete_entities(entity_type: str, entity_ids: list):
    """Bulk delete entities of any type"""
    db = get_firestore_client()
    deleted_count = 0
    
    for entity_id in entity_ids:
        try:
            db.collection(entity_type).document(entity_id).delete()
            deleted_count += 1
        except Exception as e:
            print(f"Error deleting {entity_type} {entity_id}: {e}")
    
    return deleted_count

def bulk_update_entities(entity_type: str, updates: list):
    """Bulk update entities of any type"""
    db = get_firestore_client()
    updated_count = 0
    
    for update in updates:
        try:
            entity_id = update.get("id")
            if entity_id:
                data = {k: v for k, v in update.items() if k != "id"}
                data["updated_at"] = datetime.utcnow().isoformat()
                db.collection(entity_type).document(entity_id).set(data, merge=True)
                data["id"] = entity_id
                db.collection(entity_type).document(entity_id).set(data)
                updated_count += 1
        except Exception as e:
            print(f"Error updating {entity_type} {update.get('id')}: {e}")
    
    return updated_count 

# Simplified HIL Review CRUD functions
async def save_hil_review(contract_id: str, agent_comments: str):
    """Save simplified HIL review data for a contract"""
    db = get_firestore_client()
    doc_ref = db.collection("hil_reviews").document(contract_id)
    
    hil_data = {
        "contract_id": contract_id,
        "agent_comments": agent_comments,
        "status": "pending",
        "created_at": datetime.utcnow().isoformat(),
        "updated_at": datetime.utcnow().isoformat()
    }
    hil_data["id"] = contract_id
    doc_ref.set(hil_data)
    
    # Broadcast the new HIL review
    await websocket_service.broadcast_to_channel("hil_reviews", {
        "type": "hil_review_created",
        "data": hil_data
    })
    
    return hil_data

def get_hil_review(contract_id: str):
    """Get HIL review data for a contract"""
    db = get_firestore_client()
    doc = db.collection("hil_reviews").document(contract_id).get()
    return doc.to_dict() if doc.exists else None

async def update_hil_review(contract_id: str, data: dict):
    """Update HIL review data for a contract"""
    db = get_firestore_client()
    doc_ref = db.collection("hil_reviews").document(contract_id)
    
    data["updated_at"] = datetime.utcnow().isoformat()
    data["id"] = contract_id
    doc_ref.set(data)
    
    # Broadcast the updated HIL review
    await websocket_service.broadcast_to_channel("hil_reviews", {
        "type": "hil_review_updated",
        "data": data
    })
    
    return data

async def delete_hil_review(contract_id: str):
    """Delete HIL review data for a contract"""
    db = get_firestore_client()
    doc_ref = db.collection("hil_reviews").document(contract_id)
    if doc_ref.get().exists:
        doc_ref.delete()
        # Broadcast the deletion
        await websocket_service.broadcast_to_channel("hil_reviews", {
            "type": "hil_review_deleted",
            "data": {"id": contract_id}
        })
        return True
    return False

def list_hil_reviews():
    """List all HIL reviews"""
    db = get_firestore_client()
    docs = db.collection("hil_reviews").stream()
    return [doc.to_dict() for doc in docs]

def get_hil_review_status(contract_id: str):
    """Get HIL review status for a contract"""
    hil_data = get_hil_review(contract_id)
    if not hil_data:
        return {"status": "no_hil_review"}
    
    return {
        "status": hil_data.get("status", "unknown"),
        "agent_comments": hil_data.get("agent_comments", ""),
        "timestamp": hil_data.get("timestamp"),
        "applied_by_agent": hil_data.get("applied_by_agent"),
        "applied_timestamp": hil_data.get("applied_timestamp")
    } 

# Contract Renewal Functions
def create_contract_renewal(data: dict):
    """Create a new contract renewal request"""
    db = get_firestore_client()
    timestamp = datetime.utcnow().isoformat()
    
    renewal_data = {
        **data,
        "created_at": timestamp,
        "updated_at": timestamp,
        "status": "pending"
    }
    
    # Generate renewal ID
    renewal_id = f"renewal_{data['contract_id']}_{int(datetime.utcnow().timestamp())}"
    renewal_data["id"] = renewal_id
    
    # Save to renewals collection
    db.collection("contract_renewals").document(renewal_id).set(renewal_data)
    
    # Update contract with renewal information
    contract_ref = db.collection("contracts").document(data["contract_id"])
    contract_ref.update({
        "renewal_enabled": True,
        "renewal_date": data["renewal_date"],
        "renewal_frequency": data.get("renewal_frequency"),
        "renewal_terms": data.get("renewal_terms"),
        "updated_at": timestamp
    })
    
    return renewal_data

def get_contract_renewals(contract_id: str = None, status: str = None):
    """Get contract renewals with optional filtering"""
    db = get_firestore_client()
    query = db.collection("contract_renewals")
    
    if contract_id:
        query = query.where("contract_id", "==", contract_id)
    
    if status:
        query = query.where("status", "==", status)
    
    docs = query.order_by("created_at", direction="DESCENDING").stream()
    return [doc.to_dict() for doc in docs]

def update_renewal_status(renewal_id: str, status: str, new_contract_id: str = None):
    """Update renewal status and optionally link to new contract"""
    db = get_firestore_client()
    timestamp = datetime.utcnow().isoformat()
    
    update_data = {
        "status": status,
        "updated_at": timestamp
    }
    
    if new_contract_id:
        update_data["new_contract_id"] = new_contract_id
    
    db.collection("contract_renewals").document(renewal_id).update(update_data)
    
    # If renewal is completed, update the original contract
    if status == "completed" and new_contract_id:
        renewal_doc = db.collection("contract_renewals").document(renewal_id).get()
        if renewal_doc.exists:
            renewal_data = renewal_doc.to_dict()
            contract_id = renewal_data["contract_id"]
            
            # Update original contract
            contract_ref = db.collection("contracts").document(contract_id)
            contract_ref.update({
                "status": "renewed",
                "renewal_count": db.collection("contracts").document(contract_id).get().to_dict().get("renewal_count", 0) + 1,
                "updated_at": timestamp
            })
            
            # Update new contract with parent reference
            new_contract_ref = db.collection("contracts").document(new_contract_id)
            new_contract_ref.update({
                "parent_contract_id": contract_id,
                "renewal_count": 0,
                "updated_at": timestamp
            })
    
    return {"status": "success", "renewal_id": renewal_id}

def get_contracts_due_for_renewal(days_ahead: int = 30):
    """Get contracts that are due for renewal within specified days"""
    db = get_firestore_client()
    current_date = datetime.utcnow()
    target_date = current_date.replace(day=current_date.day + days_ahead)
    
    # Get contracts with renewal enabled and renewal date approaching
    query = db.collection("contracts").where("renewal_enabled", "==", True)
    docs = query.stream()
    
    contracts_due = []
    for doc in docs:
        contract_data = doc.to_dict()
        if contract_data.get("renewal_date"):
            try:
                renewal_date = datetime.fromisoformat(contract_data["renewal_date"])
                if renewal_date <= target_date:
                    contracts_due.append(contract_data)
            except ValueError:
                continue
    
    return contracts_due

def update_contract_renewal_settings(contract_id: str, settings: dict):
    """Update contract renewal settings"""
    db = get_firestore_client()
    timestamp = datetime.utcnow().isoformat()
    
    settings_data = {
        **settings,
        "updated_at": timestamp
    }
    
    # Update contract with renewal settings
    db.collection("contracts").document(contract_id).update(settings_data)
    
    # Also save to renewal_settings collection for easier querying
    db.collection("contract_renewal_settings").document(contract_id).set(settings_data)
    
    return {"status": "success", "contract_id": contract_id}

def get_contract_renewal_settings(contract_id: str):
    """Get renewal settings for a specific contract"""
    db = get_firestore_client()
    doc = db.collection("contract_renewal_settings").document(contract_id).get()
    return doc.to_dict() if doc.exists else None

def create_renewal_contract(original_contract_id: str, renewal_data: dict):
    """Create a new contract based on renewal of an existing one"""
    db = get_firestore_client()
    timestamp = datetime.utcnow().isoformat()
    
    # Get original contract data
    original_contract = get_entity("contracts", original_contract_id)
    if not original_contract:
        raise ValueError("Original contract not found")
    
    # Create new contract with renewal information
    new_contract_data = {
        "name": renewal_data.get("name", f"{original_contract['name']} (Renewal)"),
        "description": renewal_data.get("description", f"Renewal of {original_contract['name']}"),
        "taxonomy_id": original_contract["taxonomy_id"],
        "taxonomy_name": original_contract["taxonomy_name"],
        "status": "active",
        "uploaded_at": timestamp,
        "renewal_enabled": renewal_data.get("renewal_enabled", True),
        "renewal_date": renewal_data.get("renewal_date"),
        "renewal_frequency": renewal_data.get("renewal_frequency"),
        "renewal_terms": renewal_data.get("renewal_terms"),
        "parent_contract_id": original_contract_id,
        "renewal_count": 0,
        "metadata": {
            **original_contract.get("metadata", {}),
            "renewal_source": original_contract_id,
            "renewal_date": renewal_data.get("renewal_date"),
            "renewal_type": renewal_data.get("renewal_type", "renewal")
        }
    }
    
    # Create the new contract
    new_contract_id = create_entity("contracts", new_contract_data)
    
    return {
        "new_contract_id": new_contract_id,
        "contract_data": new_contract_data
    } 