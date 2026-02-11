from fastapi import FastAPI, UploadFile, File, HTTPException, BackgroundTasks, Form, Query, Body, WebSocket, WebSocketDisconnect, Depends, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from app.schemas import Clause, Taxonomy, Connector, ContractExtractedClauses, ExtractedClause, OperationSchema, FieldDefinition, MappingRules, Contract, ContractStatus, ClauseCreate, TaxonomyCreate, ConnectorCreate, ContractCreate, ContractCreationRequest, ContractCreationResponse, ContractReviewRequest, ContractUploadRequest, ContractRenewalResponse, ContractRenewalRequest, ContractRenewalHistory, ContractRenewalSettings, ValidationRule, ValidationRuleCreate
from app.crud import (
    create_entity, get_entity, list_entities, update_entity, delete_entity,
    save_contract_extracted_clauses, get_contract_extracted_clauses,
    create_contract, get_contract, list_contracts, update_contract, delete_contract,
    update_contract_status, execute_contract_action, get_contract_file, delete_contract_file,
    get_connectors_by_type, get_active_connectors, get_connector_operations, get_connector_schemas,
    get_connector_operation_schema, update_connector_operation_schema,
    get_clauses_by_connector, get_signature_clauses, get_clause_mapping_rules, update_clause_mapping_rules,
    validate_connector_schema, validate_clause_schema,
    bulk_create_entities, search_entities, get_entity_statistics,
    search_clauses, bulk_delete_clauses, bulk_update_clauses,
    test_connector, toggle_connector_status, bulk_delete_connectors, bulk_update_connectors,
    search_taxonomies, bulk_delete_taxonomies, bulk_update_taxonomies,
    bulk_delete_entities, bulk_update_entities,
    save_hil_review, get_hil_review, update_hil_review, delete_hil_review, list_hil_reviews, get_hil_review_status,
    get_state_history, save_state_history,
    create_contract_renewal, get_contract_renewals, update_renewal_status, get_contracts_due_for_renewal, update_contract_renewal_settings, get_contract_renewal_settings, create_renewal_contract
)
from app.models import get_firestore_client
from app.workflow.graph import workflow, WorkflowState
from app.workflow.dynamic_workflow import create_dynamic_workflow
from app.services.renewal_automation_service import renewal_automation_service
from app.services.pipeline_recommendation_service import pipeline_recommendation_service
from app.services.agent_builder_service import agent_builder_service
from app.config import settings
from app.logger import get_logger, time_step
from app.security.firebase_auth import get_current_user, require_roles, CurrentUser
from firebase_admin import auth as fb_auth
from app.crud import get_entity, list_entities, get_entities_batch
from google.cloud import storage
import logging
import json
import asyncio
import uuid
import time
from functools import lru_cache
from datetime import datetime
#
# Cache for sample data generation
@lru_cache(maxsize=10)
def get_cached_sample_data(taxonomy_type: str):
    """Cached sample data generation"""
    try:
        import sys
        import os
        # Add parent directory to path to find bulk_loader
        parent_dir = os.path.dirname(os.path.dirname(__file__))
        if parent_dir not in sys.path:
            sys.path.insert(0, parent_dir)
        from bulk_loader import generate_sample_contract_data
        return generate_sample_contract_data(taxonomy_type)
    except ImportError as e:
        logger.error(f"Failed to import bulk_loader: {e}")
        # Return fallback data
        return {
            "contract_title": f"{taxonomy_type.replace('_', ' ').title()} Agreement",
            "parties": {
                "party_1": {"name": "", "role": "", "address": "", "contact": ""},
                "party_2": {"name": "", "role": "", "address": "", "contact": ""}
            },
            "contract_terms": {
                "effective_date": "",
                "expiration_date": "",
                "renewal_terms": "",
                "termination_conditions": ""
            }
        }
from typing import List, Optional, Dict, Any
from fastapi.responses import StreamingResponse
import io
import os
from pydantic import BaseModel, Field
from app.services.hil_service import hil_service
from app.services.rag_service import rag_service
from app.services.storage_service import storage_service
from app.services.websocket_service import websocket_service
from app.services.contract_creation_service import contract_creation_service
from app.services.vertexai_service import vertexai_service
from app.services.docusign_service import docusign_service
from app.services.renewal_automation_service import renewal_automation_service

# Temporary fix: Ensure environment variables are loaded
if not os.getenv('PROJECT_ID'):
    print("WARNING: PROJECT_ID not set, loading from env.yaml manually")
    try:
        import yaml
        if os.path.exists("env.yaml"):
            with open("env.yaml", "r") as f:
                env_data = yaml.safe_load(f)
                for key, value in env_data.items():
                    os.environ[key] = str(value)
            print(f"Manually loaded environment variables: {list(env_data.keys())}")
    except Exception as e:
        print(f"Failed to manually load environment: {e}")

logging.basicConfig(level=logging.INFO)

# Set up detailed logging for google-auth to diagnose metadata service issues
logging.getLogger('google.auth').setLevel(logging.DEBUG)
logging.getLogger('google.auth.transport.requests').setLevel(logging.DEBUG)
logging.getLogger('google.auth.compute_engine').setLevel(logging.DEBUG)

logger = get_logger("main")

app = FastAPI()

# Add comprehensive CORS headers and basic request timing to all responses
@app.middleware("http")
async def add_cors_headers(request: Request, call_next):
    """
    Global middleware that:
    - Applies permissive CORS headers
    - Captures per-request latency with lightweight timing logs
    """
    request_id = request.headers.get("x-request-id") or str(uuid.uuid4())
    route_path = request.url.path
    method = request.method

    start_ns = time.perf_counter_ns()
    try:
        response = await call_next(request)
        status = "OK"
        return response
    except Exception:
        status = "ERROR"
        raise
    finally:
        end_ns = time.perf_counter_ns()
        duration_ms = (end_ns - start_ns) / 1_000_000.0
        # Attach CORS headers regardless of success/failure
        try:
            # response may not exist if exception occurred before creation
            if "response" in locals():
                response.headers["Access-Control-Allow-Origin"] = "*"
                response.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, DELETE, PATCH, OPTIONS"
                response.headers["Access-Control-Allow-Headers"] = "*"
                response.headers["Access-Control-Expose-Headers"] = "*"
        except Exception:
            # Avoid failing the request due to logging/header errors
            pass

        logger.info(
            "REQUEST_TIMING %s",
            {
                "event": "request_timing",
                "method": method,
                "path": route_path,
                "request_id": request_id,
                "duration_ms": round(duration_ms, 3),
                "status": status,
            },
        )

# Add OPTIONS handler for preflight requests
@app.options("/{path:path}")
async def options_handler(path: str):
    return Response(
        status_code=200,
        headers={
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Methods": "GET, POST, PUT, DELETE, PATCH, OPTIONS",
            "Access-Control-Allow-Headers": "*",
            "Access-Control-Max-Age": "86400"
        }
    )

# Configure CORS - Allow all origins and headers for deployment
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,  # Set to False when using allow_origins=["*"]
    allow_methods=["GET", "POST", "PUT", "DELETE", "PATCH", "OPTIONS"],
    allow_headers=["*"],
    expose_headers=["*"],
    max_age=86400,  # Cache preflight requests for 24 hours
)



# --- WEBSOCKET ENDPOINTS ---
@app.websocket("/ws/contracts")
async def websocket_contracts(websocket: WebSocket):
    if not await websocket_service.connect(websocket, "contracts"):
        return  # Connection failed, close the WebSocket
    try:
        while True:
            # Keep connection alive
            await websocket.receive_text()
    except WebSocketDisconnect:
        await websocket_service.disconnect(websocket, "contracts")

@app.websocket("/ws/contract-history/{contract_id}")
async def websocket_contract_history(websocket: WebSocket, contract_id: str):
    """Stream live workflow history updates for a specific contract.
    Channel name pattern: contract_history:{contract_id}
    """
    channel_name = f"contract_history:{contract_id}"
    if not await websocket_service.connect(websocket, channel_name):
        return
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        await websocket_service.disconnect(websocket, channel_name)

@app.websocket("/ws/clauses")
async def websocket_clauses(websocket: WebSocket):
    if not await websocket_service.connect(websocket, "clauses"):
        return  # Connection failed, close the WebSocket
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        await websocket_service.disconnect(websocket, "clauses")

@app.websocket("/ws/taxonomies")
async def websocket_taxonomies(websocket: WebSocket):
    if not await websocket_service.connect(websocket, "taxonomies"):
        return  # Connection failed, close the WebSocket
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        await websocket_service.disconnect(websocket, "taxonomies")

@app.websocket("/ws/connectors")
async def websocket_connectors(websocket: WebSocket):
    if not await websocket_service.connect(websocket, "connectors"):
        return  # Connection failed, close the WebSocket
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        await websocket_service.disconnect(websocket, "connectors")

@app.websocket("/ws/hil-reviews")
async def websocket_hil_reviews(websocket: WebSocket):
    if not await websocket_service.connect(websocket, "hil_reviews"):
        return  # Connection failed, close the WebSocket
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        await websocket_service.disconnect(websocket, "hil_reviews")

@app.websocket("/ws/notifications")
async def websocket_notifications(websocket: WebSocket):
    if not await websocket_service.connect(websocket, "notifications"):
        return  # Connection failed, close the WebSocket
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        await websocket_service.disconnect(websocket, "notifications")

# --- WEBSOCKET STATUS API ---
@app.get("/ws/status")
async def websocket_status():
    """Get WebSocket connection statistics"""
    return websocket_service.get_connection_stats()

@app.get("/ws/health")
async def websocket_health():
    """Get WebSocket health check"""
    stats = websocket_service.get_connection_stats()
    total_connections = sum(stats.values())
    return {
        "status": "healthy" if total_connections < 50 else "warning",
        "total_connections": total_connections,
        "connections_per_channel": stats,
        "timestamp": datetime.utcnow().isoformat()
    }

@app.post("/test/notification")
async def test_notification():
    """Test endpoint to send a test notification"""
    try:
        websocket_service.broadcast_threadsafe(
            "notifications",
            {
                "type": "app_notification",
                "data": {
                    "id": f"test_{datetime.utcnow().isoformat()}",
                    "message": "This is a test notification from the backend",
                    "type": "success",
                    "title": "Test Notification",
                    "timestamp": datetime.utcnow().isoformat()
                }
            }
        )
        return {"status": "success", "message": "Test notification sent"}
    except Exception as e:
        return {"status": "error", "message": str(e)}

# --- CONTRACT MANAGEMENT API ---
@app.get("/contracts/", response_model=List[Contract], dependencies=[Depends(get_current_user)])
def list_contracts_api(
    skip: int = Query(0, ge=0, description="Number of records to skip"),
    limit: int = Query(100, ge=1, le=1000, description="Number of records to return"),
    status: Optional[str] = Query(None, description="Filter by contract status"),
    taxonomy_id: Optional[str] = Query(None, description="Filter by taxonomy ID"),
    search: Optional[str] = Query(None, description="Search in contract names and descriptions")
):
    """List all contracts with pagination and filtering, including taxonomy_name"""
    contracts = list_contracts(skip=skip, limit=limit, status=status, taxonomy_id=taxonomy_id, search=search)
    # Add taxonomy_name to each contract if not present
    for contract in contracts:
        if "taxonomy_id" in contract and contract.get("taxonomy_id") and not contract.get("taxonomy_name"):
            taxonomy = get_entity("taxonomies", contract["taxonomy_id"])
            contract["taxonomy_name"] = taxonomy.get("name") if taxonomy else None
    return contracts

@app.get("/contracts/{contract_id}", response_model=Contract, dependencies=[Depends(get_current_user)])
def get_contract_api(contract_id: str):
    """Get contract details by ID, including taxonomy_name"""
    contract = get_contract(contract_id)
    if not contract:
        raise HTTPException(status_code=404, detail="Contract not found")
    if "taxonomy_id" in contract and contract.get("taxonomy_id") and not contract.get("taxonomy_name"):
        taxonomy = get_entity("taxonomies", contract["taxonomy_id"])
        contract["taxonomy_name"] = taxonomy.get("name") if taxonomy else None
    return contract

@app.put("/contracts/{contract_id}", response_model=Contract, dependencies=[Depends(get_current_user)])
async def update_contract_api(contract_id: str, contract: Contract):
    """Update contract metadata"""
    data = contract.dict(exclude_unset=True)
    updated = await update_contract(contract_id, data)
    if not updated:
        raise HTTPException(status_code=404, detail="Contract not found")
    return updated

@app.delete("/contracts/{contract_id}", dependencies=[Depends(get_current_user)])
async def delete_contract_api(contract_id: str):
    """Delete a contract and its associated files"""
    result = await delete_contract(contract_id)
    if not result:
        raise HTTPException(status_code=404, detail="Contract not found")
    return {"deleted": True, "contract_id": contract_id}

@app.patch("/contracts/{contract_id}/status", dependencies=[Depends(get_current_user)])
async def update_contract_status_api(contract_id: str, status: ContractStatus):
    """Update contract status (active, archived, etc.)"""
    updated = await update_contract_status(contract_id, status.status)
    if not updated:
        raise HTTPException(status_code=404, detail="Contract not found")
    return updated

@app.post("/contracts/{contract_id}/actions", dependencies=[Depends(get_current_user)])
async def contract_action_api(contract_id: str, action: str, payload: Dict[str, Any] = {}):
    """Execute workflow actions on a contract (approve, reject, etc.)"""
    result = await execute_contract_action(contract_id, action, payload)
    if not result:
        raise HTTPException(status_code=404, detail="Contract not found or action failed")
    return result

@app.get("/contracts/{contract_id}/download", dependencies=[Depends(get_current_user)])
def download_contract_file(contract_id: str):
    """Download the original contract file"""
    file_data = get_contract_file(contract_id)
    if not file_data:
        raise HTTPException(status_code=404, detail="Contract file not found")
    
    filename, content = file_data
    return StreamingResponse(
        io.BytesIO(content),
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )

@app.delete("/contracts/{contract_id}/file", dependencies=[Depends(get_current_user)])
def delete_contract_file_api(contract_id: str):
    """Delete the contract file while keeping metadata"""
    result = delete_contract_file(contract_id)
    if not result:
        raise HTTPException(status_code=404, detail="Contract file not found")
    return {"deleted": True, "contract_id": contract_id}

# --- CONTRACT EXTRACTED CLAUSES API ---
@app.get("/contracts/{contract_id}/extracted-clauses", response_model=ContractExtractedClauses, dependencies=[Depends(get_current_user)])
def get_contract_extracted_clauses_api(contract_id: str):
    """Get all extracted clauses for a specific contract as a single record"""
    contract_data = get_contract_extracted_clauses(contract_id)
    if not contract_data:
        raise HTTPException(status_code=404, detail="No extracted clauses found for this contract")
    return contract_data

# --- TAXONOMY TEMPLATE API ---
@app.get("/taxonomies/{taxonomy_id}/template")
def get_taxonomy_template(taxonomy_id: str):
    """Get contract template for a specific taxonomy with clause content"""
    try:
        logger.info(f"Getting template for taxonomy: {taxonomy_id}")
        taxonomy = get_entity("taxonomies", taxonomy_id)
        if not taxonomy:
            logger.error(f"Taxonomy not found: {taxonomy_id}")
            raise HTTPException(status_code=404, detail="Taxonomy not found")
        
        # Get all clauses for this taxonomy using batch query
        clause_ids = taxonomy.get("clause_ids", [])
        logger.info(f"Loading {len(clause_ids)} clauses for taxonomy {taxonomy_id}")
        clauses = get_entities_batch("clauses", clause_ids)
        
        # Use cached sample data generator
        
        # Get sample data for this taxonomy type (cached)
        sample_data = get_cached_sample_data(taxonomy.get("taxonomy_type", ""))
        
        # Build template structure with sample data
        template = {
            "taxonomy_id": taxonomy_id,
            "taxonomy_name": taxonomy.get("name"),
            "taxonomy_type": taxonomy.get("taxonomy_type"),
            "description": taxonomy.get("description"),
            "clauses": clauses,
            "content_templates": taxonomy.get("content_templates", {}),
            "template_structure": {
                "contract_title": sample_data.get("contract_title", f"{taxonomy.get('name')} Template"),
                "parties": sample_data.get("parties", {
                    "party_1": {"name": "", "role": "", "address": "", "contact": ""},
                    "party_2": {"name": "", "role": "", "address": "", "contact": ""}
                }),
                "contract_terms": sample_data.get("contract_terms", {
                    "effective_date": "",
                    "expiration_date": "",
                    "renewal_terms": "",
                    "termination_conditions": ""
                })
            }
        }
        
        logger.info(f"Successfully built template for {taxonomy_id}")
        return template
        
    except Exception as e:
        logger.error(f"Error getting taxonomy template {taxonomy_id}: {e}")
        raise HTTPException(status_code=500, detail=f"Error loading template: {str(e)}")

@app.get("/taxonomies/templates")
def list_taxonomy_templates():
    """List all available taxonomy templates (lightweight)"""
    try:
        logger.info("Loading taxonomy templates")
        taxonomies = list_entities("taxonomies")
        templates = []
        
        for taxonomy in taxonomies:
            templates.append({
                "id": taxonomy["id"],
                "name": taxonomy["name"],
                "description": taxonomy["description"],
                "taxonomy_type": taxonomy.get("taxonomy_type"),
                "clause_count": len(taxonomy.get("clause_ids", []))
            })
        
        logger.info(f"Successfully loaded {len(templates)} templates")
        return templates
        
    except Exception as e:
        logger.error(f"Error loading taxonomy templates: {e}")
        raise HTTPException(status_code=500, detail=f"Error loading templates: {str(e)}")

@app.get("/taxonomies/{taxonomy_id}/sample-data", dependencies=[Depends(get_current_user)])
def get_taxonomy_sample_data(taxonomy_id: str):
    """Get sample contract data for a specific taxonomy type"""
    taxonomy = get_entity("taxonomies", taxonomy_id)
    if not taxonomy:
        raise HTTPException(status_code=404, detail="Taxonomy not found")
    
    sample_data = get_cached_sample_data(taxonomy.get("taxonomy_type", ""))
    
    return {
        "taxonomy_id": taxonomy_id,
        "taxonomy_type": taxonomy.get("taxonomy_type"),
        "sample_data": sample_data
    }

# --- VALIDATION RULES CRUD ---
@app.get("/validation-rules")
def list_validation_rules():
    return list_entities("validation_rules")

@app.get("/validation-rules/{rule_id}")
def get_validation_rule(rule_id: str):
    rule = get_entity("validation_rules", rule_id)
    if not rule:
        raise HTTPException(status_code=404, detail="Validation rule not found")
    return rule

@app.post("/validation-rules")
async def create_validation_rule(rule: ValidationRuleCreate):
    data = rule.dict(exclude_unset=True)
    data["created_at"] = datetime.utcnow().isoformat()
    data["updated_at"] = data["created_at"]
    created = await create_entity("validation_rules", data)
    return created

@app.put("/validation-rules/{rule_id}")
async def update_validation_rule(rule_id: str, rule: ValidationRule):
    existing = get_entity("validation_rules", rule_id)
    if not existing:
        raise HTTPException(status_code=404, detail="Validation rule not found")
    updates = rule.dict(exclude_unset=True)
    updates["updated_at"] = datetime.utcnow().isoformat()
    updated = await update_entity("validation_rules", rule_id, updates)
    return updated

@app.delete("/validation-rules/{rule_id}")
def delete_validation_rule(rule_id: str):
    existing = get_entity("validation_rules", rule_id)
    if not existing:
        raise HTTPException(status_code=404, detail="Validation rule not found")
    delete_entity("validation_rules", rule_id)
    return {"deleted": True}


# --- CLAUSE CRUD ---
@app.post("/clauses/", response_model=Clause, dependencies=[Depends(get_current_user)])
async def create_clause(clause: ClauseCreate):
    data = clause.dict(exclude_unset=True)
    created = await create_entity("clauses", data)
    return created

@app.get("/clauses/{clause_id}", response_model=Clause)
def get_clause_api(clause_id: str):
    clause = get_entity("clauses", clause_id)
    if not clause:
        raise HTTPException(status_code=404, detail="Clause not found")
    return clause

@app.get("/clauses/", response_model=List[Clause])
def list_clauses_api():
    return list_entities("clauses")

@app.put("/clauses/{clause_id}", response_model=Clause)
async def update_clause_api(clause_id: str, clause: Clause):
    data = clause.dict(exclude_unset=True)
    updated = await update_entity("clauses", clause_id, data)
    if not updated:
        raise HTTPException(status_code=404, detail="Clause not found")
    return updated

@app.delete("/clauses/{clause_id}")
def delete_clause_api(clause_id: str):
    delete_entity("clauses", clause_id)
    return {"deleted": True}

# --- ENHANCED CLAUSE ENDPOINTS ---
@app.get("/clauses/{clause_id}/mapping-rules")
def get_clause_mapping_rules(clause_id: str):
    """Get mapping rules for a specific clause"""
    clause = get_entity("clauses", clause_id)
    if not clause:
        raise HTTPException(status_code=404, detail="Clause not found")
    return clause.get("mapping_rules", {})

@app.put("/clauses/{clause_id}/mapping-rules")
async def update_clause_mapping_rules(clause_id: str, mapping_rules: MappingRules):
    """Update mapping rules for a specific clause"""
    clause = get_entity("clauses", clause_id)
    if not clause:
        raise HTTPException(status_code=404, detail="Clause not found")
    
    clause["mapping_rules"] = mapping_rules.dict(exclude_unset=True)
    updated = await update_entity("clauses", clause_id, clause)
    return updated

@app.get("/clauses/by-connector/{connector_id}", response_model=List[Clause])
def get_clauses_by_connector(connector_id: str):
    """Get all clauses that use a specific connector"""
    clauses = list_entities("clauses")
    return [clause for clause in clauses if clause.get("connector_id") == connector_id]

@app.get("/clauses/signature-clauses", response_model=List[Clause])
def get_signature_clauses():
    """Get all signature clauses"""
    clauses = list_entities("clauses")
    return [clause for clause in clauses if clause.get("is_signature_clause", False)]

@app.get("/clauses/search", response_model=List[Clause])
def search_clauses_api(
    query: str = Query(..., description="Search query"),
    connector_id: Optional[str] = Query(None, description="Filter by connector ID"),
    content_type: Optional[str] = Query(None, description="Filter by content type"),
    skip: int = Query(0, ge=0, description="Number of records to skip"),
    limit: int = Query(100, ge=1, le=1000, description="Number of records to return")
):
    """Search clauses with filters and pagination"""
    clauses = search_clauses(query, connector_id, content_type, skip, limit)
    return clauses

@app.post("/clauses/bulk-delete")
def bulk_delete_clauses_api(clause_ids: List[str]):
    """Bulk delete clauses"""
    result = bulk_delete_clauses(clause_ids)
    return {"deleted": result}

@app.put("/clauses/bulk-update")
def bulk_update_clauses_api(updates: List[Dict[str, Any]]):
    """Bulk update clauses"""
    result = bulk_update_clauses(updates)
    return {"updated": result}

# --- TAXONOMY CRUD ---
@app.post("/taxonomies/", response_model=Taxonomy)
async def create_taxonomy(taxonomy: TaxonomyCreate):
    return await create_entity("taxonomies", taxonomy.dict(exclude_unset=True))

@app.get("/taxonomies/{taxonomy_id}", response_model=Taxonomy)
def get_taxonomy_api(taxonomy_id: str):
    taxonomy = get_entity("taxonomies", taxonomy_id)
    if not taxonomy:
        raise HTTPException(status_code=404, detail="Taxonomy not found")
    return taxonomy

@app.get("/taxonomies/", response_model=List[Taxonomy])
def list_taxonomies_api():
    """List all taxonomies"""
    try:
        print("DEBUG: Starting taxonomies endpoint...")
        print(f"DEBUG: Environment PROJECT_ID: {os.getenv('PROJECT_ID')}")
        print(f"DEBUG: Environment SERVICE_ACCOUNT_SECRET_ID: {os.getenv('SERVICE_ACCOUNT_SECRET_ID')}")
        
        # Test Firestore connection first
        try:
            from app.models import get_firestore_client
            print("DEBUG: About to create Firestore client...")
            db = get_firestore_client()
            print("DEBUG: Firestore client created successfully")
        except Exception as firestore_error:
            print(f"DEBUG: Firestore client creation failed: {firestore_error}")
            import traceback
            traceback.print_exc()
            # Don't fail completely, try to continue with default credentials
            print("DEBUG: Trying to continue with default credentials...")
            try:
                from google.cloud import firestore
                db = firestore.Client()
                print("DEBUG: Created Firestore client with default credentials")
            except Exception as default_error:
                print(f"DEBUG: Default credentials also failed: {default_error}")
                raise HTTPException(status_code=500, detail=f"Firestore connection failed: {str(firestore_error)}")
        
        # Try to get taxonomies using the Firestore client we created
        try:
            print("DEBUG: Querying Firestore for taxonomies...")
            taxonomies = [doc.to_dict() for doc in db.collection("taxonomies").stream()]
            print(f"DEBUG: Found {len(taxonomies)} taxonomies")
        except Exception as query_error:
            print(f"DEBUG: Error querying Firestore: {query_error}")
            # Fallback to list_entities function
            try:
                taxonomies = list_entities("taxonomies")
                print(f"DEBUG: Found {len(taxonomies)} taxonomies using list_entities")
            except Exception as fallback_error:
                print(f"DEBUG: list_entities also failed: {fallback_error}")
                taxonomies = []
        
        # If no taxonomies exist, create some sample ones
        if not taxonomies:
            print("DEBUG: No taxonomies found, creating sample ones...")
            sample_taxonomies = [
                {
                    "id": "taxonomy_real_life_agreement",
                    "name": "Real-Life Software Development Agreement",
                    "description": "Comprehensive software development services agreement"
                },
                {
                    "id": "taxonomy_simple_service_agreement", 
                    "name": "Simple Service Agreement",
                    "description": "Standard service agreement template"
                },
                {
                    "id": "taxonomy_nda",
                    "name": "Non-Disclosure Agreement",
                    "description": "Confidentiality and non-disclosure agreement"
                },
                {
                    "id": "taxonomy_employment_contract",
                    "name": "Employment Contract",
                    "description": "Employment terms and conditions agreement"
                }
            ]
            
            for taxonomy in sample_taxonomies:
                try:
                    # Use the Firestore client directly
                    doc_ref = db.collection("taxonomies").document(taxonomy["id"])
                    doc_ref.set(taxonomy)
                    print(f"DEBUG: Created taxonomy: {taxonomy['name']}")
                except Exception as e:
                    print(f"DEBUG: Failed to create taxonomy {taxonomy['name']}: {e}")
            
            # Reload taxonomies after creating them
            try:
                taxonomies = [doc.to_dict() for doc in db.collection("taxonomies").stream()]
                print(f"DEBUG: Now have {len(taxonomies)} taxonomies")
            except Exception as reload_error:
                print(f"DEBUG: Error reloading taxonomies: {reload_error}")
                taxonomies = []
        
        for t in taxonomies[:3]:  # Print first 3 for debugging
            print(f"DEBUG: Taxonomy: {t}")
        return taxonomies
    except Exception as e:
        print(f"DEBUG: Error listing taxonomies: {e}")
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")

@app.put("/taxonomies/{taxonomy_id}", response_model=Taxonomy)
async def update_taxonomy_api(taxonomy_id: str, taxonomy: Taxonomy):
    updated = await update_entity("taxonomies", taxonomy_id, taxonomy.dict(exclude_unset=True))
    if not updated:
        raise HTTPException(status_code=404, detail="Taxonomy not found")
    return updated

@app.delete("/taxonomies/{taxonomy_id}")
def delete_taxonomy_api(taxonomy_id: str):
    delete_entity("taxonomies", taxonomy_id)
    return {"deleted": True}

@app.post("/taxonomies/{taxonomy_id}/add_clause/{clause_id}")
def add_clause_to_taxonomy_api(taxonomy_id: str, clause_id: str):
    updated = add_clause_to_taxonomy(taxonomy_id, clause_id)
    if not updated:
        raise HTTPException(status_code=404, detail="Taxonomy or Clause not found")
    return updated

@app.post("/taxonomies/{taxonomy_id}/remove_clause/{clause_id}")
def remove_clause_from_taxonomy_api(taxonomy_id: str, clause_id: str):
    updated = remove_clause_from_taxonomy(taxonomy_id, clause_id)
    if not updated:
        raise HTTPException(status_code=404, detail="Taxonomy or Clause not found")
    return updated

@app.get("/taxonomies/search", response_model=List[Taxonomy])
def search_taxonomies_api(
    query: str = Query(..., description="Search query"),
    skip: int = Query(0, ge=0, description="Number of records to skip"),
    limit: int = Query(100, ge=1, le=1000, description="Number of records to return")
):
    """Search taxonomies with pagination"""
    taxonomies = search_taxonomies(query, skip, limit)
    return taxonomies

@app.post("/taxonomies/bulk-delete")
def bulk_delete_taxonomies_api(taxonomy_ids: List[str]):
    """Bulk delete taxonomies"""
    result = bulk_delete_taxonomies(taxonomy_ids)
    return {"deleted": result}

@app.put("/taxonomies/bulk-update")
def bulk_update_taxonomies_api(updates: List[Dict[str, Any]]):
    """Bulk update taxonomies"""
    result = bulk_update_taxonomies(updates)
    return {"updated": result}

# --- CONNECTOR CRUD ---
@app.post("/connectors/", response_model=Connector)
async def create_connector(
    connector_data: dict = Body(...),
    current_user: CurrentUser = Depends(get_current_user)
):
    logger.info(f"[CreateConnector] Received raw connector data: {json.dumps(connector_data, indent=2, default=str)}")
    
    # Validate using Pydantic model (this will raise if required fields are missing)
    try:
        connector = ConnectorCreate(**connector_data)
        logger.info(f"[CreateConnector] Validated connector: name={connector.name}, type={connector.type}")
    except Exception as e:
        logger.error(f"[CreateConnector] Validation error: {e}")
        raise HTTPException(status_code=400, detail=f"Invalid connector data: {str(e)}")
    
    # Use the raw data dict to preserve all fields (including extra ones)
    connector_dict = connector_data.copy()
    
    # Check for duplicates by name (case-insensitive)
    existing_connectors = list_entities("connectors") or []
    connector_name_lower = connector.name.lower().strip()
    for existing in existing_connectors:
        if existing.get("name", "").lower().strip() == connector_name_lower:
            logger.warning(f"[CreateConnector] Duplicate connector name found: {connector.name}")
            raise HTTPException(
                status_code=409,
                detail=f"Connector with name '{connector.name}' already exists. No duplicates allowed."
            )
    
    logger.info(f"[CreateConnector] Final connector dict to save: {json.dumps(connector_dict, indent=2, default=str)}")
    
    # Log schemas specifically
    if "schemas" in connector_dict:
        logger.info(f"[CreateConnector] Schemas in connector_dict: {json.dumps(connector_dict['schemas'], indent=2, default=str)}")
        if "execute" in connector_dict.get("schemas", {}):
            execute_schema = connector_dict["schemas"]["execute"]
            logger.info(f"[CreateConnector] Execute schema keys: {list(execute_schema.keys())}")
            if "available_handlers" in execute_schema:
                logger.info(f"[CreateConnector] available_handlers in execute schema: {execute_schema['available_handlers']}")
            if "required_fields" in execute_schema:
                logger.info(f"[CreateConnector] required_fields in execute schema: {execute_schema['required_fields']}")
            if "input_schema" in execute_schema:
                logger.info(f"[CreateConnector] input_schema in execute schema: {json.dumps(execute_schema['input_schema'], indent=2, default=str)}")
    
    if "available_handlers" in connector_dict:
        logger.info(f"[CreateConnector] available_handlers at top level: {connector_dict['available_handlers']}")
    
    result = await create_entity("connectors", connector_dict)
    logger.info(f"[CreateConnector] Created connector with ID: {result.get('id')}")
    logger.info(f"[CreateConnector] Created connector data: {json.dumps(result, indent=2, default=str)}")
    return result

