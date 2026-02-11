from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional
import asyncio
import json
import os
from google.cloud import firestore
from app.models import get_firestore_client
from app.services.docusign_service import docusign_service
from app.services.vertexai_service import vertexai_service
from app.services.storage_service import storage_service
from app.logger import get_logger

# Optional imports for Cloud Scheduler and Tasks
try:
    from google.cloud import scheduler_v1
    from google.cloud import tasks_v2
    SCHEDULER_AVAILABLE = True
except ImportError:
    scheduler_v1 = None
    tasks_v2 = None
    SCHEDULER_AVAILABLE = False

logger = get_logger(__name__)

class RenewalAutomationService:
    """AI-powered contract renewal automation service"""
    
    def __init__(self):
        self.db = get_firestore_client()
        self.project_id = os.getenv("GOOGLE_CLOUD_PROJECT_ID", "your-project-id")
        self.location = os.getenv("GOOGLE_CLOUD_LOCATION", "us-central1")
        
        if SCHEDULER_AVAILABLE:
            try:
                self.scheduler_client = scheduler_v1.CloudSchedulerClient()
                self.tasks_client = tasks_v2.CloudTasksClient()
            except Exception as e:
                logger.warning(f"Could not initialize scheduler clients: {e}")
                self.scheduler_client = None
                self.tasks_client = None
        else:
            logger.warning("Cloud Scheduler and Tasks libraries not available. Renewal scheduling will be limited.")
            self.scheduler_client = None
            self.tasks_client = None
    
    async def analyze_contract_for_renewal(self, contract_id: str, gcs_uri: str) -> Dict[str, Any]:
        """Analyze contract during upload/processing for renewal information"""
        try:
            logger.info(f"Analyzing contract {contract_id} for renewal information")
            
            # Get contract content from GCS
            contract_content = await self._get_contract_content_from_gcs(gcs_uri)
            
            # AI analysis prompt for renewal information
            analysis_prompt = f"""
            Analyze the following contract document and extract renewal-related information:
            
            Please identify and extract:
            1. Contract expiration/end date (if any)
            2. Renewal clauses and automatic renewal terms
            3. Notice period requirements for renewal/termination
            4. Contract parties and their roles
            5. Renewal frequency (annual, monthly, etc.)
            6. Any special renewal conditions or terms
            7. Required approvals or signatures for renewal
            
            Contract Content:
            {contract_content[:8000]}  # Limit content to avoid token limits
            
            Return the analysis in JSON format with the following structure:
            {{
                "has_renewal_clause": boolean,
                "expiration_date": "YYYY-MM-DD or null",
                "notice_period_days": number or null,
                "renewal_frequency": "string or null",
                "auto_renewal": boolean,
                "parties": [
                    {{
                        "name": "string",
                        "role": "string",
                        "email": "string or null"
                    }}
                ],
                "renewal_terms": {{
                    "conditions": "string",
                    "pricing_changes": "string or null",
                    "term_changes": "string or null"
                }},
                "required_signatures": ["list of required signers"],
                "confidence_score": number between 0-1
            }}
            """
            
            # Use Vertex AI for analysis
            analysis_result = vertexai_service.generate_text(analysis_prompt)
            
            # Parse and validate the AI response
            try:
                contract_analysis = json.loads(analysis_result)
            except json.JSONDecodeError:
                # Fallback: extract JSON from text response
                import re
                json_match = re.search(r'\{.*\}', analysis_result, re.DOTALL)
                if json_match:
                    contract_analysis = json.loads(json_match.group())
                else:
                    # Default structure if parsing fails
                    contract_analysis = {
                        "has_renewal_clause": False,
                        "expiration_date": None,
                        "notice_period_days": None,
                        "renewal_frequency": None,
                        "auto_renewal": False,
                        "parties": [],
                        "renewal_terms": {},
                        "required_signatures": [],
                        "confidence_score": 0.0
                    }
            
            # Save analysis to Firestore
            analysis_doc_id = f"{contract_id}_renewal_analysis"
            analysis_data = {
                "contract_id": contract_id,
                "analysis": contract_analysis,
                "created_at": datetime.utcnow().isoformat(),
                "ai_model": "gemini-1.5-pro",
                "gcs_uri": gcs_uri
            }
            
            self.db.collection("contract_renewal_analysis").document(analysis_doc_id).set(analysis_data)
            
            # If contract has renewal clause, setup automation
            if contract_analysis.get("has_renewal_clause", False) and contract_analysis.get("expiration_date"):
                await self._setup_renewal_automation_from_analysis(contract_id, contract_analysis)
            
            logger.info(f"Contract analysis completed for {contract_id}")
            return contract_analysis
            
        except Exception as e:
            logger.error(f"AI contract analysis failed for {contract_id}: {str(e)}")
            # Return default analysis to not break the workflow
            return {
                "has_renewal_clause": False,
                "expiration_date": None,
                "notice_period_days": None,
                "renewal_frequency": None,
                "auto_renewal": False,
                "parties": [],
                "renewal_terms": {},
                "required_signatures": [],
                "confidence_score": 0.0,
                "error": str(e)
            }
    
    async def _get_contract_content_from_gcs(self, gcs_uri: str) -> str:
        """Extract text content from contract stored in GCS"""
        try:
            # Use storage service to get file content
            # Note: storage_service doesn't have download_file_content method, skip file content extraction for now
            file_content = ""
            
            # If it's a PDF, extract text (simplified - you may want to use Document AI)
            if gcs_uri.lower().endswith('.pdf'):
                # For now, return a placeholder - in production, use Document AI
                return "PDF content extraction would be implemented here using Document AI"
            else:
                # For text files, return content directly
                return file_content.decode('utf-8') if isinstance(file_content, bytes) else file_content
                
        except Exception as e:
            logger.error(f"Failed to extract content from {gcs_uri}: {str(e)}")
            return ""
    
    async def _setup_renewal_automation_from_analysis(self, contract_id: str, analysis: Dict[str, Any]) -> None:
        """Setup renewal automation based on AI analysis"""
        try:
            logger.info(f"Setting up renewal automation for contract {contract_id}")
            
            # Calculate renewal schedule
            expiration_date = datetime.fromisoformat(analysis["expiration_date"])
            notice_period_days = analysis.get("notice_period_days", 30)
            
            # Create reminder schedule
            reminder_schedule = self._create_reminder_schedule(expiration_date, notice_period_days)
            
            # Create renewal tracking document
            tracking_data = {
                "contract_id": contract_id,
                "status": "scheduled",
                "expiration_date": analysis["expiration_date"],
                "notice_period_days": notice_period_days,
                "renewal_frequency": analysis.get("renewal_frequency"),
                "auto_renewal": analysis.get("auto_renewal", False),
                "parties": analysis.get("parties", []),
                "renewal_terms": analysis.get("renewal_terms", {}),
                "required_signatures": analysis.get("required_signatures", []),
                "reminder_schedule": reminder_schedule,
                "created_at": datetime.utcnow().isoformat(),
                "ai_confidence": analysis.get("confidence_score", 0.0)
            }
            
            # Save tracking document
            self.db.collection("contract_renewal_tracking").document(contract_id).set(tracking_data)
            
            # Setup Cloud Scheduler jobs if available
            if self.scheduler_client:
                await self._setup_scheduler_jobs(contract_id, reminder_schedule)
            
            # Update contract with renewal information
            self.db.collection("contracts").document(contract_id).update({
                "renewal_enabled": True,
                "renewal_date": analysis["expiration_date"],
                "renewal_frequency": analysis.get("renewal_frequency"),
                "auto_renewal": analysis.get("auto_renewal", False),
                "renewal_analysis_completed": True,
                "renewal_automation_setup": True
            })
            
            logger.info(f"Renewal automation setup completed for contract {contract_id}")
            
        except Exception as e:
            logger.error(f"Failed to setup renewal automation for {contract_id}: {str(e)}")
            # Don't raise exception to avoid breaking contract processing
    
    def _create_reminder_schedule(self, expiration_date: datetime, notice_period_days: int) -> List[Dict[str, Any]]:
        """Create intelligent reminder schedule"""
        reminder_schedule = []
        
        # Primary notice at start of notice period
        primary_reminder_date = expiration_date - timedelta(days=notice_period_days)
        reminder_schedule.append({
            "type": "primary_notice",
            "date": primary_reminder_date.isoformat(),
            "description": f"Initial renewal notice ({notice_period_days} days before expiration)",
            "executed": False
        })
        
        # Follow-up reminders at intelligent intervals
        follow_up_intervals = []
        if notice_period_days >= 30:
            follow_up_intervals = [notice_period_days // 2, 14, 7, 1]
        elif notice_period_days >= 14:
            follow_up_intervals = [7, 3, 1]
        elif notice_period_days >= 7:
            follow_up_intervals = [3, 1]
        else:
            follow_up_intervals = [1]
        
        for days_before in follow_up_intervals:
            if days_before < notice_period_days:
                reminder_date = expiration_date - timedelta(days=days_before)
                reminder_schedule.append({
                    "type": "follow_up",
                    "date": reminder_date.isoformat(),
                    "description": f"Follow-up reminder ({days_before} days before expiration)",
                    "executed": False
                })
        
        # Final execution check
        final_check_date = expiration_date - timedelta(hours=12)  # 12 hours before expiration
        reminder_schedule.append({
            "type": "final_check",
            "date": final_check_date.isoformat(),
            "description": "Final renewal status check",
            "executed": False
        })
        
        return reminder_schedule
    
    async def _setup_scheduler_jobs(self, contract_id: str, reminder_schedule: List[Dict[str, Any]]) -> None:
        """Setup Cloud Scheduler jobs for reminders"""
        try:
            if not self.scheduler_client:
                logger.warning("Scheduler client not available, skipping job creation")
                return
            
            parent = f"projects/{self.project_id}/locations/{self.location}"
            backend_url = os.getenv("BACKEND_URL", "https://your-backend-url.com")
            
            scheduler_jobs = []
            
            for i, reminder in enumerate(reminder_schedule):
                # Create unique job name
                job_name = f"renewal-{contract_id}-{reminder['type']}-{i}"
                job_path = f"{parent}/jobs/{job_name}"
                
                # Convert reminder date to cron schedule
                reminder_datetime = datetime.fromisoformat(reminder["date"])
                
                # Only create jobs for future dates
                if reminder_datetime > datetime.utcnow():
                    cron_schedule = f"{reminder_datetime.minute} {reminder_datetime.hour} {reminder_datetime.day} {reminder_datetime.month} *"
                    
                    job_config = {
                        "name": job_path,
                        "schedule": cron_schedule,
                        "time_zone": "UTC",
                        "http_target": {
                            "uri": f"{backend_url}/api/renewal/execute-reminder",
                            "http_method": "POST",
                            "headers": {"Content-Type": "application/json"},
                            "body": json.dumps({
                                "contract_id": contract_id,
                                "reminder_type": reminder["type"],
                                "reminder_data": reminder
                            }).encode()
                        }
                    }
                    
                    try:
                        job = self.scheduler_client.create_job(parent=parent, job=job_config)
                        scheduler_jobs.append({
                            "job_name": job_name,
                            "job_path": job.name,
                            "schedule": cron_schedule,
                            "reminder_type": reminder["type"]
                        })
                        logger.info(f"Created scheduler job: {job_name}")
                    except Exception as e:
                        logger.error(f"Failed to create scheduler job {job_name}: {str(e)}")
                        continue
            
            # Update tracking with scheduler job info
            if scheduler_jobs:
                self.db.collection("contract_renewal_tracking").document(contract_id).update({
                    "scheduler_jobs": scheduler_jobs
                })
            
        except Exception as e:
            logger.error(f"Failed to setup scheduler jobs for {contract_id}: {str(e)}")
    
    async def execute_renewal_reminder(self, contract_id: str, reminder_type: str, reminder_data: Dict[str, Any]) -> Dict[str, Any]:
        """Execute a scheduled renewal reminder"""
        try:
            logger.info(f"Executing renewal reminder for contract {contract_id}, type: {reminder_type}")
            
            # Get renewal tracking data
            tracking_doc = self.db.collection("contract_renewal_tracking").document(contract_id).get()
            if not tracking_doc.exists:
                raise ValueError(f"Renewal tracking not found for contract {contract_id}")
            
            tracking_data = tracking_doc.to_dict()
            
            # Execute based on reminder type
            if reminder_type == "primary_notice":
                result = await self._send_primary_renewal_notice(contract_id, tracking_data)
            elif reminder_type == "follow_up":
                result = await self._send_follow_up_reminder(contract_id, tracking_data)
            elif reminder_type == "final_check":
                result = await self._execute_final_renewal_check(contract_id, tracking_data)
            else:
                raise ValueError(f"Unknown reminder type: {reminder_type}")
            
            # Mark reminder as executed
            self._mark_reminder_executed(contract_id, reminder_type)
            
            return result
                
        except Exception as e:
            logger.error(f"Failed to execute renewal reminder for {contract_id}: {str(e)}")
            return {"status": "error", "message": str(e)}
    
    async def _send_primary_renewal_notice(self, contract_id: str, tracking_data: Dict[str, Any]) -> Dict[str, Any]:
        """Send primary renewal notice via DocuSign"""
        try:
            logger.info(f"Sending primary renewal notice for contract {contract_id}")
            
            # Generate renewal document using AI
            renewal_document = await self._generate_renewal_document(contract_id, tracking_data)
            
            # Get parties from tracking data
            parties = tracking_data.get("parties", [])
            if not parties:
                logger.warning(f"No parties found for contract {contract_id}, cannot send renewal notice")
                return {"status": "error", "message": "No parties found for renewal"}
            
            # Create DocuSign envelope
            envelope_data = {
                "email_subject": f"Contract Renewal Notice - {contract_id}",
                "email_message": "Please review and sign the contract renewal document.",
                "documents": [renewal_document],
                "recipients": self._format_recipients_for_docusign(parties),
                "status": "sent"
            }
            
            # Send via DocuSign
            envelope_result = await docusign_service.create_envelope(envelope_data)
            
            # Update tracking with DocuSign envelope info
            self.db.collection("contract_renewal_tracking").document(contract_id).update({
                "docusign_envelope_id": envelope_result.get("envelope_id"),
                "primary_notice_sent": True,
                "primary_notice_date": datetime.utcnow().isoformat(),
                "status": "awaiting_signatures"
            })
            
            logger.info(f"Primary renewal notice sent for contract {contract_id}")
            return {
                "status": "success",
                "envelope_id": envelope_result.get("envelope_id"),
                "message": "Primary renewal notice sent successfully"
            }
            
        except Exception as e:
            logger.error(f"Failed to send primary renewal notice for {contract_id}: {str(e)}")
            return {"status": "error", "message": str(e)}
    
    async def _generate_renewal_document(self, contract_id: str, tracking_data: Dict[str, Any]) -> Dict[str, Any]:
        """Generate AI-powered renewal document"""
        try:
            # Get original contract
            contract = self.db.collection("contracts").document(contract_id).get().to_dict()
            
            # Generate renewal document using AI
            generation_prompt = f"""
            Generate a professional contract renewal document with the following information:
            
            Original Contract: {contract.get('name', 'Contract')}
            Contract ID: {contract_id}
            Expiration Date: {tracking_data.get('expiration_date')}
            Renewal Terms: {json.dumps(tracking_data.get('renewal_terms', {}), indent=2)}
            Parties: {json.dumps(tracking_data.get('parties', []), indent=2)}
            
            Create an HTML document that includes:
            1. Header with renewal notice title
            2. Reference to original contract
            3. Renewal terms and conditions
            4. Signature blocks for all parties
            5. Date and effective date fields
            
            Format as clean HTML suitable for DocuSign.
            """
            
            # Generate document using AI
            generated_content = await vertexai_service.generate_content(generation_prompt)
            
            # Create document object for DocuSign
            document = {
                "document_id": "1",
                "name": f"Renewal_{contract.get('name', contract_id)}.html",
                "html_definition": {
                    "source": generated_content
                }
            }
            
            return document
            
        except Exception as e:
            logger.error(f"Failed to generate renewal document for {contract_id}: {str(e)}")
            # Return a simple fallback document
            return {
                "document_id": "1",
                "name": f"Renewal_{contract_id}.html",
                "html_definition": {
                    "source": f"<html><body><h1>Contract Renewal Notice</h1><p>Contract ID: {contract_id}</p><p>Please review and sign to renew this contract.</p></body></html>"
                }
            }
    
    def _format_recipients_for_docusign(self, parties: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Format parties for DocuSign recipients"""
        recipients = []
        for i, party in enumerate(parties):
            if party.get("email"):
                recipients.append({
                    "email": party["email"],
                    "name": party.get("name", f"Party {i+1}"),
                    "recipient_id": str(i+1),
                    "routing_order": str(i+1)
                })
        return recipients
    
    def _mark_reminder_executed(self, contract_id: str, reminder_type: str) -> None:
        """Mark a reminder as executed in the tracking document"""
        try:
            tracking_doc = self.db.collection("contract_renewal_tracking").document(contract_id).get()
            if tracking_doc.exists:
                tracking_data = tracking_doc.to_dict()
                reminder_schedule = tracking_data.get("reminder_schedule", [])
                
                # Update the executed status
                for reminder in reminder_schedule:
                    if reminder.get("type") == reminder_type:
                        reminder["executed"] = True
                        reminder["executed_at"] = datetime.utcnow().isoformat()
                        break
                
                # Update the document
                self.db.collection("contract_renewal_tracking").document(contract_id).update({
                    "reminder_schedule": reminder_schedule,
                    "last_reminder_executed": reminder_type,
                    "last_reminder_date": datetime.utcnow().isoformat()
                })
                
        except Exception as e:
            logger.error(f"Failed to mark reminder executed for {contract_id}: {str(e)}")
    
    async def get_renewal_status(self, contract_id: str) -> Dict[str, Any]:
        """Get renewal status for a contract"""
        try:
            # Get tracking document
            tracking_doc = self.db.collection("contract_renewal_tracking").document(contract_id).get()
            if not tracking_doc.exists:
                return {"status": "not_found", "message": "No renewal tracking found"}
            
            tracking_data = tracking_doc.to_dict()
            
            # Check DocuSign status if envelope exists
            envelope_id = tracking_data.get("docusign_envelope_id")
            if envelope_id:
                try:
                    envelope_status = await docusign_service.get_envelope_status(envelope_id)
                    tracking_data["docusign_status"] = envelope_status
                    
                    # Update tracking with latest status
                    self.db.collection("contract_renewal_tracking").document(contract_id).update({
                        "last_status_check": datetime.utcnow().isoformat(),
                        "docusign_status": envelope_status
                    })
                    
                except Exception as e:
                    logger.error(f"Failed to get DocuSign status for {contract_id}: {str(e)}")
            
            return {
                "status": "success",
                "contract_id": contract_id,
                "renewal_data": tracking_data
            }
            
        except Exception as e:
            logger.error(f"Failed to get renewal status for {contract_id}: {str(e)}")
            return {"status": "error", "message": str(e)}

    async def generate_renewal_contract_pdf(self, contract_id: str, tracking_data: dict) -> str:
        """Generate a new contract PDF based on renewal clauses and original contract"""
        try:
            logger.info(f"[RENEWAL_CONTRACT] Generating new contract PDF for {contract_id}")
            
            # Get original contract
            original_contract_ref = self.db.collection("contracts").document(contract_id)
            original_contract_doc = original_contract_ref.get()
            
            if not original_contract_doc.exists:
                raise Exception("Original contract not found")
            
            original_contract = original_contract_doc.to_dict()
            
            # Get renewal terms from tracking data
            renewal_terms = tracking_data.get("renewal_terms", {})
            parties = tracking_data.get("parties", [])
            
            # Generate contract content using LLM based on original contract and renewal terms
            contract_content = await self._generate_renewal_contract_content_with_llm(original_contract, renewal_terms, tracking_data)
            
            # Generate PDF using reportlab or fallback
            try:
                logger.info(f"[RENEWAL_CONTRACT] Attempting reportlab PDF generation")
                return await self._generate_renewal_contract_reportlab_pdf(contract_content, contract_id, tracking_data)
            except ImportError as e:
                logger.warning(f"[RENEWAL_CONTRACT] reportlab not available: {e}. Using simple text fallback.")
                return await self._generate_simple_renewal_contract_pdf(contract_content, contract_id)
                
        except Exception as e:
            logger.error(f"[RENEWAL_CONTRACT] Error generating renewal contract PDF: {e}")
            raise

    async def _generate_renewal_contract_content_with_llm(self, original_contract: dict, renewal_terms: dict, tracking_data: dict) -> str:
        """Use LLM to generate proper renewal contract content similar to original document"""
        try:
            logger.info(f"[LLM_RENEWAL] Generating renewal contract using LLM for {original_contract.get('id')}")
            
            # Get original contract clauses for context
            original_clauses = await self._get_original_contract_clauses(original_contract.get("id"))
            
            # Calculate new contract period
            expiration_date = tracking_data.get("expiration_date")
            current_expiration = datetime.fromisoformat(expiration_date.replace('Z', '+00:00'))
            renewal_frequency = tracking_data.get("renewal_frequency", "1 year")
            
            if "year" in renewal_frequency.lower():
                years = int(renewal_frequency.split()[0]) if renewal_frequency.split()[0].isdigit() else 1
                new_expiration = current_expiration + timedelta(days=365 * years)
            elif "month" in renewal_frequency.lower():
                months = int(renewal_frequency.split()[0]) if renewal_frequency.split()[0].isdigit() else 12
                new_expiration = current_expiration + timedelta(days=30 * months)
            else:
                new_expiration = current_expiration + timedelta(days=365)
            
            # Prepare LLM prompt for contract generation
            llm_prompt = f"""
You are a senior contract attorney specializing in contract renewals. Generate a comprehensive renewal contract that maintains the structure and style of the original contract while incorporating renewal terms.

ORIGINAL CONTRACT INFORMATION:
- Contract Name: {original_contract.get('name', 'Contract')}
- Contract ID: {original_contract.get('id')}
- Contract Type: {original_contract.get('taxonomy_name', 'Agreement')}
- Current Expiration: {expiration_date}
- New Expiration: {new_expiration.strftime('%Y-%m-%d')}
- Renewal Period: {renewal_frequency}

PARTIES INFORMATION:
{self._format_parties_for_llm(tracking_data.get('parties', []))}

ORIGINAL CONTRACT CLAUSES:
{self._format_clauses_for_llm(original_clauses)}

RENEWAL TERMS EXTRACTED FROM ORIGINAL:
{self._format_renewal_terms_for_llm(renewal_terms)}

INSTRUCTIONS:
1. Generate a complete renewal contract that follows the same structure and legal style as the original
2. Include all standard contract sections: parties, recitals, terms, conditions, signatures
3. Incorporate the specific renewal terms and conditions
4. Maintain professional legal language and formatting
5. Include updated dates, renewal period, and party information
6. Add proper legal clauses for contract renewal (incorporation by reference, amendments, etc.)
7. Ensure the contract is legally sound and enforceable
8. Include signature blocks and execution provisions

Generate ONLY the contract content without any explanations or metadata.
"""

            # Use Vertex AI to generate the contract
            from app.services.vertexai_service import vertexai_service
            
            logger.info("[LLM_RENEWAL] Calling Vertex AI for contract generation")
            generated_contract = vertexai_service.generate_text(llm_prompt)
            
            if generated_contract and len(generated_contract.strip()) > 500:
                logger.info(f"[LLM_RENEWAL] Successfully generated contract with {len(generated_contract)} characters")
                return generated_contract.strip()
            else:
                logger.warning("[LLM_RENEWAL] LLM generated insufficient content, falling back to template")
                return self._generate_fallback_renewal_contract_content(original_contract, renewal_terms, tracking_data)
                
        except Exception as e:
            logger.error(f"[LLM_RENEWAL] Error generating contract with LLM: {e}")
            return self._generate_fallback_renewal_contract_content(original_contract, renewal_terms, tracking_data)

    async def _get_original_contract_clauses(self, contract_id: str) -> list:
        """Get original contract clauses for LLM context"""
        try:
            clauses_doc = self.db.collection("contract_extracted_clauses").document(contract_id).get()
            if clauses_doc.exists:
                clauses_data = clauses_doc.to_dict()
                return clauses_data.get("clauses", [])
            return []
        except Exception as e:
            logger.warning(f"[LLM_RENEWAL] Could not retrieve original clauses: {e}")
            return []

    def _format_parties_for_llm(self, parties: list) -> str:
        """Format party information for LLM prompt"""
        if not parties:
            return "No party information available"
        
        formatted_parties = []
        for i, party in enumerate(parties, 1):
            party_info = f"""
Party {i}:
- Name: {party.get('name', 'Not specified')}
- Role: {party.get('role', 'Contract Party')}
- Company: {party.get('company', 'Not specified')}
- Email: {party.get('email', 'Not specified')}
- Address: {party.get('address', 'Not specified')}
"""
            formatted_parties.append(party_info)
        
        return "\n".join(formatted_parties)

    def _format_clauses_for_llm(self, clauses: list) -> str:
        """Format original contract clauses for LLM context"""
        if not clauses:
            return "No original clauses available"
        
        formatted_clauses = []
        for clause in clauses[:10]:  # Limit to first 10 clauses to avoid token limits
            clause_info = f"""
- Clause: {clause.get('clause_name', 'Unknown')}
- Content: {clause.get('clause_value', '')[:500]}...
- Type: {clause.get('clause_type', 'General')}
"""
            formatted_clauses.append(clause_info)
        
        return "\n".join(formatted_clauses)

    def _format_renewal_terms_for_llm(self, renewal_terms: dict) -> str:
        """Format renewal terms for LLM prompt"""
        if not renewal_terms:
            return "No specific renewal terms extracted"
        
        formatted_terms = []
        for key, value in renewal_terms.items():
            if value and str(value).strip():
                formatted_terms.append(f"- {key.replace('_', ' ').title()}: {value}")
        
        return "\n".join(formatted_terms) if formatted_terms else "No specific renewal terms extracted"

    def _generate_fallback_renewal_contract_content(self, original_contract: dict, renewal_terms: dict, tracking_data: dict) -> str:
        """Generate fallback renewal contract content when LLM fails"""
        
        contract_name = original_contract.get("name", "Contract")
        expiration_date = tracking_data.get("expiration_date")
        parties = tracking_data.get("parties", [])
        
        # Calculate new contract period
        try:
            current_expiration = datetime.fromisoformat(expiration_date.replace('Z', '+00:00'))
            renewal_frequency = tracking_data.get("renewal_frequency", "1 year")
            
            # Parse renewal frequency (simple implementation)
            if "year" in renewal_frequency.lower():
                years = int(renewal_frequency.split()[0]) if renewal_frequency.split()[0].isdigit() else 1
                new_expiration = current_expiration + timedelta(days=365 * years)
            elif "month" in renewal_frequency.lower():
                months = int(renewal_frequency.split()[0]) if renewal_frequency.split()[0].isdigit() else 12
                new_expiration = current_expiration + timedelta(days=30 * months)
            else:
                new_expiration = current_expiration + timedelta(days=365)  # Default 1 year
                
        except Exception as e:
            logger.warning(f"Error calculating new expiration date: {e}")
            new_expiration = datetime.now() + timedelta(days=365)
        
        # Generate renewal contract content
        contract_content = f"""
CONTRACT RENEWAL AGREEMENT

Original Contract: {contract_name}
Contract ID: {original_contract.get('id', 'N/A')}
Previous Expiration Date: {expiration_date}
New Expiration Date: {new_expiration.strftime('%Y-%m-%d')}

PARTIES:
"""
        
        for i, party in enumerate(parties, 1):
            party_info = f"""
Party {i}: {party.get('name', 'Unknown')}
Role: {party.get('role', 'Contract Party')}
Email: {party.get('email', 'Not provided')}
Company: {party.get('company', 'Not provided')}
"""
            contract_content += party_info
        
        contract_content += f"""

RENEWAL TERMS:
This agreement serves to renew the original contract under the following terms:

1. RENEWAL PERIOD: This contract is renewed for a period of {tracking_data.get('renewal_frequency', '1 year')}, 
   effective from {current_expiration.strftime('%Y-%m-%d')} to {new_expiration.strftime('%Y-%m-%d')}.

2. TERMS AND CONDITIONS: All terms and conditions of the original contract remain in effect 
   unless specifically modified by this renewal agreement.

3. RENEWAL PROVISIONS: 
   - Auto-renewal: {'Yes' if tracking_data.get('auto_renewal') else 'No'}
   - Notice period: {tracking_data.get('notice_period_days', 30)} days

4. SPECIFIC RENEWAL TERMS:
"""
        
        # Add specific renewal terms from AI analysis
        if renewal_terms:
            for key, value in renewal_terms.items():
                if value and str(value).strip():
                    contract_content += f"   - {key.replace('_', ' ').title()}: {value}\n"
        
        contract_content += f"""

5. EFFECTIVE DATE: This renewal agreement becomes effective upon signature by all parties.

6. GOVERNING LAW: This renewal agreement shall be governed by the same laws as the original contract.

By signing below, all parties agree to the terms of this contract renewal.

Generated on: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
Contract Management System - Automated Renewal
"""
        
        return contract_content

    async def _generate_renewal_contract_reportlab_pdf(self, contract_content: str, contract_id: str, tracking_data: dict) -> str:
        """Generate professional renewal contract PDF using reportlab"""
        try:
            from reportlab.lib.pagesizes import letter
            from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
            from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
            from reportlab.lib.units import inch
            import io
            import base64
            
            # Create a BytesIO buffer
            buffer = io.BytesIO()
            
            # Create the PDF document
            doc = SimpleDocTemplate(buffer, pagesize=letter, 
                                  rightMargin=72, leftMargin=72, 
                                  topMargin=72, bottomMargin=18)
            
            # Get styles
            styles = getSampleStyleSheet()
            title_style = ParagraphStyle(
                'CustomTitle',
                parent=styles['Heading1'],
                fontSize=18,
                spaceAfter=30,
                alignment=1  # Center alignment
            )
            
            # Build the document
            story = []
            
            # Title
            title = Paragraph("CONTRACT RENEWAL AGREEMENT", title_style)
            story.append(title)
            story.append(Spacer(1, 12))
            
            # Split content into paragraphs and format
            paragraphs = contract_content.split('\n\n')
            for para in paragraphs:
                if para.strip():
                    if para.strip().startswith('PARTIES:') or para.strip().startswith('RENEWAL TERMS:'):
                        # Section headers
                        story.append(Paragraph(para.strip(), styles['Heading2']))
                    else:
                        # Regular content
                        story.append(Paragraph(para.strip().replace('\n', '<br/>'), styles['Normal']))
                    story.append(Spacer(1, 12))
            
            # Build PDF
            doc.build(story)
            
            # Get PDF bytes and encode as base64
            pdf_bytes = buffer.getvalue()
            buffer.close()
            
            pdf_base64 = base64.b64encode(pdf_bytes).decode('utf-8')
            
            logger.info(f"[RENEWAL_CONTRACT] Generated reportlab PDF with {len(pdf_bytes)} bytes, base64 length: {len(pdf_base64)}")
            return pdf_base64
            
        except Exception as e:
            logger.error(f"[RENEWAL_CONTRACT] Error generating reportlab PDF: {e}")
            raise

    async def _generate_simple_renewal_contract_pdf(self, contract_content: str, contract_id: str) -> str:
        """Generate simple renewal contract PDF as fallback"""
        try:
            import base64
            
            # Simple text-based PDF content (this is a fallback)
            pdf_content = f"""Contract Renewal Agreement
Contract ID: {contract_id}

{contract_content}
"""
            
            # Convert to base64 (this is a simplified approach)
            pdf_bytes = pdf_content.encode('utf-8')
            pdf_base64 = base64.b64encode(pdf_bytes).decode('utf-8')
            
            logger.info(f"[RENEWAL_CONTRACT] Generated simple PDF fallback with {len(pdf_bytes)} bytes")
            return pdf_base64
            
        except Exception as e:
            logger.error(f"[RENEWAL_CONTRACT] Error generating simple PDF: {e}")
            raise

    async def _check_existing_renewal_contract(self, contract_id: str) -> dict:
        """Check if a renewal contract already exists for the given contract"""
        try:
            # Check renewal tracking for existing renewal contract
            tracking_doc = self.db.collection("contract_renewal_tracking").document(contract_id).get()
            if tracking_doc.exists:
                tracking_data = tracking_doc.to_dict()
                renewal_contract_id = tracking_data.get("renewal_contract_id")
                
                if renewal_contract_id:
                    # Check if the renewal contract still exists
                    renewal_doc = self.db.collection("contracts").document(renewal_contract_id).get()
                    if renewal_doc.exists:
                        renewal_contract = renewal_doc.to_dict()
                        
                        # Try to get PDF content from GCS if available
                        pdf_content = None
                        contract_content = None
                        
                        try:
                            gcs_uri = renewal_contract.get("gcs_uri")
                            if gcs_uri:
                                # Note: For now, we'll return the URI instead of downloading the full content
                                # to avoid unnecessary downloads. The calling code can download if needed.
                                pass
                            
                            # Get full contract content (prefer full_contract_content over metadata)
                            contract_content = renewal_contract.get("full_contract_content")
                            if not contract_content:
                                # Fallback to metadata for older contracts
                                metadata = renewal_contract.get("metadata", {})
                                contract_content = metadata.get("contract_content") or metadata.get("contract_content_preview")
                            
                        except Exception as e:
                            logger.warning(f"[CONTRACT_VERSIONING] Could not retrieve PDF content for existing renewal: {e}")
                        
                        return {
                            "renewal_contract_id": renewal_contract_id,
                            "renewal_gcs_uri": renewal_contract.get("gcs_uri"),
                            "pdf_content": pdf_content,
                            "contract_content": contract_content,
                            "created_at": renewal_contract.get("created_at"),
                            "status": renewal_contract.get("status")
                        }
            
            return None
            
        except Exception as e:
            logger.error(f"[CONTRACT_VERSIONING] Error checking existing renewal contract: {e}")
            return None

    async def create_and_persist_renewal_contract(self, contract_id: str, tracking_data: dict, force_regenerate: bool = False) -> dict:
        """Generate renewal contract, persist it, and create contract versioning
        
        Args:
            contract_id: The original contract ID
            tracking_data: Contract renewal tracking data
            force_regenerate: If True, regenerate even if renewal contract already exists
        """
        try:
            logger.info(f"[CONTRACT_VERSIONING] Creating and persisting renewal contract for {contract_id}")
            
            # Check if renewal contract already exists
            existing_renewal = await self._check_existing_renewal_contract(contract_id)
            if existing_renewal and not force_regenerate:
                logger.info(f"[CONTRACT_VERSIONING] Reusing existing renewal contract: {existing_renewal['renewal_contract_id']}")
                
                # If contract content is missing, we need to regenerate
                if not existing_renewal.get("contract_content"):
                    logger.warning(f"[CONTRACT_VERSIONING] Existing renewal contract missing content, regenerating...")
                    # Don't return early, continue with generation
                else:
                    return {
                        "success": True,
                        "renewal_contract_id": existing_renewal["renewal_contract_id"],
                        "renewal_gcs_uri": existing_renewal["renewal_gcs_uri"],
                        "original_contract_id": contract_id,
                        "pdf_content": existing_renewal.get("pdf_content"),
                        "contract_content": existing_renewal.get("contract_content"),
                        "reused_existing": True
                    }
            
            if existing_renewal and force_regenerate:
                logger.info(f"[CONTRACT_VERSIONING] Force regenerating renewal contract (existing: {existing_renewal['renewal_contract_id']})")
            
            # Generate the renewal contract PDF
            renewal_contract_pdf = await self.generate_renewal_contract_pdf(contract_id, tracking_data)
            
            # Get original contract for versioning
            original_contract_ref = self.db.collection("contracts").document(contract_id)
            original_contract_doc = original_contract_ref.get()
            
            if not original_contract_doc.exists:
                raise Exception("Original contract not found")
            
            original_contract = original_contract_doc.to_dict()
            
            # Generate renewal contract content for storage
            renewal_terms = tracking_data.get("renewal_terms", {})
            contract_content = await self._generate_renewal_contract_content_with_llm(
                original_contract, renewal_terms, tracking_data
            )
            
            # Create new contract version ID or reuse existing if force regenerating
            if existing_renewal and force_regenerate:
                renewal_contract_id = existing_renewal["renewal_contract_id"]
                logger.info(f"[CONTRACT_VERSIONING] Reusing renewal contract ID: {renewal_contract_id}")
            else:
                renewal_contract_id = f"{contract_id}_renewal_{int(datetime.now().timestamp())}"
                logger.info(f"[CONTRACT_VERSIONING] Creating new renewal contract ID: {renewal_contract_id}")
            
            # Upload renewal contract PDF to GCS
            renewal_gcs_uri = await self._upload_renewal_contract_to_gcs(
                renewal_contract_pdf, renewal_contract_id, original_contract.get("name", "Contract")
            )
            
            # Create renewal contract document
            renewal_contract_data = {
                "id": renewal_contract_id,
                "name": f"{original_contract.get('name', 'Contract')} - Renewal",
                "filename": f"renewal_{original_contract.get('filename', 'contract.pdf')}",
                "gcs_uri": renewal_gcs_uri,
                "taxonomy_id": original_contract.get("taxonomy_id"),
                "taxonomy_name": original_contract.get("taxonomy_name"),
                "status": "renewal_generated",
                "created_at": datetime.utcnow().isoformat(),
                "file_size": len(renewal_contract_pdf),
                "content_type": "application/pdf",
                "metadata": {
                    "original_contract_id": contract_id,
                    "contract_type": "renewal",
                    "generated_by": "ai_renewal_automation",
                    "renewal_terms": renewal_terms,
                    "contract_content_preview": contract_content[:1000] + "..." if len(contract_content) > 1000 else contract_content
                },
                # Store full contract content separately (not in metadata to avoid size limits)
                "full_contract_content": contract_content,
                # Versioning information
                "version_info": {
                    "version": "2.0",
                    "version_type": "renewal",
                    "parent_contract_id": contract_id,
                    "parent_version": "1.0",
                    "is_current": False,  # Will be set to True when signed
                    "created_from": "ai_renewal_automation"
                }
            }
            
            # Save renewal contract to Firestore (use merge for updates)
            if existing_renewal and force_regenerate:
                # Update existing renewal contract
                renewal_contract_data["updated_at"] = datetime.utcnow().isoformat()
                self.db.collection("contracts").document(renewal_contract_id).set(renewal_contract_data, merge=True)
                logger.info(f"[CONTRACT_VERSIONING] Updated existing renewal contract: {renewal_contract_id}")
            else:
                # Create new renewal contract
                self.db.collection("contracts").document(renewal_contract_id).set(renewal_contract_data)
                logger.info(f"[CONTRACT_VERSIONING] Created new renewal contract: {renewal_contract_id}")
            
            # Update original contract with version information
            original_contract_ref.update({
                "version_info": {
                    "version": "1.0",
                    "version_type": "original",
                    "is_current": True,
                    "has_renewals": True,
                    "latest_renewal_id": renewal_contract_id
                },
                "updated_at": datetime.utcnow().isoformat()
            })
            
            # Create contract version relationship
            version_relationship = {
                "original_contract_id": contract_id,
                "renewal_contract_id": renewal_contract_id,
                "relationship_type": "renewal",
                "created_at": datetime.utcnow().isoformat(),
                "status": "generated",
                "version_sequence": ["1.0", "2.0"]
            }
            
            self.db.collection("contract_versions").document(f"{contract_id}_versions").set(version_relationship)
            
            # Update renewal tracking with new contract information
            self.db.collection("contract_renewal_tracking").document(contract_id).update({
                "renewal_contract_id": renewal_contract_id,
                "renewal_contract_gcs_uri": renewal_gcs_uri,
                "renewal_contract_generated_at": datetime.utcnow().isoformat(),
                "renewal_contract_status": "generated"
            })
            
            logger.info(f"[CONTRACT_VERSIONING] Successfully created renewal contract {renewal_contract_id}")
            
            return {
                "success": True,
                "renewal_contract_id": renewal_contract_id,
                "renewal_gcs_uri": renewal_gcs_uri,
                "original_contract_id": contract_id,
                "pdf_content": renewal_contract_pdf,
                "contract_content": contract_content
            }
            
        except Exception as e:
            logger.error(f"[CONTRACT_VERSIONING] Error creating renewal contract: {e}")
            raise

    async def _upload_renewal_contract_to_gcs(self, pdf_content_base64: str, renewal_contract_id: str, original_name: str) -> str:
        """Upload renewal contract PDF to Google Cloud Storage"""
        try:
            from app.services.storage_service import StorageService
            from app.config import settings
            import base64
            
            storage_service = StorageService()
            
            # Decode base64 PDF content
            pdf_bytes = base64.b64decode(pdf_content_base64)
            
            # Generate GCS filename
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"renewal_{original_name.replace(' ', '_')}_{timestamp}.pdf"
            blob_name = f"renewals/{renewal_contract_id}/{filename}"
            
            # Upload to GCS
            bucket = storage_service.client.bucket(settings.RAW_BUCKET)
            blob = bucket.blob(blob_name)
            
            blob.upload_from_string(pdf_bytes, content_type="application/pdf")
            
            gcs_uri = f"gs://{settings.RAW_BUCKET}/{blob_name}"
            
            logger.info(f"[CONTRACT_VERSIONING] Uploaded renewal contract to GCS: {gcs_uri}")
            
            return gcs_uri
            
        except Exception as e:
            logger.error(f"[CONTRACT_VERSIONING] Error uploading to GCS: {e}")
            raise

# Create singleton instance
renewal_automation_service = RenewalAutomationService()
