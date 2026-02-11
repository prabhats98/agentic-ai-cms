from .base_agent import BaseAgent
from app.crud import get_entity, list_entities, save_contract_extracted_clauses
from app.services.vertexai_service import vertexai_service
from app.services.agent_progress_service import send_agent_progress
from app.logger import get_logger
import logging
import json
from concurrent.futures import ThreadPoolExecutor, as_completed
# from app.llm_service import extract_relevant_clauses  # (to be implemented)

# Use shared logger so logs also go to app.log when file logging is enabled
logger = get_logger("agent.clause_extraction")

class ClauseExtractionAgent(BaseAgent):
    def __init__(self):
        super().__init__("clause_extraction")
        self.success_criteria = {"clauses_extracted": True}

    def execute(self, state):
        # Log state structure without sensitive content
        state_keys = list(state.__dict__.keys()) if hasattr(state, '__dict__') else list(state.keys()) if hasattr(state, 'keys') else 'No keys'
        logger.info(f"[ClauseExtractionAgent] State keys: {state_keys}")
        logger.info(f"[ClauseExtractionAgent] Contract ID: {getattr(state, 'contract_id', 'NOT_FOUND')}")
        logger.info(f"[ClauseExtractionAgent] GCS URI: {getattr(state, 'gcs_uri', 'NOT_FOUND')}")
        try:
            taxonomy_id = state.taxonomy.get("id") if state.taxonomy else None
            logger.info(f"[ClauseExtractionAgent] Taxonomy ID: {taxonomy_id}")
            taxonomy = get_entity("taxonomies", taxonomy_id) if taxonomy_id else None
            # Log taxonomy structure without sensitive content
            if taxonomy:
                sanitized_taxonomy = {
                    "id": taxonomy.get("id"),
                    "name": taxonomy.get("name"),
                    "description": taxonomy.get("description", "")[:100] if taxonomy.get("description") else None
                }
                logger.info(f"[ClauseExtractionAgent] Taxonomy object: {sanitized_taxonomy}")
            else:
                logger.info(f"[ClauseExtractionAgent] Taxonomy object: None")
            if taxonomy is None:
                logger.warning("[ClauseExtractionAgent] Taxonomy is None!")
            clause_ids = taxonomy.get("clause_ids", []) if taxonomy else []
            logger.info(f"[ClauseExtractionAgent] Clause IDs: {clause_ids}")
            if not clause_ids:
                logger.warning("[ClauseExtractionAgent] clause_ids is empty!")
            clauses = [get_entity("clauses", cid) for cid in clause_ids]
            # Log clause objects structure without sensitive content
            sanitized_clauses = []
            for clause in clauses:
                if clause:
                    sanitized_clause = {
                        "id": clause.get("id"),
                        "name": clause.get("name"),
                        "description": clause.get("description", "")[:100] if clause.get("description") else None,
                        "connector_id": clause.get("connector_id")
                    }
                    sanitized_clauses.append(sanitized_clause)
                else:
                    sanitized_clauses.append(None)
            logger.info(f"[ClauseExtractionAgent] Clause objects: {sanitized_clauses}")
            if not clauses:
                logger.warning("[ClauseExtractionAgent] No clause objects loaded!")
            logger.info(f"[ClauseExtractionAgent] Clauses loaded: {[c['name'] if c else None for c in clauses]}")
            
            # Get available connectors for compatibility analysis
            connectors = list_entities("connectors")
            logger.info(f"[ClauseExtractionAgent] Available connectors: {[c['name'] for c in connectors]}")
            
            # 3. Get page-wise block structure from converted JSON in GCS if available
            pages = {}
            converted_json_gcs_uri = getattr(state, "converted_json_gcs_uri", None)
            logger.info(f"[ClauseExtractionAgent] converted_json_gcs_uri: {converted_json_gcs_uri}")
            if converted_json_gcs_uri:
                from app.services.storage_service import StorageService
                storage_service = StorageService()
                import json as _json
                # Parse bucket and blob from GCS URI
                def parse_gcs_uri(gcs_uri):
                    # gcs_uri: gs://bucket-name/path/to/blob
                    assert gcs_uri.startswith("gs://")
                    path = gcs_uri[5:]
                    bucket, blob = path.split("/", 1)
                    return bucket, blob
                if converted_json_gcs_uri.startswith("gs://"):
                    bucket, blob = parse_gcs_uri(converted_json_gcs_uri)
                    logger.info(f"[ClauseExtractionAgent] Downloading converted JSON from: bucket={bucket}, blob={blob}")
                    client = storage_service.client
                    gcs_blob = client.bucket(bucket).blob(blob)
                    try:
                        json_str = gcs_blob.download_as_text()
                        logger.info(f"[ClauseExtractionAgent] Downloaded JSON string (first 1000 chars): {json_str[:1000]}")
                        converted_json = _json.loads(json_str)
                        pages = converted_json.get("pages", {})
                        logger.info(f"[ClauseExtractionAgent] Loaded pages from converted JSON: {list(pages.keys())}")
                        if pages:
                            first_page = next(iter(pages.values()))
                            logger.info(f"[ClauseExtractionAgent] First page sample blocks: {first_page[:2] if isinstance(first_page, list) else first_page}")
                    except Exception as e:
                        logger.error(f"[ClauseExtractionAgent] Error downloading or parsing converted JSON: {e}", exc_info=True)
            if not pages:
                pages = state.structured_data.get("pages", {}) if hasattr(state, "structured_data") and state.structured_data else {}
                logger.info(f"[ClauseExtractionAgent] Pages found (fallback to state): {list(pages.keys())}")
                if pages:
                    first_page = next(iter(pages.values()))
                    logger.info(f"[ClauseExtractionAgent] Fallback first page sample blocks: {first_page[:2] if isinstance(first_page, list) else first_page}")
            if not clauses:
                logger.warning("[ClauseExtractionAgent] No clauses found. Clause extraction will be skipped.")
            if not pages:
                logger.warning("[ClauseExtractionAgent] No pages found. Clause extraction will be skipped.")
            matched_clauses = []
            all_clause_objects = []  # Collect all clause objects from all pages
            
            # 4. Process pages in PARALLEL for faster extraction
            def process_page(page_num, blocks):
                """Process a single page - called in parallel"""
                logger.info(f"[ClauseExtractionAgent] Processing page {page_num} with {len(blocks)} blocks.")
                page_matches = vertexai_service.extract_relevant_clauses(clauses, blocks, page_num)
                logger.info(f"[ClauseExtractionAgent] LLM matches for page {page_num}: {page_matches}")
                return page_num, page_matches
            
            # Send initial progress
            send_agent_progress(
                contract_id=getattr(state, "contract_id", ""),
                agent=self.__class__.__name__,
                stage="page_extraction",
                message=f"Running parallel clause extraction on {len(pages)} pages",
                progress={"total_pages": len(pages)},
            )
            logger.info(f"[ClauseExtractionAgent] Clauses for extraction: {[c['name'] if c else None for c in clauses]}")
            
            # Process all pages in parallel using ThreadPoolExecutor
            page_results = {}
            with ThreadPoolExecutor(max_workers=min(len(pages), 5)) as executor:
                futures = {
                    executor.submit(process_page, page_num, blocks): page_num 
                    for page_num, blocks in pages.items()
                }
                for future in as_completed(futures):
                    page_num = futures[future]
                    try:
                        result_page_num, page_matches = future.result()
                        page_results[result_page_num] = page_matches
                        # Send progress update
                        send_agent_progress(
                            contract_id=getattr(state, "contract_id", ""),
                            agent=self.__class__.__name__,
                            stage="page_extraction",
                            message=f"Completed clause extraction on page {result_page_num}",
                            progress={"page": result_page_num, "total_pages": len(pages), "completed": len(page_results)},
                        )
                    except Exception as e:
                        logger.error(f"[ClauseExtractionAgent] Error processing page {page_num}: {e}")
            
            # Collect all clause objects from all pages (in page order)
            for page_num in sorted(page_results.keys(), key=lambda x: int(x) if str(x).isdigit() else x):
                page_matches = page_results[page_num]
                for clause_match in page_matches:
                    if isinstance(clause_match, dict) and "clause_name" in clause_match and "matches" in clause_match:
                        all_clause_objects.append(clause_match)
                    elif isinstance(clause_match, dict):
                        # Fallback: if it's a simple dict, assume it's the old structure
                        clause_match["page"] = page_num
                        matched_clauses.append(clause_match)
                    else:
                        logger.warning(f"[ClauseExtractionAgent] Unexpected match format: {clause_match}")
            
            # 5. Aggregate clause objects by clause_name across all pages
            clause_map = {}
            clause_name_to_id = {c['name']: c['id'] for c in clauses if c and 'name' in c and 'id' in c}
            clause_name_to_connector_id = {c['name']: c.get('connector_id') for c in clauses if c and 'name' in c}
            clause_name_to_redirect_flag = {c['name']: c.get('redirect_to_system', True) for c in clauses if c and 'name' in c}
            clause_name_to_content_type = {c['name']: c.get('content_type', 'clause_information') for c in clauses if c and 'name' in c}
            clause_name_to_signature_flag = {c['name']: c.get('is_signature_clause', False) for c in clauses if c and 'name' in c}
            
            for clause_obj in all_clause_objects:
                clause_name = clause_obj["clause_name"]
                clause_id = clause_name_to_id.get(clause_name)
                connector_id = clause_name_to_connector_id.get(clause_name)
                redirect_to_system = clause_name_to_redirect_flag.get(clause_name, True)
                content_type = clause_name_to_content_type.get(clause_name, 'clause_information')
                is_signature_clause = clause_name_to_signature_flag.get(clause_name, False)
                
                if clause_name not in clause_map:
                    clause_map[clause_name] = {
                        "clause_name": clause_name,
                        "clause_id": clause_id,
                        "connector_id": connector_id,
                        "redirect_to_system": redirect_to_system,
                        "content_type": content_type,
                        "is_signature_clause": is_signature_clause,
                        "matches": clause_obj["matches"]
                    }
                else:
                    for match in clause_obj["matches"]:
                        existing_values = [m["value"] for m in clause_map[clause_name]["matches"]]
                        if match["value"] not in existing_values:
                            clause_map[clause_name]["matches"].append(match)
            
            for clause_name, clause_data in clause_map.items():
                clause_data["matches"] = sorted(clause_data["matches"], key=lambda x: x["page_number"])
                matched_clauses.append(clause_data)
            
            # 6. Save all extracted clauses to Firestore as a single record
            if matched_clauses:
                logger.info(f"[ClauseExtractionAgent] Saving {len(matched_clauses)} extracted clauses to Firestore as single record")
                send_agent_progress(
                    contract_id=getattr(state, "contract_id", ""),
                    agent=self.__class__.__name__,
                    stage="saving_clauses",
                    message=f"Persisting {len(matched_clauses)} extracted clause(s) to storage",
                    progress={"clauses": len(matched_clauses)},
                )
                
                # Convert matched clauses to the format expected by save_contract_extracted_clauses
                clauses_for_saving = []
                for clause in matched_clauses:
                    clause_value = self._extract_clause_value(clause)
                    clauses_for_saving.append({
                        "clause_name": clause.get("clause_name", "Unknown"),
                        "clause_value": clause_value,
                        "connector_id": clause.get("connector_id"),
                        "redirect_to_system": clause.get("redirect_to_system", True)
                    })
                
                try:
                    saved_contract = save_contract_extracted_clauses(
                        contract_id=state.contract_id,
                        clauses=clauses_for_saving
                    )
                    logger.info(f"[ClauseExtractionAgent] Successfully saved contract clauses to Firestore: {len(clauses_for_saving)} clauses")
                except Exception as e:
                    logger.error(f"[ClauseExtractionAgent] Failed to save contract clauses to Firestore: {e}")
            else:
                logger.warning("[ClauseExtractionAgent] No matched clauses to save")
            
            # 7. Analyze connector system compatibility
            compatibility_analysis = self._analyze_connector_compatibility(matched_clauses, connectors)
            send_agent_progress(
                contract_id=getattr(state, "contract_id", ""),
                agent=self.__class__.__name__,
                stage="connector_analysis",
                message="Analyzing connector readiness for extracted clauses",
                progress={
                    "total_clauses_extracted": len(matched_clauses),
                    "connectors_available": len(connectors),
                },
            )
            
            # 8. Upload final aggregated results to GCS after all pages are processed
            clause_extraction_gcs_uri = None
            if matched_clauses:
                logger.info(f"[ClauseExtractionAgent] Uploading final aggregated results to GCS: {len(matched_clauses)} total matches")
                # Log only the structure without sensitive content
                sanitized_clauses = []
                for clause in matched_clauses:
                    sanitized_clause = clause.copy()
                    if "matches" in sanitized_clause:
                        sanitized_clause["matches"] = f"[{len(sanitized_clause['matches'])} matches]"
                    sanitized_clauses.append(sanitized_clause)
                logger.info(f"[ClauseExtractionAgent] Matched clauses structure: {json.dumps(sanitized_clauses, indent=2)}")
                # Call VertexAI service to upload the final results
                upload_result = vertexai_service.upload_clause_extraction_results(matched_clauses, state.contract_id)
                # Log upload result structure without sensitive content
                sanitized_upload_result = {
                    "success": upload_result.get("success"),
                    "gcs_uri": upload_result.get("gcs_uri"),
                    "total_matches": upload_result.get("total_matches"),
                    "error": upload_result.get("error")[:100] if upload_result.get("error") else None
                }
                logger.info(f"[ClauseExtractionAgent] GCS upload result: {sanitized_upload_result}")
                clause_extraction_gcs_uri = upload_result.get("gcs_uri")
                logger.info(f"[ClauseExtractionAgent] GCS URI for orchestrator: {clause_extraction_gcs_uri}")
            else:
                logger.warning("[ClauseExtractionAgent] No matches found, skipping GCS upload")
            
            # Generate connector recommendations for clauses without connectors
            connector_recommendations = {}
            needs_hil_for_connectors = False
            
            # Check if HIL is already in progress - if so, skip generating recommendations
            from app.services.hil_service import hil_service
            hil_in_progress = hil_service.get_hil_review(state.contract_id)
            if hil_in_progress and hil_in_progress.get("status") in ["ready_for_resume", "pending"]:
                logger.info(f"[ClauseExtractionAgent] HIL already in progress for contract {state.contract_id}, skipping connector recommendations")
            elif matched_clauses:
                try:
                    from app.services.pipeline_recommendation_service import pipeline_recommendation_service
                    # Note: get_entity is already imported at the top of the file, no need to import again
                    
                    # Collect all clauses that actually need recommendations
                    clauses_needing_reco = []
                    clause_id_list = []
                    for clause in matched_clauses:
                        # Use clause_id from matched clause (not "id")
                        clause_id = clause.get("clause_id")
                        if not clause_id:
                            # Fallback: try to get from clause_name mapping
                            clause_name = clause.get("clause_name")
                            if clause_name:
                                clause_id = clause_name_to_id.get(clause_name)
                            if not clause_id:
                                logger.warning(f"[ClauseExtractionAgent] No clause_id found for clause: {clause.get('clause_name')}")
                                continue
                        
                        # Get full clause from database
                        full_clause = get_entity("clauses", clause_id)
                        if not full_clause:
                            logger.warning(f"[ClauseExtractionAgent] Clause not found in database: {clause_id}")
                            continue
                        
                        # Only recommend if clause doesn't have a connector
                        if not full_clause.get("connector_id"):
                            clauses_needing_reco.append(full_clause)
                            clause_id_list.append(clause_id)
                    
                    if clauses_needing_reco:
                        logger.info(f"[ClauseExtractionAgent] Generating connector recommendations for {len(clauses_needing_reco)} clause(s) in a single batch")
                        batch_results = pipeline_recommendation_service.recommend_connectors_for_clauses(clauses_needing_reco)
                        
                        for full_clause in clauses_needing_reco:
                            cid = str(full_clause.get("id"))
                            rec = batch_results.get(cid)
                            if not rec:
                                continue
                            recs = rec.get("recommendations") or []
                            if recs:
                                connector_recommendations[cid] = rec
                                needs_hil_for_connectors = True
                                logger.info(f"[ClauseExtractionAgent] Generated {len(recs)} connector recommendation(s) for clause {cid}")
                except Exception as e:
                    logger.warning(f"[ClauseExtractionAgent] Error generating connector recommendations: {e}")
            
            result = {
                "clauses_extracted": True,
                "clause_extraction_gcs_uri": clause_extraction_gcs_uri,
                "connector_compatibility_analysis": compatibility_analysis,
                "saved_clauses_count": len(matched_clauses),
                "connector_recommendations": connector_recommendations,
                "needs_hil_for_connectors": needs_hil_for_connectors
            }
            logger.info(f"[ClauseExtractionAgent] Returning state update: {result}")
            if not clause_extraction_gcs_uri:
                logger.warning("[ClauseExtractionAgent] clause_extraction_gcs_uri is None or empty at return!")
            agent_events = list(getattr(state, "agent_events", []))
            agent_status = "completed" if self.validate_success(result) else "failed"
            error_message = None
            if agent_status == "failed":
                error_message = "Clause extraction failed: One or more success criteria not met."
                result["status"] = "failed"
                result["error_message"] = error_message
            else:
                result["status"] = "completed"
            
            # Mark as needing HIL if connector recommendations exist
            if needs_hil_for_connectors and len(connector_recommendations) > 0:
                result["needs_hil"] = True
                result["hil_reason"] = f"Found {len(connector_recommendations)} clause(s) without connectors but with suitable connector recommendations. Human review required to select appropriate connectors."
            
            agent_events.append({
                "agent": self.__class__.__name__,
                "status": agent_status,
                "result": result,
                "needsHuman": needs_hil_for_connectors
            })
            self.log_execution(state, result)
            self.persist_state(state.contract_id, self.name, agent_status, {**result}, agent_events)
            return state.copy(update={**result, "clause_extraction_gcs_uri": clause_extraction_gcs_uri, "agent_events": agent_events})
        except Exception as e:
            logger.error(f"[ClauseExtractionAgent] Exception in execute: {e}", exc_info=True)
            raise

    def _extract_clause_value(self, clause):
        """Extract the clause value from matches"""
        matches = clause.get("matches", [])
        if not matches:
            return "No content found"
        
        # Combine all match values into a single string
        values = []
        for match in matches:
            value = match.get("value", "")
            if value and value.strip():
                values.append(value.strip())
        
        if not values:
            return "No content found"
        
        # Join all values with newlines
        return "\n".join(values)

    def _analyze_connector_compatibility(self, matched_clauses, connectors):
        """Analyze whether extracted clauses can be transformed to connector systems"""
        analysis = {
            "total_clauses_extracted": len(matched_clauses),
            "clauses_with_connectors": 0,
            "clauses_without_connectors": 0,
            "clauses_redirect_disabled": 0,
            "connector_system_ready": 0,
            "connector_system_not_ready": 0,
            "detailed_analysis": [],
            "recommendations": []
        }
        
        connector_names = {c['id']: c['name'] for c in connectors}
        
        for clause in matched_clauses:
            clause_name = clause.get('clause_name', 'Unknown')
            clause_id = clause.get('clause_id', 'Unknown')
            connector_id = clause.get('connector_id')
            redirect_to_system = clause.get('redirect_to_system', True)
            matches_count = len(clause.get('matches', []))
            
            clause_analysis = {
                "clause_name": clause_name,
                "clause_id": clause_id,
                "connector_id": connector_id,
                "connector_name": connector_names.get(connector_id, "Unknown") if connector_id else None,
                "redirect_to_system": redirect_to_system,
                "matches_count": matches_count,
                "can_transform_to_system": False,
                "reason": "",
                "recommendation": ""
            }
            
            # Analyze connector compatibility
            if connector_id is None:
                clause_analysis["reason"] = "No connector associated with this clause"
                clause_analysis["recommendation"] = "Consider adding a connector_id to enable system integration"
                analysis["clauses_without_connectors"] += 1
                analysis["connector_system_not_ready"] += 1
            elif not redirect_to_system:
                clause_analysis["reason"] = "Clause is configured to not redirect to systems (redirect_to_system=False)"
                clause_analysis["recommendation"] = "This clause is intentionally informational only"
                analysis["clauses_redirect_disabled"] += 1
                analysis["connector_system_not_ready"] += 1
            elif connector_id not in connector_names:
                clause_analysis["reason"] = f"Connector '{connector_id}' not found in available connectors"
                clause_analysis["recommendation"] = f"Verify connector configuration or add missing connector"
                analysis["clauses_with_connectors"] += 1
                analysis["connector_system_not_ready"] += 1
            elif matches_count == 0:
                clause_analysis["reason"] = "No content matches found for this clause"
                clause_analysis["recommendation"] = "Review clause extraction or document content"
                analysis["clauses_with_connectors"] += 1
                analysis["connector_system_not_ready"] += 1
            else:
                clause_analysis["can_transform_to_system"] = True
                clause_analysis["reason"] = "Ready for connector system transformation"
                clause_analysis["recommendation"] = "Proceed with orchestrator routing"
                analysis["clauses_with_connectors"] += 1
                analysis["connector_system_ready"] += 1
            
            analysis["detailed_analysis"].append(clause_analysis)
        
        # Generate overall recommendations
        if analysis["connector_system_ready"] == 0:
            analysis["recommendations"].append("No clauses are ready for connector system transformation. Review clause configurations and connector setup.")
        elif analysis["connector_system_not_ready"] > 0:
            analysis["recommendations"].append(f"{analysis['connector_system_not_ready']} clauses cannot be transformed to connector systems. Review detailed analysis for specific issues.")
        
        if analysis["clauses_without_connectors"] > 0:
            analysis["recommendations"].append(f"{analysis['clauses_without_connectors']} clauses have no connector associations. Consider adding connector_id for system integration.")
        
        if analysis["clauses_redirect_disabled"] > 0:
            analysis["recommendations"].append(f"{analysis['clauses_redirect_disabled']} clauses are configured as informational only (redirect_to_system=False). This is intentional for reference clauses.")
        
        # Add success metrics
        if analysis["total_clauses_extracted"] > 0:
            analysis["system_readiness_percentage"] = (analysis["connector_system_ready"] / analysis["total_clauses_extracted"]) * 100
        else:
            analysis["system_readiness_percentage"] = 0
        
                    # Log analysis structure without sensitive content
            sanitized_analysis = {
                "total_clauses_extracted": analysis.get("total_clauses_extracted"),
                "clauses_with_connectors": analysis.get("clauses_with_connectors"),
                "clauses_without_connectors": analysis.get("clauses_without_connectors"),
                "clauses_redirect_disabled": analysis.get("clauses_redirect_disabled"),
                "connector_system_ready": analysis.get("connector_system_ready"),
                "connector_system_not_ready": analysis.get("connector_system_not_ready"),
                "recommendations": analysis.get("recommendations", [])
            }
            logger.info(f"[ClauseExtractionAgent] Connector compatibility analysis: {sanitized_analysis}")
        return analysis

    def _stub_llm_extract(self, clauses, pages):
        # TODO: Replace with real Vertex AI/Gemini LLM call
        # For now, just return a dummy match for the first clause
        if clauses and pages:
            return [{"clause": clauses[0]["name"], "page": 1, "value": "Stub value"}]
        return [] 