@app.get("/connectors/{connector_id}", response_model=Connector)
def get_connector_api(connector_id: str):
    connector = get_entity("connectors", connector_id)
    if not connector:
        raise HTTPException(status_code=404, detail="Connector not found")
    return connector

@app.get("/connectors/", response_model=List[Connector])
def list_connectors_api():
    return list_entities("connectors")

@app.put("/connectors/{connector_id}", response_model=Connector)
async def update_connector_api(connector_id: str, connector: Connector):
    updated = await update_entity("connectors", connector_id, connector.dict(exclude_unset=True))
    if not updated:
        raise HTTPException(status_code=404, detail="Connector not found")
    return updated

@app.delete("/connectors/{connector_id}")
def delete_connector_api(connector_id: str):
    delete_entity("connectors", connector_id)
    return {"deleted": True}

# --- ENHANCED CONNECTOR ENDPOINTS ---
@app.get("/connectors/{connector_id}/operations")
def get_connector_operations(connector_id: str):
    """Get available operations for a connector"""
    connector = get_entity("connectors", connector_id)
    if not connector:
        raise HTTPException(status_code=404, detail="Connector not found")
    return connector.get("operations", [])

@app.get("/connectors/{connector_id}/schemas")
def get_connector_schemas(connector_id: str):
    """Get all operation schemas for a connector"""
    connector = get_entity("connectors", connector_id)
    if not connector:
        raise HTTPException(status_code=404, detail="Connector not found")
    return connector.get("schemas", {})

@app.get("/connectors/{connector_id}/schemas/{operation}")
def get_connector_operation_schema(connector_id: str, operation: str):
    """Get schema for a specific operation"""
    connector = get_entity("connectors", connector_id)
    if not connector:
        raise HTTPException(status_code=404, detail="Connector not found")
    
    schemas = connector.get("schemas", {})
    if operation not in schemas:
        raise HTTPException(status_code=404, detail="Operation schema not found")
    
    return schemas[operation]

@app.put("/connectors/{connector_id}/schemas/{operation}")
async def update_connector_operation_schema(connector_id: str, operation: str, schema: OperationSchema):
    """Update schema for a specific operation"""
    connector = get_entity("connectors", connector_id)
    if not connector:
        raise HTTPException(status_code=404, detail="Connector not found")
    
    if "schemas" not in connector:
        connector["schemas"] = {}
    
    connector["schemas"][operation] = schema.dict(exclude_unset=True)
    updated = await update_entity("connectors", connector_id, connector)
    return updated

@app.get("/connectors/by-type/{connector_type}")
def get_connectors_by_type(connector_type: str):
    """Get all connectors of a specific type"""
    connectors = list_entities("connectors")
    return [connector for connector in connectors if connector.get("type") == connector_type]

@app.get("/connectors/active")
def get_active_connectors():
    """Get all active connectors"""
    connectors = list_entities("connectors")
    return [connector for connector in connectors if connector.get("status") == "active"]

# --- CONNECTOR OPERATION ENDPOINTS ---
@app.post("/connectors/{connector_id}/execute/{operation}")
def execute_connector_operation(connector_id: str, operation: str, payload: Dict[str, Any]):
    """Execute a connector operation with payload"""
    connector = get_entity("connectors", connector_id)
    if not connector:
        raise HTTPException(status_code=404, detail="Connector not found")
    
    operations = connector.get("operations", [])
    if operation not in operations:
        raise HTTPException(status_code=404, detail="Operation not found")
    
    # Here you would implement the actual connector execution logic
    # For now, return a mock response
    return {
        "connector_id": connector_id,
        "operation": operation,
        "status": "executed",
        "payload": payload,
        "result": {"message": "Operation executed successfully"}
    }

@app.post("/connectors/{connector_id}/test")
def test_connector_api(connector_id: str):
    """Test connector connection and configuration"""
    result = test_connector(connector_id)
    if not result:
        raise HTTPException(status_code=404, detail="Connector not found")
    return result

@app.patch("/connectors/{connector_id}/status")
async def toggle_connector_status_api(connector_id: str, active: bool):
    """Toggle connector active/inactive status"""
    result = await toggle_connector_status(connector_id, active)
    if not result:
        raise HTTPException(status_code=404, detail="Connector not found")
    return result

@app.post("/connectors/bulk-delete")
def bulk_delete_connectors_api(connector_ids: List[str]):
    """Bulk delete connectors"""
    result = bulk_delete_connectors(connector_ids)
    return {"deleted": result}

@app.put("/connectors/bulk-update")
def bulk_update_connectors_api(updates: List[Dict[str, Any]]):
    """Bulk update connectors"""
    result = bulk_update_connectors(updates)
    return {"updated": result}

# --- SCHEMA VALIDATION ENDPOINTS ---
@app.post("/validate/connector-schema")
def validate_connector_schema(connector: ConnectorCreate):
    """Validate a connector schema"""
    # Basic validation - you can add more sophisticated validation logic
    errors = []
    
    if not connector.name:
        errors.append("Connector name is required")
    
    if not connector.endpoint:
        errors.append("Connector endpoint is required")
    
    if connector.schemas:
        for operation, schema in connector.schemas.items():
            if schema.required_fields:
                for field in schema.required_fields:
                    if schema.available_fields and field not in schema.available_fields:
                        errors.append(f"Required field '{field}' not found in available_fields for operation '{operation}'")
    
    if errors:
        return {"valid": False, "errors": errors}
    
    return {"valid": True, "message": "Connector schema is valid"}

@app.post("/validate/clause-schema")
def validate_clause_schema(clause: ClauseCreate):
    """Validate a clause schema"""
    errors = []
    
    if not clause.name:
        errors.append("Clause name is required")
    
    if clause.connector_id and clause.mapping_rules:
        if clause.mapping_rules.operation and not clause.connector_id:
            errors.append("Operation specified but no connector_id provided")
    
    if errors:
        return {"valid": False, "errors": errors}
    
    return {"valid": True, "message": "Clause schema is valid"}

# --- BULK OPERATIONS ---
@app.post("/bulk/connectors")
async def bulk_create_connectors(connectors: List[ConnectorCreate]):
    """Bulk create connectors"""
    results = []
    for connector in connectors:
        try:
            created = await create_entity("connectors", connector.dict(exclude_unset=True))
            results.append({"id": created["id"], "status": "created"})
        except Exception as e:
            results.append({"id": getattr(connector, 'id', None), "status": "error", "error": str(e)})
    return {"results": results}

@app.post("/bulk/clauses")
async def bulk_create_clauses(clauses: List[ClauseCreate]):
    """Bulk create clauses"""
    results = []
    for clause in clauses:
        try:
            created = await create_entity("clauses", clause.dict(exclude_unset=True))
            results.append({"id": created["id"], "status": "created"})
        except Exception as e:
            results.append({"id": getattr(clause, 'id', None), "status": "error", "error": str(e)})
    return {"results": results}

@app.post("/bulk/taxonomies")
async def bulk_create_taxonomies(taxonomies: List[TaxonomyCreate]):
    """Bulk create taxonomies"""
    results = []
    for taxonomy in taxonomies:
        try:
            created = await create_entity("taxonomies", taxonomy.dict(exclude_unset=True))
            results.append({"id": created["id"], "status": "created"})
        except Exception as e:
            results.append({"id": getattr(taxonomy, 'id', None), "status": "error", "error": str(e)})
    return {"results": results}

@app.post("/bulk/delete")
def bulk_delete_entities_api(
    entity_type: str,
    entity_ids: List[str]
):
    """Bulk delete entities of any type"""
    result = bulk_delete_entities(entity_type, entity_ids)
    return {"deleted": result}

@app.put("/bulk/update")
def bulk_update_entities_api(
    entity_type: str,
    updates: List[Dict[str, Any]]
):
    """Bulk update entities of any type"""
    result = bulk_update_entities(entity_type, updates)
    return {"updated": result}

def upload_file_to_gcs(file_obj, destination_blob_name):
    from app.auth_service import auth_service
    client = auth_service.get_storage_client()
    bucket = client.bucket(settings.RAW_BUCKET)
    blob = bucket.blob(destination_blob_name)
    
    # Log file information before upload
    logger = logging.getLogger("api.upload")
    logger.info(f"Uploading file: {file_obj.filename}")
    logger.info(f"Content type: {file_obj.content_type}")
    logger.info(f"Destination blob: {destination_blob_name}")
    
    # Read file content to check size
    try:
        file_content = file_obj.file.read()
        file_size = len(file_content)
        logger.info(f"File size: {file_size} bytes")
        
        if file_size < 1000:
            logger.warning(f"Uploaded file is very small ({file_size} bytes). This might indicate an issue.")
        
        # Check if file appears to be a PDF
        if len(file_content) > 4:
            header = file_content[:4]
            if header == b'%PDF':
                logger.info("File appears to be a valid PDF (starts with %PDF)")
            else:
                logger.info(f"File header: {header} (not a PDF, which is expected for text files)")
        
        # Reset file pointer for upload
        file_obj.file.seek(0)
    except Exception as read_error:
        logger.error(f"Error reading file content: {read_error}")
        # Try to continue with upload even if reading fails
        file_obj.file.seek(0)
    
    try:
        blob.upload_from_file(file_obj.file, content_type=file_obj.content_type)
        logger.info(f"File uploaded to GCS successfully: gs://{settings.RAW_BUCKET}/{destination_blob_name}")
        return f"gs://{settings.RAW_BUCKET}/{destination_blob_name}"
    except Exception as upload_error:
        logger.error(f"GCS upload failed: {upload_error}")
        raise Exception(f"GCS upload failed: {str(upload_error)}")

@app.post("/contracts/upload/")
async def upload_contract(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    taxonomy_id: str = Form(...),
    name: str = Form(None),
    pipeline_config: str = Form(None)  # JSON string of selected pipeline
):
    logger = logging.getLogger("api.upload")
    if not logger.hasHandlers():
        handler = logging.StreamHandler()
        formatter = logging.Formatter('[%(asctime)s] %(levelname)s %(name)s: %(message)s')
        handler.setFormatter(formatter)
        logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    
    # Validate PDF file type
    from app.utils.pdf_validator import validate_pdf_file
    is_valid, error_message = validate_pdf_file(file)
    if not is_valid:
        logger.error(f"[UPLOAD] PDF validation failed: {error_message}")
        raise HTTPException(
            status_code=400,
            detail={
                "error": "Invalid file type",
                "message": error_message,
                "filename": file.filename
            }
        )
    
    logger.info(f"[UPLOAD] PDF validation passed for file: {file.filename}")
    
    contract_id = str(uuid.uuid4())
    destination_blob_name = f"{contract_id}_{file.filename}"
    gcs_uri = upload_file_to_gcs(file, destination_blob_name)
    save_state_history(contract_id, "uploaded", "pending", {"gcs_uri": gcs_uri, "filename": file.filename})
    
    logger.info(f"[UPLOAD] Received taxonomy_id: {taxonomy_id}")
    taxonomy = get_entity("taxonomies", taxonomy_id) if taxonomy_id else None
    logger.info(f"[UPLOAD] get_entity returned: {taxonomy}")
    if not taxonomy:
        logger.error(f"[UPLOAD] Invalid or missing taxonomy_id: {taxonomy_id}")
        raise HTTPException(status_code=400, detail="Invalid or missing taxonomy_id. Please provide a valid taxonomy_id that exists in Firestore.")

    # Parse pipeline configuration if provided
    pipeline_order = None
    if pipeline_config:
        try:
            pipeline_data = json.loads(pipeline_config)
            # Extract agent sequence from pipeline recommendation
            if "recommended_agents" in pipeline_data:
                pipeline_order = [
                    agent["agent_id"] for agent in sorted(
                        pipeline_data["recommended_agents"],
                        key=lambda x: x["sequence_order"]
                    )
                ]
        except (json.JSONDecodeError, KeyError) as e:
            logger.warning(f"Failed to parse pipeline_config: {e}")
    
    # Create contract metadata, including taxonomy_name and pipeline
    contract_data = {
        "id": contract_id,
        "name": name if name else file.filename,
        "filename": file.filename,
        "gcs_uri": gcs_uri,
        "taxonomy_id": taxonomy_id,
        "taxonomy_name": taxonomy.get("name") if taxonomy else None,
        "status": "pending",
        "uploaded_at": datetime.utcnow().isoformat(),
        "file_size": file.size,
        "content_type": file.content_type,
        "metadata": {
            "original_filename": file.filename,
            "upload_method": "api",
            "pipeline_order": pipeline_order  # Store selected pipeline order
        }
    }
    await create_contract(contract_data)
    
    # Update contract status to indicate processing has started
    await update_contract_status(contract_id, "processing")
    
    # Add workflow processing to background tasks, passing pipeline_order
    background_tasks.add_task(process_contract_workflow, contract_id, gcs_uri, taxonomy, pipeline_order)
    
    logger.info(f"[UPLOAD] Contract {contract_id} uploaded successfully. Workflow processing started in background.")
    
    from fastapi.responses import JSONResponse
    # Define the canonical pipeline sequence for UI consumption
    pipeline_agents = [
        "ExtractionDecisionAgent",
        "DocumentAIAgent",
        "ClauseExtractionAgent",
        "ContractRenewalAgent",
        "TrainingAgent",
        "ValidatorAgent",
        "OrchestratorAgent"
    ]

    response_data = {
        "contract_id": contract_id, 
        "gcs_uri": gcs_uri, 
        "name": contract_data["name"], 
        "taxonomy_name": contract_data["taxonomy_name"], 
        "status": "uploaded",
        "message": "Contract uploaded successfully. Processing started in background.",
        "pipeline_agents": pipeline_agents
    }
    response = JSONResponse(content=response_data)
    response.headers["Access-Control-Allow-Origin"] = "*"
    response.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, DELETE, PATCH, OPTIONS"
    response.headers["Access-Control-Allow-Headers"] = "*"
    return response


async def process_contract_workflow(contract_id: str, gcs_uri: str, taxonomy: Dict[str, Any], pipeline_order: List[str] = None):
    """
    Background task to process the contract workflow asynchronously.
    This function runs after the upload response has been sent to the client.
    """
    logger = logging.getLogger("api.background_workflow")
    if not logger.hasHandlers():
        handler = logging.StreamHandler()
        formatter = logging.Formatter('[%(asctime)s] %(levelname)s %(name)s: %(message)s')
        handler.setFormatter(formatter)
        logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    
    try:
        logger.info(f"[BACKGROUND_WORKFLOW] Starting workflow processing for contract {contract_id}")
        
        # Log custom pipeline order if provided
        if pipeline_order:
            logger.info(f"[BACKGROUND_WORKFLOW] Using custom pipeline order: {pipeline_order}")
        
        # Update contract status to indicate processing has started
        await update_contract_status(contract_id, "processing")
        
        # Create workflow state with pipeline order
        state = WorkflowState(
            contract_id=contract_id,
            gcs_uri=gcs_uri,
            taxonomy=taxonomy,
            pipeline_order=pipeline_order  # Pass the custom pipeline order
        )
        
        # Create dynamic workflow based on custom pipeline order
        dynamic_workflow = create_dynamic_workflow(pipeline_order)
        
        # Run the workflow in a thread pool to avoid blocking
        loop = asyncio.get_event_loop()
        
        # Store the pipeline order in state history for UI display
        if pipeline_order:
            logger.info(f"[BACKGROUND_WORKFLOW] Using custom pipeline order: {pipeline_order}")
            save_state_history(
                contract_id, 
                "pipeline_configured", 
                "ready", 
                {"pipeline_order": pipeline_order}
            )
        
        result = await loop.run_in_executor(None, dynamic_workflow.invoke, state)
        
        logger.info(f"[BACKGROUND_WORKFLOW] Workflow completed for contract {contract_id}. Result: {result}")
        
        # Update contract status based on workflow result
        if result and hasattr(result, 'agent_events') and result.agent_events:
            last_event = result.agent_events[-1]
            if last_event.get('result', {}).get('status') == 'failed':
                await update_contract_status(contract_id, "failed")
                logger.error(f"[BACKGROUND_WORKFLOW] Workflow failed for contract {contract_id}")
            else:
                await update_contract_status(contract_id, "completed")
                logger.info(f"[BACKGROUND_WORKFLOW] Workflow completed successfully for contract {contract_id}")
                # Renewal analysis is now handled by Contract Renewal Agent in the workflow
        else:
            await update_contract_status(contract_id, "completed")
            logger.info(f"[BACKGROUND_WORKFLOW] Workflow completed for contract {contract_id}")
            # Renewal analysis is now handled by Contract Renewal Agent in the workflow
            
    except Exception as e:
        logger.error(f"[BACKGROUND_WORKFLOW] Error processing workflow for contract {contract_id}: {e}")
        # Update contract status to failed
        try:
            await update_contract_status(contract_id, "failed")
        except Exception as update_error:
            logger.error(f"[BACKGROUND_WORKFLOW] Failed to update contract status to failed: {update_error}")
        
        # Log the error for debugging
        import traceback
        logger.error(f"[BACKGROUND_WORKFLOW] Full traceback: {traceback.format_exc()}")


@app.get("/contracts/{contract_id}/history")
def get_contract_state_history(contract_id: str):
    history = get_state_history(contract_id)
    if not history:
        raise HTTPException(status_code=404, detail="No history found for contract")
    return history

@app.get("/contracts/{contract_id}/pdf-url")
async def get_contract_pdf_url(contract_id: str):
    """Return a direct or signed URL to the contract PDF in GCS."""
    try:
        contract = get_contract(contract_id)
        if not contract or not contract.get("gcs_uri"):
            raise HTTPException(status_code=404, detail="Contract or file not found")
        
        gcs_uri = contract["gcs_uri"]
        logger = logging.getLogger("api.pdf_url")
        logger.info(f"Generating PDF URL for contract {contract_id}, GCS URI: {gcs_uri}")
        
        # Parse bucket and blob from gcs_uri
        if not gcs_uri.startswith("gs://"):
            raise HTTPException(status_code=400, detail="Invalid GCS URI")
        
        parts = gcs_uri[5:].split("/", 1)
        if len(parts) != 2:
            raise HTTPException(status_code=400, detail="Invalid GCS URI format")
        
        bucket_name, blob_name = parts
        logger.info(f"Parsed bucket: {bucket_name}, blob: {blob_name}")
        
        # Use the storage service for consistent signing
        from app.services.storage_service import storage_service
        
        # Check if blob exists
        if not await storage_service.validate_file_exists(bucket_name, blob_name):
            logger.error(f"Blob does not exist: {gcs_uri}")
            raise HTTPException(status_code=404, detail="File not found in GCS")
        
        logger.info(f"Blob exists, generating signed URL...")
        url = await storage_service.generate_download_signed_url(bucket_name, blob_name, expiration=3600)
        logger.info(f"Generated signed URL successfully")
        
        return {"url": url}
        
    except HTTPException:
        # Re-raise HTTP exceptions as-is
        raise
    except Exception as e:
        logger.error(f"Error generating PDF URL for contract {contract_id}: {e}")
        raise HTTPException(status_code=500, detail=f"Error generating PDF URL: {str(e)}")

# Simplified HIL endpoints
@app.post("/contracts/{contract_id}/hil/review")
async def submit_hil_review(
    contract_id: str,
    review_data: dict = Body(...)
):
    """
    Submit HIL review with agent comments and optional connector mappings.
    
    Expected format:
    {
        "agent_comments": "The payment amount should be $1000 USD. The contact information is missing for the confidentiality clause.",
        "connector_mappings": {"clause_id_1": "connector_id_1", "clause_id_2": "connector_id_2"},
        "connector_recommendations": {...}
    }
    
    Note: Both agent_comments and connector_mappings are optional. At least one should be provided.
    """
    try:
        logger.info(f"[HIL_REVIEW] Starting HIL review submission for contract {contract_id}")
        logger.info(f"[HIL_REVIEW] Received review_data keys: {list(review_data.keys())}")
        
        # Validate contract exists
        contract = get_contract(contract_id)
        if not contract:
            logger.error(f"[HIL_REVIEW] Contract {contract_id} not found")
            raise HTTPException(status_code=404, detail="Contract not found")
        
        logger.info(f"[HIL_REVIEW] Contract {contract_id} found")
        
        # Get review data
        agent_comments = review_data.get("agent_comments", "")
        connector_mappings = review_data.get("connector_mappings", {})
        connector_recommendations = review_data.get("connector_recommendations", {})
        
        # Normalize empty values - allow empty strings and empty dicts
        agent_comments = agent_comments.strip() if isinstance(agent_comments, str) else str(agent_comments) if agent_comments else ""
        connector_mappings = connector_mappings if isinstance(connector_mappings, dict) else {}
        
        logger.info(f"[HIL_REVIEW] Parsed data:")
        logger.info(f"[HIL_REVIEW]   - agent_comments: '{agent_comments}' (length: {len(agent_comments)})")
        logger.info(f"[HIL_REVIEW]   - connector_mappings: {connector_mappings} (count: {len(connector_mappings)})")
        logger.info(f"[HIL_REVIEW]   - connector_recommendations present: {bool(connector_recommendations)}")
        
        # Both fields are optional - allow submission even if both are empty
        # This allows users to submit HIL reviews with just connector_recommendations or empty submissions
        has_agent_comments = bool(agent_comments and agent_comments.strip())
        has_connector_mappings = bool(connector_mappings and len(connector_mappings) > 0)
        has_connector_recommendations = bool(connector_recommendations)
        
        logger.info(f"[HIL_REVIEW] Validation check:")
        logger.info(f"[HIL_REVIEW]   - has_agent_comments: {has_agent_comments}")
        logger.info(f"[HIL_REVIEW]   - has_connector_mappings: {has_connector_mappings}")
        logger.info(f"[HIL_REVIEW]   - has_connector_recommendations: {has_connector_recommendations}")
        
        # Allow submission if at least one field has content, or if connector_recommendations is present
        if not has_agent_comments and not has_connector_mappings and not has_connector_recommendations:
            logger.warning(f"[HIL_REVIEW] Validation failed: All fields are empty")
            raise HTTPException(
                status_code=400, 
                detail="At least one of agent_comments, connector_mappings, or connector_recommendations must be provided"
            )
        
        logger.info(f"[HIL_REVIEW] Validation passed - proceeding with HIL review submission")
        
        # If connector mappings are provided, apply them to clauses
        connector_mappings_applied = 0
        if connector_mappings:
            logger.info(f"[HIL_REVIEW] Processing {len(connector_mappings)} connector mappings")
            from app.crud import get_entity, update_entity
            for clause_id, connector_id in connector_mappings.items():
                try:
                    logger.debug(f"[HIL_REVIEW] Processing mapping: clause_id={clause_id}, connector_id={connector_id}")
                    clause = get_entity("clauses", clause_id)
                    if clause:
                        await update_entity("clauses", clause_id, {"connector_id": connector_id})
                        connector_mappings_applied += 1
                        logger.info(f"[HIL_REVIEW] Updated clause {clause_id} with connector {connector_id}")
                    else:
                        logger.warning(f"[HIL_REVIEW] Clause {clause_id} not found, skipping connector mapping")
                except Exception as e:
                    logger.error(f"[HIL_REVIEW] Error updating clause {clause_id} with connector {connector_id}: {e}")
                    import traceback
                    logger.error(f"[HIL_REVIEW] Traceback: {traceback.format_exc()}")
        else:
            logger.info(f"[HIL_REVIEW] No connector mappings provided, skipping clause updates")
        
        # Save HIL review
        logger.info(f"[HIL_REVIEW] Saving HIL review to database")
        saved_hil = hil_service.save_hil_review(
            contract_id, 
            agent_comments, 
            connector_mappings if connector_mappings else None,
            connector_recommendations if connector_recommendations else None
        )
        
        if not saved_hil:
            logger.error(f"[HIL_REVIEW] Failed to save HIL review to database for contract {contract_id}")
            raise HTTPException(status_code=500, detail="Failed to save HIL review to database")
        
        logger.info(f"[HIL_REVIEW] Successfully saved HIL review for contract {contract_id}")
        
        response = {
            "success": True,
            "message": "HIL review submitted successfully. Call /contracts/{contract_id}/hil/resume to resume workflow.",
            "contract_id": contract_id,
            "hil_review_id": contract_id,
            "connector_mappings_applied": connector_mappings_applied,
            "next_step": "restart_workflow"
        }
        
        logger.info(f"[HIL_REVIEW] HIL review submission completed successfully for contract {contract_id}")
        return response
    except HTTPException:
        raise
    except Exception as e:
        import traceback
        error_trace = traceback.format_exc()
        logger.error(f"Error submitting HIL review: {e}")
        logger.error(f"Traceback: {error_trace}")
        raise HTTPException(status_code=500, detail=f"Error submitting HIL review: {str(e)}")

@app.get("/contracts/{contract_id}/hil/review")
async def get_hil_review_endpoint(contract_id: str):
    """
    Get HIL review data for a contract.
    """
    try:
        hil_data = get_hil_review(contract_id)
        if not hil_data:
            raise HTTPException(status_code=404, detail="HIL review not found")
        
        return hil_data
    except Exception as e:
        logger.error(f"Error getting HIL review: {e}")
        raise HTTPException(status_code=500, detail=f"Error getting HIL review: {str(e)}")

@app.get("/contracts/{contract_id}/hil/status")
async def get_hil_status(contract_id: str):
    """
    Get HIL status for a contract.
    """
    try:
        hil_data = get_hil_review_status(contract_id)
        return hil_data
    except Exception as e:
        logger.error(f"Error getting HIL status: {e}")
        raise HTTPException(status_code=500, detail=f"Error getting HIL status: {str(e)}")

# Workflow Management endpoints
@app.post("/contracts/{contract_id}/workflow/restart")
async def restart_workflow(contract_id: str):
    """
    Restart workflow for a contract after HIL intervention.
    """
    try:
        logger.info(f"Restarting workflow for contract {contract_id}")
        
        # Validate contract exists
        contract = get_contract(contract_id)
        if not contract:
            logger.error(f"Contract {contract_id} not found")
            raise HTTPException(status_code=404, detail="Contract not found")
        
        logger.info(f"Found contract: {contract.get('name')} with GCS URI: {contract.get('gcs_uri')}")
        
        # Get contract state
        state = WorkflowState(
            contract_id=contract_id,
            gcs_uri=contract.get("gcs_uri"),
            taxonomy={"id": contract.get("taxonomy_id")}
        )
        
        logger.info(f"Initialized workflow state: {state}")
        
        # Restart workflow
        loop = asyncio.get_event_loop()
        logger.info("Invoking workflow...")
        result = await loop.run_in_executor(None, workflow.invoke, state)
        logger.info(f"Workflow completed with result: {result}")
        
        return {
            "success": True,
            "message": "Workflow restarted successfully",
            "contract_id": contract_id,
            "workflow_result": result
        }
    except Exception as e:
        logger.error(f"Error restarting workflow: {e}")
        raise HTTPException(status_code=500, detail=f"Error restarting workflow: {str(e)}")

@app.get("/contracts/{contract_id}/workflow/status")
async def get_workflow_status(contract_id: str):
    """
    Get workflow status and progress for a contract.
    """
    try:
        # Validate contract exists
        contract = get_contract(contract_id)
        if not contract:
            raise HTTPException(status_code=404, detail="Contract not found")
        
        # Get contract state history
        history = get_state_history(contract_id)
        
        # Get HIL status
        hil_status = get_hil_review_status(contract_id)
        
        return {
            "contract_id": contract_id,
            "contract_status": contract.get("status"),
            "workflow_history": history,
            "hil_status": hil_status,
            "last_updated": contract.get("updated_at") or contract.get("uploaded_at")
        }
    except Exception as e:
        logger.error(f"Error getting workflow status: {e}")
        raise HTTPException(status_code=500, detail=f"Error getting workflow status: {str(e)}")

@app.post("/contracts/{contract_id}/hil/resume")
async def resume_workflow_after_hil(contract_id: str):
    """
    Resume workflow after HIL intervention from where it paused.
    """
    try:
        logger.info(f"Resuming workflow after HIL for contract {contract_id}")
        
        # Validate contract exists
        contract = get_contract(contract_id)
        if not contract:
            logger.error(f"Contract {contract_id} not found")
            raise HTTPException(status_code=404, detail="Contract not found")
        
        # Get HIL review data
        hil_data = get_hil_review(contract_id)
        if not hil_data:
            logger.error(f"HIL review not found for contract {contract_id}")
            raise HTTPException(status_code=404, detail="HIL review not found")
        
        logger.info(f"Found HIL data: {hil_data}")
        
        # Get contract state history to resume from where it paused
        from app.crud import get_state_history
        history_list = get_state_history(contract_id)
        state_history = history_list[0] if history_list else None
        
        # Reconstruct workflow state from history
        agent_events = []
        clause_extraction_gcs_uri = None
        converted_json_gcs_uri = None
        route = None
        pipeline_order = None
        
        if state_history:
            agent_events = state_history.get("agent_events", [])
            data = state_history.get("data", {})
            clause_extraction_gcs_uri = data.get("clause_extraction_gcs_uri")
            converted_json_gcs_uri = data.get("converted_json_gcs_uri")
            route = data.get("route")
            pipeline_order = contract.get("metadata", {}).get("pipeline_order")
            
            logger.info(f"Loaded state history: {len(agent_events)} agent events, clause_extraction_gcs_uri: {clause_extraction_gcs_uri}")
        
        # Reconstruct workflow state
        state = WorkflowState(
            contract_id=contract_id,
            gcs_uri=contract.get("gcs_uri"),
            taxonomy={"id": contract.get("taxonomy_id")},
            agent_events=agent_events,
            clause_extraction_gcs_uri=clause_extraction_gcs_uri,
            converted_json_gcs_uri=converted_json_gcs_uri,
            route=route,
            pipeline_order=pipeline_order
        )
        
        logger.info(f"Reconstructed workflow state with {len(agent_events)} agent events")
        
        # Determine which workflow to use and where to resume
        from app.workflow.dynamic_workflow import create_dynamic_workflow
        dynamic_workflow = create_dynamic_workflow(pipeline_order)
        
        # Find the last completed agent to determine where to resume
        last_agent_name = None
        if agent_events:
            last_event = agent_events[-1]
            last_agent_name = last_event.get("agent")
            logger.info(f"Last agent was: {last_agent_name}")
        
        # Resume workflow - it will check HIL status and continue from next agent
        loop = asyncio.get_event_loop()
        logger.info("Resuming workflow from where it paused...")
        result = await loop.run_in_executor(None, dynamic_workflow.invoke, state)
        logger.info(f"Workflow resumed and completed with result: {result}")
        
        # Mark HIL as applied
        hil_service.mark_hil_applied(contract_id, "workflow_resume")
        
        return {
            "success": True,
            "message": "Workflow resumed successfully from where it paused",
            "contract_id": contract_id,
            "hil_data": hil_data,
            "resumed_from_agent": last_agent_name,
            "workflow_result": result,
            "next_step": "Workflow continued with enhanced agent context"
        }
    except Exception as e:
        logger.error(f"Error resuming workflow: {e}")
        raise HTTPException(status_code=500, detail=f"Error resuming workflow: {str(e)}")

