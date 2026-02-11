from .base_agent import BaseAgent
from app.crud import get_contract_extracted_clauses
from app.services.renewal_automation_service import renewal_automation_service
from app.logger import get_logger
import json
from datetime import datetime, timedelta

logger = get_logger("ContractRenewalAgent")

class ContractRenewalAgent(BaseAgent):
    """
    Contract Renewal Agent that processes extracted renewal clauses
    and triggers renewal automation scheduling.
    
    This agent:
    1. Analyzes extracted renewal clauses from the clause extraction agent
    2. Processes renewal information using AI
    3. Sets up automated renewal scheduling
    4. Integrates with the renewal automation service
    """
    
    def __init__(self):
        super().__init__("contract_renewal")
        self.success_criteria = {"renewal_analysis_completed": True}
    
    def _run_async(self, coro):
        """Helper method to run async coroutines synchronously"""
        import asyncio
        try:
            loop = asyncio.get_event_loop()
            if loop.is_running():
                # If we're already in an async context, we can't use run_until_complete
                # This is a limitation - in this case, we'll need to handle it differently
                import concurrent.futures
                with concurrent.futures.ThreadPoolExecutor() as executor:
                    future = executor.submit(asyncio.run, coro)
                    return future.result()
            else:
                return loop.run_until_complete(coro)
        except RuntimeError:
            # If no event loop exists, create one
            return asyncio.run(coro)

    def execute(self, state):
        """Execute the contract renewal agent"""
        try:
            logger.info(f"[ContractRenewalAgent] Starting renewal analysis for contract {state.contract_id}")
            
            # Check if we have extracted clauses from the previous agent
            extracted_clauses = get_contract_extracted_clauses(state.contract_id)
            
            if not extracted_clauses:
                logger.warning(f"[ContractRenewalAgent] No extracted clauses found for contract {state.contract_id}")
                return self._complete_with_result(state, {
                    "renewal_analysis_completed": True,
                    "renewal_clause_found": False,
                    "status": "completed",
                    "message": "No extracted clauses found - skipping renewal analysis"
                })
            
            logger.info(f"[ContractRenewalAgent] Found {len(extracted_clauses.get('clauses', []))} extracted clauses")
            
            # Look for renewal clauses in the extracted clauses
            renewal_clauses = self._find_renewal_clauses(extracted_clauses.get('clauses', []))
            
            if not renewal_clauses:
                logger.info(f"[ContractRenewalAgent] No renewal clauses found in extracted clauses")
                return self._complete_with_result(state, {
                    "renewal_analysis_completed": True,
                    "renewal_clause_found": False,
                    "status": "completed",
                    "message": "No renewal clauses detected"
                })
            
            logger.info(f"[ContractRenewalAgent] Found {len(renewal_clauses)} renewal clauses")
            
            # Process ALL renewal clauses together as a single unit
            try:
                logger.info(f"[ContractRenewalAgent] Processing {len(renewal_clauses)} renewal clauses together")
                analysis_result = self._run_async(
                    self._process_all_renewal_clauses(state.contract_id, renewal_clauses, state.gcs_uri)
                )
                renewal_analysis_results = [analysis_result]
                logger.info(f"[ContractRenewalAgent] Processed all renewal clauses together")
            except Exception as e:
                logger.error(f"[ContractRenewalAgent] Failed to process renewal clauses: {str(e)}")
                renewal_analysis_results = [{
                    "clause_names": [clause.get('clause_name') for clause in renewal_clauses],
                    "status": "failed",
                    "error": str(e)
                }]
            
            # Determine overall success
            successful_analyses = [r for r in renewal_analysis_results if r.get('status') == 'success']
            
            result = {
                "renewal_analysis_completed": True,
                "renewal_clause_found": len(renewal_clauses) > 0,
                "renewal_clauses_processed": len(renewal_clauses),
                "successful_analyses": len(successful_analyses),
                "failed_analyses": len(renewal_analysis_results) - len(successful_analyses),
                "renewal_analysis_results": renewal_analysis_results,
                "status": "completed" if successful_analyses else "failed",
                "renewal_automation_enabled": len(successful_analyses) > 0,
                "combined_processing": True  # Indicate that clauses were processed together
            }
            
            if successful_analyses:
                logger.info(f"[ContractRenewalAgent] Successfully processed {len(renewal_clauses)} renewal clauses together")
                result["message"] = f"Renewal automation set up from {len(renewal_clauses)} combined renewal clauses"
            else:
                logger.warning(f"[ContractRenewalAgent] Failed to process {len(renewal_clauses)} renewal clauses")
                result["message"] = f"Failed to process {len(renewal_clauses)} combined renewal clauses"
            
            return self._complete_with_result(state, result)
            
        except Exception as e:
            logger.error(f"[ContractRenewalAgent] Exception in execute: {e}", exc_info=True)
            return self._complete_with_result(state, {
                "renewal_analysis_completed": False,
                "status": "failed",
                "error_message": str(e),
                "message": f"Renewal agent failed: {str(e)}"
            })

    def _find_renewal_clauses(self, extracted_clauses):
        """Find renewal-related clauses from extracted clauses"""
        renewal_clauses = []
        
        # Look for clauses that are explicitly renewal clauses
        for clause in extracted_clauses:
            clause_name = clause.get('clause_name', '').lower()
            clause_value = clause.get('clause_value', '').lower()
            
            # Check if this is a renewal clause by name
            if 'renewal' in clause_name:
                renewal_clauses.append(clause)
                continue
            
            # Check if this clause contains renewal-related content
            renewal_keywords = [
                'renewal', 'renew', 'extend', 'extension', 'automatic renewal',
                'auto-renew', 'term extension', 'contract extension',
                'renewal period', 'renewal terms', 'expiration', 'expire'
            ]
            
            if any(keyword in clause_value for keyword in renewal_keywords):
                # Add renewal flag to the clause
                clause['is_renewal_related'] = True
                renewal_clauses.append(clause)
                logger.info(f"[ContractRenewalAgent] Found renewal-related content in clause: {clause_name}")
        
        return renewal_clauses

    def _combine_renewal_clauses(self, renewal_clauses):
        """Combine all renewal clause content into a comprehensive structure"""
        combined_content = {
            "clause_names": [],
            "combined_text": "",
            "clause_details": []
        }
        
        for clause in renewal_clauses:
            clause_name = clause.get('clause_name', 'Unknown')
            clause_content = clause.get('clause_value', '')
            
            combined_content["clause_names"].append(clause_name)
            combined_content["combined_text"] += f"\n--- {clause_name} ---\n{clause_content}\n"
            
            combined_content["clause_details"].append({
                "name": clause_name,
                "content": clause_content,
                "connector_id": clause.get('connector_id'),
                "matches": clause.get('matches', [])
            })
        
        logger.info(f"[ContractRenewalAgent] Combined {len(renewal_clauses)} clauses into comprehensive content")
        return combined_content

    def _enhance_with_party_information(self, combined_content, all_clauses):
        """Enhance renewal content with party contact information from other clauses"""
        try:
            logger.info(f"[ContractRenewalAgent] Enhancing renewal content with party information from {len(all_clauses)} clauses")
            
            # Debug: Log the structure of clauses
            if all_clauses:
                logger.info(f"[ContractRenewalAgent] Sample clause structure: {list(all_clauses[0].keys()) if all_clauses else 'No clauses'}")
            
            # Find clauses that typically contain party information
            party_clauses = []
            contact_info = {}
            
            for clause in all_clauses:
                clause_name = clause.get('clause_name', '').lower()
                clause_id = clause.get('clause_id', '').lower()
                
                # Look for contact management, signature, party information clauses
                if any(keyword in clause_name or keyword in clause_id for keyword in [
                    'contact', 'party', 'parties', 'signature', 'management', 
                    'client', 'provider', 'seller', 'buyer', 'tenant', 'landlord',
                    'disclosing', 'receiving', 'service provider'
                ]):
                    logger.info(f"[ContractRenewalAgent] Found party-related clause: {clause_name}")
                    party_clauses.append(clause)
                    
                    # Extract contact information from clause content
                    clause_value = clause.get('clause_value', '')
                    if clause_value and isinstance(clause_value, str):
                        contact_info[clause_name] = clause_value
                        logger.info(f"[ContractRenewalAgent] Extracted clause_value for {clause_name}: {clause_value[:200]}...")
                    
                    # Also check matches for contact details - this is often where the actual data is
                    matches = clause.get('matches', [])
                    logger.info(f"[ContractRenewalAgent] Found {len(matches)} matches for {clause_name}")
                    
                    # Combine all match values into a single text block for this clause
                    combined_match_text = ""
                    for match in matches:
                        match_value = match.get('value', '')
                        if match_value:
                            combined_match_text += match_value + "\n"
                            logger.info(f"[ContractRenewalAgent] Match value: {match_value[:100]}...")
                    
                    # If we have match text but no clause_value, use the matches
                    if combined_match_text.strip() and not clause_value:
                        contact_info[clause_name] = combined_match_text.strip()
                        logger.info(f"[ContractRenewalAgent] Using combined matches for {clause_name}: {combined_match_text[:200]}...")
                    elif combined_match_text.strip():
                        # If we have both, combine them
                        contact_info[f"{clause_name}_full"] = (clause_value + "\n" + combined_match_text).strip()
                        logger.info(f"[ContractRenewalAgent] Combined clause_value and matches for {clause_name}")
            
            logger.info(f"[ContractRenewalAgent] Found {len(party_clauses)} party-related clauses")
            
            # Enhance the combined content
            enhanced_content = combined_content.copy()
            enhanced_content['party_information'] = {
                'party_clauses_found': len(party_clauses),
                'contact_details': contact_info,
                'party_clause_names': [clause.get('clause_name') for clause in party_clauses]
            }
            
            # Add party information to combined text for AI analysis
            if contact_info:
                party_text = "\n\n--- PARTY CONTACT INFORMATION FROM OTHER CLAUSES ---\n"
                for clause_name, content in contact_info.items():
                    party_text += f"\n{clause_name.title()}:\n{content}\n"
                
                enhanced_content['combined_text'] += party_text
                logger.info(f"[ContractRenewalAgent] Enhanced content with party information from {len(contact_info)} sources")
            
            return enhanced_content
            
        except Exception as e:
            logger.error(f"[ContractRenewalAgent] Failed to enhance with party information: {str(e)}")
            # Return original content if enhancement fails
            return combined_content

    async def _process_all_renewal_clauses(self, contract_id, renewal_clauses, gcs_uri):
        """Process all renewal clauses together to get comprehensive renewal information"""
        try:
            logger.info(f"[ContractRenewalAgent] Processing {len(renewal_clauses)} renewal clauses as a group")
            
            # Get all extracted clauses for party information
            contract_clauses_doc = get_contract_extracted_clauses(contract_id)
            all_clauses = contract_clauses_doc.get('clauses', []) if contract_clauses_doc else []
            logger.info(f"[ContractRenewalAgent] Found {len(all_clauses)} total clauses for party information extraction")
            
            # Combine all renewal clause content
            combined_renewal_content = self._combine_renewal_clauses(renewal_clauses)
            
            # Enhance with party information from other clauses
            enhanced_content = self._enhance_with_party_information(combined_renewal_content, all_clauses)
            
            # Extract renewal information from enhanced content
            renewal_info = self._extract_comprehensive_renewal_information(enhanced_content)
            
            if not renewal_info:
                return {
                    "clause_names": [clause.get('clause_name') for clause in renewal_clauses],
                    "status": "failed",
                    "error": "Failed to extract renewal information from combined clauses"
                }
            
            # Validate renewal information
            if not self._validate_renewal_info(renewal_info):
                return {
                    "clause_names": [clause.get('clause_name') for clause in renewal_clauses],
                    "status": "failed",
                    "error": "Invalid or incomplete renewal information extracted from combined clauses"
                }
            
            # Set up basic renewal automation directly
            logger.info(f"[ContractRenewalAgent] Attempting automation setup with renewal_info keys: {list(renewal_info.keys())}")
            automation_result = self._setup_basic_renewal_automation(contract_id, renewal_info)
            logger.info(f"[ContractRenewalAgent] Automation setup result: {automation_result}")
            
            if automation_result.get('success', False):
                return {
                    "clause_names": [clause.get('clause_name') for clause in renewal_clauses],
                    "clause_count": len(renewal_clauses),
                    "status": "success",
                    "renewal_info": renewal_info,
                    "automation_result": automation_result,
                    "automation_setup": True
                }
            else:
                return {
                    "clause_names": [clause.get('clause_name') for clause in renewal_clauses],
                    "clause_count": len(renewal_clauses),
                    "status": "partial_success",
                    "renewal_info": renewal_info,
                    "message": "Renewal information extracted but automation setup failed",
                    "automation_setup": False
                }
            
        except Exception as e:
            logger.error(f"[ContractRenewalAgent] Error processing all renewal clauses: {str(e)}")
            return {
                "clause_names": [clause.get('clause_name') for clause in renewal_clauses],
                "status": "failed",
                "error": str(e)
            }

    async def _process_renewal_clause(self, contract_id, renewal_clause, gcs_uri):
        """Process a single renewal clause and set up automation"""
        try:
            logger.info(f"[ContractRenewalAgent] Processing renewal clause: {renewal_clause.get('clause_name')}")
            
            # Extract renewal information from the clause using AI
            renewal_info = self._extract_renewal_information(renewal_clause)
            
            if not renewal_info:
                return {
                    "clause_name": renewal_clause.get('clause_name'),
                    "status": "failed",
                    "error": "Failed to extract renewal information"
                }
            
            # Validate renewal information
            if not self._validate_renewal_info(renewal_info):
                return {
                    "clause_name": renewal_clause.get('clause_name'),
                    "status": "failed",
                    "error": "Invalid or incomplete renewal information extracted"
                }
            
            # Set up basic renewal automation directly
            automation_result = self._setup_basic_renewal_automation(contract_id, renewal_info)
            
            if automation_result.get('success', False):
                return {
                    "clause_name": renewal_clause.get('clause_name'),
                    "status": "success",
                    "renewal_info": renewal_info,
                    "automation_result": automation_result,
                    "automation_setup": True
                }
            else:
                return {
                    "clause_name": renewal_clause.get('clause_name'),
                    "status": "partial_success",
                    "renewal_info": renewal_info,
                    "message": "Renewal information extracted but automation setup failed",
                    "automation_setup": False
                }
            
        except Exception as e:
            logger.error(f"[ContractRenewalAgent] Error processing renewal clause: {str(e)}")
            return {
                "clause_name": renewal_clause.get('clause_name'),
                "status": "failed",
                "error": str(e)
            }

    def _extract_renewal_information(self, renewal_clause):
        """Extract structured renewal information from clause content"""
        try:
            from app.services.vertexai_service import vertexai_service
            
            clause_content = renewal_clause.get('clause_value', '')
            clause_name = renewal_clause.get('clause_name', '')
            
            logger.info(f"[ContractRenewalAgent] Extracting from clause '{clause_name}' with content: {clause_content[:100]}...")
            
            # Create AI prompt for renewal information extraction
            extraction_prompt = f"""
            Extract renewal information from the following contract clause:
            
            Clause Name: {clause_name}
            Clause Content: {clause_content}
            
            Please analyze the clause and extract the following information in JSON format:
            {{
                "has_renewal_terms": boolean,
                "expiration_date": "YYYY-MM-DD or null",
                "renewal_frequency": "string (annual, monthly, etc.) or null", 
                "notice_period_days": number or null,
                "auto_renewal": boolean,
                "renewal_conditions": "string describing conditions",
                "price_adjustments": "string describing price changes or null",
                "parties_involved": ["list of party names or roles"],
                "renewal_duration": "string describing new term length",
                "termination_rights": "string describing termination options",
                "confidence_score": number between 0-1
            }}
            
            Focus on extracting specific dates, numbers, and conditions. If information is not clearly stated, use null values.
            """
            
            # Use Vertex AI to extract information
            ai_response = vertexai_service.generate_text(extraction_prompt)
            
            # Parse the JSON response
            try:
                renewal_info = json.loads(ai_response)
                logger.info(f"[ContractRenewalAgent] Extracted renewal info: {renewal_info}")
                return renewal_info
            except json.JSONDecodeError:
                # Try to extract JSON from the response
                import re
                json_match = re.search(r'\{.*\}', ai_response, re.DOTALL)
                if json_match:
                    renewal_info = json.loads(json_match.group())
                    return renewal_info
                else:
                    logger.warning(f"[ContractRenewalAgent] Could not parse AI response as JSON: {ai_response}")
                    return None
                    
        except Exception as e:
            logger.error(f"[ContractRenewalAgent] Error extracting renewal information: {str(e)}")
            logger.error(f"[ContractRenewalAgent] Clause content was: {clause_content[:200]}...")
            return None

    def _extract_comprehensive_renewal_information(self, combined_content):
        """Extract comprehensive renewal information from all renewal clauses combined"""
        try:
            from app.services.vertexai_service import vertexai_service
            
            combined_text = combined_content.get('combined_text', '')
            clause_names = combined_content.get('clause_names', [])
            
            logger.info(f"[ContractRenewalAgent] Extracting comprehensive renewal info from {len(clause_names)} clauses")
            logger.info(f"[ContractRenewalAgent] Combined content length: {len(combined_text)} characters")
            
            # Create enhanced AI prompt for comprehensive analysis
            extraction_prompt = f"""
               Analyze the following contract clauses to extract comprehensive renewal information.
               These clauses may contain different aspects of renewal terms that should be analyzed together.
               The content includes renewal clauses AND party contact information from other contract clauses.
               
               Clauses to analyze: {', '.join(clause_names)}
               
               Combined Content:
               {combined_text}
               
               Please analyze ALL the clauses together and extract the following information in JSON format:
               {{
                   "has_renewal_terms": boolean,
                   "expiration_date": "YYYY-MM-DD or null (look for contract end date, expiration date, term completion)",
                   "renewal_frequency": "string (annual, monthly, etc.) or null", 
                   "notice_period_days": number or null,
                   "auto_renewal": boolean,
                   "renewal_conditions": "string describing all renewal conditions found",
                   "price_adjustments": "string describing any price changes or adjustments or null",
                   "parties_involved": [
                       {{
                           "role": "string (e.g., Client, Service Provider, Landlord, Tenant)",
                           "name": "string (actual party name if found)",
                           "company": "string (company name if found)",
                           "email": "string (email address if found)",
                           "phone": "string (phone number if found)",
                           "address": "string (full address if found)"
                       }}
                   ],
                   "renewal_duration": "string describing new term length after renewal",
                   "termination_rights": "string describing termination options and procedures",
                   "contract_duration": "string describing the overall contract duration or term",
                   "confidence_score": number between 0-1,
                   "source_clauses": {clause_names},
                   "analysis_notes": "string with any additional relevant observations"
               }}
               
               IMPORTANT INSTRUCTIONS:
               1. Look across ALL clauses to find renewal information
               2. A "Contract Duration and Term" clause may contain expiration dates
               3. A "Contract Renewal and Extension Terms" clause may contain renewal procedures
               4. EXTRACT DETAILED PARTY INFORMATION from the "PARTY CONTACT INFORMATION" section if present
               5. Look for actual names, companies, emails, phone numbers, and addresses - not just roles
               6. If you find contact management or party information clauses, extract specific contact details
               7. Parse contact information that may be in formats like:
                  - "Corporation: [Company Name]"
                  - "Primary Contact Person: [Name], [Title]"
                  - "Email: [email@domain.com]"
                  - "Phone: [phone number]"
                  - "Address: [full address]"
               8. Combine information from multiple clauses to get the complete picture
               9. If specific information is not clearly stated, use null values
               10. Provide high confidence score only if you find clear renewal-related information
               
               Focus on extracting specific dates, numbers, conditions, AND detailed party contact information.
               """
            
            # Use Vertex AI to extract information
            ai_response = vertexai_service.generate_text(extraction_prompt)
            
            # Parse the JSON response
            try:
                renewal_info = json.loads(ai_response)
                logger.info(f"[ContractRenewalAgent] Extracted comprehensive renewal info with confidence: {renewal_info.get('confidence_score', 0)}")
                return renewal_info
            except json.JSONDecodeError:
                # Try to extract JSON from text response
                import re
                json_match = re.search(r'\{.*\}', ai_response, re.DOTALL)
                if json_match:
                    renewal_info = json.loads(json_match.group())
                    logger.info(f"[ContractRenewalAgent] Parsed renewal info from text response")
                    return renewal_info
                else:
                    logger.warning(f"[ContractRenewalAgent] Could not parse AI response as JSON: {ai_response[:200]}...")
                    return None
                    
        except Exception as e:
            logger.error(f"[ContractRenewalAgent] Error extracting comprehensive renewal information: {str(e)}")
            logger.error(f"[ContractRenewalAgent] Combined content was: {combined_text[:200]}...")
            return None

    def _setup_basic_renewal_automation(self, contract_id: str, renewal_info: dict) -> dict:
        """Set up basic renewal automation using extracted renewal information"""
        try:
            logger.info(f"[ContractRenewalAgent] Setting up renewal automation for contract {contract_id}")
            
            from app.models import get_firestore_client
            db = get_firestore_client()
            
            # Create renewal analysis document
            analysis_data = {
                "contract_id": contract_id,
                "analysis": {
                    "has_renewal_clause": True,
                    "expiration_date": renewal_info.get("expiration_date"),
                    "renewal_frequency": renewal_info.get("renewal_frequency"),
                    "notice_period_days": renewal_info.get("notice_period_days"),
                    "auto_renewal": renewal_info.get("auto_renewal", False),
                    "parties": renewal_info.get("parties_involved", []),
                    "renewal_terms": {
                        "conditions": renewal_info.get("renewal_conditions"),
                        "price_adjustments": renewal_info.get("price_adjustments"),
                        "renewal_duration": renewal_info.get("renewal_duration"),
                        "termination_rights": renewal_info.get("termination_rights")
                    },
                    "confidence_score": renewal_info.get("confidence_score", 0.0)
                },
                "created_at": datetime.utcnow().isoformat(),
                "ai_model": "gemini-1.5-pro",
                "source": "contract_renewal_agent"
            }
            
            # Save renewal analysis
            analysis_doc_id = f"{contract_id}_renewal_analysis"
            logger.info(f"[ContractRenewalAgent] Saving renewal analysis to Firestore: {analysis_doc_id}")
            try:
                db.collection("contract_renewal_analysis").document(analysis_doc_id).set(analysis_data)
                logger.info(f"[ContractRenewalAgent] Successfully saved renewal analysis")
            except Exception as e:
                logger.error(f"[ContractRenewalAgent] Failed to save renewal analysis: {str(e)}")
                return {
                    "success": False,
                    "message": f"Failed to save analysis to Firestore: {str(e)}",
                    "analysis_saved": False,
                    "tracking_created": False
                }
            
            # Create renewal tracking document if we have expiration date
            expiration_date_str = renewal_info.get("expiration_date")
            logger.info(f"[ContractRenewalAgent] Checking expiration date: {expiration_date_str}")
            
            if expiration_date_str:
                try:
                    logger.info(f"[ContractRenewalAgent] Parsing expiration date: {expiration_date_str}")
                    expiration_date = datetime.fromisoformat(expiration_date_str)
                    notice_period_days = renewal_info.get("notice_period_days", 30)
                    
                    # Create reminder schedule
                    reminder_schedule = self._create_simple_reminder_schedule(expiration_date, notice_period_days)
                    
                    # Prepare party information with contact details
                    parties_with_contacts = []
                    parties_info = renewal_info.get("parties_involved", [])
                    
                    # Handle both old format (list of strings) and new format (list of objects)
                    for party in parties_info:
                        if isinstance(party, dict):
                            # New enhanced format with contact details
                            parties_with_contacts.append(party)
                        else:
                            # Old format - just role/name as string
                            parties_with_contacts.append({
                                "role": str(party),
                                "name": None,
                                "company": None,
                                "email": None,
                                "phone": None,
                                "address": None
                            })
                    
                    # Get original contract details including PDF link
                    from app.crud import get_contract
                    original_contract = get_contract(contract_id)
                    original_pdf_uri = original_contract.get("gcs_uri") if original_contract else None
                    
                    tracking_data = {
                        "contract_id": contract_id,
                        "status": "scheduled",
                        "expiration_date": renewal_info["expiration_date"],
                        "notice_period_days": notice_period_days,
                        "renewal_frequency": renewal_info.get("renewal_frequency"),
                        "auto_renewal": renewal_info.get("auto_renewal", False),
                        "parties": parties_with_contacts,
                        "renewal_terms": analysis_data["analysis"]["renewal_terms"],
                        "reminder_schedule": reminder_schedule,
                        "created_at": datetime.utcnow().isoformat(),
                        "ai_confidence": renewal_info.get("confidence_score", 0.0),
                        "source": "contract_renewal_agent",
                        "party_contact_extracted": len([p for p in parties_with_contacts if p.get("email") or p.get("phone")]) > 0,
                        "original_pdf_uri": original_pdf_uri,  # Store original PDF location
                        "original_contract_name": original_contract.get("name") if original_contract else None
                    }
                    
                    # Save tracking document
                    logger.info(f"[ContractRenewalAgent] Saving tracking document to Firestore")
                    try:
                        db.collection("contract_renewal_tracking").document(contract_id).set(tracking_data)
                        logger.info(f"[ContractRenewalAgent] Successfully saved tracking document")
                        
                        logger.info(f"[ContractRenewalAgent] Renewal automation setup completed for contract {contract_id}")
                        
                        return {
                            "success": True,
                            "message": "Renewal automation setup completed",
                            "analysis_saved": True,
                            "tracking_created": True,
                            "reminder_count": len(reminder_schedule)
                        }
                    except Exception as e:
                        logger.error(f"[ContractRenewalAgent] Failed to save tracking document: {str(e)}")
                        return {
                            "success": False,
                            "message": f"Analysis saved but tracking creation failed: {str(e)}",
                            "analysis_saved": True,
                            "tracking_created": False
                        }
                    
                except ValueError as e:
                    logger.warning(f"[ContractRenewalAgent] Invalid expiration date format: {e}")
                    return {
                        "success": True,
                        "message": "Analysis saved but tracking creation failed due to invalid date",
                        "analysis_saved": True,
                        "tracking_created": False
                    }
            else:
                logger.info(f"[ContractRenewalAgent] No expiration date found, saving analysis only")
                return {
                    "success": True,
                    "message": "Analysis saved but no tracking created (no expiration date)",
                    "analysis_saved": True,
                    "tracking_created": False
                }
                
        except Exception as e:
            logger.error(f"[ContractRenewalAgent] Failed to setup renewal automation: {str(e)}")
            return {
                "success": False,
                "message": f"Automation setup failed: {str(e)}",
                "analysis_saved": False,
                "tracking_created": False
            }

    def _create_simple_reminder_schedule(self, expiration_date: datetime, notice_period_days: int) -> list:
        """Create a simple reminder schedule"""
        reminder_schedule = []
        
        # Primary notice at start of notice period
        primary_reminder_date = expiration_date - timedelta(days=notice_period_days)
        reminder_schedule.append({
            "type": "primary_notice",
            "date": primary_reminder_date.isoformat(),
            "description": f"Initial renewal notice ({notice_period_days} days before expiration)",
            "executed": False
        })
        
        # Follow-up reminders
        if notice_period_days >= 14:
            follow_up_date = expiration_date - timedelta(days=7)
            reminder_schedule.append({
                "type": "follow_up",
                "date": follow_up_date.isoformat(),
                "description": "Follow-up reminder (7 days before expiration)",
                "executed": False
            })
        
        # Final reminder
        final_date = expiration_date - timedelta(days=1)
        reminder_schedule.append({
            "type": "final_check",
            "date": final_date.isoformat(),
            "description": "Final renewal check (1 day before expiration)",
            "executed": False
        })
        
        return reminder_schedule

    def _validate_renewal_info(self, renewal_info):
        """Validate that renewal information is complete and valid"""
        if not renewal_info:
            return False
        
        # Check if we have essential renewal information
        has_essential_info = (
            renewal_info.get('has_renewal_terms', False) and
            (renewal_info.get('expiration_date') or 
             renewal_info.get('renewal_frequency') or 
             renewal_info.get('notice_period_days'))
        )
        
        # Check confidence score
        confidence_score = renewal_info.get('confidence_score', 0)
        has_good_confidence = confidence_score >= 0.5
        
        return has_essential_info and has_good_confidence

    def _complete_with_result(self, state, result):
        """Complete agent execution with result"""
        try:
            # Determine agent status
            agent_status = "completed" if result.get("status") == "completed" else "failed"
            
            # Add to agent events
            agent_events = list(getattr(state, "agent_events", []))
            agent_events.append({
                "agent": self.__class__.__name__,
                "status": agent_status,
                "result": result
            })
            
            # Log execution
            self.log_execution(state, result)
            
            # Persist state
            self.persist_state(state.contract_id, self.name, agent_status, result, agent_events)
            
            # Return updated state
            return state.copy(update={**result, "agent_events": agent_events})
            
        except Exception as e:
            logger.error(f"[ContractRenewalAgent] Error completing with result: {str(e)}")
            raise