# --- RAG CHAT API ENDPOINTS ---
@app.post("/contracts/{contract_id}/chat")
async def chat_with_contract(contract_id: str, query: str = Body(..., embed=True)):
    """
    Chat with a contract using only its extracted clauses (no FAISS).
    
    This endpoint allows you to ask questions about a specific contract and get
    AI-generated responses based only on that contract's extracted clauses.
    
    Example:
    {
        "query": "What are the payment terms in this contract?"
    }
    """
    try:
        result = rag_service.chat_with_contract(contract_id, query)
        return result
    except Exception as e:
        logger.error(f"Error in chat_with_contract: {e}")
        raise HTTPException(status_code=500, detail=f"Chat error: {str(e)}")

# --- RAG SERVICE ENDPOINTS ---
@app.post("/rag/initialize-global-index")
async def initialize_global_faiss_index():
    """Initialize global FAISS index from all existing contracts with extracted clauses"""
    try:
        from app.services.rag_service import rag_service
        
        result = rag_service.initialize_global_faiss_index()
        
        if result.get("success"):
            return {
                "success": True,
                "message": result.get("message", "Global FAISS index initialized successfully"),
                "contracts_processed": result.get("contracts_processed", 0),
                "clauses_added": result.get("clauses_added", 0),
                "total_contracts": result.get("total_contracts", 0),
                "index_size": result.get("index_size", 0),
                "timestamp": result.get("timestamp")
            }
        else:
            return {
                "success": False,
                "error": result.get("error", "Failed to initialize global FAISS index"),
                "contracts_processed": result.get("contracts_processed", 0),
                "clauses_added": result.get("clauses_added", 0),
                "total_contracts": result.get("total_contracts", 0),
                "suggestion": "Please ensure contracts have been uploaded and processed through the workflow."
            }
            
    except Exception as e:
        logger.error(f"Error initializing global FAISS index: {e}")
        return {
            "success": False,
            "error": f"Failed to initialize global FAISS index: {str(e)}"
        }

@app.post("/rag/clear-and-recreate-index")
async def clear_and_recreate_global_faiss_index():
    """Clear existing global FAISS index and recreate it from contracts"""
    try:
        from app.services.rag_service import rag_service
        
        result = rag_service.clear_and_recreate_global_faiss_index()
        return result
        
    except Exception as e:
        logger.error(f"Error clearing and recreating global FAISS index: {e}")
        return {
            "success": False,
            "error": f"Failed to clear and recreate global FAISS index: {str(e)}"
        }

@app.get("/rag/global-index-stats")
async def get_global_index_stats():
    """Get statistics about the global FAISS index"""
    try:
        from app.services.rag_service import rag_service
        
        stats = rag_service.get_global_index_stats()
        return stats
        
    except Exception as e:
        logger.error(f"Error getting global index stats: {e}")
        return {
            "success": False,
            "error": f"Failed to get global index stats: {str(e)}"
        }

@app.post("/rag/force-recreate-index")
async def force_recreate_faiss_index():
    """Force recreate the global FAISS index by deleting corrupted files"""
    try:
        from app.services.rag_service import rag_service
        
        result = rag_service.force_recreate_faiss_index()
        return result
        
    except Exception as e:
        logger.error(f"Error force recreating FAISS index: {e}")
        return {
            "success": False,
            "error": f"Failed to force recreate FAISS index: {str(e)}"
        }

@app.post("/chat/global")
async def global_chat(query: str = Body(..., embed=True, description="Search query")):
    """Global chat interface that queries across all contracts using FAISS index"""
    try:
        from app.services.rag_service import rag_service
        
        result = rag_service.global_chat(query)
        return result
        
    except Exception as e:
        logger.error(f"Error in global chat: {e}")
        return {
            "success": False,
            "error": f"Global chat failed: {str(e)}",
            "query": query
        }

@app.get("/contracts/{contract_id}/chat/summary")
async def get_contract_chat_summary(contract_id: str):
    """
    Get a summary of available clauses for chat functionality.
    
    This endpoint provides information about what clauses are available
    for the RAG chat system to work with.
    """
    try:
        result = rag_service.get_contract_summary(contract_id)
        return result
    except Exception as e:
        logger.error(f"Error getting contract chat summary: {e}")
        raise HTTPException(status_code=500, detail=f"Summary error: {str(e)}")

@app.post("/contracts/search")
async def search_all_contract_clauses(
    query: str = Body(..., embed=True),
    top_k: int = Query(3, ge=1, le=10, description="Number of results to return")
):
    """
    Search for similar clauses across ALL contracts using semantic search.
    
    This endpoint performs vector similarity search across the global FAISS index
    to find the most relevant clauses from all contracts.
    
    Example:
    {
        "query": "payment terms"
    }
    """
    try:
        # Search for relevant clauses across all contracts
        relevant_clauses = rag_service.search_similar_clauses(query, top_k)
        
        return {
            "success": True,
            "query": query,
            "results": relevant_clauses,
            "total_results": len(relevant_clauses),
            "timestamp": datetime.utcnow().isoformat()
        }
    except Exception as e:
        logger.error(f"Error searching all contract clauses: {e}")
        raise HTTPException(status_code=500, detail=f"Search error: {str(e)}")

@app.get("/faiss/stats")
async def get_faiss_stats():
    """
    Get statistics about the global FAISS index.
    
    This endpoint provides information about the global FAISS index,
    including total clauses, contracts, and index size.
    """
    try:
        stats = rag_service.get_global_index_stats()
        return stats
    except Exception as e:
        logger.error(f"Error getting FAISS stats: {e}")
        raise HTTPException(status_code=500, detail=f"Stats error: {str(e)}")

# --- SYSTEM HEALTH AND STATUS ENDPOINTS ---

# Pydantic models for Vertex AI prediction requests
class PredictionInstance(BaseModel):
    operation: str
    parameters: Dict[str, Any] = Field(default_factory=dict)

class PredictionRequest(BaseModel):
    instances: List[PredictionInstance]

@app.post(os.environ.get("AIP_PREDICT_ROUTE", "/predict"))
async def predict(request: PredictionRequest):
    """
    Main prediction endpoint for Vertex AI.
    Handles different operations based on the 'operation' field in the instance.
    
    Example Instance for 'global_chat':
    {
        "operation": "global_chat",
        "parameters": {"query": "What are the termination clauses?"}
    }

    Example Instance for 'contract_chat':
    {
        "operation": "contract_chat",
        "parameters": {"contract_id": "some_id", "query": "What is the renewal date?"}
    }
    
    Example Instance for 'search_clauses':
    {
        "operation": "search_clauses",
        "parameters": {"query": "indemnity", "top_k": 5}
    }
    """
    predictions = []
    for instance in request.instances:
        operation = instance.operation
        params = instance.parameters
        
        try:
            if operation == "global_chat":
                query = params.get("query")
                if not query:
                    raise HTTPException(status_code=400, detail="Missing 'query' in parameters for global_chat")
                result = await rag_service.global_chat(query)
                predictions.append({"operation": operation, "result": result})

            elif operation == "contract_chat":
                contract_id = params.get("contract_id")
                query = params.get("query")
                if not contract_id or not query:
                    raise HTTPException(status_code=400, detail="Missing 'contract_id' or 'query' in parameters for contract_chat")
                result = await rag_service.chat_with_contract(contract_id, query)
                predictions.append({"operation": operation, "result": result})

            elif operation == "search_clauses":
                query = params.get("query")
                top_k = params.get("top_k", 3)
                if not query:
                    raise HTTPException(status_code=400, detail="Missing 'query' in parameters for search_clauses")
                result = await rag_service.search_and_summarize_clauses(query, top_k)
                predictions.append({"operation": operation, "result": result})
            
            else:
                predictions.append({"operation": operation, "error": f"Unknown operation: {operation}"})

        except Exception as e:
            logger.error(f"Error during prediction for operation {operation}: {e}")
            predictions.append({"operation": operation, "error": str(e)})
            
    return {"predictions": predictions}


@app.get(os.environ.get("AIP_HEALTH_ROUTE", "/health"), status_code=200)
def health_check():
    """Simple health check that doesn't depend on external services"""
    try:
        return {
            "status": "healthy", 
            "timestamp": datetime.utcnow().isoformat(),
            "service": "ai-contract-management",
            "version": "1.0.0"
        }
    except Exception as e:
        return {
            "status": "unhealthy",
            "error": str(e),
            "timestamp": datetime.utcnow().isoformat()
        }


@app.get("/status")
def system_status():
    """Get system status, including DB connection and other checks."""
    try:
        # Get basic statistics
        connectors_count = len(list_entities("connectors"))
        clauses_count = len(list_entities("clauses"))
        taxonomies_count = len(list_entities("taxonomies"))
        
        # Get active connectors
        active_connectors = [c for c in list_entities("connectors") if c.get("status") == "active"]
        
        return {
            "status": "operational",
            "statistics": {
                "connectors": connectors_count,
                "clauses": clauses_count,
                "taxonomies": taxonomies_count,
                "active_connectors": len(active_connectors)
            },
            "timestamp": datetime.utcnow().isoformat()
        }
    except Exception as e:
        return {
            "status": "error",
            "error": str(e),
            "timestamp": datetime.utcnow().isoformat()
        }

@app.get("/test/signed-url")
async def test_signed_url_generation():
    """Test endpoint for IAM-based signed URL generation"""
    try:
        # Test upload signed URL
        upload_url = await storage_service.generate_signed_url("test-file.pdf", expiration=300)
        
        # Test download signed URL (if you have a test file)
        download_url = None
        try:
            download_url = await storage_service.generate_download_signed_url(
                settings.RAW_BUCKET, 
                "test/test-file.pdf", 
                expiration=300
            )
        except Exception as e:
            logger.warning(f"Could not generate download URL (test file may not exist): {e}")
        
        return {
            "success": True,
            "upload_url": upload_url,
            "download_url": download_url,
            "signing_method": "IAM-based signing using service account credentials",
            "raw_bucket": settings.RAW_BUCKET,
            "upload_folder": "uploads"
        }
    except Exception as e:
        logger.error(f"Error testing signed URL generation: {e}")
        return {
            "success": False,
            "error": str(e),
            "signing_method": "IAM-based signing using service account credentials",
            "raw_bucket": settings.RAW_BUCKET,
            "upload_folder": "uploads"
        }

@app.get("/test/metadata-service")
async def test_metadata_service():
    """Test endpoint for metadata service connectivity"""
    try:
        from google.auth import default
        from google.auth.transport.requests import Request
        import time
        
        results = {
            "timestamp": datetime.utcnow().isoformat(),
            "tests": {}
        }
        
        # Test 1: Basic credential acquisition
        try:
            start_time = time.time()
            credentials, project = default()
            acquisition_time = time.time() - start_time
            
            results["tests"]["credential_acquisition"] = {
                "success": True,
                "credential_type": str(type(credentials)),
                "project": project,
                "acquisition_time_ms": round(acquisition_time * 1000, 2)
            }
        except Exception as e:
            results["tests"]["credential_acquisition"] = {
                "success": False,
                "error": str(e),
                "error_type": type(e).__name__
            }
        
        # Test 2: Token refresh
        if results["tests"]["credential_acquisition"]["success"]:
            try:
                start_time = time.time()
                if not credentials.valid or credentials.expired:
                    credentials.refresh(Request())
                refresh_time = time.time() - start_time
                
                results["tests"]["token_refresh"] = {
                    "success": True,
                    "token_valid": credentials.valid,
                    "token_expired": credentials.expired,
                    "refresh_time_ms": round(refresh_time * 1000, 2)
                }
            except Exception as e:
                results["tests"]["token_refresh"] = {
                    "success": False,
                    "error": str(e),
                    "error_type": type(e).__name__
                }
        
        # Test 3: Scoped credentials
        if results["tests"]["credential_acquisition"]["success"]:
            try:
                start_time = time.time()
                scoped_credentials = credentials.with_scopes([
                    'https://www.googleapis.com/auth/cloud-platform',
                    'https://www.googleapis.com/auth/integrations',
                    'https://www.googleapis.com/auth/integrations.execute'
                ])
                scoping_time = time.time() - start_time
                
                results["tests"]["scoped_credentials"] = {
                    "success": True,
                    "scoping_time_ms": round(scoping_time * 1000, 2)
                }
            except Exception as e:
                results["tests"]["scoped_credentials"] = {
                    "success": False,
                    "error": str(e),
                    "error_type": type(e).__name__
                }
        
        # Overall assessment
        successful_tests = sum(1 for test in results["tests"].values() if test.get("success", False))
        total_tests = len(results["tests"])
        
        results["summary"] = {
            "total_tests": total_tests,
            "successful_tests": successful_tests,
            "overall_success": successful_tests == total_tests
        }
        
        return results
        
    except Exception as e:
        logger.error(f"Error testing metadata service: {e}")
        return {
            "timestamp": datetime.utcnow().isoformat(),
            "error": str(e),
            "error_type": type(e).__name__,
            "summary": {
                "total_tests": 0,
                "successful_tests": 0,
                "overall_success": False
            }
        } 

@app.get("/test/cors")
async def test_cors():
    """Test endpoint to verify CORS is working correctly"""
    from fastapi.responses import JSONResponse
    response = JSONResponse(content={
        "message": "CORS test successful",
        "timestamp": datetime.utcnow().isoformat(),
        "cors_headers": {
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Methods": "GET, POST, PUT, DELETE, PATCH, OPTIONS",
            "Access-Control-Allow-Headers": "*"
        }
    })
    response.headers["Access-Control-Allow-Origin"] = "*"
    response.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, DELETE, PATCH, OPTIONS"
    response.headers["Access-Control-Allow-Headers"] = "*"
    return response 

# --- CONTRACT CREATION API ENDPOINTS ---
@app.post("/contract-creation/ai/start")
async def start_ai_contract_creation(request: ContractCreationRequest):
    """Start a new AI-driven contract creation session"""
    try:
        session_data = await contract_creation_service.start_ai_session(
            user_id=request.user_id,
            contract_type=request.contract_type,
            initial_context=request.initial_context
        )
        return session_data
    except Exception as e:
        logger.error(f"Failed to start AI contract creation session: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to start contract creation: {str(e)}")

@app.get("/contract-creation/available-types")
async def get_available_contract_types():
    """Get available contract types from the AI system"""
    try:
        # Get contract types from the AI service
        contract_types = await contract_creation_service.get_available_contract_types()
        return {"contract_types": contract_types}
    except Exception as e:
        logger.error(f"Failed to fetch available contract types: {str(e)}")
        # Return fallback contract types if AI service fails
        fallback_types = [
            "service_agreement",
            "nda", 
            "sales_contract",
            "employment_contract",
            "partnership_agreement",
            "licensing_agreement",
            "lease_agreement",
            "purchase_agreement",
            "consulting_agreement",
            "maintenance_agreement",
            "distribution_agreement",
            "franchise_agreement",
            "joint_venture_agreement",
            "merger_agreement",
            "acquisition_agreement"
        ]
        return {"contract_types": fallback_types}

@app.post("/contract-creation/ai/{session_id}/message")
async def ai_chat_message(session_id: str, message_data: dict = Body(...)):
    """Send a user message and get the assistant's next reply from Vertex AI."""
    try:
        logger.info(f"Received message data: {message_data}")
        message = message_data.get("message", "")
        if not message:
            raise HTTPException(status_code=400, detail="Message content is required")
        
        logger.info(f"Processing message: {message} for session: {session_id}")
        result = await contract_creation_service.send_ai_chat_message(session_id, message)
        logger.info(f"AI response result: {result}")
        return {"session_id": session_id, **result}
    except Exception as e:
        logger.error(f"Error sending AI chat message: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to send message: {str(e)}")

@app.post("/contract-creation/ai/{session_id}/finalize")
async def ai_finalize_contract(session_id: str):
    """Generate the final contract based on the chat history."""
    try:
        result = await contract_creation_service.finalize_ai_contract(session_id)
        return {"session_id": session_id, **result}
    except Exception as e:
        logger.error(f"Error finalizing AI contract: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to finalize contract: {str(e)}")
@app.post("/contract-creation/start")
async def start_contract_creation(request: ContractCreationRequest):
    """Start a new AI-powered contract creation session"""
    try:
        session = await contract_creation_service.create_session(
            contract_type=request.contract_type,
            user_id=request.user_id,
            initial_context=request.initial_context
        )
        
        # Get the first question
        first_question = await contract_creation_service.get_next_question(session["id"])
        
        return {
            "session_id": session["id"],
            "message": f"Started AI-powered contract creation for {session['contract_type']}. Let's begin with the first question.",
            "current_question": first_question,
            "progress": 0.0,
            "is_complete": False
        }
    except Exception as e:
        logger.error(f"Error starting AI-powered contract creation: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to start AI-powered contract creation: {str(e)}")

@app.post("/contract-creation/{session_id}/answer")
async def submit_contract_answer(session_id: str, answer: str = Body(...)):
    """Submit an answer to the current question"""
    try:
        result = await contract_creation_service.process_answer(session_id, answer)
        
        if result["is_complete"]:
            return {
                "session_id": session_id,
                "message": "Contract creation completed! Please review the generated contract.",
                "progress": 100.0,
                "is_complete": True,
                "contract_generated": True
            }
        else:
            # Get the next question
            next_question = await contract_creation_service.get_next_question(session_id)
            return {
                "session_id": session_id,
                "message": "Answer recorded. Here's the next question.",
                "current_question": next_question,
                "progress": result["progress"],
                "is_complete": False
            }
    except Exception as e:
        logger.error(f"Error processing answer: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to process answer: {str(e)}")

@app.get("/contract-creation/{session_id}")
async def get_contract_session(session_id: str):
    """Get contract creation session details"""
    try:
        session = contract_creation_service.get_session(session_id)
        if not session:
            raise HTTPException(status_code=404, detail="Session not found")
        return session
    except Exception as e:
        logger.error(f"Error getting session: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to get session: {str(e)}")

@app.get("/contract-creation/{session_id}/template")
async def get_contract_template_structure(session_id: str):
    """Get the AI-generated template structure for a contract creation session"""
    try:
        session = contract_creation_service.get_session(session_id)
        if not session:
            raise HTTPException(status_code=404, detail="Session not found")
        
        # Get the template structure based on contract type
        contract_type = session.get("contract_type", "")
        if not contract_type:
            raise HTTPException(status_code=400, detail="Contract type not found in session")
        
        # Generate or get the template structure
        template_structure = await contract_creation_service.get_template_structure(contract_type)
        
        return {
            "session_id": session_id,
            "contract_type": contract_type,
            "template_structure": template_structure,
            "message": f"Template structure generated for {contract_type}"
        }
    except Exception as e:
        logger.error(f"Error getting template structure: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to get template structure: {str(e)}")

@app.get("/contract-creation/{session_id}/messages")
async def get_contract_messages(session_id: str):
    """Get all messages for a contract creation session"""
    try:
        messages = await contract_creation_service.get_session_messages(session_id)
        return {"messages": messages}
    except Exception as e:
        logger.error(f"Error getting messages: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to get messages: {str(e)}")

@app.get("/contract-creation/templates")
async def get_contract_templates():
    """Get available contract templates"""
    try:
        templates = contract_creation_service.contract_templates
        return {
            "templates": [
                {
                    "id": key,
                    "name": template["name"],
                    "description": template["description"],
                    "total_questions": len(template["questions"])
                }
                for key, template in templates.items()
            ]
        }
    except Exception as e:
        logger.error(f"Error getting templates: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to get templates: {str(e)}")

@app.post("/contract-creation/{session_id}/review")
async def review_contract(session_id: str, review: ContractReviewRequest):
    """Review and approve/reject/modify the generated contract"""
    try:
        session = contract_creation_service.get_session(session_id)
        if not session:
            raise HTTPException(status_code=404, detail="Session not found")
        
        if session["status"] != "completed":
            raise HTTPException(status_code=400, detail="Contract not yet generated")
        
        if review.action == "approve":
            # Mark as approved
            await contract_creation_service.update_session(session_id, {"status": "approved"})
            return {"message": "Contract approved successfully"}
        
        elif review.action == "reject":
            # Mark as rejected
            await contract_creation_service.update_session(session_id, {"status": "rejected"})
            return {"message": "Contract rejected"}
        
        elif review.action == "modify":
            # Handle modifications
            if review.modifications:
                # Update contract data and regenerate
                session["contract_data"].update(review.modifications)
                session["status"] = "active"
                session["current_step"] = len(session["contract_data"])
                
                await contract_creation_service.update_session(session_id, session)
                return {"message": "Contract modified, please continue with additional questions"}
        
        elif review.action == "submit_legal":
            # Mark as pending legal review
            await contract_creation_service.update_session(session_id, {"status": "pending_legal"})
            return {"message": "Submitted for legal review", "status": "pending_legal"}
        
        raise HTTPException(status_code=400, detail="Invalid action")
        
    except Exception as e:
        logger.error(f"Error reviewing contract: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to review contract: {str(e)}")

@app.put("/contract-creation/{session_id}/update")
async def update_session(session_id: str, updates: dict):
    """Update session data"""
    try:
        session = contract_creation_service.get_session(session_id)
        if not session:
            raise HTTPException(status_code=404, detail="Session not found")
        
        # Update session with provided data
        await contract_creation_service.update_session(session_id, updates)
        
        return {"message": "Session updated successfully"}
        
    except Exception as e:
        logger.error(f"Error updating session: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to update session: {str(e)}")

@app.post("/contract-creation/validate/ai")
async def validate_contract_with_ai(request: dict):
    """Validate contract using AI and provide detailed feedback"""
    try:
        contract_text = request.get("contract_text")
        contract_type = request.get("contract_type")
        validation_type = request.get("validation_type", "comprehensive")
        
        if not contract_text or not contract_type:
            raise HTTPException(status_code=400, detail="Missing contract_text or contract_type")
        
        # Create AI prompt for comprehensive validation with better JSON formatting
        prompt = f"""You are a senior contract attorney and legal expert. Analyze this {contract_type} contract and provide validation feedback.

Contract Text:
{contract_text}

CRITICAL INSTRUCTIONS:
1. Return ONLY a valid JSON object
2. No explanations, markdown, or additional text
3. Use exactly this structure

Return this exact JSON format:
{{
    "summary": "Write a brief overall assessment of the contract quality and completeness",
    "issues": [
        "Write specific problems or missing elements found",
        "Each issue should be clear and actionable",
        "Include at least 1-3 issues if any are found"
    ],
    "recommendations": [
        "Write specific improvements needed", 
        "Each recommendation should be practical",
        "Include at least 1-3 recommendations"
    ]
}}

Focus on: legal completeness, missing clauses, unclear language, compliance, risk assessment.

JSON ONLY - NO OTHER TEXT:"""
        
        # Get AI validation
        ai_response = vertexai_service.generate_text(prompt)
        
        if not ai_response:
            raise HTTPException(status_code=500, detail="AI validation failed - no response generated")
        
        try:
            # Parse AI response as JSON with multiple attempt strategies
            import json
            
            # Log the raw response for debugging
            logger.info(f"Raw AI response (first 500 chars): {ai_response[:500]}...")
            
            # Clean the response
            cleaned_response = ai_response.strip()
            
            # Try direct JSON parsing first
            try:
                validation_result = json.loads(cleaned_response)
            except json.JSONDecodeError:
                # Try to extract JSON from markdown or other formatting
                if "```json" in cleaned_response:
                    start = cleaned_response.find("```json") + 7
                    end = cleaned_response.find("```", start)
                    if end > start:
                        json_text = cleaned_response[start:end].strip()
                        validation_result = json.loads(json_text)
                    else:
                        raise json.JSONDecodeError("Could not extract JSON from markdown", cleaned_response, 0)
                elif "{" in cleaned_response and "}" in cleaned_response:
                    # Try to extract just the JSON object
                    start = cleaned_response.find("{")
                    end = cleaned_response.rfind("}") + 1
                    json_text = cleaned_response[start:end]
                    validation_result = json.loads(json_text)
                else:
                    raise json.JSONDecodeError("No JSON found in response", cleaned_response, 0)
            
            # Validate structure and fix missing fields
            required_fields = ["summary", "issues", "recommendations"]
            for field in required_fields:
                if field not in validation_result:
                    logger.warning(f"Missing field '{field}' in AI response, adding default")
                    if field == "summary":
                        validation_result[field] = "AI validation completed with partial results"
                    elif field == "issues":
                        validation_result[field] = ["Some contract elements may need review"]
                    elif field == "recommendations":
                        validation_result[field] = ["Consider professional legal review"]
            
            # Ensure lists are actually lists and contain strings
            for list_field in ["issues", "recommendations"]:
                if not isinstance(validation_result[list_field], list):
                    validation_result[list_field] = [str(validation_result[list_field])] if validation_result[list_field] else []
                
                # Ensure all items in lists are strings
                validation_result[list_field] = [str(item) for item in validation_result[list_field]]
                
                # Ensure at least one item exists
                if not validation_result[list_field]:
                    if list_field == "issues":
                        validation_result[list_field] = ["No specific issues identified in initial review"]
                    else:
                        validation_result[list_field] = ["Contract appears to meet basic requirements"]
            
            # Ensure summary is a string
            validation_result["summary"] = str(validation_result["summary"]) if validation_result["summary"] else "Contract validation completed"
            
            logger.info(f"AI validation completed successfully for {contract_type}")
            return {
                "status": "success",
                "analysis": validation_result,
                "contract_type": contract_type
            }
            
        except (json.JSONDecodeError, ValueError) as e:
            logger.error(f"Failed to parse AI validation response: {e}")
            logger.error(f"AI response was: {ai_response}")
            
            # Try to extract useful information even from malformed responses
            summary = "AI validation completed but response format was unexpected"
            issues = ["AI response parsing failed - manual review recommended"]
            recommendations = ["Consider having a legal professional review this contract"]
            
            # Try to extract some meaningful content from the response
            if ai_response and len(ai_response) > 50:
                # If response contains recognizable contract terms, try to provide better feedback
                if any(term in ai_response.lower() for term in ["missing", "unclear", "incomplete", "needs", "should"]):
                    summary = "AI identified potential areas for improvement"
                    issues = ["AI analysis suggests some contract elements may need attention"]
                    recommendations = ["Review AI feedback and consider professional legal consultation"]
            
            return {
                "status": "success",
                "analysis": {
                    "summary": summary,
                    "issues": issues,
                    "recommendations": recommendations
                },
                "contract_type": contract_type,
                "debug_info": f"Original response: {ai_response[:200]}..." if ai_response else "No response received"
            }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in AI contract validation: {e}")
        raise HTTPException(status_code=500, detail=f"AI validation failed: {str(e)}")

@app.post("/contract-creation/validate/legal")
async def validate_contract_with_legal(request: dict):
    """Validate contract with legal team and send to DocuSign for signature"""
    try:
        contract_text = request.get("contract_text")
        contract_type = request.get("contract_type")
        legal_email = request.get("legal_email")
        session_id = request.get("session_id")
        pdf_content = request.get("pdf_content")  # Pre-generated PDF from frontend
        pdf_filename = request.get("pdf_filename")  # PDF filename from frontend
        
        if not all([contract_text, contract_type, legal_email, session_id]):
            raise HTTPException(status_code=400, detail="Missing required fields: contract_text, contract_type, legal_email, or session_id")
        
        # Validate email format
        import re
        email_pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
        if not re.match(email_pattern, legal_email):
            raise HTTPException(status_code=400, detail="Invalid email format")
        
        # Get session to verify it exists
        session = contract_creation_service.get_session(session_id)
        if not session:
            raise HTTPException(status_code=404, detail="Contract session not found")
        
        # Create AI prompt for legal validation
        legal_prompt = f"""
        You are a senior legal counsel specializing in {contract_type} contracts. Please perform a final legal review of this contract.
        
        Contract Text:
        {contract_text}
        
        Please provide a legal validation assessment in JSON format:
        {{
            "legal_status": "approved|requires_revision|rejected",
            "legal_notes": "Brief legal assessment notes",
            "risk_level": "low|medium|high",
            "compliance_status": "compliant|needs_review|non_compliant"
        }}
        
        Focus on legal enforceability, compliance, and risk assessment.
        Return only valid JSON.
        """
        
        # Get AI legal validation
        legal_ai_response = vertexai_service.generate_text(legal_prompt)
        
        legal_validation = {
            "legal_status": "approved",
            "legal_notes": "Contract appears legally sound and enforceable",
            "risk_level": "low",
            "compliance_status": "compliant"
        }
        
        if legal_ai_response:
            try:
                import json
                ai_legal_result = json.loads(legal_ai_response)
                if "legal_status" in ai_legal_result:
                    legal_validation = ai_legal_result
            except:
                logger.warning("Failed to parse AI legal validation, using default")
        
        # Integrate with DocuSign using GCP Integration Framework patterns
        # Use pre-generated PDF from frontend if available, otherwise fall back to generating one
        try:
            logger.info("Processing PDF for DocuSign integration")
            
            if pdf_content and pdf_filename:
                # Use the pre-generated PDF from frontend
                logger.info(f"Using pre-generated PDF: {pdf_filename} ({len(pdf_content)} chars)")
                pdf_base64 = pdf_content
            else:
                # Fallback: Generate PDF from contract text using reportlab
                logger.info("No pre-generated PDF provided, falling back to reportlab generation")
                
                from reportlab.lib.pagesizes import letter
                from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, PageBreak
                from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
                from reportlab.lib.units import inch
                from reportlab.lib.enums import TA_CENTER, TA_LEFT
                import io
                import base64
                
                # Create PDF in memory
                buffer = io.BytesIO()
                doc = SimpleDocTemplate(buffer, pagesize=letter)
                story = []
                
                # Get styles
                styles = getSampleStyleSheet()
                title_style = ParagraphStyle(
                    'CustomTitle',
                    parent=styles['Heading1'],
                    fontSize=20,
                    spaceAfter=30,
                    alignment=TA_CENTER,
                    textColor=styles['Heading1'].textColor
                )
                
                header_style = ParagraphStyle(
                    'CustomHeader',
                    parent=styles['Heading2'],
                    fontSize=14,
                    spaceAfter=12,
                    spaceBefore=20,
                    textColor=styles['Heading2'].textColor
                )
                
                body_style = ParagraphStyle(
                    'CustomBody',
                    parent=styles['Normal'],
                    fontSize=11,
                    spaceAfter=8,
                    alignment=TA_LEFT
                )
                
                # Contract Header
                contract_title = contract_type if contract_type.endswith(' Agreement') else f"{contract_type} Agreement"
                story.append(Paragraph(contract_title, title_style))
                story.append(Paragraph(f"This Agreement is made and entered into as of {datetime.now().strftime('%m/%d/%Y')}", body_style))
                story.append(Spacer(1, 20))
                
                # Add contract content
                story.append(Paragraph(contract_text, body_style))
                
                # Build PDF
                doc.build(story)
                buffer.seek(0)
                pdf_content_bytes = buffer.getvalue()
                buffer.close()
                
                # Convert to base64 for DocuSign
                pdf_base64 = base64.b64encode(pdf_content_bytes).decode('utf-8')
                pdf_filename = f"{contract_type.replace(' ', '_').lower()}_agreement.pdf"
                
                logger.info(f"Fallback PDF generated successfully: {len(pdf_content_bytes)} bytes")
            
            # Prepare contract data for DocuSign service
            contract_data = {
                "contract_text": contract_text,
                "contract_type": contract_type,
                "legal_email": legal_email,
                "session_id": session_id,
                "legal_validation": legal_validation,
                "timestamp": datetime.now().isoformat(),
                "pdf_content": pdf_base64,
                "pdf_filename": pdf_filename
            }
            
            # Use DocuSign service to create and send envelope
            docusign_result = docusign_service.create_and_send_envelope(contract_data)
            
            if docusign_result.get("success"):
                docusign_status = "sent"
                envelope_id = docusign_result.get("envelope_id", "unknown")
                docusign_message = f"Document sent to DocuSign successfully. Envelope ID: {envelope_id}"
                logger.info(f"DocuSign integration successful: {envelope_id}")
            else:
                docusign_status = "failed"
                error_msg = docusign_result.get("error", "Unknown error")
                docusign_message = f"DocuSign integration failed: {error_msg}"
                logger.error(f"DocuSign integration failed: {error_msg}")
                
        except Exception as e:
            logger.error(f"DocuSign integration error: {e}")
            docusign_status = "error"
            docusign_message = f"DocuSign integration error: {str(e)}"
        
        # Update session with legal validation status
        try:
            contract_creation_service.update_session_legal_status(session_id, legal_validation, docusign_status)
        except Exception as e:
            logger.warning(f"Failed to update session legal status: {e}")
        
        return {
            "status": "success",
            "message": "Legal validation completed and document sent to DocuSign",
            "legal_validation": legal_validation,
            "docusign_status": docusign_status,
            "docusign_message": docusign_message,
            "contract_type": contract_type,
            "legal_email": legal_email
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in legal contract validation: {e}")
        raise HTTPException(status_code=500, detail=f"Legal validation failed: {str(e)}")

@app.post("/contract-creation/enhance-answer")
async def enhance_user_answer(
    request: dict
):
    """Enhance user's answer using AI to make it more professional and contract-appropriate"""
    try:
        contract_type = request.get("contract_type")
        field_name = request.get("field_name")
        user_answer = request.get("user_answer")
        context = request.get("context")
        
        if not all([contract_type, field_name, user_answer]):
            raise HTTPException(status_code=400, detail="Missing required fields")
        
        # Create AI prompt for enhancement
        prompt = f"""
        You are a senior contract attorney. The user is drafting a {contract_type} contract and has provided an answer for the field "{field_name}".
        
        Context: {context}
        User's answer: "{user_answer}"
        
        Please enhance this answer to make it:
        1. More professional and legally precise
        2. Appropriate for a {contract_type} contract
        3. Clear and unambiguous
        4. Follow standard legal language conventions
        
        Return only the enhanced answer, no explanations or additional text.
        If the user's answer is already professional and complete, return it as-is.
        """
        
        # Get AI enhancement
        enhanced_answer = vertexai_service.generate_text(prompt)
        
        if not enhanced_answer:
            # If AI fails, return original answer
            enhanced_answer = user_answer
        
        return {
            "enhanced_answer": enhanced_answer,
            "original_answer": user_answer,
            "field_name": field_name,
            "contract_type": contract_type
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error enhancing user answer: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to enhance answer: {str(e)}")

@app.post("/contract-creation/enhance-answers-bulk")
async def enhance_answers_bulk(
    request: dict
):
    """Enhance multiple user answers using AI in a single LLM call"""
    try:
        import time
        start_time = time.time()
        
        contract_type = request.get("contract_type")
        fields_data = request.get("fields_data", [])
        
        if not contract_type or not fields_data:
            raise HTTPException(status_code=400, detail="Missing required fields: contract_type and fields_data")
        
        if not isinstance(fields_data, list) or len(fields_data) == 0:
            raise HTTPException(status_code=400, detail="fields_data must be a non-empty list")
        
        logger.info(f"Bulk enhancement request: {contract_type} contract, {len(fields_data)} fields")
        
        # Create bulk AI prompt for enhancement
        prompt = f"""
        You are a senior contract attorney. The user is drafting a {contract_type} contract and has provided answers for multiple fields.
        
        Please enhance each answer to make it:
        1. More professional and legally precise
        2. Appropriate for a {contract_type} contract
        3. Clear and unambiguous
        4. Follow standard legal language conventions
        
        For each field, return the enhanced answer only. If an answer is already professional and complete, return it as-is.
        
        Return the results in this exact JSON format:
        {{
            "enhanced_answers": [
                {{
                    "field_name": "field_name_here",
                    "enhanced_answer": "enhanced_answer_here"
                }}
            ]
        }}
        
        Fields to enhance:
        """
        
        # Add each field to the prompt
        for field_data in fields_data:
            field_name = field_data.get("field_name")
            user_answer = field_data.get("user_answer")
            context = field_data.get("context", "")
            
            if field_name and user_answer:
                prompt += f"""
        Field: {field_name}
        Context: {context}
        User's answer: "{user_answer}"
        """
        
        prompt += """
        
        Remember: Return only the JSON response with enhanced answers. No explanations or additional text.
        """
        
        # Get AI enhancement for all fields in one call
        logger.info(f"Making single LLM call for {len(fields_data)} fields")
        enhanced_response = vertexai_service.generate_text(prompt)
        
        # Parse the AI response
        try:
            # Try to extract JSON from the response
            import re
            json_match = re.search(r'\{.*\}', enhanced_response, re.DOTALL)
            if json_match:
                parsed_response = json.loads(json_match.group())
            else:
                # If no JSON found, try to parse the entire response
                parsed_response = json.loads(enhanced_response)
            
            enhanced_answers = parsed_response.get("enhanced_answers", [])
            
            # Validate and format the response
            result = {
                "enhanced_answers": [],
                "contract_type": contract_type,
                "total_fields": len(fields_data),
                "successfully_enhanced": len(enhanced_answers)
            }
            
            for enhanced_item in enhanced_answers:
                field_name = enhanced_item.get("field_name")
                enhanced_answer = enhanced_item.get("enhanced_answer")
                
                if field_name and enhanced_answer:
                    result["enhanced_answers"].append({
                        "field_name": field_name,
                        "enhanced_answer": enhanced_answer,
                        "original_answer": next((f.get("user_answer") for f in fields_data if f.get("field_name") == field_name), "")
                    })
            
            elapsed_time = time.time() - start_time
            logger.info(f"Bulk enhancement completed in {elapsed_time:.2f}s: {len(enhanced_answers)}/{len(fields_data)} fields enhanced successfully")
            
            return result
            
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse AI response as JSON: {e}")
            logger.error(f"AI Response: {enhanced_response}")
            
            # Fallback: return original answers if AI response parsing fails
            fallback_result = {
                "enhanced_answers": [],
                "contract_type": contract_type,
                "total_fields": len(fields_data),
                "successfully_enhanced": 0,
                "error": "AI response parsing failed, returning original answers"
            }
            
            for field_data in fields_data:
                field_name = field_data.get("field_name")
                user_answer = field_data.get("user_answer")
                if field_name and user_answer:
                    fallback_result["enhanced_answers"].append({
                        "field_name": field_name,
                        "enhanced_answer": user_answer,  # Return original as fallback
                        "original_answer": user_answer
                    })
            
            return fallback_result
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in bulk answer enhancement: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to enhance answers in bulk: {str(e)}")

@app.post("/contract-creation/{session_id}/upload")
async def upload_generated_contract(
    session_id: str,
    file: UploadFile = File(...),
    taxonomy_id: str = Form(...),
    name: str = Form(None)
):
    """Upload the generated contract as a document"""
    try:
        # Verify session exists and is completed
        session = contract_creation_service.get_session(session_id)
        if not session:
            raise HTTPException(status_code=404, detail="Session not found")
        
        logger.info(f"Session status: {session.get('status')}, contract_type: {session.get('contract_type')}")
        
        # Check if session is ready for upload (has final contract text or is completed/approved)
        if (session["status"] != "completed" and 
            session["status"] != "approved" and 
            not session.get("final_contract_text")):
            raise HTTPException(status_code=400, detail="Contract not yet completed or approved")
        
        # Validate PDF file type
        from app.utils.pdf_validator import validate_pdf_file
        is_valid, error_message = validate_pdf_file(file)
        if not is_valid:
            logger.error(f"[UPLOAD] PDF validation failed: {error_message}")
            raise HTTPException(
                status_code=400,
                detail={
                    "error": "Invalid file type",
                    "message": error_message,
                    "filename": file.filename
                }
            )
        
        logger.info(f"[UPLOAD] PDF validation passed for file: {file.filename}")
        
        # Create contract metadata
        contract_id = str(uuid.uuid4())
        destination_blob_name = f"{contract_id}_{file.filename}"
        
        # Log file details for debugging
        logger.info(f"File details - filename: {file.filename}, content_type: {file.content_type}, size: {file.size}")
        
        # Upload file to GCS
        try:
            gcs_uri = upload_file_to_gcs(file, destination_blob_name)
            logger.info(f"File uploaded to GCS successfully: {gcs_uri}")
        except Exception as gcs_error:
            logger.error(f"GCS upload failed: {gcs_error}")
            raise HTTPException(status_code=500, detail=f"GCS upload failed: {str(gcs_error)}")
        
        # Get taxonomy
        taxonomy = get_entity("taxonomies", taxonomy_id) if taxonomy_id else None
        if not taxonomy:
            raise HTTPException(status_code=400, detail="Invalid taxonomy_id")
        
        # Create contract record
        contract_data = {
            "id": contract_id,
            "name": name if name else f"Generated {session['contract_type'].replace('_', ' ').title()}",
            "filename": file.filename,
            "gcs_uri": gcs_uri,
            "taxonomy_id": taxonomy_id,
            "taxonomy_name": taxonomy.get("name"),
            "status": "completed",
            "uploaded_at": datetime.utcnow().isoformat(),
            "file_size": file.size,
            "content_type": file.content_type,
            "metadata": {
                "original_filename": file.filename,
                "upload_method": "contract_creation",
                "creation_session_id": session_id,
                "contract_type": session["contract_type"]
            }
        }
        
        await create_contract(contract_data)
        
        # Update session with uploaded contract ID
        await contract_creation_service.update_session(session_id, {
            "uploaded_contract_id": contract_id,
            "status": "uploaded"
        })
        
        return {
            "message": "Contract uploaded successfully",
            "contract_id": contract_id,
            "session_id": session_id
        }
        
    except Exception as e:
        import traceback
        logger.error(f"Error uploading generated contract: {e}")
        logger.error(f"Full traceback: {traceback.format_exc()}")
        raise HTTPException(status_code=500, detail=f"Failed to upload contract: {str(e)}")

@app.post("/contract-creation/{session_id}/generate-pdf")
async def generate_contract_pdf(
    session_id: str,
    request: dict = Body(...)
):
    """Generate a PDF from the contract text and upload it"""
    try:
        # Verify session exists and has final contract text
        session = contract_creation_service.get_session(session_id)
        if not session:
            raise HTTPException(status_code=404, detail="Session not found")
        
        contract_text = session.get("final_contract_text")
        if not contract_text:
            raise HTTPException(status_code=400, detail="No final contract text found in session")
        
        contract_name = request.get("name", f"Generated {session['contract_type'].replace('_', ' ').title()}")
        taxonomy_id = request.get("taxonomy_id")
        pdf_content = request.get("pdf_content")  # Pre-generated PDF from frontend
        pdf_filename = request.get("pdf_filename")  # PDF filename from frontend
        
        if not taxonomy_id:
            raise HTTPException(status_code=400, detail="taxonomy_id is required")
        
        # Get taxonomy
        taxonomy = get_entity("taxonomies", taxonomy_id)
        if not taxonomy:
            raise HTTPException(status_code=400, detail="Invalid taxonomy_id")
        
        # Use pre-generated PDF from frontend if available, otherwise fall back to generating one
        if pdf_content and pdf_filename:
            logger.info(f"Using pre-generated PDF from frontend: {pdf_filename} ({len(pdf_content)} chars)")
            
            # Convert base64 to bytes for GCS upload
            import base64
            try:
                pdf_bytes = base64.b64decode(pdf_content)
                logger.info(f"Converted base64 PDF to {len(pdf_bytes)} bytes")
            except Exception as decode_error:
                logger.error(f"Failed to decode base64 PDF: {decode_error}")
                raise HTTPException(status_code=400, detail="Invalid PDF content format")
            
            # Create contract metadata
            contract_id = str(uuid.uuid4())
            destination_blob_name = f"{contract_id}_{pdf_filename}"
            
            # Upload PDF to GCS
            try:
                # Create a file-like object for upload
                import io  # Import io here to ensure it's in scope
                
                class PDFFile:
                    def __init__(self, pdf_bytes, filename):
                        self.file = io.BytesIO(pdf_bytes)
                        self.filename = filename
                        self.content_type = "application/pdf"
                        self.size = len(pdf_bytes)
                
                pdf_file = PDFFile(pdf_bytes, pdf_filename)
                gcs_uri = upload_file_to_gcs(pdf_file, destination_blob_name)
                logger.info(f"Pre-generated PDF uploaded to GCS successfully: {gcs_uri}")
                
            except Exception as gcs_error:
                logger.error(f"GCS upload failed: {gcs_error}")
                raise HTTPException(status_code=500, detail=f"GCS upload failed: {str(gcs_error)}")
            
        else:
            # Fallback: Generate PDF from contract text using reportlab
            logger.info("No pre-generated PDF provided, falling back to reportlab generation")
            
            try:
                from reportlab.lib.pagesizes import letter
                from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, PageBreak
                from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
                from reportlab.lib.units import inch
                from reportlab.lib import colors
                from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_JUSTIFY
                import io
                import re
                
                logger.info(f"Starting PDF generation for contract: {contract_name}")
                logger.info(f"Contract text length: {len(contract_text)} characters")
                logger.info(f"Contract text preview: {contract_text[:200]}...")
                
                # Create PDF in memory
                buffer = io.BytesIO()
                doc = SimpleDocTemplate(buffer, pagesize=letter, 
                                         leftMargin=0.75*inch, rightMargin=0.75*inch,
                                         topMargin=0.75*inch, bottomMargin=0.75*inch)
                story = []
                
                # Get styles
                styles = getSampleStyleSheet()
                
                # Enhanced title style
                title_style = ParagraphStyle(
                    'CustomTitle',
                    parent=styles['Heading1'],
                    fontSize=20,
                    spaceAfter=20,
                    spaceBefore=10,
                    alignment=TA_CENTER,
                    textColor=colors.darkblue,
                    fontName='Helvetica-Bold'
                )
                
                # Enhanced subtitle style
                subtitle_style = ParagraphStyle(
                    'CustomSubtitle',
                    parent=styles['Normal'],
                    fontSize=12,
                    spaceAfter=30,
                    alignment=TA_CENTER,
                    textColor=colors.darkblue,
                    fontName='Helvetica'
                )
                
                # Enhanced section header style
                header_style = ParagraphStyle(
                    'SectionHeader',
                    parent=styles['Heading2'],
                    fontSize=14,
                    spaceAfter=8,
                    spaceBefore=20,
                    textColor=colors.darkblue,
                    fontName='Helvetica-Bold',
                    leftIndent=0
                )
                
                # Enhanced body style
                body_style = ParagraphStyle(
                    'CustomBody',
                    parent=styles['Normal'],
                    fontSize=11,
                    spaceAfter=8,
                    spaceBefore=6,
                    alignment=TA_JUSTIFY,
                    fontName='Helvetica',
                    leftIndent=0,
                    rightIndent=0
                )
                
                # Enhanced numbered list style
                numbered_style = ParagraphStyle(
                    'NumberedList',
                    parent=styles['Normal'],
                    fontSize=11,
                    spaceAfter=8,
                    spaceBefore=6,
                    alignment=TA_LEFT,
                    fontName='Helvetica',
                    leftIndent=0.2*inch,
                    rightIndent=0
                )
                
                # Add title
                contract_title = contract_name if contract_name.endswith(' Agreement') else f"{contract_name} Agreement"
                story.append(Paragraph(contract_title, title_style))
                
                # Add date
                story.append(Paragraph(f"This Agreement is made and entered into as of {datetime.now().strftime('%B %d, %Y')}", subtitle_style))
                
                # Add separator line
                story.append(Spacer(1, 20))
                
                # Process contract text with improved formatting
                if '\n\n' in contract_text:
                    # Split by double newlines for major sections
                    paragraphs = contract_text.split('\n\n')
                    logger.info(f"Split contract into {len(paragraphs)} paragraphs using double newlines")
                else:
                    # Fallback: split by single newlines if no double newlines found
                    paragraphs = contract_text.split('\n')
                    logger.info(f"Split contract into {len(paragraphs)} paragraphs using single newlines")
                
                processed_paragraphs = 0
                for para in paragraphs:
                    if para.strip():
                        clean_text = para.strip()
                        
                        # Skip separator lines
                        if clean_text.startswith('=') or clean_text.startswith('-'):
                            logger.debug(f"Skipping separator line: {clean_text[:30]}...")
                            continue
                        
                        # Handle section headers (numbered items or all-caps headers)
                        if (re.match(r'^\d+\.', clean_text) or 
                            (clean_text.isupper() and ':' in clean_text) or
                            (len(clean_text) < 100 and clean_text.endswith(':'))):
                            
                            # Clean up header text
                            header_text = clean_text
                            if header_text.endswith(':'):
                                header_text = header_text[:-1]  # Remove trailing colon
                            
                            story.append(Paragraph(header_text, header_style))
                            logger.debug(f"Added header paragraph: {header_text[:50]}...")
                            
                        # Handle numbered list items
                        elif re.match(r'^\d+\.', clean_text):
                            # Format as numbered list item
                            story.append(Paragraph(clean_text, numbered_style))
                            logger.debug(f"Added numbered item: {clean_text[:50]}...")
                            
                        else:
                            # Regular paragraph content
                            # Clean up text: replace single newlines with spaces, preserve paragraph breaks
                            clean_text = re.sub(r'\n(?!\n)', ' ', clean_text)
                            
                            # Skip very short paragraphs that are likely formatting artifacts
                            if len(clean_text.strip()) > 10:
                                story.append(Paragraph(clean_text, body_style))
                                logger.debug(f"Added content paragraph: {clean_text[:50]}...")
                            
                        processed_paragraphs += 1
                
                logger.info(f"Processed {processed_paragraphs} paragraphs for PDF generation")
                
                # Build PDF
                doc.build(story)
                buffer.seek(0)
                
                logger.info(f"PDF built successfully, size: {len(buffer.getvalue())} bytes")
                
                # Create contract metadata
                contract_id = str(uuid.uuid4())
                pdf_filename = f"{contract_name.replace(' ', '_')}.pdf"
                destination_blob_name = f"{contract_id}_{pdf_filename}"
                
                # Upload PDF to GCS
                try:
                    # Create a file-like object for upload
                    import io  # Import io here to ensure it's in scope
                    
                    class PDFFile:
                        def __init__(self, buffer, filename):
                            self.file = buffer
                            self.filename = filename
                            self.content_type = "application/pdf"
                            self.size = len(buffer.getvalue())
                    
                    pdf_file = PDFFile(buffer, pdf_filename)
                    gcs_uri = upload_file_to_gcs(pdf_file, destination_blob_name)
                    logger.info(f"Generated PDF uploaded to GCS successfully: {gcs_uri}")
                    
                except Exception as gcs_error:
                    logger.error(f"GCS upload failed: {gcs_error}")
                    raise HTTPException(status_code=500, detail=f"GCS upload failed: {str(gcs_error)}")
                
            except ImportError:
                logger.error("ReportLab not available for PDF generation")
                raise HTTPException(status_code=500, detail="PDF generation not available - ReportLab library missing")
            except Exception as pdf_error:
                logger.error(f"PDF generation failed: {pdf_error}")
                raise HTTPException(status_code=500, detail=f"PDF generation failed: {str(pdf_error)}")
        
        # Create contract record
        contract_data = {
            "id": contract_id,
            "name": contract_name,
            "filename": pdf_filename,
            "gcs_uri": gcs_uri,
            "taxonomy_id": taxonomy_id,
            "taxonomy_name": taxonomy.get("name"),
            "status": "completed",
            "uploaded_at": datetime.utcnow().isoformat(),
            "file_size": pdf_file.size,
            "content_type": "application/pdf",
            "metadata": {
                "original_filename": pdf_filename,
                "upload_method": "contract_creation_pdf",
                "creation_session_id": session_id,
                "contract_type": session["contract_type"]
            }
        }
        
        await create_contract(contract_data)
        
        # Update session with uploaded contract ID
        await contract_creation_service.update_session(session_id, {
            "uploaded_contract_id": contract_id,
            "status": "uploaded"
        })
        
        return {
            "message": "Contract PDF generated and uploaded successfully",
            "contract_id": contract_id,
            "session_id": session_id,
            "pdf_filename": pdf_filename,
            "gcs_uri": gcs_uri
        }
        
    except Exception as e:
        import traceback
        logger.error(f"Error generating contract PDF: {e}")
        logger.error(f"Full traceback: {traceback.format_exc()}")
        raise HTTPException(status_code=500, detail=f"Failed to generate contract PDF: {str(e)}")

@app.on_event("startup")
async def startup_event():
    """Startup tasks"""
    async def cleanup_websockets():
        while True:
            try:
                websocket_service.cleanup_dead_connections()
                await asyncio.sleep(30)  # Clean up every 30 seconds
            except Exception as e:
                logger.error(f"Error in WebSocket cleanup task: {e}")
                await asyncio.sleep(30)
    
    # Start cleanup task in background
    asyncio.create_task(cleanup_websockets()) 

@app.get("/health")
async def health_check():
    """Health check endpoint"""
    from app.services.model_armor_service import model_armor_service
    return {
        "status": "healthy",
        "timestamp": datetime.now().isoformat(),
        "services": {
            "contract_creation": "active",
            "vertex_ai": "active",
            "gcp_integration_framework": "active",
            "docusign_service": "active" if docusign_service else "inactive",
            "model_armor": "active" if model_armor_service.enabled else "inactive"
        }
    }

@app.get("/model-armor/status")
async def model_armor_status():
    """Get Model Armor security service status"""
    from app.services.model_armor_service import model_armor_service
    return model_armor_service.get_status()

@app.post("/model-armor/test")
async def test_model_armor(prompt: str):
    """Test Model Armor sanitization on a prompt"""
    from app.services.model_armor_service import model_armor_service
    result = model_armor_service.sanitize_user_prompt(prompt)
    return {
        "result": result.result.value,
        "is_safe": result.is_safe,
        "threats_detected": result.threats_detected,
        "error_message": result.error_message
    }

@app.post("/model-armor/test-raw")
async def test_model_armor_raw(prompt: str):
    """Test Model Armor and return raw API response for debugging"""
    from google.api_core.client_options import ClientOptions
    from google.cloud import modelarmor_v1
    import os
    
    project_id = os.getenv("MODEL_ARMOR_PROJECT_ID") or os.getenv("PROJECT_ID")
    location = os.getenv("MODEL_ARMOR_LOCATION", "us-central1")
    template_id = os.getenv("MODEL_ARMOR_TEMPLATE_ID")
    
    client = modelarmor_v1.ModelArmorClient(
        transport="rest",
        client_options=ClientOptions(
            api_endpoint=f"modelarmor.{location}.rep.googleapis.com"
        )
    )
    
    user_prompt_data = modelarmor_v1.DataItem(text=prompt)
    request = modelarmor_v1.SanitizeUserPromptRequest(
        name=f"projects/{project_id}/locations/{location}/templates/{template_id}",
        user_prompt_data=user_prompt_data,
    )
    
    response = client.sanitize_user_prompt(request=request)
    
    # Convert response to dict for JSON serialization
    result = {
        "sanitization_result": {
            "filter_match_state": str(response.sanitization_result.filter_match_state) if response.sanitization_result else None,
            "filter_results": {}
        }
    }
    
    if response.sanitization_result and response.sanitization_result.filter_results:
        for key, value in response.sanitization_result.filter_results.items():
            result["sanitization_result"]["filter_results"][key] = str(value)
    
    return result

@app.get("/docusign/status")
async def docusign_status():
    """Check DocuSign integration status via GCP Integration Framework"""
    try:
        # Get DocuSign connector configuration through service
        connector = docusign_service._get_docusign_connector()
        
        if not connector:
            return {
                "status": "error",
                "message": "DocuSign connector not found in GCP Integration Framework",
                "configuration": {
                    "framework": "GCP Integration Framework",
                    "connector_id": "docusign_connector",
                    "configured": False
                }
            }
        
        # Check service availability
        service_available = True
        try:
            # Test service initialization
            test_service = docusign_service
            service_available = test_service is not None
        except Exception as e:
            service_available = False
            logger.warning(f"DocuSign service not available: {e}")
        
        config_info = {
            "framework": "GCP Integration Framework",
            "connector_id": connector.get("id"),
            "connector_name": connector.get("name"),
            "connector_type": connector.get("type"),
            "endpoint": connector.get("endpoint"),
            "connection_id": connector.get("connection_id"),
            "status": connector.get("status"),
            "operations": connector.get("operations", []),
            "service_available": service_available,
            "service_patterns": "Replicates Orchestrator Agent patterns"
        }
        
        return {
            "status": "success",
            "configuration": config_info,
            "message": "DocuSign integration status retrieved using GCP Integration Framework patterns"
        }
        
    except Exception as e:
        logger.error(f"Error checking DocuSign status: {e}")
        return {
            "status": "error",
            "message": f"Failed to check DocuSign status: {str(e)}"
        }

# Contract Renewal Endpoints
@app.post("/contracts/{contract_id}/renewal", response_model=ContractRenewalResponse)
async def create_contract_renewal_api(
    contract_id: str, 
    renewal_request: ContractRenewalRequest
):
    """Create a new contract renewal request"""
    try:
        renewal_data = create_contract_renewal({
            **renewal_request.dict(),
            "contract_id": contract_id
        })
        
        return ContractRenewalResponse(
            renewal_id=renewal_data["id"],
            contract_id=contract_id,
            status=renewal_data["status"],
            message="Renewal request created successfully",
            renewal_date=renewal_data["renewal_date"],
            renewal_terms=renewal_data.get("renewal_terms")
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/contracts/{contract_id}/renewals", response_model=List[ContractRenewalHistory])
async def get_contract_renewals_api(
    contract_id: str,
    status: Optional[str] = None
):
    """Get renewal history for a specific contract"""
    try:
        renewals = get_contract_renewals(contract_id=contract_id, status=status)
        return renewals
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.put("/contracts/{contract_id}/renewal/{renewal_id}/status")
async def update_renewal_status_api(
    contract_id: str,
    renewal_id: str,
    status: str,
    new_contract_id: Optional[str] = None
):
    """Update renewal status"""
    try:
        result = update_renewal_status(renewal_id, status, new_contract_id)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/contracts/renewals/due")
async def get_contracts_due_for_renewal_api(days_ahead: int = 30):
    """Get contracts due for renewal within specified days"""
    try:
        contracts_due = get_contracts_due_for_renewal(days_ahead)
        return {
            "contracts_due": contracts_due,
            "count": len(contracts_due),
            "days_ahead": days_ahead
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.put("/contracts/{contract_id}/renewal-settings")
async def update_contract_renewal_settings_api(
    contract_id: str,
    settings: ContractRenewalSettings
):
    """Update contract renewal settings"""
    try:
        result = update_contract_renewal_settings(contract_id, settings.dict())
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/contracts/{contract_id}/renewal-settings")
async def get_contract_renewal_settings_api(contract_id: str):
    """Get renewal settings for a specific contract"""
    try:
        settings = get_contract_renewal_settings(contract_id)
        if not settings:
            raise HTTPException(status_code=404, detail="Renewal settings not found")
        return settings
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/contracts/{contract_id}/renewal/execute")
async def execute_contract_renewal_api(
    contract_id: str,
    renewal_data: dict
):
    """Execute a contract renewal by creating a new contract"""
    try:
        result = create_renewal_contract(contract_id, renewal_data)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# === RENEWAL AUTOMATION ENDPOINTS ===

@app.get("/contracts/{contract_id}/renewal/analysis")
async def get_contract_renewal_analysis(contract_id: str):
    """Get AI analysis results for contract renewal"""
    try:
        db = get_firestore_client()
        analysis_doc = db.collection("contract_renewal_analysis").document(f"{contract_id}_renewal_analysis").get()
        
        if not analysis_doc.exists:
            raise HTTPException(status_code=404, detail="Renewal analysis not found")
        
        return analysis_doc.to_dict()
    except Exception as e:
        logger.error(f"Failed to get renewal analysis for {contract_id}: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/contracts/{contract_id}/renewal/automation-status")
async def get_renewal_automation_status(contract_id: str):
    """Get the status of renewal automation for a contract"""
    try:
        result = await renewal_automation_service.get_renewal_status(contract_id)
        return result
    except Exception as e:
        logger.error(f"Failed to get renewal automation status: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/renewal/execute-reminder")
async def execute_renewal_reminder(reminder_request: Dict[str, Any] = Body(...)):
    """Execute scheduled renewal reminder (called by Cloud Scheduler)"""
    try:
        contract_id = reminder_request.get("contract_id")
        reminder_type = reminder_request.get("reminder_type")
        reminder_data = reminder_request.get("reminder_data")
        
        if not all([contract_id, reminder_type, reminder_data]):
            raise HTTPException(status_code=400, detail="Missing required fields")
        
        result = await renewal_automation_service.execute_renewal_reminder(
            contract_id, reminder_type, reminder_data
        )
        return result
    except Exception as e:
        logger.error(f"Failed to execute renewal reminder: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/contracts/renewal/batch-check")
async def batch_check_renewal_status():
    """Batch check renewal status for all active renewals"""
    try:
        # Get all active renewal trackings
        db = get_firestore_client()
        active_renewals = db.collection("contract_renewal_tracking").where(
            "status", "in", ["scheduled", "awaiting_signatures", "in_progress"]
        ).stream()
        
        results = []
        successful = 0
        failed = 0
        
        for renewal_doc in active_renewals:
            contract_id = renewal_doc.id
            try:
                status = await renewal_automation_service.get_renewal_status(contract_id)
                results.append({
                    "contract_id": contract_id,
                    "status": status
                })
                successful += 1
            except Exception as e:
                results.append({
                    "contract_id": contract_id,
                    "error": str(e)
                })
                failed += 1
        
        return {
            "results": results,
            "total_checked": len(results),
            "successful": successful,
            "failed": failed
        }
    except Exception as e:
        logger.error(f"Failed batch renewal status check: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/contracts/{contract_id}/renewal/manual-trigger")
async def manually_trigger_renewal_process(contract_id: str):
    """Manually trigger renewal process for a contract"""
    try:
        # Get contract data
        contract = get_contract(contract_id)
        if not contract:
            raise HTTPException(status_code=404, detail="Contract not found")
        
        # Get GCS URI from contract
        gcs_uri = contract.get("gcs_uri")
        if not gcs_uri:
            raise HTTPException(status_code=400, detail="Contract GCS URI not found")
        
        # Run renewal analysis manually
        analysis_result = await renewal_automation_service.analyze_contract_for_renewal(contract_id, gcs_uri)
        
        return {
            "status": "success",
            "contract_id": contract_id,
            "analysis_result": analysis_result,
            "message": "Renewal analysis completed successfully"
        }
    except Exception as e:
        logger.error(f"Failed to manually trigger renewal process: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/contracts/renewals/dashboard")
async def get_renewals_dashboard():
    """Get dashboard data for contract renewals"""
    try:
        db = get_firestore_client()
        
        # Get renewal statistics
        renewal_trackings = list(db.collection("contract_renewal_tracking").stream())
        
        stats = {
            "total_renewals": len(renewal_trackings),
            "scheduled": 0,
            "awaiting_signatures": 0,
            "in_progress": 0,
            "completed": 0,
            "failed": 0
        }
        
        upcoming_renewals = []
        overdue_renewals = []
        
        current_time = datetime.utcnow()
        
        for doc in renewal_trackings:
            data = doc.to_dict()
            status = data.get("status", "unknown")
            
            # Count by status
            if status in stats:
                stats[status] += 1
            
            # Check for upcoming and overdue renewals
            expiration_date_str = data.get("expiration_date")
            if expiration_date_str:
                try:
                    expiration_date = datetime.fromisoformat(expiration_date_str)
                    days_until_expiration = (expiration_date - current_time).days
                    
                    if days_until_expiration < 0:
                        overdue_renewals.append({
                            "contract_id": doc.id,
                            "expiration_date": expiration_date_str,
                            "days_overdue": abs(days_until_expiration),
                            "status": status
                        })
                    elif days_until_expiration <= 30:
                        upcoming_renewals.append({
                            "contract_id": doc.id,
                            "expiration_date": expiration_date_str,
                            "days_until_expiration": days_until_expiration,
                            "status": status
                        })
                except ValueError:
                    continue
        
        # Sort by urgency
        upcoming_renewals.sort(key=lambda x: x["days_until_expiration"])
        overdue_renewals.sort(key=lambda x: x["days_overdue"], reverse=True)
        
        return {
            "stats": stats,
            "upcoming_renewals": upcoming_renewals[:10],  # Top 10 most urgent
            "overdue_renewals": overdue_renewals[:10],    # Top 10 most overdue
            "total_upcoming": len(upcoming_renewals),
            "total_overdue": len(overdue_renewals)
        }
        
    except Exception as e:
        logger.error(f"Failed to get renewals dashboard: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


# --- DAILY RENEWAL AUTOMATION API ---
@app.post("/renewals/daily-check")
async def daily_renewal_check(request: dict = None):
    """
    Daily scheduled endpoint to check for contracts requiring renewal actions.
    This endpoint is designed to be called by Cloud Scheduler.
    
    Request body (optional):
    {
        "force_regenerate": bool  # If true, regenerate renewal contracts even if they already exist
    }
    """
    try:
        # Extract force_regenerate parameter from request body
        force_regenerate = False
        if request and isinstance(request, dict):
            force_regenerate = request.get("force_regenerate", False)
        
        logger.info(f"[DAILY_RENEWAL_CHECK] Starting daily renewal automation check (force_regenerate={force_regenerate})")
        
        # Get all contracts with scheduled renewals
        db = get_firestore_client()
        tracking_docs = db.collection("contract_renewal_tracking").where("status", "==", "scheduled").stream()
        
        results = {
            "processed_contracts": 0,
            "reminders_sent": 0,
            "renewals_initiated": 0,
            "errors": 0,
            "details": []
        }
        
        from datetime import datetime, timedelta
        today = datetime.utcnow().date()
        
        for doc in tracking_docs:
            try:
                tracking_data = doc.to_dict()
                contract_id = tracking_data.get("contract_id")
                expiration_date_str = tracking_data.get("expiration_date")
                reminder_schedule = tracking_data.get("reminder_schedule", [])
                
                if not expiration_date_str:
                    continue
                    
                expiration_date = datetime.fromisoformat(expiration_date_str).date()
                results["processed_contracts"] += 1
                
                logger.info(f"[DAILY_RENEWAL_CHECK] Processing contract {contract_id}, expires {expiration_date}")
                
                # Check if any reminders are due today
                reminders_due = []
                for reminder in reminder_schedule:
                    if not reminder.get("executed", False):
                        reminder_date = datetime.fromisoformat(reminder["date"]).date()
                        if reminder_date <= today:
                            reminders_due.append(reminder)
                
                if reminders_due:
                    logger.info(f"[DAILY_RENEWAL_CHECK] Found {len(reminders_due)} reminders due for contract {contract_id}")
                    
                    # Send reminders
                    for reminder in reminders_due:
                        try:
                            reminder_result = await _send_renewal_reminder(contract_id, tracking_data, reminder, force_regenerate)
                            if reminder_result.get("success"):
                                results["reminders_sent"] += 1
                                # Mark reminder as executed
                                reminder["executed"] = True
                                reminder["executed_at"] = datetime.utcnow().isoformat()
                            
                            results["details"].append({
                                "contract_id": contract_id,
                                "action": "reminder_sent",
                                "reminder_type": reminder.get("type"),
                                "success": reminder_result.get("success", False),
                                "message": reminder_result.get("message", "")
                            })
                            
                        except Exception as e:
                            logger.error(f"[DAILY_RENEWAL_CHECK] Failed to send reminder for {contract_id}: {str(e)}")
                            results["errors"] += 1
                            results["details"].append({
                                "contract_id": contract_id,
                                "action": "reminder_failed",
                                "error": str(e)
                            })
                    
                    # Update tracking document with executed reminders
                    db.collection("contract_renewal_tracking").document(contract_id).update({
                        "reminder_schedule": reminder_schedule,
                        "last_checked": datetime.utcnow().isoformat()
                    })
                
                # Check if contract has expired and needs renewal initiation
                if expiration_date <= today and tracking_data.get("status") == "scheduled":
                    logger.info(f"[DAILY_RENEWAL_CHECK] Contract {contract_id} has expired, initiating renewal process")
                    
                    renewal_result = await _initiate_contract_renewal(contract_id, tracking_data)
                    if renewal_result.get("success"):
                        results["renewals_initiated"] += 1
                        
                        # Update status to renewal_in_progress
                        db.collection("contract_renewal_tracking").document(contract_id).update({
                            "status": "renewal_in_progress",
                            "renewal_initiated_at": datetime.utcnow().isoformat()
                        })
                    
                    results["details"].append({
                        "contract_id": contract_id,
                        "action": "renewal_initiated",
                        "success": renewal_result.get("success", False),
                        "message": renewal_result.get("message", "")
                    })
                    
            except Exception as e:
                logger.error(f"[DAILY_RENEWAL_CHECK] Error processing contract {contract_id}: {str(e)}")
                results["errors"] += 1
                results["details"].append({
                    "contract_id": contract_id,
                    "action": "processing_failed",
                    "error": str(e)
                })
        
        logger.info(f"[DAILY_RENEWAL_CHECK] Daily check completed: {results}")
        return {
            "success": True,
            "message": "Daily renewal check completed",
            "timestamp": datetime.utcnow().isoformat(),
            "results": results
        }
        
    except Exception as e:
        logger.error(f"[DAILY_RENEWAL_CHECK] Daily renewal check failed: {str(e)}")
        return {
            "success": False,
            "message": f"Daily renewal check failed: {str(e)}",
            "timestamp": datetime.utcnow().isoformat()
        }


async def _send_renewal_reminder(contract_id: str, tracking_data: dict, reminder: dict, force_regenerate: bool = False):
    """Send renewal reminder via DocuSign"""
    try:
        logger.info(f"[RENEWAL_REMINDER] Sending {reminder.get('type')} reminder for contract {contract_id}")
        
        parties = tracking_data.get("parties", [])
        if not parties:
            return {"success": False, "message": "No parties found for reminder"}
        
        # Get contract details
        contract = get_entity("contracts", contract_id)
        if not contract:
            return {"success": False, "message": "Contract not found"}
        
        # Prepare reminder document content
        reminder_content = _generate_renewal_reminder_content(contract, tracking_data, reminder)
        
        # Send via DocuSign to all parties with email addresses
        docusign_results = []
        for party in parties:
            if party.get("email"):
                try:
                    # Generate and send renewal contract (not just reminder)
                    docusign_result = await _send_renewal_contract_for_signature(
                        contract_id=contract_id,
                        recipient_email=party.get("email"),
                        recipient_name=party.get("name", "Contract Party"),
                        tracking_data=tracking_data,
                        reminder_type=reminder.get("type"),
                        force_regenerate=force_regenerate
                    )
                    docusign_results.append(docusign_result)
                    
                except Exception as e:
                    logger.error(f"[RENEWAL_REMINDER] Failed to send DocuSign reminder to {party.get('email')}: {str(e)}")
                    docusign_results.append({"success": False, "error": str(e), "email": party.get("email")})
        
        successful_sends = sum(1 for r in docusign_results if r.get("success"))
        
        return {
            "success": successful_sends > 0,
            "message": f"Sent reminders to {successful_sends}/{len(docusign_results)} recipients",
            "docusign_results": docusign_results
        }
        
    except Exception as e:
        logger.error(f"[RENEWAL_REMINDER] Failed to send reminder: {str(e)}")
        return {"success": False, "message": str(e)}


async def _initiate_contract_renewal(contract_id: str, tracking_data: dict):
    """Initiate the contract renewal process"""
    try:
        logger.info(f"[CONTRACT_RENEWAL] Initiating renewal process for contract {contract_id}")
        
        # Get original contract
        contract = get_entity("contracts", contract_id)
        if not contract:
            return {"success": False, "message": "Original contract not found"}
        
        parties = tracking_data.get("parties", [])
        if not parties:
            return {"success": False, "message": "No parties found for renewal"}
        
        # Generate renewal contract document
        renewal_document = _generate_renewal_contract(contract, tracking_data)
        
        # Send renewal contract via DocuSign for signatures
        docusign_envelope_id = await _send_renewal_contract_for_signatures(
            contract_id=contract_id,
            parties=parties,
            renewal_document=renewal_document
        )
        
        if docusign_envelope_id:
            return {
                "success": True,
                "message": "Renewal contract sent for signatures",
                "docusign_envelope_id": docusign_envelope_id
            }
        else:
            return {"success": False, "message": "Failed to send renewal contract"}
            
    except Exception as e:
        logger.error(f"[CONTRACT_RENEWAL] Failed to initiate renewal: {str(e)}")
        return {"success": False, "message": str(e)}


def _generate_renewal_reminder_content(contract: dict, tracking_data: dict, reminder: dict) -> str:
    """Generate reminder document content"""
    contract_name = contract.get("name", "Contract")
    expiration_date = tracking_data.get("expiration_date")
    reminder_type = reminder.get("type", "reminder")
    
    return f"""
CONTRACT RENEWAL REMINDER

Contract: {contract_name}
Contract ID: {contract.get("id")}
Current Expiration Date: {expiration_date}
Reminder Type: {reminder_type.replace('_', ' ').title()}

Dear Contract Party,

This is a {reminder_type.replace('_', ' ')} regarding the upcoming expiration of the above-referenced contract.

Key Details:
- Contract expires on: {expiration_date}
- Auto-renewal: {'Yes' if tracking_data.get('auto_renewal') else 'No'}
- Notice period required: {tracking_data.get('notice_period_days', 'N/A')} days

Action Required:
{reminder.get('description', 'Please review the contract terms and confirm renewal intentions.')}

If you wish to renew this contract, please respond to this notice. If you wish to terminate, please provide written notice as specified in the contract terms.

For questions, please contact the contract administrator.

This is an automated reminder generated by the Contract Management System.
    """




async def _send_renewal_contract_for_signature(contract_id: str, recipient_email: str, recipient_name: str, tracking_data: dict, reminder_type: str, force_regenerate: bool = False):
    """Generate and send renewal contract (full contract, not just reminder) via DocuSign"""
    try:
        logger.info(f"[RENEWAL_CONTRACT] Generating and sending renewal contract to {recipient_email} for {reminder_type} (force_regenerate={force_regenerate})")
        
        # Get DocuSign connector
        docusign_connector = get_entity("connectors", "docusign_connector")
        if not docusign_connector:
            logger.error("[RENEWAL_CONTRACT] DocuSign connector not found")
            return {"success": False, "message": "DocuSign connector not configured"}
        
        # Check if connector is active
        if docusign_connector.get("status") != "active":
            logger.error(f"[RENEWAL_CONTRACT] DocuSign connector is not active: {docusign_connector.get('status')}")
            return {"success": False, "message": "DocuSign connector is not active"}
        
        # Generate and persist the full renewal contract using the renewal automation service
        from app.services.renewal_automation_service import renewal_automation_service
        
        logger.info(f"[RENEWAL_CONTRACT] Creating and persisting renewal contract for {contract_id} (force_regenerate={force_regenerate})")
        renewal_result = await renewal_automation_service.create_and_persist_renewal_contract(contract_id, tracking_data, force_regenerate)
        
        if not renewal_result.get("success"):
            return {"success": False, "message": "Failed to generate renewal contract"}
        
        renewal_contract_pdf = renewal_result.get("pdf_content")
        renewal_contract_id = renewal_result.get("renewal_contract_id")
        contract_content = renewal_result.get("contract_content", "")
        
        # Use the same DocuSign service that works for Send Legal functionality
        from app.services.docusign_service import docusign_service
        
        logger.info(f"[RENEWAL_CONTRACT] Invoking DocuSign via DocuSignService for contract signing")
        
        # Get original contract name for better subject line
        original_contract = get_entity("contracts", contract_id)
        contract_name = original_contract.get("name", "Contract") if original_contract else "Contract"
        
        # Prepare contract data in the format expected by DocuSignService
        contract_data = {
            "contract_text": contract_content,
            "contract_type": f"Contract Renewal - {contract_name}",
            "legal_email": recipient_email,
            "session_id": f"renewal_contract_{contract_id}_{reminder_type}",
            "pdf_content": renewal_contract_pdf,  # Base64 encoded PDF
            "pdf_filename": f"renewal_contract_{contract_name}_{contract_id}.pdf"
        }
        
        # Use DocuSign service to create and send envelope (same as Send Legal)
        result = docusign_service.create_and_send_envelope(contract_data)
        
        if result and result.get("success"):
            envelope_id = result.get("envelope_id", f"envelope_{contract_id}_{reminder_type}")
            logger.info(f"[RENEWAL_CONTRACT] Successfully sent renewal contract to {recipient_email}, envelope: {envelope_id}")
            
            # Update tracking data with DocuSign envelope ID
            try:
                from app.models import get_firestore_client
                db = get_firestore_client()
                db.collection("contract_renewal_tracking").document(contract_id).update({
                    "docusign_envelope_id": envelope_id,
                    "contract_sent_at": datetime.utcnow().isoformat(),
                    "contract_sent_to": recipient_email,
                    "contract_status": "sent_for_signature"
                })
                logger.info(f"[RENEWAL_CONTRACT] Updated tracking with envelope ID: {envelope_id}")
            except Exception as update_error:
                logger.warning(f"[RENEWAL_CONTRACT] Failed to update tracking with envelope ID: {update_error}")
            
            return {
                "success": True,
                "message": f"Renewal contract sent to {recipient_email}",
                "envelope_id": envelope_id,
                "docusign_result": result
            }
        else:
            error_msg = result.get("error", "Unknown DocuSign error") if result else "No response from DocuSign"
            logger.error(f"[RENEWAL_CONTRACT] Failed to send renewal contract: {error_msg}")
            
            return {
                "success": False,
                "message": f"DocuSign failed: {error_msg}",
                "docusign_result": result
            }
        
    except Exception as e:
        logger.error(f"[RENEWAL_CONTRACT] Exception sending renewal contract: {str(e)}")
        return {"success": False, "message": str(e)}


@app.get("/contracts/{contract_id}/versions")
async def get_contract_versions(contract_id: str):
    """Get all versions of a contract (original + renewals)"""
    try:
        logger.info(f"[CONTRACT_VERSIONS] Getting versions for contract {contract_id}")
        
        # Get version relationship document
        version_doc = get_firestore_client().collection("contract_versions").document(f"{contract_id}_versions").get()
        
        versions = []
        
        # Always include the original contract
        original_contract = get_entity("contracts", contract_id)
        if original_contract:
            versions.append({
                "contract_id": contract_id,
                "version": original_contract.get("version_info", {}).get("version", "1.0"),
                "version_type": "original",
                "name": original_contract.get("name"),
                "status": original_contract.get("status"),
                "created_at": original_contract.get("uploaded_at", original_contract.get("created_at")),
                "is_current": original_contract.get("version_info", {}).get("is_current", True),
                "gcs_uri": original_contract.get("gcs_uri"),
                "file_size": original_contract.get("file_size"),
                "content_type": original_contract.get("content_type")
            })
        
        # Add renewal versions if they exist
        if version_doc.exists:
            version_data = version_doc.to_dict()
            renewal_contract_id = version_data.get("renewal_contract_id")
            
            if renewal_contract_id:
                renewal_contract = get_entity("contracts", renewal_contract_id)
                if renewal_contract:
                    versions.append({
                        "contract_id": renewal_contract_id,
                        "version": renewal_contract.get("version_info", {}).get("version", "2.0"),
                        "version_type": "renewal",
                        "name": renewal_contract.get("name"),
                        "status": renewal_contract.get("status"),
                        "created_at": renewal_contract.get("created_at"),
                        "is_current": renewal_contract.get("version_info", {}).get("is_current", False),
                        "gcs_uri": renewal_contract.get("gcs_uri"),
                        "file_size": renewal_contract.get("file_size"),
                        "content_type": renewal_contract.get("content_type"),
                        "parent_contract_id": contract_id
                    })
        
        # Sort versions by version number
        versions.sort(key=lambda x: float(x["version"]))
        
        return {
            "success": True,
            "contract_id": contract_id,
            "versions": versions,
            "total_versions": len(versions)
        }
        
    except Exception as e:
        logger.error(f"[CONTRACT_VERSIONS] Error getting versions: {e}")
        raise HTTPException(status_code=500, detail=f"Error getting contract versions: {str(e)}")


@app.get("/contracts/{contract_id}/version/{version}")
async def get_contract_version(contract_id: str, version: str):
    """Get a specific version of a contract"""
    try:
        logger.info(f"[CONTRACT_VERSION] Getting version {version} of contract {contract_id}")
        
        if version == "1.0" or version == "original":
            # Return original contract
            contract = get_entity("contracts", contract_id)
            if not contract:
                raise HTTPException(status_code=404, detail="Original contract not found")
            return contract
        
        elif version == "2.0" or version == "renewal":
            # Get renewal contract ID from version relationship
            version_doc = get_firestore_client().collection("contract_versions").document(f"{contract_id}_versions").get()
            
            if not version_doc.exists:
                raise HTTPException(status_code=404, detail="No renewal version found")
            
            version_data = version_doc.to_dict()
            renewal_contract_id = version_data.get("renewal_contract_id")
            
            if not renewal_contract_id:
                raise HTTPException(status_code=404, detail="Renewal contract ID not found")
            
            renewal_contract = get_entity("contracts", renewal_contract_id)
            if not renewal_contract:
                raise HTTPException(status_code=404, detail="Renewal contract not found")
            
            return renewal_contract
        
        else:
            raise HTTPException(status_code=400, detail="Invalid version specified")
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[CONTRACT_VERSION] Error getting version: {e}")
        raise HTTPException(status_code=500, detail=f"Error getting contract version: {str(e)}")


@app.post("/contracts/{contract_id}/set-current-version")
async def set_current_contract_version(contract_id: str, version: str = Body(..., embed=True)):
    """Set the current active version of a contract"""
    try:
        logger.info(f"[CONTRACT_VERSION] Setting version {version} as current for contract {contract_id}")
        
        if version == "1.0" or version == "original":
            # Set original as current
            original_contract_ref = get_firestore_client().collection("contracts").document(contract_id)
            original_contract_ref.update({
                "version_info.is_current": True,
                "status": "active",
                "updated_at": datetime.utcnow().isoformat()
            })
            
            # Set renewal as not current if it exists
            version_doc = get_firestore_client().collection("contract_versions").document(f"{contract_id}_versions").get()
            if version_doc.exists:
                version_data = version_doc.to_dict()
                renewal_contract_id = version_data.get("renewal_contract_id")
                if renewal_contract_id:
                    renewal_contract_ref = get_firestore_client().collection("contracts").document(renewal_contract_id)
                    renewal_contract_ref.update({
                        "version_info.is_current": False,
                        "status": "superseded"
                    })
        
        elif version == "2.0" or version == "renewal":
            # Set renewal as current
            version_doc = get_firestore_client().collection("contract_versions").document(f"{contract_id}_versions").get()
            if not version_doc.exists:
                raise HTTPException(status_code=404, detail="No renewal version found")
            
            version_data = version_doc.to_dict()
            renewal_contract_id = version_data.get("renewal_contract_id")
            
            if not renewal_contract_id:
                raise HTTPException(status_code=404, detail="Renewal contract not found")
            
            # Set renewal as current
            renewal_contract_ref = get_firestore_client().collection("contracts").document(renewal_contract_id)
            renewal_contract_ref.update({
                "version_info.is_current": True,
                "status": "active",
                "updated_at": datetime.utcnow().isoformat()
            })
            
            # Set original as not current
            original_contract_ref = get_firestore_client().collection("contracts").document(contract_id)
            original_contract_ref.update({
                "version_info.is_current": False,
                "status": "renewed"
            })
        
        else:
            raise HTTPException(status_code=400, detail="Invalid version specified")
        
        return {
            "success": True,
            "message": f"Version {version} set as current",
            "contract_id": contract_id,
            "current_version": version
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[CONTRACT_VERSION] Error setting current version: {e}")
        raise HTTPException(status_code=500, detail=f"Error setting current version: {str(e)}")


async def _generate_reminder_pdf(reminder_content: str, contract_id: str, reminder_type: str) -> str:
    """Generate PDF content for renewal reminder and return as base64"""
    
    # Try reportlab first, fall back to simple text if not available
    try:
        logger.info(f"[PDF_GENERATION] Attempting reportlab PDF generation for {reminder_type} reminder")
        return await _generate_reportlab_pdf(reminder_content, contract_id, reminder_type)
    except ImportError as e:
        logger.warning(f"[PDF_GENERATION] reportlab not available: {e}. Using simple text fallback.")
        return await _generate_simple_text_pdf(reminder_content, contract_id, reminder_type)
    except Exception as e:
        logger.error(f"[PDF_GENERATION] reportlab PDF generation failed: {e}. Using simple text fallback.")
        return await _generate_simple_text_pdf(reminder_content, contract_id, reminder_type)


async def _generate_reportlab_pdf(reminder_content: str, contract_id: str, reminder_type: str) -> str:
    """Generate PDF using reportlab library"""
    from reportlab.lib.pagesizes import A4
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib import colors
    import io
    import base64
    from datetime import datetime
    
    logger.info(f"[PDF_GENERATION] Generating reportlab PDF for {reminder_type} reminder")
    
    # Create a buffer to hold the PDF
    buffer = io.BytesIO()
    
    # Create the PDF document
    doc = SimpleDocTemplate(buffer, pagesize=A4, rightMargin=72, leftMargin=72,
                          topMargin=72, bottomMargin=18)
    
    # Get styles
    styles = getSampleStyleSheet()
    
    # Create custom styles
    title_style = ParagraphStyle(
        'CustomTitle',
        parent=styles['Heading1'],
        fontSize=18,
        spaceAfter=30,
        textColor=colors.darkblue,
        alignment=1  # Center alignment
    )
    
    body_style = ParagraphStyle(
        'CustomBody',
        parent=styles['Normal'],
        fontSize=11,
        spaceAfter=12
    )
    
    # Build the document content
    story = []
    
    # Add title
    title_text = f"CONTRACT RENEWAL {reminder_type.replace('_', ' ').upper()}"
    story.append(Paragraph(title_text, title_style))
    story.append(Spacer(1, 20))
    
    # Add timestamp
    timestamp = datetime.utcnow().strftime("%B %d, %Y at %H:%M UTC")
    story.append(Paragraph(f"<b>Generated:</b> {timestamp}", body_style))
    story.append(Paragraph(f"<b>Contract ID:</b> {contract_id}", body_style))
    story.append(Paragraph(f"<b>Reminder Type:</b> {reminder_type.replace('_', ' ').title()}", body_style))
    story.append(Spacer(1, 20))
    
    # Add reminder content
    content_lines = reminder_content.strip().split('\n')
    for line in content_lines:
        line = line.strip()
        if line:
            story.append(Paragraph(line, body_style))
    
    # Add footer
    story.append(Spacer(1, 30))
    footer_style = ParagraphStyle(
        'Footer',
        parent=styles['Normal'],
        fontSize=9,
        textColor=colors.grey,
        alignment=1  # Center alignment
    )
    
    story.append(Paragraph("This is an automated document generated by the Contract Management System.", footer_style))
    story.append(Paragraph(f"Document ID: renewal_reminder_{reminder_type}_{contract_id[:8]}", footer_style))
    
    # Build the PDF
    doc.build(story)
    
    # Get the PDF content
    buffer.seek(0)
    pdf_content = buffer.getvalue()
    buffer.close()
    
    # Convert to base64
    pdf_base64 = base64.b64encode(pdf_content).decode('utf-8')
    
    logger.info(f"[PDF_GENERATION] Generated PDF with {len(pdf_content)} bytes, base64 length: {len(pdf_base64)}")
    
    return pdf_base64


async def _generate_simple_text_pdf(reminder_content: str, contract_id: str, reminder_type: str) -> str:
    """Generate simple text-based content as fallback when reportlab is not available"""
    from datetime import datetime
    import base64
    
    logger.info(f"[PDF_GENERATION] Generating simple text fallback for {reminder_type} reminder")
    
    # Create a simple text-based content
    simple_content = f"""CONTRACT RENEWAL REMINDER - {reminder_type.replace('_', ' ').upper()}

{reminder_content}

Generated: {datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S UTC')}
Contract ID: {contract_id}
Reminder Type: {reminder_type}

This document was generated by the Contract Management System.
Document ID: renewal_reminder_{reminder_type}_{contract_id[:8]}
"""
    
    # Return base64 encoded text content
    pdf_base64 = base64.b64encode(simple_content.encode('utf-8')).decode('utf-8')
    
    logger.info(f"[PDF_GENERATION] Generated simple text content, base64 length: {len(pdf_base64)}")
    
    return pdf_base64


async def _send_email_notification(recipient_email: str, recipient_name: str, subject: str, content: str, attachment_base64: str = None):
    """Send email notification as temporary replacement for DocuSign integration"""
    try:
        logger.info(f"[EMAIL_NOTIFICATION] Sending email to {recipient_email}")
        
        # For now, this is a mock implementation
        # In production, you would integrate with SendGrid, AWS SES, or similar service
        
        # Simulate successful email sending
        import time
        await asyncio.sleep(0.5)  # Simulate email sending delay
        
        # Log the email details (for debugging)
        logger.info(f"[EMAIL_NOTIFICATION] Email details:")
        logger.info(f"  To: {recipient_email}")
        logger.info(f"  Subject: {subject}")
        logger.info(f"  Content length: {len(content)} characters")
        logger.info(f"  Has attachment: {bool(attachment_base64)}")
        
        # In a real implementation, you would:
        # 1. Use SendGrid, AWS SES, or similar service
        # 2. Create HTML email template
        # 3. Attach the PDF document
        # 4. Send the actual email
        
        # For demonstration, log the email content
        logger.info(f"[EMAIL_NOTIFICATION] Email content preview: {content[:200]}...")
        
        return {
            "success": True,
            "message": f"Email notification sent to {recipient_email}",
            "envelope_id": f"email_notification_{int(time.time())}",
            "method": "email_notification"
        }
        
    except Exception as e:
        logger.error(f"[EMAIL_NOTIFICATION] Failed to send email: {str(e)}")
        return {
            "success": False,
            "message": f"Email notification failed: {str(e)}",
            "method": "email_notification"
        }


def _generate_renewal_contract(contract: dict, tracking_data: dict) -> str:
    """Generate renewal contract document"""
    # This would generate the actual renewal contract content
    return f"""
RENEWAL CONTRACT

Original Contract: {contract.get('name')}
Renewal Terms: {tracking_data.get('renewal_terms', {})}
New Term Duration: {tracking_data.get('renewal_duration', 'As specified in original contract')}

[Contract renewal content would be generated here]
    """


async def _send_renewal_contract_for_signatures(contract_id: str, parties: list, renewal_document: str):
    """Send renewal contract for signatures via DocuSign"""
    try:
        # TODO: Implement actual DocuSign integration for renewal contracts
        logger.info(f"[RENEWAL_CONTRACT] Sending renewal contract for signatures: {contract_id}")
        
        # Mock envelope ID for now
        return f"renewal_envelope_{contract_id}"
        
    except Exception as e:
        logger.error(f"[RENEWAL_CONTRACT] Failed to send for signatures: {str(e)}")
        return None


@app.post("/contracts/{contract_id}/generate-renewal")
async def generate_renewal_contract(contract_id: str, request: dict = None):
    """
    Generate or regenerate a renewal contract for a specific contract.
    
    Request body (optional):
    {
        "force_regenerate": bool  # If true, regenerate even if renewal contract already exists
    }
    """
    try:
        logger.info(f"[RENEWAL_GENERATION] Manual renewal generation requested for contract {contract_id}")
        
        # Extract force_regenerate parameter
        force_regenerate = False
        if request and isinstance(request, dict):
            force_regenerate = request.get("force_regenerate", False)
        
        logger.info(f"[RENEWAL_GENERATION] force_regenerate={force_regenerate}")
        
        # Get contract renewal tracking data
        db = get_firestore_client()
        tracking_doc = db.collection("contract_renewal_tracking").document(contract_id).get()
        
        if not tracking_doc.exists:
            raise HTTPException(status_code=404, detail="Contract renewal tracking not found")
        
        tracking_data = tracking_doc.to_dict()
        
        # Generate renewal contract using the renewal automation service
        from app.services.renewal_automation_service import renewal_automation_service
        
        logger.info(f"[RENEWAL_GENERATION] Generating renewal contract for {contract_id}")
        renewal_result = await renewal_automation_service.create_and_persist_renewal_contract(
            contract_id, tracking_data, force_regenerate
        )
        
        if not renewal_result.get("success"):
            raise HTTPException(status_code=500, detail="Failed to generate renewal contract")
        
        return {
            "success": True,
            "message": "Renewal contract generated successfully",
            "contract_id": contract_id,
            "renewal_contract_id": renewal_result.get("renewal_contract_id"),
            "renewal_gcs_uri": renewal_result.get("renewal_gcs_uri"),
            "reused_existing": renewal_result.get("reused_existing", False),
            "force_regenerate": force_regenerate,
            "timestamp": datetime.utcnow().isoformat()
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[RENEWAL_GENERATION] Failed to generate renewal contract: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Renewal generation failed: {str(e)}")


@app.post("/renewals/debug-docusign-integration")
async def debug_docusign_integration(test_email: str = "test@example.com"):
    """Debug DocuSign Integration Connectors with detailed logging"""
    try:
        logger.info(f"[DOCUSIGN_DEBUG] Starting Integration Connectors debug test")
        
        # Get DocuSign connector
        docusign_connector = get_entity("connectors", "docusign_connector")
        if not docusign_connector:
            return {"success": False, "error": "DocuSign connector not found"}
        
        logger.info(f"[DOCUSIGN_DEBUG] DocuSign connector found:")
        logger.info(f"  Status: {docusign_connector.get('status')}")
        logger.info(f"  Endpoint: {docusign_connector.get('endpoint')}")
        logger.info(f"  Operations: {docusign_connector.get('operations')}")
        
        # Create minimal test payload
        test_payload = {
            "EmailSubject": "Integration Connectors Debug Test",
            "SignersEmail": test_email,
            "SignersName": "Debug Test User",
            "FileName": "debug_test.pdf",
            "ContentBytes": "VGVzdCBjb250ZW50",  # Base64 for "Test content"
            "SignersRecipientId": "1",
            "DocumentId": "1"
        }
        
        logger.info(f"[DOCUSIGN_DEBUG] Test payload prepared")
        
        # Use orchestrator to invoke connector
        from app.agents.orchestrator_agent import OrchestratorAgent
        orchestrator = OrchestratorAgent()
        
        logger.info(f"[DOCUSIGN_DEBUG] Invoking Integration Connectors...")
        
        result = orchestrator._invoke_connector(
            decision={
                "connector_id": "docusign_connector",
                "operation": "CreateAndSendEnvelope",
                "payload": test_payload
            },
            connectors=[docusign_connector]
        )
        
        logger.info(f"[DOCUSIGN_DEBUG] Integration result: {result}")
        
        return {
            "success": result.get("success", False) if result else False,
            "test_email": test_email,
            "connector_status": docusign_connector.get('status'),
            "connector_endpoint": docusign_connector.get('endpoint'),
            "integration_result": result,
            "debug_info": {
                "connector_found": True,
                "payload_size": len(str(test_payload)),
                "operations_available": docusign_connector.get('operations', [])
            }
        }
        
    except Exception as e:
        logger.error(f"[DOCUSIGN_DEBUG] Debug test failed: {str(e)}")
        return {
            "success": False,
            "error": str(e),
            "test_email": test_email
        }


@app.get("/renewals/docusign-status")
async def check_docusign_connector_status():
    """Check DocuSign connector status and configuration"""
    try:
        # Get DocuSign connector
        docusign_connector = get_entity("connectors", "docusign_connector")
        
        if not docusign_connector:
            return {
                "success": False,
                "message": "DocuSign connector not found",
                "connector_exists": False,
                "status": None,
                "endpoint": None
            }
        
        # Check connector configuration
        status = docusign_connector.get("status", "unknown")
        endpoint = docusign_connector.get("endpoint", "not configured")
        operations = docusign_connector.get("operations", [])
        
        # Test basic connectivity (without sending actual envelope)
        connectivity_test = "not tested"
        try:
            # Just check if we can get an access token
            from app.agents.orchestrator_agent import OrchestratorAgent
            orchestrator = OrchestratorAgent()
            access_token = orchestrator._get_fresh_gcp_token()
            if access_token:
                connectivity_test = "GCP authentication successful"
            else:
                connectivity_test = "GCP authentication failed"
        except Exception as e:
            connectivity_test = f"Authentication test failed: {str(e)}"
        
        return {
            "success": True,
            "connector_exists": True,
            "status": status,
            "endpoint": endpoint,
            "operations": operations,
            "connectivity_test": connectivity_test,
            "configuration": {
                "has_endpoint": bool(endpoint and endpoint != "not configured"),
                "has_operations": len(operations) > 0,
                "is_active": status == "active",
                "create_envelope_available": "CreateAndSendEnvelope" in operations
            }
        }
        
    except Exception as e:
        logger.error(f"[DOCUSIGN_STATUS] Error checking DocuSign status: {str(e)}")
        return {
            "success": False,
            "message": str(e),
            "connector_exists": False
        }


@app.post("/renewals/test-docusign")
async def test_docusign_integration(test_email: str = "test@example.com"):
    """Test DocuSign integration with a sample reminder"""
    try:
        logger.info(f"[DOCUSIGN_TEST] Testing DocuSign integration with email: {test_email}")
        
        # Generate test content
        test_content = """
CONTRACT RENEWAL REMINDER - TEST

This is a test reminder to verify DocuSign integration is working correctly.

Test Details:
- Test email: """ + test_email + """
- Generated at: """ + datetime.utcnow().isoformat() + """
- Purpose: Integration testing

If you receive this email, the DocuSign integration is working properly.

This is a test message from the Contract Management System.
        """
        
        # Send test reminder
        result = await _send_docusign_reminder(
            contract_id="test-contract-123",
            recipient_email=test_email,
            recipient_name="Test Recipient",
            reminder_content=test_content,
            reminder_type="integration_test"
        )
        
        return {
            "success": result.get("success", False),
            "message": result.get("message", "Unknown result"),
            "test_email": test_email,
            "envelope_id": result.get("envelope_id"),
            "full_result": result
        }
        
    except Exception as e:
        logger.error(f"[DOCUSIGN_TEST] Error testing DocuSign: {str(e)}")
        return {
            "success": False,
            "message": str(e),
            "test_email": test_email
        }


# ============= PIPELINE BUILDER ENDPOINTS =============

@app.get("/api/agents/pool", response_model=Dict[str, Any])
async def get_agent_pool(current_user: CurrentUser = Depends(get_current_user)):
    """Get list of all available agents for pipeline building, grouped by category"""
    try:
        from app.services.agent_factory_service import agent_factory_service
        
        # Built-in agents
        built_in_agents = [
            {
                "id": "extraction_decision",
                "name": "Extraction Decision Agent",
                "type": "extraction_decision",
                "description": "Determines the optimal extraction route (Document AI vs direct clause extraction)",
                "category": "extraction",
                "inputs": [
                    {"name": "gcs_uri", "type": "string", "required": True, "description": "GCS URI of the document"},
                    {"name": "taxonomy", "type": "object", "required": True, "description": "Taxonomy for clause extraction"}
                ],
                "outputs": [
                    {"name": "route", "type": "string", "description": "Chosen extraction route"}
                ],
                "configurable": False,
                "parameters": []
            },
            {
                "id": "document_ai",
                "name": "Document AI Agent",
                "type": "document_ai",
                "description": "Converts PDF to structured JSON using Google Document AI",
                "category": "extraction",
                "inputs": [
                    {"name": "gcs_uri", "type": "string", "required": True, "description": "GCS URI of the document"}
                ],
                "outputs": [
                    {"name": "converted_json_gcs_uri", "type": "string", "description": "GCS URI of converted JSON"}
                ],
                "configurable": False,
                "parameters": []
            },
            {
                "id": "clause_extraction",
                "name": "Clause Extraction Agent",
                "type": "clause_extraction",
                "description": "Extracts and matches clauses from contract based on taxonomy",
                "category": "analysis",
                "inputs": [
                    {"name": "contract_text", "type": "string", "required": True, "description": "Contract text"},
                    {"name": "taxonomy", "type": "object", "required": True, "description": "Taxonomy for matching"}
                ],
                "outputs": [
                    {"name": "matched_clauses", "type": "array", "description": "Extracted clauses"},
                    {"name": "clause_extraction_gcs_uri", "type": "string", "description": "GCS URI of extraction results"}
                ],
                "configurable": True,
                "parameters": [
                    {
                        "name": "confidence_threshold",
                        "type": "number",
                        "label": "Confidence Threshold",
                        "default_value": 0.7,
                        "required": False,
                        "description": "Minimum confidence for clause matching"
                    }
                ]
            },
            {
                "id": "contract_renewal",
                "name": "Contract Renewal Agent",
                "type": "contract_renewal",
                "description": "Analyzes contract for renewal opportunities and automation setup",
                "category": "automation",
                "inputs": [
                    {"name": "matched_clauses", "type": "array", "required": True, "description": "Extracted clauses"}
                ],
                "outputs": [
                    {"name": "renewal_analysis_completed", "type": "boolean", "description": "Whether renewal analysis was completed"}
                ],
                "configurable": True,
                "parameters": [
                    {
                        "name": "auto_setup_automation",
                        "type": "boolean",
                        "label": "Auto Setup Automation",
                        "default_value": True,
                        "required": False,
                        "description": "Automatically set up renewal automation if eligible"
                    }
                ]
            },
            {
                "id": "validator",
                "name": "Validator Agent",
                "type": "validator",
                "description": "Validates contract data against business rules",
                "category": "validation",
                "inputs": [
                    {"name": "matched_clauses", "type": "array", "required": True, "description": "Clauses to validate"}
                ],
                "outputs": [
                    {"name": "validation_results", "type": "object", "description": "Validation results"}
                ],
                "configurable": True,
                "parameters": [
                    {
                        "name": "strict_mode",
                        "type": "boolean",
                        "label": "Strict Mode",
                        "default_value": False,
                        "required": False,
                        "description": "Fail on any validation errors"
                    }
                ]
            },
            {
                "id": "orchestrator",
                "name": "Orchestrator Agent",
                "type": "orchestrator",
                "description": "Routes clauses to appropriate connectors using AI",
                "category": "integration",
                "inputs": [
                    {"name": "matched_clauses", "type": "array", "required": True, "description": "Clauses to route"}
                ],
                "outputs": [
                    {"name": "orchestrator_results", "type": "array", "description": "Connector invocation results"}
                ],
                "configurable": False,
                "parameters": []
            },
            {
                "id": "training",
                "name": "Training Agent",
                "type": "training",
                "description": "Trains and improves clause extraction models",
                "category": "ml",
                "inputs": [
                    {"name": "matched_clauses", "type": "array", "required": True, "description": "Training data"}
                ],
                "outputs": [
                    {"name": "training_results", "type": "object", "description": "Training results"}
                ],
                "configurable": False,
                "parameters": []
            }
        ]
        
        # Get custom agents from agent factory service
        custom_agents_list = []
        try:
            custom_agents_metadata = agent_factory_service.list_agents()
            for agent_meta in custom_agents_metadata:
                agent_id = agent_meta.get("id")
                agent_name = agent_meta.get("name", agent_id)
                agent_description = agent_meta.get("description", agent_meta.get("goal", ""))
                agent_status = agent_meta.get("status", "active")
                
                # Include agents with status "active", "deployed", "deploy_complete", or no status
                # Exclude only explicitly inactive/deleted agents
                excluded_statuses = {"deleted", "inactive", "rolled_back", "failed"}
                if agent_status in excluded_statuses:
                    continue
                
                # Extract inputs/outputs from metadata or use defaults
                # Custom agents typically accept WorkflowState fields
                inputs = agent_meta.get("inputs", [
                    {"name": "contract_id", "type": "string", "required": True, "description": "Contract ID"},
                    {"name": "gcs_uri", "type": "string", "required": False, "description": "GCS URI of the document"},
                    {"name": "shared_data", "type": "object", "required": False, "description": "Shared data from previous agents"}
                ])
                
                outputs = agent_meta.get("outputs", [
                    {"name": "result", "type": "object", "description": "Agent execution result"},
                    {"name": "status", "type": "string", "description": "Execution status"}
                ])
                
                # Extract configurable parameters from metadata
                parameters = agent_meta.get("parameters", [])
                if not parameters and agent_meta.get("deploymentConfig"):
                    # Try to extract from deployment config
                    dep_config = agent_meta.get("deploymentConfig", {})
                    for key, value in dep_config.items():
                        if key not in ["api_url", "projectId", "location"]:
                            param_type = "string"
                            if isinstance(value, bool):
                                param_type = "boolean"
                            elif isinstance(value, (int, float)):
                                param_type = "number"
                            parameters.append({
                                "name": key,
                                "type": param_type,
                                "label": key.replace("_", " ").title(),
                                "default_value": value,
                                "required": False,
                                "description": f"Configuration for {key}"
                            })
                
                custom_agent = {
                    "id": agent_id,
                    "name": agent_name,
                    "type": f"custom_{agent_id}",  # Prefix with custom_ to identify
                    "description": agent_description,
                    "category": agent_meta.get("category", "custom"),
                    "agent_category": "custom",
                    "inputs": inputs,
                    "outputs": outputs,
                    "configurable": len(parameters) > 0,
                    "parameters": parameters,
                    "provider": agent_meta.get("provider", "vertex_ai_agent_builder"),
                    "status": agent_status
                }
                custom_agents_list.append(custom_agent)
        except Exception as e:
            logger.warning(f"Error fetching custom agents: {e}")
            custom_agents_list = []
        
        # Return grouped by category
        return {
            "built_in": built_in_agents,
            "custom": custom_agents_list,
            "all": built_in_agents + custom_agents_list  # For backward compatibility
        }
    except Exception as e:
        logger.error(f"Error fetching agent pool: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/pipelines", response_model=Dict[str, Any])
async def create_pipeline(
    pipeline: Dict[str, Any],
    current_user: CurrentUser = Depends(get_current_user)
):
    """Create a new pipeline"""
    try:
        from app.workflow.dynamic_graph import validate_pipeline_structure
        
        # Validate pipeline structure
        validation = validate_pipeline_structure(
            pipeline.get("nodes", []),
            pipeline.get("edges", [])
        )
        
        if not validation["valid"]:
            raise HTTPException(
                status_code=400,
                detail={
                    "message": "Invalid pipeline structure",
                    "errors": validation["errors"],
                    "warnings": validation["warnings"]
                }
            )
        
        pipeline_id = str(uuid.uuid4())
        pipeline_data = {
            "id": pipeline_id,
            "name": pipeline.get("name"),
            "description": pipeline.get("description"),
            "nodes": pipeline.get("nodes", []),
            "edges": pipeline.get("edges", []),
            "status": "draft",
            "created_at": datetime.utcnow().isoformat(),
            "updated_at": datetime.utcnow().isoformat(),
            "created_by": current_user.uid
        }
        
        # Save to Firestore
        db = get_firestore_client()
        db.collection("pipelines").document(pipeline_id).set(pipeline_data)
        
        logger.info(f"Created pipeline {pipeline_id} by user {current_user.uid}")
        
        return pipeline_data
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error creating pipeline: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/pipelines", response_model=List[Dict[str, Any]])
async def list_pipelines(current_user: CurrentUser = Depends(get_current_user)):
    """List all pipelines created by the current user"""
    try:
        db = get_firestore_client()
        pipelines = []
        docs = db.collection("pipelines").where("created_by", "==", current_user.uid).stream()
        for doc in docs:
            pipeline_data = doc.to_dict()
            pipeline_data["id"] = doc.id
            pipelines.append(pipeline_data)
        
        # Sort by updated_at descending
        pipelines.sort(key=lambda x: x.get("updated_at", ""), reverse=True)
        
        return pipelines
    except Exception as e:
        logger.error(f"Error listing pipelines: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/pipelines/{pipeline_id}", response_model=Dict[str, Any])
async def get_pipeline(
    pipeline_id: str,
    current_user: CurrentUser = Depends(get_current_user)
):
    """Get a specific pipeline"""
    try:
        db = get_firestore_client()
        doc = db.collection("pipelines").document(pipeline_id).get()
        if not doc.exists:
            raise HTTPException(status_code=404, detail="Pipeline not found")
        
        pipeline_data = doc.to_dict()
        pipeline_data["id"] = doc.id
        
        # Check ownership
        if pipeline_data.get("created_by") != current_user.uid:
            raise HTTPException(status_code=403, detail="Access denied")
        
        return pipeline_data
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting pipeline: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.put("/api/pipelines/{pipeline_id}", response_model=Dict[str, Any])
async def update_pipeline(
    pipeline_id: str,
    pipeline: Dict[str, Any],
    current_user: CurrentUser = Depends(get_current_user)
):
    """Update a pipeline"""
    try:
        from app.workflow.dynamic_graph import validate_pipeline_structure
        
        db = get_firestore_client()
        doc_ref = db.collection("pipelines").document(pipeline_id)
        doc = doc_ref.get()
        
        if not doc.exists:
            raise HTTPException(status_code=404, detail="Pipeline not found")
        
        existing_data = doc.to_dict()
        
        # Check ownership
        if existing_data.get("created_by") != current_user.uid:
            raise HTTPException(status_code=403, detail="Access denied")
        
        # Validate pipeline structure
        validation = validate_pipeline_structure(
            pipeline.get("nodes", []),
            pipeline.get("edges", [])
        )
        
        if not validation["valid"]:
            raise HTTPException(
                status_code=400,
                detail={
                    "message": "Invalid pipeline structure",
                    "errors": validation["errors"],
                    "warnings": validation["warnings"]
                }
            )
        
        update_data = {
            "name": pipeline.get("name"),
            "description": pipeline.get("description"),
            "nodes": pipeline.get("nodes"),
            "edges": pipeline.get("edges"),
            "updated_at": datetime.utcnow().isoformat()
        }
        
        doc_ref.update(update_data)
        
        updated_doc = doc_ref.get()
        pipeline_data = updated_doc.to_dict()
        pipeline_data["id"] = updated_doc.id
        
        logger.info(f"Updated pipeline {pipeline_id} by user {current_user.uid}")
        
        return pipeline_data
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating pipeline: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.delete("/api/pipelines/{pipeline_id}")
async def delete_pipeline(
    pipeline_id: str,
    current_user: CurrentUser = Depends(get_current_user)
):
    """Delete a pipeline"""
    try:
        db = get_firestore_client()
        doc_ref = db.collection("pipelines").document(pipeline_id)
        doc = doc_ref.get()
        
        if not doc.exists:
            raise HTTPException(status_code=404, detail="Pipeline not found")
        
        pipeline_data = doc.to_dict()
        
        # Check ownership
        if pipeline_data.get("created_by") != current_user.uid:
            raise HTTPException(status_code=403, detail="Access denied")
        
        doc_ref.delete()
        
        logger.info(f"Deleted pipeline {pipeline_id} by user {current_user.uid}")
        
        return {"message": "Pipeline deleted successfully"}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting pipeline: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/pipelines/{pipeline_id}/execute", response_model=Dict[str, Any])
async def execute_pipeline(
    pipeline_id: str,
    background_tasks: BackgroundTasks,
    contract_id: Optional[str] = None,
    current_user: CurrentUser = Depends(get_current_user)
):
    """Execute a pipeline on a contract"""
    try:
        # Get pipeline
        db = get_firestore_client()
        pipeline_doc = db.collection("pipelines").document(pipeline_id).get()
        if not pipeline_doc.exists:
            raise HTTPException(status_code=404, detail="Pipeline not found")
        
        pipeline = pipeline_doc.to_dict()
        
        # Check ownership
        if pipeline.get("created_by") != current_user.uid:
            raise HTTPException(status_code=403, detail="Access denied")
        
        # Validate contract exists if provided
        if contract_id:
            contract = get_contract(contract_id)
            if not contract:
                raise HTTPException(status_code=404, detail="Contract not found")
        
        # Create execution record
        execution_id = str(uuid.uuid4())
        execution_data = {
            "id": execution_id,
            "pipeline_id": pipeline_id,
            "contract_id": contract_id,
            "status": "running",
            "start_time": datetime.utcnow().isoformat(),
            "created_by": current_user.uid
        }
        
        db.collection("pipeline_executions").document(execution_id).set(execution_data)
        
        # Execute pipeline in background
        background_tasks.add_task(
            execute_custom_pipeline,
            execution_id,
            pipeline,
            contract_id
        )
        
        logger.info(f"Started pipeline execution {execution_id} for pipeline {pipeline_id}")
        
        return execution_data
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error executing pipeline: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/pipelines/{pipeline_id}/executions", response_model=List[Dict[str, Any]])
async def list_pipeline_executions(
    pipeline_id: str,
    current_user: CurrentUser = Depends(get_current_user)
):
    """List all executions for a pipeline"""
    try:
        db = get_firestore_client()
        
        # Verify pipeline ownership
        pipeline_doc = db.collection("pipelines").document(pipeline_id).get()
        if not pipeline_doc.exists:
            raise HTTPException(status_code=404, detail="Pipeline not found")
        
        pipeline = pipeline_doc.to_dict()
        if pipeline.get("created_by") != current_user.uid:
            raise HTTPException(status_code=403, detail="Access denied")
        
        # Get executions
        executions = []
        docs = db.collection("pipeline_executions").where("pipeline_id", "==", pipeline_id).stream()
        for doc in docs:
            execution_data = doc.to_dict()
            execution_data["id"] = doc.id
            executions.append(execution_data)
        
        # Sort by start_time descending
        executions.sort(key=lambda x: x.get("start_time", ""), reverse=True)
        
        return executions
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error listing pipeline executions: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/pipelines/executions/{execution_id}", response_model=Dict[str, Any])
async def get_pipeline_execution(
    execution_id: str,
    current_user: CurrentUser = Depends(get_current_user)
):
    """Get details of a specific pipeline execution including current state"""
    try:
        db = get_firestore_client()
        
        # Get execution
        execution_doc = db.collection("pipeline_executions").document(execution_id).get()
        if not execution_doc.exists:
            raise HTTPException(status_code=404, detail="Execution not found")
        
        execution_data = execution_doc.to_dict()
        execution_data["id"] = execution_doc.id
        
        # Verify pipeline ownership
        pipeline_id = execution_data.get("pipeline_id")
        if pipeline_id:
            pipeline_doc = db.collection("pipelines").document(pipeline_id).get()
            if pipeline_doc.exists:
                pipeline = pipeline_doc.to_dict()
                if pipeline.get("created_by") != current_user.uid:
                    raise HTTPException(status_code=403, detail="Access denied")
        
        # Get current state from contract workflow if contract_id exists
        current_state = None
        contract_id = execution_data.get("contract_id")
        if contract_id:
            try:
                contract = get_contract(contract_id)
                if contract:
                    # Get workflow state history
                    state_history = get_state_history(contract_id)
                    current_state = {
                        "contract_status": contract.get("status"),
                        "state_history": state_history[-10:] if state_history else [],  # Last 10 states
                        "latest_state": state_history[-1] if state_history and len(state_history) > 0 else None,
                        "workflow_status": contract.get("status"),  # processing, completed, failed
                    }
                    
                    # Also get agent events from results if available
                    if execution_data.get("results") and execution_data["results"].get("agent_events"):
                        current_state["agent_events"] = execution_data["results"]["agent_events"]
                    
                    # Get final state if available
                    if execution_data.get("results") and execution_data["results"].get("final_state"):
                        current_state["final_state"] = execution_data["results"]["final_state"]
            except Exception as e:
                logger.warning(f"Could not fetch current state for execution {execution_id}: {e}")
        
        execution_data["current_state"] = current_state
        
        return execution_data
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting pipeline execution: {e}")
        raise HTTPException(status_code=500, detail=str(e))


async def execute_custom_pipeline(execution_id: str, pipeline: Dict, contract_id: str):
    """Background task to execute custom pipeline"""
    try:
        from app.workflow.dynamic_graph import create_dynamic_workflow
        
        db = get_firestore_client()
        
        logger.info(f"Executing custom pipeline for execution {execution_id}")
        
        # Get contract data
        contract = get_contract(contract_id)
        if not contract:
            raise ValueError(f"Contract {contract_id} not found")
        
        # Build custom workflow from pipeline definition
        nodes = pipeline.get("nodes", [])
        edges = pipeline.get("edges", [])
        
        workflow = create_dynamic_workflow(nodes, edges)
        
        # Create initial state
        initial_state = WorkflowState(
            contract_id=contract_id,
            gcs_uri=contract.get("gcs_uri", ""),
            taxonomy=contract.get("taxonomy", {}),
            agent_events=[]
        )
        
        # Execute workflow
        logger.info(f"Starting workflow execution for contract {contract_id}")
        final_state = workflow.invoke(initial_state)
        
        # Update execution status
        db.collection("pipeline_executions").document(execution_id).update({
            "status": "completed",
            "end_time": datetime.utcnow().isoformat(),
            "results": {
                "agent_events": final_state.get("agent_events", []),
                "final_state": dict(final_state) if hasattr(final_state, '__dict__') else {}
            }
        })
        
        logger.info(f"Pipeline execution {execution_id} completed successfully")
        
    except Exception as e:
        logger.error(f"Pipeline execution {execution_id} failed: {e}", exc_info=True)
        db = get_firestore_client()
        db.collection("pipeline_executions").document(execution_id).update({
            "status": "failed",
            "error": str(e),
            "end_time": datetime.utcnow().isoformat()
        })


# Pipeline Recommendation Endpoints
@app.get("/pipeline-recommendations/agents")
async def get_available_agents():
    """Get list of available agents for pipeline building"""
    try:
        agents = pipeline_recommendation_service.get_available_agents()
        return {"agents": agents}
    except Exception as e:
        logger.error(f"Failed to get available agents: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/pipeline-recommendations/recommend")
async def recommend_pipeline(
    contract_type: str = Body(..., description="Type of contract"),
    taxonomy_id: Optional[str] = Body(None, description="Taxonomy ID for contract classification"),
    contract_metadata: Optional[Dict[str, Any]] = Body(None, description="Additional contract metadata")
):
    """Get pipeline recommendation based on contract type and taxonomy"""
    try:
        recommendation = pipeline_recommendation_service.recommend_pipeline(
            contract_type=contract_type,
            taxonomy_id=taxonomy_id,
            contract_metadata=contract_metadata
        )
        return recommendation
    except Exception as e:
        logger.error(f"Pipeline recommendation failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/pipeline-recommendations/agents/create")
async def create_custom_agent(agent_definition: Dict[str, Any] = Body(...)):
    """Create a new custom agent"""
    try:
        agent = pipeline_recommendation_service.create_custom_agent(agent_definition)
        return {"agent": agent, "message": "Custom agent created successfully"}
    except Exception as e:
        logger.error(f"Failed to create custom agent: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/pipeline-recommendations/agents/templates")
async def get_agent_templates():
    """Get templates for creating new agents"""
    try:
        templates = pipeline_recommendation_service.get_agent_templates()
        return {"templates": templates}
    except Exception as e:
        logger.error(f"Failed to get agent templates: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/pipeline-recommendations/connectors/recommend")
async def recommend_connector_for_clause(clause_id: str = Body(..., embed=True)):
    """AI-based connector recommendation for a clause without a connector"""
    try:
        from app.crud import get_entity
        
        # Get clause
        clause = get_entity("clauses", clause_id)
        if not clause:
            raise HTTPException(status_code=404, detail=f"Clause {clause_id} not found")
        
        # Check if clause already has a connector
        if clause.get("connector_id"):
            return {
                "clause_id": clause_id,
                "clause_name": clause.get("name"),
                "recommendations": [],
                "message": f"Clause already has connector: {clause.get('connector_id')}"
            }
        
        # Generate recommendation
        recommendation = pipeline_recommendation_service.recommend_connector_for_clause(clause)
        return recommendation
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to recommend connector: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/pipeline-recommendations/connectors/approve")
async def approve_connector_mapping(
    clause_id: str = Body(...),
    connector_id: str = Body(...),
    mapping_config: Optional[Dict[str, Any]] = Body(None),
    current_user: CurrentUser = Depends(get_current_user)
):
    """Approve and establish connector mapping for a clause"""
    try:
        result = await pipeline_recommendation_service.approve_connector_mapping(
            clause_id=clause_id,
            connector_id=connector_id,
            mapping_config=mapping_config
        )
        return result
        
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.error(f"Failed to approve connector mapping: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/pipeline-recommendations/validate-sequence")
async def validate_agent_sequence(agents: List[Dict[str, Any]] = Body(...)):
    """Validate agent sequence for pipeline"""
    try:
        # Basic validation logic
        validation_results = []
        
        for i, agent in enumerate(agents):
            agent_id = agent.get("agent_id")
            sequence_order = agent.get("sequence_order", i + 1)
            
            # Check for required agents
            if sequence_order == 1 and agent_id != "document_ai":
                validation_results.append({
                    "agent_id": agent_id,
                    "warning": "First agent should typically be document_ai for document processing"
                })
            
            # Check for logical sequence
            if agent_id == "validator" and sequence_order < 2:
                validation_results.append({
                    "agent_id": agent_id,
                    "warning": "Validator should come after extraction agents"
                })
            
            # Check for orchestrator placement
            if agent_id == "orchestrator" and sequence_order < 3:
                validation_results.append({
                    "agent_id": agent_id,
                    "warning": "Orchestrator should come after extraction and validation"
                })
        
        return {
            "valid": len(validation_results) == 0,
            "validation_results": validation_results,
            "suggestions": [
                "Ensure document_ai is first for document processing",
                "Place validator after extraction agents",
                "Use orchestrator for workflow management",
                "Include renewal agent only for renewable contracts"
            ]
        }
    except Exception as e:
        logger.error(f"Agent sequence validation failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ==================== Agent Factory Endpoints ====================
from app.services.agent_factory_service import agent_factory_service, generated_agent_runtime
from app.services.code_generation_service import code_generation_service

# from app.services.code_generation_service import code_generation_service
# from app.services.code_generation import CodeGenerationService

# code_generation_service = CodeGenerationService()


class CreateAgentRequest(BaseModel):
    prompt: str = Field(..., description="Natural language description of what the agent should do")
    name: Optional[str] = None
    description: Optional[str] = None
    goal: Optional[str] = None
    config: Optional[Dict[str, Any]] = None


class ExecuteAgentRequest(BaseModel):
    agent_id: str
    contract_id: Optional[str] = None
    input_data: Optional[Dict[str, Any]] = None


@app.post("/agents/create-from-prompt", response_model=Dict[str, Any])
async def create_agent_from_prompt(request: CreateAgentRequest, current_user: Dict = Depends(get_current_user)):
    """
    Create an agent dynamically from a natural language prompt.
    
    Example prompts:
    - "Create an agent that validates contracts for high-risk clauses"
    - "Build an agent to extract payment terms from contracts"
    - "Make an agent that scores contracts on compliance with company policies"
    """
    try:
        config = request.config or {}
        if request.name:
            config["name"] = request.name
        if request.description:
            config["description"] = request.description
        if request.goal:
            config["goal"] = request.goal
        
        result = agent_factory_service.create_agent_from_prompt(
            prompt=request.prompt,
            config=config
        )
        
        if "error" in result:
            raise HTTPException(status_code=400, detail=result["error"])
        
        return {
            "success": True,
            "agent": result,
            "message": f"Agent '{result['name']}' created successfully"
        }
    except Exception as e:
        logger.error(f"Failed to create agent from prompt: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/agents/suggest", response_model=List[Dict[str, Any]])
async def suggest_agents(
    contract_id: Optional[str] = Query(None),
    context: Optional[str] = Query(None),
    current_user: Dict = Depends(get_current_user)
):
    """
    Get agent suggestions based on context.
    
    Can suggest agents for:
    - Specific contract (provide contract_id)
    - General context (provide context description)
    - Default suggestions if neither provided
    """
    try:
        suggest_context = {}
        if contract_id:
            # Get contract context
            contract = get_contract(contract_id)
            if contract:
                suggest_context["contract_type"] = contract.get("taxonomy_type")
                suggest_context["contract_id"] = contract_id
        elif context:
            suggest_context["description"] = context
        
        suggestions = agent_factory_service.suggest_agents_for_context(suggest_context)
        return suggestions
    except Exception as e:
        logger.error(f"Failed to get agent suggestions: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/agents/{agent_id}/execute", response_model=Dict[str, Any])
async def execute_agent(
    agent_id: str,
    request: ExecuteAgentRequest = Body(...),
    current_user: Dict = Depends(get_current_user)
):
    """
    Execute a dynamically created agent.
    
    The agent will run with the provided state/input data.
    """
    try:
        agent = agent_factory_service.get_agent(agent_id)
        if not agent:
            raise HTTPException(status_code=404, detail=f"Agent {agent_id} not found")
        
        # Build state from request
        state = {
            "contract_id": request.contract_id,
            **(request.input_data or {})
        }
        
        # Execute agent
        result = agent_factory_service.execute_agent(agent_id, state)
        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to execute agent {agent_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/agents", response_model=List[Dict[str, Any]])
async def list_agents(current_user: Dict = Depends(get_current_user)):
    """List all dynamically created agents"""
    try:
        agents = agent_factory_service.list_agents()
        return agents
    except Exception as e:
        logger.error(f"Failed to list agents: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/agents/{agent_id}", response_model=Dict[str, Any])
async def get_agent_details(agent_id: str, current_user: Dict = Depends(get_current_user)):
    """Get details about a specific agent - fetched from Firestore in real-time"""
    try:
        # Try to get from agent factory (in-memory or fetch from Firestore)
        metadata = agent_factory_service.get_agent_metadata(agent_id)
        if not metadata:
            raise HTTPException(status_code=404, detail=f"Agent {agent_id} not found")
        
        # Check if agent instance exists in memory
        agent = agent_factory_service.get_agent(agent_id)
        
        return {
            "id": agent_id,
            "name": metadata.get("name", agent_id),
            "description": metadata.get("description", ""),
            "prompt": metadata.get("prompt", ""),
            "goal": metadata.get("goal", ""),
            "status": metadata.get("status", "active"),
            "created_from": metadata.get("created_from", ""),
            "provider": metadata.get("provider", ""),
            "externalAgentId": metadata.get("externalAgentId"),
            "created_at": metadata.get("created_at"),
            "loaded_in_memory": agent is not None,
            **{k: v for k, v in metadata.items() if k not in ["id", "name", "description", "prompt", "goal", "status", "created_from", "provider", "externalAgentId", "created_at"]}
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get agent details: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# =============== Generated Vertex Agent: Create / Preview / Deploy ===============
class CreateBasicAgentRequest(BaseModel):
    name: str
    description: Optional[str] = None
    purpose: Optional[str] = None


@app.post("/api/agents", response_model=Dict[str, Any])
async def create_basic_agent(request: CreateBasicAgentRequest, current_user: CurrentUser = Depends(get_current_user)):
    """Create a Vertex AI Agent Builder-backed agent and persist metadata."""
    try:
        # Basic validation
        if not request.name or not request.name.strip():
            raise HTTPException(status_code=400, detail="name is required")
        if len(request.name) > 100:
            raise HTTPException(status_code=400, detail="name too long (max 100)")

        # Tentative ID via service (slugified)
        created = agent_builder_service.create_agent(
            name=request.name.strip(),
            description=request.description or "",
            purpose=request.purpose or "",
        )
        agent_id = created["agentId"]

        # Prevent duplicates
        if agent_id in agent_factory_service.agent_metadata:
            raise HTTPException(status_code=409, detail=f"Agent '{agent_id}' already exists")
        try:
            existing = get_entity("custom_agents", agent_id)  # type: ignore[arg-type]
            if existing:
                raise HTTPException(status_code=409, detail=f"Agent '{agent_id}' already exists")
        except Exception:
            # get_entity may throw if not found; ignore
            pass

        # Assemble metadata
        metadata: Dict[str, Any] = {
            "id": agent_id,
            "name": created.get("name", request.name),
            "description": created.get("description", request.description or ""),
            "goal": created.get("purpose", request.purpose or ""),
            "status": created.get("status", "draft"),
            "version": 1,
            "created_from": "vertex_ai_agent_builder",
            "provider": created.get("provider", "vertex_ai_agent_builder"),
            "externalAgentId": created.get("externalAgentId"),
            "created_at": datetime.utcnow().isoformat() + "Z",
            "created_by": current_user.uid,
        }

        # Persist to store
        try:
            create_entity("custom_agents", metadata)
        except Exception as pe:
            logger.warning(f"Failed to persist agent in store: {pe}")

        # Register in-memory
        agent_factory_service.agent_metadata[agent_id] = metadata

        return {
            "success": True,
            "agent": {
                "id": agent_id,
                "name": metadata["name"],
                "description": metadata["description"],
                "goal": metadata["goal"],
                "status": metadata["status"],
                "provider": metadata["provider"],
                "externalAgentId": metadata["externalAgentId"],
            },
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to create basic agent: {e}")
        raise HTTPException(status_code=500, detail=str(e))


class PreviewChatRequest(BaseModel):
    agentId: str
    message: str


@app.post("/api/agents/preview/chat", response_model=Dict[str, Any])
async def preview_chat(request: PreviewChatRequest, current_user: Dict = Depends(get_current_user)):
    try:
        meta = agent_factory_service.agent_metadata.get(request.agentId)
        if not meta:
            raise HTTPException(status_code=404, detail=f"Agent {request.agentId} not found")
        external_id = meta.get("externalAgentId") or f"vab-{request.agentId}"
        result = agent_builder_service.preview_chat(external_id, request.message)
        return {"success": True, "result": result}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Preview chat failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/agents/{agent_id}/deploy", response_model=Dict[str, Any])
async def deploy_agent(agent_id: str, current_user: Dict = Depends(get_current_user)):
    """Deploy the agent via Vertex AI Agent Builder adapter and return deployment info."""
    try:
        meta = agent_factory_service.agent_metadata.get(agent_id)
        if not meta:
            raise HTTPException(status_code=404, detail=f"Agent {agent_id} not found")
        external_id = meta.get("externalAgentId") or f"vab-{agent_id}"
        deployment = agent_builder_service.deploy_agent(external_id)
        return deployment
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to deploy agent {agent_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))

"""
Conversational Agent Generation Flow:
1) POST /api/agent-gen/session { prompt, model? }
2) POST /api/agent-gen/message { sessionId, message }
3) POST /api/agent-gen/generate { sessionId } -> { code }
4) POST /api/agent-gen/deploy { sessionId, serviceName } -> deploy Cloud Run (stub)
"""

# Available LLM models in GCP Vertex AI
AVAILABLE_LLM_MODELS = [
    {
        "id": "gemini-2.0-flash-001",
        "name": "Gemini 2.0 Flash",
        "description": "Fast and efficient model for quick responses",
        "category": "production",
        "speed": "fast",
        "capabilities": ["text", "code", "reasoning"],
        "recommended_for": ["Quick iterations", "Simple tasks", "Cost-effective usage"],
        "is_default": True
    },
    {
        "id": "gemini-2.0-flash-lite-001",
        "name": "Gemini 2.0 Flash-Lite",
        "description": "Lightweight model for simple tasks with lowest latency",
        "category": "production",
        "speed": "fastest",
        "capabilities": ["text", "simple-code"],
        "recommended_for": ["Simple queries", "High-volume tasks", "Lowest cost"]
    },
    {
        "id": "gemini-2.5-flash-preview-05-20",
        "name": "Gemini 2.5 Flash (Preview)",
        "description": "Latest flash model with enhanced multimodal and coding capabilities",
        "category": "preview",
        "speed": "fast",
        "capabilities": ["text", "code", "multimodal", "reasoning"],
        "recommended_for": ["Complex coding", "Multimodal tasks", "Latest features"]
    },
    {
        "id": "gemini-2.5-pro-preview-05-06",
        "name": "Gemini 2.5 Pro (Preview)",
        "description": "Most capable model for complex reasoning and comprehensive tasks",
        "category": "preview",
        "speed": "moderate",
        "capabilities": ["text", "code", "multimodal", "advanced-reasoning", "agentic"],
        "recommended_for": ["Complex agents", "Advanced reasoning", "Production-quality code"]
    },
    {
        "id": "gemini-1.5-pro-002",
        "name": "Gemini 1.5 Pro",
        "description": "Stable production model with 1M token context window",
        "category": "production",
        "speed": "moderate",
        "capabilities": ["text", "code", "long-context"],
        "recommended_for": ["Long documents", "Complex analysis", "Stable production"]
    },
    {
        "id": "gemini-1.5-flash-002",
        "name": "Gemini 1.5 Flash",
        "description": "Fast model with good balance of speed and capability",
        "category": "production",
        "speed": "fast",
        "capabilities": ["text", "code"],
        "recommended_for": ["General tasks", "Balanced performance"]
    }
]


@app.get("/api/llm-models", response_model=List[Dict[str, Any]])
async def get_available_llm_models(current_user: Dict = Depends(get_current_user)):
    """Get list of available LLM models for agent creation"""
    return AVAILABLE_LLM_MODELS


@app.get("/api/llm-models/default", response_model=Dict[str, Any])
async def get_default_llm_model(current_user: Dict = Depends(get_current_user)):
    """Get the default LLM model"""
    for model in AVAILABLE_LLM_MODELS:
        if model.get("is_default"):
            return model
    return AVAILABLE_LLM_MODELS[0] if AVAILABLE_LLM_MODELS else {}


# ============================================================================
# Custom Security Service Endpoints
# ============================================================================

from app.services.custom_security_service import custom_security_service


class SecurityScanRequest(BaseModel):
    text: str
    options: Optional[Dict[str, bool]] = None


class SecuritySettingsRequest(BaseModel):
    enabled: Optional[bool] = None
    block_on_threat: Optional[bool] = None
    pii_detection_enabled: Optional[bool] = None
    injection_detection_enabled: Optional[bool] = None
    redact_pii: Optional[bool] = None


@app.get("/api/security/status", response_model=Dict[str, Any])
async def get_security_status(current_user: Dict = Depends(get_current_user)):
    """Get the current status of the custom security service"""
    return custom_security_service.get_status()


@app.post("/api/security/scan", response_model=Dict[str, Any])
async def scan_text_for_threats(
    request: SecurityScanRequest,
    current_user: Dict = Depends(get_current_user)
):
    """
    Scan text for security threats including PII, prompt injection, jailbreak attempts, and harmful content.
    
    Options:
    - pii: Enable PII detection (default: True)
    - injection: Enable injection detection (default: True)
    - jailbreak: Enable jailbreak detection (default: True)
    - harmful: Enable harmful content detection (default: True)
    """
    result = custom_security_service.scan_text(request.text, request.options)
    return result.to_dict()


@app.post("/api/security/settings", response_model=Dict[str, Any])
async def update_security_settings(
    request: SecuritySettingsRequest,
    current_user: Dict = Depends(get_current_user)
):
    """Update custom security service settings"""
    settings = {k: v for k, v in request.dict().items() if v is not None}
    return custom_security_service.update_settings(settings)


@app.post("/api/security/test", response_model=Dict[str, Any])
async def test_security_scan(
    request: SecurityScanRequest,
    current_user: Dict = Depends(get_current_user)
):
    """
    Test endpoint for security scanning with detailed output.
    Useful for testing and debugging security patterns.
    """
    result = custom_security_service.scan_text(request.text, request.options)
    response = result.to_dict()
    response["test_mode"] = True
    response["input_text_preview"] = request.text[:200] + "..." if len(request.text) > 200 else request.text
    return response


# ============================================================================
# LLM Orchestrator Endpoints
# ============================================================================

from app.services.llm_orchestrator_service import llm_orchestrator_service


class OrchestratorAnalyzeRequest(BaseModel):
    prompt: str
    context: Optional[Dict[str, Any]] = None
    user_preference: Optional[str] = None


@app.get("/api/orchestrator/status", response_model=Dict[str, Any])
async def get_orchestrator_status(current_user: Dict = Depends(get_current_user)):
    """Get the current status of the LLM orchestrator"""
    return llm_orchestrator_service.get_status()


@app.get("/api/orchestrator/models", response_model=List[Dict[str, Any]])
async def get_orchestrator_models(current_user: Dict = Depends(get_current_user)):
    """Get all available models with their profiles"""
    return llm_orchestrator_service.list_models()


@app.get("/api/orchestrator/models/{model_id}", response_model=Dict[str, Any])
async def get_orchestrator_model_info(
    model_id: str,
    current_user: Dict = Depends(get_current_user)
):
    """Get detailed information about a specific model"""
    info = llm_orchestrator_service.get_model_info(model_id)
    if not info:
        raise HTTPException(status_code=404, detail=f"Model {model_id} not found")
    return info


@app.post("/api/orchestrator/analyze", response_model=Dict[str, Any])
async def analyze_and_recommend(
    request: OrchestratorAnalyzeRequest,
    current_user: Dict = Depends(get_current_user)
):
    """
    Analyze a prompt and get model recommendations.
    
    The orchestrator will:
    1. Analyze the task type (agent creation, contract creation, validation, etc.)
    2. Determine complexity level
    3. Score available models based on task requirements
    4. Return ranked recommendations with the top model selected
    
    The user can override the selection by specifying user_preference.
    """
    result = llm_orchestrator_service.orchestrate(
        prompt=request.prompt,
        context=request.context,
        user_preference=request.user_preference
    )
    return result.to_dict()


@app.post("/api/orchestrator/select", response_model=Dict[str, Any])
async def select_model_for_task(
    request: OrchestratorAnalyzeRequest,
    current_user: Dict = Depends(get_current_user)
):
    """
    Quick endpoint to get just the selected model for a task.
    Returns only the selected model ID and name without full analysis details.
    """
    result = llm_orchestrator_service.orchestrate(
        prompt=request.prompt,
        context=request.context,
        user_preference=request.user_preference
    )
    return {
        "selected_model_id": result.selected_model_id,
        "selected_model_name": result.selected_model_name,
        "selection_reason": result.selection_reason,
        "task_type": result.task_profile.task_type.value,
        "complexity": result.task_profile.complexity.value,
        "user_can_override": result.user_can_override,
    }


class StartGenSessionRequest(BaseModel):
    prompt: str
    model: Optional[str] = None  # LLM model ID to use for this session
    security_scan: Optional[bool] = True  # Enable security scanning for this session
    use_orchestrator: Optional[bool] = True  # Use orchestrator for automatic model selection


@app.post("/api/agents/analyze-code", response_model=Dict[str, Any])
async def analyze_agent_code(
    request: dict = Body(...),
    current_user: CurrentUser = Depends(get_current_user)
):
    """Analyze agent code to extract handlers and their parameters"""
    try:
        code = request.get("code", "")
        logger.info(f"[AnalyzeCode] Received code analysis request, code length: {len(code) if code else 0}")
        
        if not code:
            logger.error("[AnalyzeCode] No code provided in request")
            raise HTTPException(status_code=400, detail="Code is required")
        
        logger.info(f"[AnalyzeCode] Code preview (first 200 chars): {code[:200]}")
        
        from app.services.agent_planner import AgentPlannerService
        planner = AgentPlannerService()
        logger.info("[AnalyzeCode] Calling _analyze_agent_code...")
        analysis = planner._analyze_agent_code(code)
        logger.info(f"[AnalyzeCode] Analysis result keys: {list(analysis.keys())}")
        logger.info(f"[AnalyzeCode] Full analysis result: {json.dumps(analysis, indent=2, default=str)}")
        
        # Extract handlers from tool_map or handlers
        available_handlers = []
        handler_params = {}
        
        # Get handlers from tool_map (if available in analysis)
        if "tools" in analysis:
            logger.info(f"[AnalyzeCode] Found 'tools' in analysis: {list(analysis['tools'].keys())}")
            available_handlers = list(analysis["tools"].keys())
            for handler_name, tool_info in analysis["tools"].items():
                logger.info(f"[AnalyzeCode] Processing tool '{handler_name}': {tool_info}")
                handler_params[handler_name] = {
                    "required_params": tool_info.get("required_params", []),
                    "optional_params": tool_info.get("optional_params", []),
                    "description": tool_info.get("docstring", "")
                }
                logger.info(f"[AnalyzeCode] Extracted params for '{handler_name}': required={handler_params[handler_name]['required_params']}, optional={handler_params[handler_name]['optional_params']}")
        else:
            logger.warning("[AnalyzeCode] No 'tools' key found in analysis result")
        
        # Also check handlers directly
        if "handlers" in analysis:
            logger.info(f"[AnalyzeCode] Found 'handlers' in analysis: {list(analysis['handlers'].keys())}")
            for handler_name, handler_info in analysis["handlers"].items():
                if handler_name not in available_handlers:
                    available_handlers.append(handler_name)
                    logger.info(f"[AnalyzeCode] Added handler '{handler_name}' from handlers dict")
                handler_params[handler_name] = {
                    "required_params": handler_info.get("required_params", []),
                    "optional_params": handler_info.get("optional_params", []),
                    "description": handler_info.get("doc", "")
                }
                logger.info(f"[AnalyzeCode] Extracted params for '{handler_name}': required={handler_params[handler_name]['required_params']}, optional={handler_params[handler_name]['optional_params']}")
        else:
            logger.warning("[AnalyzeCode] No 'handlers' key found in analysis result")
        
        result = {
            "available_handlers": available_handlers,
            "handler_params": handler_params,
            "full_analysis": analysis
        }
        
        logger.info(f"[AnalyzeCode] Final result - available_handlers: {available_handlers}, handler_params count: {len(handler_params)}")
        logger.info(f"[AnalyzeCode] Returning result: {json.dumps(result, indent=2, default=str)}")
        
        return result
    except Exception as e:
        logger.error(f"[AnalyzeCode] Error analyzing agent code: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error analyzing agent code: {str(e)}")

@app.post("/api/agent-gen/session", response_model=Dict[str, Any])
async def start_gen_session(req: StartGenSessionRequest, current_user: CurrentUser = Depends(get_current_user)):
    try:
        # Perform security scan if enabled
        security_result = None
        if req.security_scan:
            scan_result = custom_security_service.scan_text(req.prompt)
            security_result = scan_result.to_dict()
            
            # Block if threats detected and blocking is enabled
            if not scan_result.is_safe and custom_security_service.block_on_threat:
                logger.warning(f"[AgentGen] Security scan blocked prompt: {scan_result.threat_count} threats detected")
                return {
                    "sessionId": None,
                    "assistant": None,
                    "blocked": True,
                    "security_result": security_result,
                    "message": f"Your prompt was blocked due to security concerns. Detected {scan_result.threat_count} potential threat(s): {', '.join(set(t.threat_type for t in scan_result.threats[:3]))}."
                }
        
        # Use orchestrator for automatic model selection if enabled and no model specified
        orchestrator_result = None
        selected_model = req.model
        if req.use_orchestrator and not req.model:
            orchestrator_result = llm_orchestrator_service.orchestrate(
                prompt=req.prompt,
                context={"page": "agents"}
            )
            selected_model = orchestrator_result.selected_model_id
            logger.info(f"[AgentGen] Orchestrator selected model: {selected_model} for task: {orchestrator_result.task_profile.task_type.value}")
        
        # Pass user_id for memory tracking
        user_id = current_user.uid or "anonymous"
        result = code_generation_service.start_session(req.prompt, model=selected_model, user_id=user_id)
        result["security_result"] = security_result
        result["blocked"] = False
        
        # Include orchestrator analysis in response
        if orchestrator_result:
            result["orchestrator"] = {
                "selected_model_id": orchestrator_result.selected_model_id,
                "selected_model_name": orchestrator_result.selected_model_name,
                "selection_reason": orchestrator_result.selection_reason,
                "task_type": orchestrator_result.task_profile.task_type.value,
                "complexity": orchestrator_result.task_profile.complexity.value,
                "recommendations": [r.to_dict() for r in orchestrator_result.recommendations[:3]],
                "user_can_override": orchestrator_result.user_can_override,
            }
        
        return result
    except Exception as e:
        logger.error(f"start_gen_session failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


class GenMessageRequest(BaseModel):
    sessionId: str
    message: str
    security_scan: Optional[bool] = True


@app.post("/api/agent-gen/message", response_model=Dict[str, Any])
async def gen_message(req: GenMessageRequest, current_user: Dict = Depends(get_current_user)):
    try:
        # Perform security scan if enabled
        security_result = None
        if req.security_scan:
            scan_result = custom_security_service.scan_text(req.message)
            security_result = scan_result.to_dict()
            
            # Block if threats detected and blocking is enabled
            if not scan_result.is_safe and custom_security_service.block_on_threat:
                logger.warning(f"[AgentGen] Security scan blocked message: {scan_result.threat_count} threats detected")
                return {
                    "assistant": None,
                    "blocked": True,
                    "security_result": security_result,
                    "message": f"Your message was blocked due to security concerns. Detected {scan_result.threat_count} potential threat(s)."
                }
        
        result = code_generation_service.message(req.sessionId, req.message)
        result["security_result"] = security_result
        result["blocked"] = False
        return result
    except Exception as e:
        logger.error(f"gen_message failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


class GenCodeRequest(BaseModel):
    sessionId: str


@app.post("/api/agent-gen/generate", response_model=Dict[str, Any])
async def gen_generate(req: GenCodeRequest, current_user: Dict = Depends(get_current_user)):
    try:
        return code_generation_service.generate_code(req.sessionId)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"gen_generate failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


class GenDeployRequest(BaseModel):
    sessionId: str
    serviceName: str
    config: Optional[Dict[str, Any]] = None


class GenPlanRequest(BaseModel):
    sessionId: str
    agentName: Optional[str] = None
    description: Optional[str] = None


class GenHttpTestRequest(BaseModel):
    sessionId: str
    method: str = "GET"
    path: str = "/"
    headers: Optional[Dict[str, str]] = None
    query: Optional[Dict[str, str]] = None
    body: Optional[Any] = None
    includeAuth: bool = True
    timeout: float = 10.0
    config: Optional[Dict[str, Any]] = None


class UpdateCodeRequest(BaseModel):
    sessionId: str
    code: str


@app.post("/api/agent-gen/deploy", response_model=Dict[str, Any])
async def gen_deploy(req: GenDeployRequest, current_user: Dict = Depends(get_current_user)):
    try:
        return code_generation_service.deploy(req.sessionId, req.serviceName, req.config)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"gen_deploy failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/agent-gen/plan", response_model=Dict[str, Any])
async def gen_plan(req: GenPlanRequest, current_user: Dict = Depends(get_current_user)):
    try:
        plan = code_generation_service.update_plan(req.sessionId, req.agentName, req.description)
        return {"plan": plan}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"gen_plan failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/agent-gen/update-code", response_model=Dict[str, Any])
async def gen_update_code(req: UpdateCodeRequest, current_user: Dict = Depends(get_current_user)):
    try:
        return code_generation_service.update_code(req.sessionId, req.code)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"gen_update_code failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/agent-gen/http-test", response_model=Dict[str, Any])
async def gen_http_test(req: GenHttpTestRequest, current_user: Dict = Depends(get_current_user)):
    try:
        return code_generation_service.http_test(
            req.sessionId,
            method=req.method,
            path=req.path,
            headers=req.headers,
            query=req.query,
            body=req.body,
            include_auth=req.includeAuth,
            timeout=req.timeout,
            config=req.config,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"gen_http_test failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


class ValidateCodeRequest(BaseModel):
    sessionId: Optional[str] = None
    code: Optional[str] = None
    context: Optional[str] = None
    requirements: Optional[str] = None
    models: Optional[List[str]] = None  # ["deepseek-r1", "gemini"]


@app.post("/api/agent-gen/validate", response_model=Dict[str, Any])
async def validate_generated_code(req: ValidateCodeRequest, current_user: Dict = Depends(get_current_user)):
    """
    Validate generated code using multiple LLMs as judges.
    
    This endpoint:
    1. Takes the generated code (from session or directly provided)
    2. Sends it to multiple LLMs (DeepSeek R1, Gemini) for validation
    3. Returns correctness assessment, suggestions, and optimized code from each model
    4. User can then choose to accept suggestions or proceed without changes
    
    Models available:
    - deepseek-r1: DeepSeek R1 model (http://35.225.162.233:8001)
    - gemini: Google Gemini via Vertex AI
    """
    try:
        from app.services.code_validation_service import code_validation_service
        
        # Get code from session or request
        code = req.code
        context = req.context
        
        if req.sessionId:
            session = code_generation_service._sessions.get(req.sessionId)
            if session:
                if not code:
                    code = session.get("code")
                if not context:
                    # Build context from conversation
                    messages = session.get("messages", [])
                    context = "\n".join([
                        f"{m.get('role', 'user')}: {m.get('content', '')}"
                        for m in messages[-4:]  # Last 4 messages for context
                    ])
        
        if not code:
            raise HTTPException(status_code=400, detail="No code provided. Either provide code directly or a valid sessionId with generated code.")
        
        # Run validation
        result = await code_validation_service.validate_code(
            code=code,
            context=context,
            requirements=req.requirements,
            models=req.models
        )
        
        # Convert to dict for JSON response
        return code_validation_service.result_to_dict(result)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"validate_generated_code failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


class ApplyValidationSuggestionRequest(BaseModel):
    sessionId: str
    optimizedCode: str  # The optimized code to apply


@app.post("/api/agent-gen/apply-validation", response_model=Dict[str, Any])
async def apply_validation_suggestion(req: ApplyValidationSuggestionRequest, current_user: Dict = Depends(get_current_user)):
    """
    Apply the optimized code from validation to the session.
    
    This endpoint allows the user to accept the optimized code suggested by the validation models.
    """
    try:
        session = code_generation_service._sessions.get(req.sessionId)
        if not session:
            raise HTTPException(status_code=404, detail="Session not found")
        
        # Update the code in the session
        result = code_generation_service.update_code(req.sessionId, req.optimizedCode)
        
        return {
            "success": True,
            "message": "Optimized code applied successfully",
            "code": result.get("code"),
            "historyLength": result.get("historyLength")
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"apply_validation_suggestion failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


class GenerateAndDeployAgentRequest(BaseModel):
    prompt: str
    agentName: str
    description: Optional[str] = ""
    requirements: Optional[List[str]] = None
    envVars: Optional[Dict[str, str]] = None


@app.post("/api/agents/generate-and-deploy", response_model=Dict[str, Any])
async def generate_and_deploy_agent(
    req: GenerateAndDeployAgentRequest,
    current_user: CurrentUser = Depends(get_current_user)
):
    """
    Generate code for an agent and deploy it directly to Vertex AI Agent Builder.
    
    This endpoint:
    1. Generates agent code based on the prompt
    2. Deploys the generated code to Vertex AI Agent Builder
    3. Returns deployment information
    
    This is NOT a Basic Agent - it generates actual code and deploys it.
    """
    try:
        # Step 1: Start a generation session
        session_result = code_generation_service.start_session(req.prompt)
        session_id = session_result["sessionId"]
        
        # Step 2: Generate the code
        code_result = code_generation_service.generate_code(session_id)
        generated_code = code_result["code"]
        
        if not generated_code:
            raise HTTPException(status_code=400, detail="Failed to generate agent code")
        
        # Step 3: Collect environment variables from session and request
        # Get prerequisites from session's deployment_config (if available)
        session_config = code_generation_service.get_session_deployment_config(session_id) or {}
        
        # Merge session config with request envVars (request takes precedence)
        merged_env_vars = dict(session_config)
        if req.envVars:
            merged_env_vars.update(req.envVars)
        
        # Convert all values to strings and keys to uppercase (env_vars expects Dict[str, str])
        # Environment variables should be uppercase (e.g., STRIPE_API_KEY not stripe_api_key)
        # Filter out None values and empty strings - Vertex AI requires all env vars to have non-empty values
        env_vars_for_deployment = {
            str(k).upper(): str(v)
            for k, v in merged_env_vars.items()
            # Exclude api_url as it's not an environment variable for the agent
            # Exclude None values and empty/whitespace-only strings
            if k != "api_url" and v is not None and str(v).strip() != ""
        }
        
        logger.info(
            "[AgentGen] Deploying with env_vars: keys=%s (session_keys=%s, request_keys=%s)",
            list(env_vars_for_deployment.keys()),
            list(session_config.keys()) if session_config else [],
            list(req.envVars.keys()) if req.envVars else [],
        )
        
        if not env_vars_for_deployment:
            logger.warning(
                "[AgentGen] No environment variables provided for deployment. "
                "The agent may fail if it requires environment variables (e.g., API keys)."
            )
        
        # Step 4: Deploy to Vertex AI Agent Builder
        deployment_result = agent_builder_service.deploy_code_to_agent_builder(
            code=generated_code,
            agent_name=req.agentName,
            description=req.description or f"Generated agent: {req.agentName}",
            requirements=req.requirements,
            env_vars=env_vars_for_deployment if env_vars_for_deployment else None
        )
        
        # Ensure requirements are stored in deployment_result (they may have been auto-detected)
        if not deployment_result.get("requirements") and req.requirements:
            deployment_result["requirements"] = req.requirements
        
        # Step 4: Create agent metadata record
        agent_id = agent_builder_service._slugify(req.agentName)
        metadata: Dict[str, Any] = {
            "id": agent_id,
            "name": req.agentName,
            "description": req.description or "",
            "goal": req.prompt,
            "status": "deployed",
            "version": 1,
            "created_from": "code_generation_vertex_ai_agent_builder",
            "provider": "vertex_ai_agent_builder",
            "externalAgentId": deployment_result.get("deploymentId"),
            "agentResourceName": deployment_result.get("agentResourceName"),
            "deploymentInfo": deployment_result,
            "generatedCode": generated_code,
            "requirements": req.requirements,  # Store requirements in metadata
            "envVars": env_vars_for_deployment if env_vars_for_deployment else {},  # Store env vars in metadata
            "created_at": datetime.utcnow().isoformat() + "Z",
            "created_by": current_user.uid,
        }
        if deployment_result.get("url"):
            metadata["endpoints"] = {"http_base_url": deployment_result["url"]}
        metadata["deployment"] = deployment_result

        normalized_deployment_result = {
            "deploymentId": deployment_result.get("deploymentId"),
            "status": deployment_result.get("status") or "deployed",
            "serviceName": req.agentName,
            "provider": "vertex_ai_agent_builder",
            "agentResourceName": deployment_result.get("agentResourceName"),
            "url": deployment_result.get("url"),
        }
        deployment_config = dict(req.envVars or {})
        if normalized_deployment_result.get("url"):
            deployment_config.setdefault("api_url", normalized_deployment_result["url"])
        logger.info(
            "[AgentGen] Normalized Vertex deployment: session=%s id=%s status=%s url=%s api_url=%s",
            session_id,
            normalized_deployment_result.get("deploymentId"),
            normalized_deployment_result.get("status"),
            normalized_deployment_result.get("url"),
            deployment_config.get("api_url"),
        )
        code_generation_service.record_deployment_result(
            session_id,
            normalized_deployment_result,
            deployment_config=deployment_config,
        )

        # Finalize plan with enriched metadata for capability tests
        try:
            enriched_plan = code_generation_service.finalize_plan_with_metadata(
                session_id,
                agent_metadata=metadata,
            )
            if enriched_plan:
                metadata["plan"] = enriched_plan
                metadata["testScenarios"] = enriched_plan.get("test_scenarios")
                logger.info(
                    "Generated %d capability tests for agent %s",
                    len(enriched_plan.get("test_scenarios", [])),
                    req.agentName,
                )
            else:
                logger.warning("No plan produced for agent %s during deployment.", req.agentName)
        except Exception as plan_error:
            logger.error(f"Failed to finalize plan for agent {req.agentName}: {plan_error}", exc_info=True)
        
        # Persist to store (async, but we'll handle it gracefully)
        try:
            from app.crud import create_entity
            # Since we're in an async function, we can await it
            await create_entity("custom_agents", metadata)
        except Exception as pe:
            logger.warning(f"Failed to persist agent in store: {pe}")
        
        # Register in-memory
        try:
            from app.services.agent_factory_service import agent_factory_service
            agent_factory_service.agent_metadata[agent_id] = metadata
        except Exception as e:
            logger.warning(f"Failed to register agent in factory: {e}")
        
        deployment_status = deployment_result.get("status", "packaged")
        is_deployed = deployment_status == "deployed"
        
        return {
            "success": True,
            "agent": {
                "id": agent_id,
                "name": req.agentName,
                "description": req.description,
                "status": deployment_status,
                "provider": "vertex_ai_agent_builder",
            },
            "deployment": deployment_result,
            "codeGenerated": True,
            "plan": metadata.get("plan"),
            "testScenarios": metadata.get("testScenarios"),
            "sessionId": session_id,
            "message": (
                "Agent code generated and deployed to Vertex AI Agent Builder successfully"
                if is_deployed
                else "Agent code generated and packaged successfully. See deployment.nextSteps for manual deployment instructions."
            ),
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to generate and deploy agent: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to generate and deploy agent: {str(e)}")


class CommitAgentRequest(BaseModel):
    agentId: str
    provider: Optional[str] = None  # 'github' or 'gitlab', defaults to GIT_PROVIDER env var
    # Optional fields for skipped deployment case (when agent doesn't exist in Firestore)
    code: Optional[str] = None
    agentName: Optional[str] = None
    description: Optional[str] = None
    requirements: Optional[List[str]] = None


@app.post("/api/agents/{agent_id}/commit", response_model=Dict[str, Any])
async def commit_agent(
    agent_id: str,
    req: Optional[CommitAgentRequest] = Body(None),
    current_user: CurrentUser = Depends(get_current_user)
):
    """
    Commit agent code to a newly created git repository.
    
    This endpoint:
    1. Retrieves the agent metadata and generated code (or uses provided code for skipped deployment)
    2. Creates a new git repository (GitHub or GitLab)
    3. Pushes the code, requirements.txt, and README.md to the repository
    4. Updates agent metadata with repository information (if agent exists)
    
    Returns repository URL and commit information.
    """
    try:
        from app.services.git_service import git_service
        from app.crud import get_entity, update_entity
        
        # Log the incoming request for debugging
        logger.info(f"[commit_agent] Received request for agent_id={agent_id}")
        logger.info(f"[commit_agent] Request body: req={req}")
        if req:
            logger.info(f"[commit_agent] req.code present: {bool(req.code)}, req.agentName: {req.agentName}")
        
        # Get agent metadata - may not exist for skipped deployment
        agent_metadata = get_entity("custom_agents", agent_id)
        logger.info(f"[commit_agent] agent_metadata found: {bool(agent_metadata)}")
        
        # Check if code is provided in request (skipped deployment case)
        if req and req.code:
            # Use code from request body (skipped deployment case)
            generated_code = req.code
            agent_name = req.agentName or agent_id
            description = req.description or ""
            requirements = req.requirements
            deployment_info = {}
            env_vars = {}
            logger.info(f"[commit_agent] Using code from request body for agent {agent_id} (skipped deployment)")
        elif not agent_metadata:
            raise HTTPException(status_code=404, detail=f"Agent {agent_id} not found. If deployment was skipped, please provide code in the request body.")
        else:
            # Extract code and requirements from agent metadata
            generated_code = agent_metadata.get("generatedCode")
            agent_name = agent_metadata.get("name", agent_id)
            description = agent_metadata.get("description")
            deployment_info = agent_metadata.get("deploymentInfo", {}) or agent_metadata.get("deployment", {})
            requirements = agent_metadata.get("requirements") or deployment_info.get("requirements")
            env_vars = {}
        
        if not generated_code:
            raise HTTPException(
                status_code=400,
                detail="Agent code not found. Cannot commit without generated code."
            )
        
        # Only process env_vars from agent_metadata if it exists
        if agent_metadata:
            # Get environment variables from multiple sources
            # 1. From deployment_info
            if deployment_info.get("envVars"):
                env_vars.update(deployment_info.get("envVars", {}))
            
            # 2. From agent metadata
            if "envVars" in agent_metadata:
                env_vars.update(agent_metadata.get("envVars", {}))
            
            # 3. Extract from prerequisites/plan if available (user-provided values are here)
            plan = agent_metadata.get("plan") or {}
            prerequisites = plan.get("prerequisites", [])
            deployment_config = agent_metadata.get("deploymentConfig") or {}
            
            for pr in prerequisites:
                if pr.get("field_type") in ["secret", "text", "url"]:
                    key = pr.get("key", "")
                    if key and key not in ["api_url"]:  # Exclude api_url
                        # Get value from deployment config (this is where user-provided values are stored)
                        value = deployment_config.get(key)
                        if value:
                            # Convert to uppercase for environment variable naming convention
                            env_key = key.upper()
                            env_vars[env_key] = str(value)
            
            # 4. From deploymentConfig (catch any other config values)
            for key, value in deployment_config.items():
                if key not in ["api_url"] and value:
                    # Convert to uppercase for environment variable naming convention
                    env_key = key.upper()
                    if env_key not in env_vars:  # Don't override if already set
                        env_vars[env_key] = str(value)
        
        # Get provider from request or use default
        provider = (req.provider if req else None) or None
        
        # Commit to git repository with all necessary files
        commit_result = git_service.commit_agent_code(
            agent_id=agent_id,
            agent_name=agent_name,
            code=generated_code,
            requirements=requirements,
            description=description,
            provider=provider,
            deployment_info=deployment_info,
            env_vars=env_vars if env_vars else None,
            agent_metadata=agent_metadata or {},
        )
        
        # Update agent metadata with repository information (only if agent exists in Firestore)
        if agent_metadata:
            updated_metadata = {
                **agent_metadata,
                "gitRepository": {
                    "url": commit_result["repository_url"],
                    "name": commit_result["repository_name"],
                    "provider": commit_result["provider"],
                    "commitSha": commit_result["commit_sha"],
                    "branch": commit_result["branch"],
                    "cloneUrl": commit_result.get("clone_url"),
                    "committedAt": datetime.utcnow().isoformat() + "Z",
                },
                "updated_at": datetime.utcnow().isoformat() + "Z",
            }
            
            await update_entity("custom_agents", agent_id, updated_metadata)
        
        logger.info(
            f"Agent {agent_id} code committed to {commit_result['provider']} repository: {commit_result['repository_url']}"
        )
        
        return {
            "success": True,
            "agentId": agent_id,
            "repository": commit_result,
            "message": f"Agent code successfully committed to {commit_result['provider']} repository",
        }
        
    except HTTPException:
        raise
    except ValueError as e:
        logger.error(f"Invalid request for commit: {e}")
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Failed to commit agent code: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to commit agent code: {str(e)}")


class RollbackAgentRequest(BaseModel):
    agentId: str
    confirm: bool = False  # Safety flag to prevent accidental deletion


@app.post("/api/agents/{agent_id}/rollback", response_model=Dict[str, Any])
async def rollback_agent(
    agent_id: str,
    req: Optional[RollbackAgentRequest] = Body(None),
    current_user: CurrentUser = Depends(get_current_user)
):
    """
    Rollback (delete) an agent from Vertex AI.
    
    This endpoint:
    1. Retrieves the agent metadata
    2. Deletes the agent from Vertex AI Agent Builder using the agentResourceName
    3. Updates agent status to 'rolled_back' or 'deleted'
    
    WARNING: This permanently deletes the deployed agent from Vertex AI.
    The agent code and metadata remain in the database for reference.
    """
    try:
        from app.services.agent_builder_service import agent_builder_service
        from app.crud import get_entity, update_entity
        
        # Safety check
        if req and not req.confirm:
            raise HTTPException(
                status_code=400,
                detail="Rollback requires confirmation. Set 'confirm: true' in request body."
            )
        
        # Get agent metadata
        agent_metadata = get_entity("custom_agents", agent_id)
        if not agent_metadata:
            raise HTTPException(status_code=404, detail=f"Agent {agent_id} not found")
        
        # Get agent resource name from deployment info
        deployment_info = agent_metadata.get("deploymentInfo", {})
        agent_resource_name = deployment_info.get("agentResourceName")
        
        if not agent_resource_name:
            raise HTTPException(
                status_code=400,
                detail="Agent resource name not found. Agent may not be deployed to Vertex AI."
            )
        
        # Delete agent from Vertex AI
        delete_result = agent_builder_service.delete_agent_from_vertex_ai(agent_resource_name)
        
        # Update agent metadata
        updated_metadata = {
            **agent_metadata,
            "status": "rolled_back",
            "rolledBackAt": datetime.utcnow().isoformat() + "Z",
            "rolledBackBy": current_user.uid,
            "rollbackInfo": {
                "agentResourceName": agent_resource_name,
                "deletedAt": datetime.utcnow().isoformat() + "Z",
            },
            "updated_at": datetime.utcnow().isoformat() + "Z",
        }
        
        # Remove deployment info or mark as inactive
        if "deploymentInfo" in updated_metadata:
            updated_metadata["deploymentInfo"]["status"] = "deleted"
        
        await update_entity("custom_agents", agent_id, updated_metadata)
        
        logger.info(f"Agent {agent_id} rolled back (deleted from Vertex AI): {agent_resource_name}")
        
        return {
            "success": True,
            "agentId": agent_id,
            "deletion": delete_result,
            "message": "Agent successfully rolled back (deleted from Vertex AI)",
        }
        
    except HTTPException:
        raise
    except ValueError as e:
        logger.error(f"Invalid request for rollback: {e}")
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Failed to rollback agent: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to rollback agent: {str(e)}")


class UpdateRepoRequest(BaseModel):
    agentId: str
    commitMessage: Optional[str] = None
    provider: Optional[str] = None


@app.post("/api/agents/{agent_id}/update-repo", response_model=Dict[str, Any])
async def update_agent_repo(
    agent_id: str,
    req: Optional[UpdateRepoRequest] = Body(None),
    current_user: CurrentUser = Depends(get_current_user)
):
    """
    Update code in an existing git repository.
    
    This endpoint:
    1. Retrieves the agent metadata and generated code
    2. Pushes updated code to the existing repository
    3. Updates agent metadata with new commit information
    
    Returns commit information.
    """
    try:
        from app.services.git_service import git_service
        from app.crud import get_entity, update_entity
        
        # Get agent metadata
        agent_metadata = get_entity("custom_agents", agent_id)
        if not agent_metadata:
            raise HTTPException(status_code=404, detail=f"Agent {agent_id} not found")
        
        # Check if repository exists
        git_repository = agent_metadata.get("gitRepository")
        if not git_repository or not git_repository.get("url"):
            raise HTTPException(
                status_code=400,
                detail="No git repository found for this agent. Please commit first to create a repository."
            )
        
        # Extract code and requirements
        generated_code = agent_metadata.get("generatedCode")
        if not generated_code:
            raise HTTPException(
                status_code=400,
                detail="Agent code not found. Cannot update without generated code."
            )
        
        # Get requirements and env vars
        deployment_info = agent_metadata.get("deploymentInfo", {}) or agent_metadata.get("deployment", {})
        requirements = agent_metadata.get("requirements") or deployment_info.get("requirements")
        
        env_vars = {}
        if deployment_info.get("envVars"):
            env_vars.update(deployment_info.get("envVars", {}))
        if "envVars" in agent_metadata:
            env_vars.update(agent_metadata.get("envVars", {}))
        
        # Get provider from request or existing repo
        provider = (req.provider if req else None) or git_repository.get("provider") or "github"
        commit_message = req.commitMessage if req else None
        
        # Update the repository
        update_result = git_service.update_existing_repo(
            agent_id=agent_id,
            agent_name=agent_metadata.get("name", agent_id),
            code=generated_code,
            repository_url=git_repository["url"],
            requirements=requirements,
            description=agent_metadata.get("description"),
            provider=provider,
            deployment_info=deployment_info,
            env_vars=env_vars if env_vars else None,
            agent_metadata=agent_metadata,
            commit_message=commit_message,
        )
        
        # Update agent metadata with new commit information
        if update_result.get("commit_sha"):
            updated_git_repo = {
                **git_repository,
                "commitSha": update_result["commit_sha"],
                "lastUpdatedAt": datetime.utcnow().isoformat() + "Z",
            }
            
            updated_metadata = {
                **agent_metadata,
                "gitRepository": updated_git_repo,
                "updated_at": datetime.utcnow().isoformat() + "Z",
            }
            
            await update_entity("custom_agents", agent_id, updated_metadata)
        
        logger.info(
            f"Agent {agent_id} code updated in {provider} repository: {git_repository['url']}"
        )
        
        return {
            "success": True,
            "agentId": agent_id,
            "repository": update_result,
            "message": update_result.get("message", "Repository updated successfully"),
        }
        
    except HTTPException:
        raise
    except ValueError as e:
        logger.error(f"Invalid request for update-repo: {e}")
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Failed to update agent repository: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to update agent repository: {str(e)}")


class GitRollbackRequest(BaseModel):
    agentId: str
    commitSha: str
    provider: Optional[str] = None


@app.post("/api/agents/{agent_id}/git-rollback", response_model=Dict[str, Any])
async def git_rollback_agent(
    agent_id: str,
    req: GitRollbackRequest = Body(...),
    current_user: CurrentUser = Depends(get_current_user)
):
    """
    Rollback git repository to a specific commit.
    
    This endpoint:
    1. Retrieves the agent's git repository information
    2. Reverts the repository to the specified commit
    3. Updates agent metadata with rollback information
    
    Returns rollback information.
    """
    try:
        from app.services.git_service import git_service
        from app.crud import get_entity, update_entity
        
        # Get agent metadata
        agent_metadata = get_entity("custom_agents", agent_id)
        if not agent_metadata:
            raise HTTPException(status_code=404, detail=f"Agent {agent_id} not found")
        
        # Check if repository exists
        git_repository = agent_metadata.get("gitRepository")
        if not git_repository or not git_repository.get("url"):
            raise HTTPException(
                status_code=400,
                detail="No git repository found for this agent."
            )
        
        # Get provider
        provider = req.provider or git_repository.get("provider") or "github"
        
        # Rollback the repository
        rollback_result = git_service.rollback_to_commit(
            repository_url=git_repository["url"],
            commit_sha=req.commitSha,
            provider=provider,
        )
        
        # Update agent metadata with rollback information
        if rollback_result.get("new_commit_sha"):
            updated_git_repo = {
                **git_repository,
                "commitSha": rollback_result["new_commit_sha"],
                "lastRollbackAt": datetime.utcnow().isoformat() + "Z",
                "rolledBackTo": req.commitSha,
            }
            
            updated_metadata = {
                **agent_metadata,
                "gitRepository": updated_git_repo,
                "updated_at": datetime.utcnow().isoformat() + "Z",
            }
            
            await update_entity("custom_agents", agent_id, updated_metadata)
        
        logger.info(
            f"Agent {agent_id} repository rolled back to commit {req.commitSha[:7]}"
        )
        
        return {
            "success": True,
            "agentId": agent_id,
            "rollback": rollback_result,
            "message": rollback_result.get("message", "Repository rolled back successfully"),
        }
        
    except HTTPException:
        raise
    except ValueError as e:
        logger.error(f"Invalid request for git-rollback: {e}")
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Failed to rollback agent repository: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to rollback agent repository: {str(e)}")


@app.get("/api/agents/{agent_id}/commit-history", response_model=Dict[str, Any])
async def get_agent_commit_history(
    agent_id: str,
    limit: int = Query(10, ge=1, le=50),
    current_user: CurrentUser = Depends(get_current_user)
):
    """
    Get commit history for an agent's git repository.
    
    Returns list of commits with SHA, message, author, and date.
    """
    try:
        from app.services.git_service import git_service
        from app.crud import get_entity
        
        # Get agent metadata
        agent_metadata = get_entity("custom_agents", agent_id)
        if not agent_metadata:
            raise HTTPException(status_code=404, detail=f"Agent {agent_id} not found")
        
        # Check if repository exists
        git_repository = agent_metadata.get("gitRepository")
        if not git_repository or not git_repository.get("url"):
            raise HTTPException(
                status_code=400,
                detail="No git repository found for this agent."
            )
        
        # Get provider
        provider = git_repository.get("provider") or "github"
        
        # Get commit history
        history_result = git_service.get_commit_history(
            repository_url=git_repository["url"],
            provider=provider,
            limit=limit,
        )
        
        return {
            "success": True,
            "agentId": agent_id,
            "repository_url": git_repository["url"],
            "history": history_result,
        }
        
    except HTTPException:
        raise
    except ValueError as e:
        logger.error(f"Invalid request for commit-history: {e}")
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Failed to get commit history: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to get commit history: {str(e)}")


# ==================== Agent Memory API Endpoints ====================

class MemoryEntryRequest(BaseModel):
    content: str
    importance: float = 0.5
    tags: Optional[List[str]] = None
    metadata: Optional[Dict[str, Any]] = None


class MemorySearchRequest(BaseModel):
    query: str
    session_id: Optional[str] = None
    include_short_term: bool = True
    include_long_term: bool = True
    limit: int = 10


# NOTE: /api/memory/user/all MUST come BEFORE /api/memory/{session_id} to avoid route conflicts
@app.get("/api/memory/user/all")
async def get_all_user_memories(
    current_user: CurrentUser = Depends(get_current_user)
):
    """Get all memories for the current user (for sidebar display)."""
    try:
        from app.services.agent_memory_service import agent_memory_service
        
        user_id = current_user.uid or "anonymous"
        
        result = agent_memory_service.get_all_user_memories(user_id, include_sessions=True)
        
        return result
    except Exception as e:
        logger.error(f"Failed to get user memories: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/memory/{session_id}")
async def get_session_memories(
    session_id: str,
    current_user: CurrentUser = Depends(get_current_user)
):
    """Get all memories for a session (for sidebar display)."""
    try:
        from app.services.agent_memory_service import agent_memory_service
        
        user_id = current_user.uid or "anonymous"
        
        # Get short-term memories
        short_term = agent_memory_service.get_short_term_memories(user_id, session_id, limit=50)
        
        # Get long-term memories
        long_term = agent_memory_service.get_long_term_memories(user_id, session_id, limit=50)
        
        return {
            "session_id": session_id,
            "user_id": user_id,
            "short_term": [m.to_dict() for m in short_term],
            "long_term": [m.to_dict() for m in long_term],
            "total_short_term": len(short_term),
            "total_long_term": len(long_term),
        }
    except Exception as e:
        logger.error(f"Failed to get session memories: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/memory/{session_id}/short-term")
async def add_short_term_memory(
    session_id: str,
    entry: MemoryEntryRequest,
    current_user: CurrentUser = Depends(get_current_user)
):
    """Add a short-term memory for a session."""
    try:
        from app.services.agent_memory_service import agent_memory_service
        
        user_id = current_user.uid or "anonymous"
        
        memory = agent_memory_service.add_short_term_memory(
            user_id=user_id,
            session_id=session_id,
            content=entry.content,
            importance=entry.importance,
            tags=entry.tags,
            metadata=entry.metadata,
        )
        
        return {
            "status": "success",
            "memory_type": "short_term",
            "memory": memory.to_dict(),
        }
    except Exception as e:
        logger.error(f"Failed to add short-term memory: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/memory/{session_id}/long-term")
async def add_long_term_memory(
    session_id: str,
    entry: MemoryEntryRequest,
    current_user: CurrentUser = Depends(get_current_user)
):
    """Add a long-term memory for a session."""
    try:
        from app.services.agent_memory_service import agent_memory_service
        
        user_id = current_user.uid or "anonymous"
        
        memory = agent_memory_service.add_long_term_memory(
            user_id=user_id,
            content=entry.content,
            importance=entry.importance,
            tags=entry.tags,
            metadata=entry.metadata,
            session_id=session_id,
        )
        
        return {
            "status": "success",
            "memory_type": "long_term",
            "memory": memory.to_dict(),
        }
    except Exception as e:
        logger.error(f"Failed to add long-term memory: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/memory/promote/{memory_id}")
async def promote_to_long_term(
    memory_id: str,
    current_user: CurrentUser = Depends(get_current_user)
):
    """Promote a short-term memory to long-term."""
    try:
        from app.services.agent_memory_service import agent_memory_service
        
        user_id = current_user.uid or "anonymous"
        
        # Find the short-term memory and promote it
        short_term = agent_memory_service.get_short_term_memories(user_id, limit=100)
        memory_to_promote = next((m for m in short_term if m.memory_id == memory_id), None)
        
        if not memory_to_promote:
            raise HTTPException(status_code=404, detail="Memory not found")
        
        # Add to long-term
        long_term_memory = agent_memory_service.add_long_term_memory(
            user_id=user_id,
            content=memory_to_promote.content,
            importance=max(memory_to_promote.importance, 0.7),  # Ensure high importance
            tags=memory_to_promote.tags + ["promoted"],
            metadata=memory_to_promote.metadata,
            session_id=memory_to_promote.metadata.get("session_id"),
        )
        
        return {
            "status": "success",
            "message": "Memory promoted to long-term",
            "memory": long_term_memory.to_dict(),
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to add long-term memory: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.delete("/api/memory/{session_id}/short-term")
async def clear_short_term_memory(
    session_id: str,
    current_user: CurrentUser = Depends(get_current_user)
):
    """Clear short-term memory for a session."""
    try:
        from app.services.agent_memory_service import agent_memory_service
        
        user_id = current_user.uid or "anonymous"
        
        success = agent_memory_service.clear_short_term_memory(user_id, session_id)
        
        return {
            "status": "success" if success else "not_found",
            "message": "Short-term memory cleared" if success else "No memory found for session",
        }
    except Exception as e:
        logger.error(f"Failed to clear short-term memory: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.delete("/api/memory/long-term/{memory_id}")
async def delete_long_term_memory(
    memory_id: str,
    session_id: Optional[str] = None,
    current_user: CurrentUser = Depends(get_current_user)
):
    """Delete a specific long-term memory."""
    try:
        from app.services.agent_memory_service import agent_memory_service
        
        user_id = current_user.uid or "anonymous"
        
        success = agent_memory_service.delete_long_term_memory(user_id, memory_id, session_id)
        
        return {
            "status": "success" if success else "not_found",
            "message": "Memory deleted" if success else "Memory not found",
        }
    except Exception as e:
        logger.error(f"Failed to delete long-term memory: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/memory/search")
async def search_memories(
    request: MemorySearchRequest,
    current_user: CurrentUser = Depends(get_current_user)
):
    """Search memories by content."""
    try:
        from app.services.agent_memory_service import agent_memory_service
        
        user_id = current_user.uid or "anonymous"
        
        results = agent_memory_service.search_memories(
            user_id=user_id,
            query=request.query,
            session_id=request.session_id,
            include_short_term=request.include_short_term,
            include_long_term=request.include_long_term,
            limit=request.limit,
        )
        
        return {
            "query": request.query,
            "results": [m.to_dict() for m in results],
            "count": len(results),
        }
    except Exception as e:
        logger.error(f"Failed to search memories: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/memory/{session_id}/consolidate")
async def consolidate_session_memory(
    session_id: str,
    summary: Optional[str] = None,
    current_user: CurrentUser = Depends(get_current_user)
):
    """Consolidate session memories to long-term storage."""
    try:
        from app.services.agent_memory_service import agent_memory_service
        
        user_id = current_user.uid or "anonymous"
        
        result = agent_memory_service.consolidate_session(user_id, session_id, summary)
        
        return {
            "status": "success",
            **result,
        }
    except Exception as e:
        logger.error(f"Failed to consolidate session memory: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/memory/{session_id}/context")
async def get_memory_context(
    session_id: str,
    max_tokens: int = Query(2000, ge=100, le=8000),
    current_user: CurrentUser = Depends(get_current_user)
):
    """Get formatted memory context for agent prompts."""
    try:
        from app.services.agent_memory_service import agent_memory_service
        
        user_id = current_user.uid or "anonymous"
        
        context = agent_memory_service.get_memory_context(user_id, session_id, max_tokens)
        
        return {
            "session_id": session_id,
            "context": context,
            "max_tokens": max_tokens,
        }
    except Exception as e:
        logger.error(f"Failed to get memory context: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.delete("/api/memory/user/all")
async def clear_all_user_memories(
    current_user: CurrentUser = Depends(get_current_user)
):
    """Clear all memories for the current user."""
    try:
        from app.services.agent_memory_service import agent_memory_service
        
        user_id = current_user.uid or "anonymous"
        
        success = agent_memory_service.clear_all_user_memories(user_id)
        
        return {
            "status": "success" if success else "error",
            "message": "All memories cleared" if success else "Failed to clear memories",
        }
    except Exception as e:
        logger.error(f"Failed to clear all user memories: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ==================== Session History Endpoints ====================

@app.get("/api/memory/sessions")
async def get_session_history(
    limit: int = Query(20, ge=1, le=50),
    current_user: CurrentUser = Depends(get_current_user)
):
    """Get session history for reopening past sessions."""
    try:
        from app.services.agent_memory_service import agent_memory_service
        
        user_id = current_user.uid or "anonymous"
        
        sessions = agent_memory_service.get_session_history(user_id, limit=limit)
        
        return {
            "user_id": user_id,
            "sessions": sessions,
            "total": len(sessions),
        }
    except Exception as e:
        logger.error(f"Failed to get session history: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/memory/sessions/{session_id}")
async def get_session_data(
    session_id: str,
    current_user: CurrentUser = Depends(get_current_user)
):
    """Get full session data for reopening a session."""
    try:
        from app.services.agent_memory_service import agent_memory_service
        
        user_id = current_user.uid or "anonymous"
        
        session_data = agent_memory_service.load_session_data(user_id, session_id)
        
        if not session_data:
            raise HTTPException(status_code=404, detail="Session not found")
        
        return session_data
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get session data: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/memory/sessions/{session_id}")
async def save_session_data(
    session_id: str,
    request: dict = Body(...),
    current_user: CurrentUser = Depends(get_current_user)
):
    """Save session data for later reopening."""
    try:
        from app.services.agent_memory_service import agent_memory_service
        
        user_id = current_user.uid or "anonymous"
        
        success = agent_memory_service.save_session_data(
            user_id=user_id,
            session_id=session_id,
            messages=request.get("messages", []),
            code=request.get("code"),
            plan=request.get("plan"),
        )
        
        return {
            "status": "success" if success else "error",
            "session_id": session_id,
        }
    except Exception as e:
        logger.error(f"Failed to save session data: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ============================================================================
# CODE TESTING ENDPOINTS (Virtual Editor)
# ============================================================================

class CodeTestRequest(BaseModel):
    code: str
    test_input: Optional[Dict[str, Any]] = None
    session_id: Optional[str] = None

class SyntaxCheckRequest(BaseModel):
    code: str

@app.post("/api/agents/test-code")
async def test_agent_code(
    request: CodeTestRequest,
    current_user: CurrentUser = Depends(get_current_user)
):
    """
    Test agent code execution in a sandboxed environment.
    
    This endpoint:
    1. Validates the Python code syntax
    2. Executes the code in a restricted environment
    3. Returns the output or any errors
    """
    try:
        import ast
        import io
        import sys
        from contextlib import redirect_stdout, redirect_stderr
        
        code = request.code
        test_input = request.test_input or {}
        
        # First, validate syntax
        try:
            ast.parse(code)
        except SyntaxError as e:
            return {
                "success": False,
                "error": f"Syntax Error at line {e.lineno}: {e.msg}",
                "output": None,
            }
        
        # Create a restricted execution environment
        stdout_capture = io.StringIO()
        stderr_capture = io.StringIO()
        
        # Prepare execution globals with limited builtins
        safe_builtins = {
            'print': print,
            'len': len,
            'str': str,
            'int': int,
            'float': float,
            'bool': bool,
            'list': list,
            'dict': dict,
            'tuple': tuple,
            'set': set,
            'range': range,
            'enumerate': enumerate,
            'zip': zip,
            'map': map,
            'filter': filter,
            'sorted': sorted,
            'reversed': reversed,
            'sum': sum,
            'min': min,
            'max': max,
            'abs': abs,
            'round': round,
            'isinstance': isinstance,
            'type': type,
            'hasattr': hasattr,
            'getattr': getattr,
            'setattr': setattr,
            'None': None,
            'True': True,
            'False': False,
            'Exception': Exception,
            'ValueError': ValueError,
            'TypeError': TypeError,
            'KeyError': KeyError,
            'IndexError': IndexError,
        }
        
        exec_globals = {
            '__builtins__': safe_builtins,
            'test_input': test_input,
            'json': __import__('json'),
        }
        
        output_lines = []
        
        # Capture output
        try:
            with redirect_stdout(stdout_capture), redirect_stderr(stderr_capture):
                # Execute the code
                exec(code, exec_globals)
                
                # Check if there's a main function or run function
                if 'main' in exec_globals and callable(exec_globals['main']):
                    result = exec_globals['main'](test_input)
                    if result is not None:
                        output_lines.append(f"Result: {result}")
                elif 'run' in exec_globals and callable(exec_globals['run']):
                    result = exec_globals['run'](test_input)
                    if result is not None:
                        output_lines.append(f"Result: {result}")
                elif 'process' in exec_globals and callable(exec_globals['process']):
                    result = exec_globals['process'](test_input)
                    if result is not None:
                        output_lines.append(f"Result: {result}")
            
            stdout_output = stdout_capture.getvalue()
            stderr_output = stderr_capture.getvalue()
            
            if stdout_output:
                output_lines.insert(0, stdout_output.strip())
            
            if stderr_output:
                output_lines.append(f"Warnings: {stderr_output.strip()}")
            
            final_output = "\n".join(output_lines) if output_lines else "Code executed successfully (no output)"
            
            return {
                "success": True,
                "output": final_output,
                "error": None,
            }
            
        except Exception as e:
            return {
                "success": False,
                "error": f"Runtime Error: {type(e).__name__}: {str(e)}",
                "output": stdout_capture.getvalue() if stdout_capture.getvalue() else None,
            }
            
    except Exception as e:
        logger.error(f"Code test failed: {e}", exc_info=True)
        return {
            "success": False,
            "error": f"Test execution failed: {str(e)}",
            "output": None,
        }


@app.post("/api/agents/check-syntax")
async def check_code_syntax(
    request: SyntaxCheckRequest,
    current_user: CurrentUser = Depends(get_current_user)
):
    """
    Check Python code syntax without executing it.
    
    Returns validation result with any syntax errors.
    """
    try:
        import ast
        
        code = request.code
        
        try:
            ast.parse(code)
            return {
                "valid": True,
                "error": None,
                "message": "Syntax is valid",
            }
        except SyntaxError as e:
            return {
                "valid": False,
                "error": f"Line {e.lineno}: {e.msg}",
                "line": e.lineno,
                "column": e.offset,
                "message": f"Syntax error at line {e.lineno}",
            }
            
    except Exception as e:
        logger.error(f"Syntax check failed: {e}")
        return {
            "valid": False,
            "error": str(e),
            "message": "Failed to check syntax",
        }

