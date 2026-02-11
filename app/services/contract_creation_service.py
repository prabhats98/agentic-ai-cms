import logging
import re
import uuid
from datetime import datetime
from typing import Dict, List, Optional, Any
from app.crud import create_entity, get_entity, update_entity
from app.services.vertexai_service import vertexai_service
from app.logger import get_logger

logger = get_logger("contract_creation")

class ContractCreationService:
    def __init__(self):
        self.logger = logger
        # Remove all hardcoded templates - everything will be AI-generated
        self.contract_templates = {}

    async def create_session(self, contract_type: str, user_id: str, initial_context: str = None) -> Dict[str, Any]:
        """Create a new contract creation session"""
        self.logger.info(f"Creating session for contract type: '{contract_type}'")
        
        # Convert contract type to internal format
        internal_type = contract_type.lower().replace(' ', '_').replace('-', '_')
        self.logger.info(f"Internal type: '{internal_type}'")
        
        # Check if template exists, if not create it dynamically
        if internal_type not in self.contract_templates:
            self.logger.info(f"Template not found for '{internal_type}', creating dynamic template...")
            await self.create_dynamic_contract_template(contract_type)
        else:
            self.logger.info(f"Template found for '{internal_type}'")
        
        template = self.contract_templates[internal_type]
        self.logger.info(f"Retrieved template for '{internal_type}': {template is not None}")
        
        if not template:
            self.logger.error(f"Template is None for '{internal_type}'")
            raise ValueError(f"Failed to create template for contract type: {contract_type}")
        session_id = str(uuid.uuid4())
        
        session_data = {
            "id": session_id,
            "user_id": user_id,
            "status": "active",
            "contract_type": contract_type,  # Keep original name for display
            "contract_type_internal": internal_type,  # Store internal type for template lookup
            "current_step": 0,
            "total_steps": len(template["questions"]),
            "created_at": datetime.utcnow().isoformat(),
            "updated_at": datetime.utcnow().isoformat(),
            "contract_data": {},
            "initial_context": initial_context
        }
        
        # Save session to database
        await create_entity("contract_creation_sessions", session_data)
        
        # Create initial system message
        initial_message = {
            "id": str(uuid.uuid4()),
            "session_id": session_id,
            "role": "system",
            "content": f"Starting contract creation for {template['name']}. I'll guide you through {len(template['questions'])} questions to create your contract.",
            "timestamp": datetime.utcnow().isoformat()
        }
        await create_entity("contract_creation_messages", initial_message)
        
        return session_data

    async def get_next_question(self, session_id: str) -> Optional[Dict[str, Any]]:
        """Get the next question for the session"""
        session = self._get_session(session_id)
        if not session or session["status"] != "active":
            return None
        
        # Convert contract type to internal format
        internal_type = session["contract_type"].lower().replace(' ', '_').replace('-', '_')
        template = self.contract_templates[internal_type]
        current_step = session["current_step"]
        
        if current_step >= len(template["questions"]):
            return None
        
        return template["questions"][current_step]

    async def process_answer(self, session_id: str, answer: str) -> Dict[str, Any]:
        """Process user's answer and move to next question"""
        session = self._get_session(session_id)
        if not session or session["status"] != "active":
            raise ValueError("Invalid or inactive session")
        
        # Convert contract type to internal format
        internal_type = session["contract_type"].lower().replace(' ', '_').replace('-', '_')
        template = self.contract_templates[internal_type]
        current_step = session["current_step"]
        
        if current_step >= len(template["questions"]):
            raise ValueError("Session already completed")
        
        # Save the answer
        question = template["questions"][current_step]
        field_name = question["field_name"]
        
        # Update session data
        session["contract_data"][field_name] = answer
        session["current_step"] += 1
        session["updated_at"] = datetime.utcnow().isoformat()
        
        # Save user message
        user_message = {
            "id": str(uuid.uuid4()),
            "session_id": session_id,
            "role": "user",
            "content": answer,
            "timestamp": datetime.utcnow().isoformat(),
            "metadata": {"question_id": question["id"], "field_name": field_name}
        }
        await create_entity("contract_creation_messages", user_message)
        
        # Check if session is complete
        is_complete = session["current_step"] >= len(template["questions"])
        
        if is_complete:
            # Generate final contract
            contract_text = await self._generate_contract(session, template)
            session["final_contract_text"] = contract_text
            session["status"] = "completed"
            
            # Save assistant message with contract
            assistant_message = {
                "id": str(uuid.uuid4()),
                "session_id": session_id,
                "role": "assistant",
                "content": f"Perfect! I've created your {template['name']}. Here's the final contract:\n\n{contract_text}\n\nPlease review this contract. If you're satisfied, you can upload it as a document. If you need changes, let me know what to modify.",
                "timestamp": datetime.utcnow().isoformat(),
                "metadata": {"contract_generated": True}
            }
            await create_entity("contract_creation_messages", assistant_message)
        else:
            # Get next question
            next_question = template["questions"][session["current_step"]]
            
            # Save assistant message with next question
            assistant_message = {
                "id": str(uuid.uuid4()),
                "session_id": session_id,
                "role": "assistant",
                "content": f"Great! Next question: {next_question['question']}",
                "timestamp": datetime.utcnow().isoformat(),
                "metadata": {"next_question": next_question}
            }
            await create_entity("contract_creation_messages", assistant_message)
        
        # Update session in database
        await update_entity("contract_creation_sessions", session_id, session)
        
        return {
            "session_id": session_id,
            "current_step": session["current_step"],
            "total_steps": session["total_steps"],
            "is_complete": is_complete,
            "progress": (session["current_step"] / session["total_steps"]) * 100
        }

    async def _generate_contract(self, session: Dict[str, Any], template: Dict[str, Any]) -> str:
        """Generate the final contract text using the template and user answers"""
        contract_text = template["template_text"]
        
        # Replace placeholders with user data (handle multiple placeholder formats)
        self.logger.info(f"Replacing placeholders in contract text. Available fields: {list(session['contract_data'].keys())}")
        for field_name, value in session["contract_data"].items():
            # Try different placeholder formats
            placeholder_formats = [
                "{" + field_name + "}",           # {parties}
                "{{" + field_name + "}}",         # {{parties}}
                "[" + field_name + "]",           # [parties]
                "{{" + field_name + "}}",         # {{parties}} (double braces)
            ]
            
            for placeholder in placeholder_formats:
                if placeholder in contract_text:
                    self.logger.info(f"Replacing placeholder '{placeholder}' with value for field '{field_name}'")
                    contract_text = contract_text.replace(placeholder, str(value))
                    break
            else:
                self.logger.warning(f"No placeholder found for field '{field_name}' in template")
        
        # Add current date
        current_date = datetime.utcnow().strftime("%B %d, %Y")
        contract_text = contract_text.replace("{current_date}", current_date)
        
        # Handle generic templates with conditional sections
        if "{{payment_section}}" in contract_text or "{{termination_section}}" in contract_text:
            # No fallback processing - fail completely if AI doesn't provide proper template
            self.logger.error(f"AI template contains generic placeholders that cannot be processed")
            raise ValueError(f"AI template contains generic placeholders. Please regenerate the template with specific field placeholders.")
        
        # Use AI to enhance the contract if available
        try:
            enhanced_text = await self._enhance_contract_with_ai(contract_text, session["contract_type"])
            if enhanced_text:
                contract_text = enhanced_text
        except Exception as e:
            self.logger.warning(f"Failed to enhance contract with AI: {e}")
        
        return contract_text

    async def _enhance_contract_with_ai(self, contract_text: str, contract_type: str) -> Optional[str]:
        """Use AI to enhance the contract text"""
        try:
            prompt = f"""
            Please review and enhance this {contract_type} contract. Make it more professional, legally sound, and comprehensive while maintaining the user's specific requirements.
            
            Original contract:
            {contract_text}
            
            Please provide an enhanced version that:
            1. Maintains all the user's specific details
            2. Uses professional legal language
            3. Includes standard legal clauses and protections
            4. Is well-structured and easy to read
            5. Follows best practices for {contract_type} contracts
            
            Return only the enhanced contract text, no explanations.
            """
            
            response = vertexai_service.generate_text(prompt)
            if response and len(response) > len(contract_text):
                return response
            
        except Exception as e:
            self.logger.error(f"Error enhancing contract with AI: {e}")
        
        return None

    # ===== Vertex AI Chat-driven contract creation (template-less) =====
    async def start_ai_chat_session(self, user_id: str, contract_type: Optional[str] = None, initial_context: Optional[str] = None) -> Dict[str, Any]:
        """Start a chat-based contract creation session powered by Vertex AI.

        This mode does not rely on predefined templates. The assistant will
        collect requirements interactively and later generate a full contract.
        """
        session_id = str(uuid.uuid4())
        created_at_iso = datetime.utcnow().isoformat()

        session_data = {
            "id": session_id,
            "user_id": user_id,
            "status": "active",
            "mode": "ai_chat",
            "contract_type": contract_type or "",
            "current_step": 0,
            "total_steps": 0,
            "created_at": created_at_iso,
            "updated_at": created_at_iso,
            "contract_data": {},
            "initial_context": initial_context or ""
        }

        await create_entity("contract_creation_sessions", session_data)

        # Create system message with instructions for the AI assistant
        system_prompt = (
            "You are a senior contract attorney and contract-drafting assistant. "
            "Work with the user in a conversational way to gather all required details "
            "to draft a high-quality contract. Ask one question at a time. Keep questions concise. "
            "When you believe you have enough information, propose to generate the full contract. "
            "Once the user confirms, you will produce the complete contract text starting with the title on the first line, "
            "followed by well-structured sections. Do not include commentary when generating the final contract."
        )

        initial_assistant_text = (
            "Hi! I'm your contract drafting assistant. "
            "Tell me what you need drafted and any key details you already know — "
            "for example the contract type or purpose, the parties, timelines/duration, payment terms, and any special clauses. "
            "I'll ask follow‑ups and provide a preview when we're ready."
        )

        await create_entity("contract_creation_messages", {
            "id": str(uuid.uuid4()),
            "session_id": session_id,
            "role": "system",
            "content": system_prompt,
            "timestamp": created_at_iso,
        })

        await create_entity("contract_creation_messages", {
            "id": str(uuid.uuid4()),
            "session_id": session_id,
            "role": "assistant",
            "content": initial_assistant_text,
            "timestamp": datetime.utcnow().isoformat(),
        })

        return session_data

    async def _build_chat_prompt(self, session_id: str) -> str:
        """Build a single prompt for Vertex AI using the chat history."""
        from app.crud import list_entities
        messages = list_entities("contract_creation_messages")
        messages = [m for m in messages if m.get("session_id") == session_id]
        messages = sorted(messages, key=lambda x: x["timestamp"]) if messages else []

        transcript_lines: List[str] = []
        for msg in messages:
            role = msg.get("role", "assistant")
            content = msg.get("content", "")
            transcript_lines.append(f"{role.upper()}: {content}")

        transcript = "\n".join(transcript_lines)
        return (
            "You are continuing a contract drafting conversation. "
            "Respond as the ASSISTANT. Ask concise, targeted questions to gather any missing details. "
            "Do not generate the full contract unless the user requests or confirms they are ready.\n\n"
            f"Conversation so far:\n{transcript}\n\nASSISTANT:"
        )

    async def send_ai_chat_message(self, session_id: str, message: str) -> Dict[str, Any]:
        """Append a user message and get the assistant's next reply from Vertex AI."""
        self.logger.info(f"Processing AI chat message: {message} for session: {session_id}")
        
        await create_entity("contract_creation_messages", {
            "id": str(uuid.uuid4()),
            "session_id": session_id,
            "role": "user",
            "content": str(message) if message else "",
            "timestamp": datetime.utcnow().isoformat(),
        })

        prompt = await self._build_chat_prompt(session_id)
        self.logger.info(f"Generated prompt for Vertex AI (first 200 chars): {prompt[:200]}...")
        assistant_text = vertexai_service.generate_text(prompt)
        self.logger.info(f"Vertex AI response: {assistant_text}")

        await create_entity("contract_creation_messages", {
            "id": str(uuid.uuid4()),
            "session_id": session_id,
            "role": "assistant",
            "content": str(assistant_text) if assistant_text else "No response generated",
            "timestamp": datetime.utcnow().isoformat(),
        })

        await update_entity("contract_creation_sessions", session_id, {"updated_at": datetime.utcnow().isoformat()})

        return {"message": str(assistant_text) if assistant_text else "No response generated"}

    async def finalize_ai_contract(self, session_id: str) -> Dict[str, Any]:
        """Generate the final contract using gathered chat history."""
        self.logger.info(f"Finalizing AI contract for session: {session_id}")
        prompt = await self._build_chat_prompt(session_id)
        final_prompt = (
            prompt
            + "\n\nNow generate the complete, final contract. "
            + "Start with the contract title on the first line. Use professional legal language. "
            + "Do not include any explanations or commentary—only the contract text."
        )
        self.logger.info(f"Final prompt for contract generation (first 300 chars): {final_prompt[:300]}...")
        contract_text = vertexai_service.generate_text(final_prompt)
        self.logger.info(f"Generated contract text (first 200 chars): {contract_text[:200] if contract_text else 'None'}...")

        # Validate that the generated text appears to be a full contract
        def _is_contract_text_valid(text: str) -> bool:
            if not text:
                return False
            lowered = text.lower()
            # Heuristics: minimum length and presence of multiple common sections
            min_len_ok = len(text) > 800
            keywords = ["agreement", "term", "payment", "termination", "governing", "services", "confidential"]
            hits = sum(1 for k in keywords if k in lowered)
            return min_len_ok and hits >= 3

        if not _is_contract_text_valid(contract_text or ""):
            # Keep session active and ask for more info
            missing_prompt = (
                "I don't have enough detail to finalize the contract. "
                "Please provide the missing items: parties, scope/services, duration/term, payment terms, and termination conditions. "
                "You can add any other clauses you need (e.g., confidentiality, governing law)."
            )

            await create_entity("contract_creation_messages", {
                "id": str(uuid.uuid4()),
                "session_id": session_id,
                "role": "assistant",
                "content": missing_prompt,
                "timestamp": datetime.utcnow().isoformat(),
            })

            await update_entity("contract_creation_sessions", session_id, {
                "status": "active",
                "updated_at": datetime.utcnow().isoformat(),
            })

            return {"needs_more_info": True, "message": missing_prompt}

        # Success path
        await update_entity("contract_creation_sessions", session_id, {
            "final_contract_text": str(contract_text),
            "status": "completed",
            "updated_at": datetime.utcnow().isoformat(),
        })

        await create_entity("contract_creation_messages", {
            "id": str(uuid.uuid4()),
            "session_id": session_id,
            "role": "assistant",
            "content": "I have generated the full contract. Please review it and let me know if you'd like any modifications.",
            "timestamp": datetime.utcnow().isoformat(),
            "metadata": {"contract_generated": True}
        })

        return {"final_contract_text": str(contract_text)}

    def get_session(self, session_id: str) -> Optional[Dict[str, Any]]:
        """Get a contract creation session by ID"""
        try:
            session = get_entity("contract_creation_sessions", session_id)
            return session
        except Exception as e:
            self.logger.error(f"Error getting session: {e}")
            return None

    def update_session_legal_status(self, session_id: str, legal_validation: Dict[str, Any], docusign_status: str) -> bool:
        """Update session with legal validation status and DocuSign information"""
        try:
            session = get_entity("contract_creation_sessions", session_id)
            if not session:
                self.logger.error(f"Session {session_id} not found for legal status update")
                return False
            
            # Update session with legal validation data
            session["legal_validation"] = legal_validation
            session["docusign_status"] = docusign_status
            session["legal_validated_at"] = datetime.now().isoformat()
            session["legal_validated"] = True
            
            # Update in database
            update_entity("contract_creation_sessions", session_id, session)
            
            self.logger.info(f"Updated legal status for session {session_id}: {legal_validation.get('legal_status', 'unknown')}")
            return True
            
        except Exception as e:
            self.logger.error(f"Error updating session legal status: {e}")
            return False

    async def get_session_messages(self, session_id: str) -> List[Dict[str, Any]]:
        """Get all messages for a session"""
        try:
            messages = await self._get_entity_list("contract_creation_messages", {"session_id": session_id})
            return sorted(messages, key=lambda x: x["timestamp"])
        except Exception as e:
            self.logger.error(f"Error getting session messages: {e}")
            return []

    async def update_session(self, session_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Update session data"""
        try:
            return await update_entity("contract_creation_sessions", session_id, updates)
        except Exception as e:
            self.logger.error(f"Error updating session: {e}")
            return None

    def _get_session(self, session_id: str) -> Optional[Dict[str, Any]]:
        """Get session from database"""
        try:
            return get_entity("contract_creation_sessions", session_id)
        except Exception as e:
            self.logger.error(f"Error getting session: {e}")
            return None

    async def _get_entity_list(self, collection: str, filters: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Get list of entities with filters"""
        try:
            from app.crud import list_entities
            entities = list_entities(collection)
            
            # Apply filters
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
        except Exception as e:
            self.logger.error(f"Error getting entity list: {e}")
            return []

    async def get_available_contract_types(self) -> List[str]:
        """Get available contract types from taxonomy system"""
        try:
            from app.crud import list_entities
            taxonomies = list_entities("taxonomies")
            taxonomy_names = [taxonomy.get("name", "") for taxonomy in taxonomies if taxonomy.get("name")]
            
            # Return only taxonomy-based contract types - no hardcoded fallbacks
            return sorted(taxonomy_names)
                
        except Exception as e:
            self.logger.error(f"Failed to get available contract types: {e}")
            # Return empty list if everything fails - no hardcoded fallbacks
            return []

    async def create_dynamic_contract_template(self, contract_type: str) -> Dict[str, Any]:
        """Create a dynamic contract template for any contract type using AI"""
        try:
            # Convert taxonomy name to snake_case for internal use
            internal_type = contract_type.lower().replace(' ', '_').replace('-', '_')
            self.logger.info(f"Creating AI-powered template for '{contract_type}' (internal: '{internal_type}')")
            
            # Enhanced AI prompt for better template generation
            prompt = f"""
            You are an expert contract attorney. Create a comprehensive contract template for a {contract_type}.
            
            Return a JSON object with the following structure:
            {{
                "name": "{contract_type}",
                "description": "Professional {contract_type} contract template",
                "questions": [
                    {{
                        "id": "parties",
                        "question": "Who are the parties involved? Please provide names, company information, and contact details.",
                        "type": "text",
                        "required": true,
                        "field_name": "parties"
                    }},
                    {{
                        "id": "purpose",
                        "question": "What is the specific purpose and objective of this {contract_type}?",
                        "type": "text",
                        "required": true,
                        "field_name": "purpose"
                    }},
                    {{
                        "id": "scope",
                        "question": "What is the scope of this agreement? What will be provided, exchanged, or covered?",
                        "type": "text",
                        "required": true,
                        "field_name": "scope"
                    }},
                    {{
                        "id": "terms",
                        "question": "What are the key terms and conditions that should govern this {contract_type}?",
                        "type": "text",
                        "required": true,
                        "field_name": "terms"
                    }},
                    {{
                        "id": "duration",
                        "question": "What is the duration or term of this agreement?",
                        "type": "text",
                        "required": true,
                        "field_name": "duration"
                    }},
                    {{
                        "id": "payment",
                        "question": "What are the payment terms, amounts, and schedules for this {contract_type}?",
                        "type": "text",
                        "required": false,
                        "field_name": "payment"
                    }},
                    {{
                        "id": "termination",
                        "question": "What are the termination conditions and procedures for this agreement?",
                        "type": "text",
                        "required": false,
                        "field_name": "termination"
                    }}
                ],
                "template_text": "Professional contract template with field placeholders",
                "required_fields": ["parties", "purpose", "scope", "terms", "duration"],
                "optional_fields": ["payment", "termination"]
            }}
            
            CRITICAL REQUIREMENTS:
            1. The template_text must be a professional, legally sound contract with field placeholders
            2. Use placeholders like {{parties}}, {{purpose}}, {{scope}}, {{terms}}, {{duration}}, {{payment}}, {{termination}}
            3. Make the questions specific to {contract_type} type
            4. Ensure questions gather all essential information for a legally sound contract
            5. Return valid JSON only
            
            EXAMPLE template_text format:
            "This {contract_type} Agreement (the 'Agreement') is entered into on [Date] between {{parties}} for the purpose of {{purpose}}. The scope of this agreement covers {{scope}} and shall be governed by the following terms: {{terms}}. This agreement shall remain in effect for {{duration}}..."
            
            Return only the JSON object, no explanations or additional text.
            """
            
            # Get AI-generated template
            ai_template = await vertexai_service.generate_contract_template(prompt)
            
            # Debug logging
            self.logger.info(f"AI generated template for {contract_type}: {ai_template}")
            
            if ai_template and isinstance(ai_template, dict):
                # Validate and enhance the AI template
                enhanced_template = self._enhance_ai_template(ai_template, contract_type)
                
                # Add to templates for future use
                self.contract_templates[internal_type] = enhanced_template
                self.logger.info(f"Successfully created AI template for '{internal_type}'")
                return enhanced_template
            else:
                # If AI fails, fail completely - no fallback available
                self.logger.error(f"AI template generation failed for '{contract_type}' - no fallback available")
                raise ValueError(f"AI failed to generate template for {contract_type}. Please try again or contact support.")
                
        except Exception as e:
            self.logger.error(f"Failed to create AI template for {contract_type}: {e}")
            # No fallback - fail completely
            raise ValueError(f"Failed to create AI template for {contract_type}: {str(e)}")

    async def start_template_session(self, user_id: str, contract_type: str, initial_context: str = "") -> Dict[str, Any]:
        """Start a new AI-powered template-based contract creation session"""
        try:
            # Convert taxonomy name to snake_case for internal use
            internal_type = contract_type.lower().replace(' ', '_').replace('-', '_')
            
            # Always create template dynamically using AI - no hardcoded templates
            if internal_type not in self.contract_templates:
                self.logger.info(f"Creating AI-powered template for new contract type: {contract_type}")
                await self.create_dynamic_contract_template(contract_type)
            
            template = self.contract_templates.get(internal_type)
            if not template:
                # If still no template, fail completely - no fallback
                self.logger.error(f"Template creation failed for {contract_type} - no fallback available")
                raise ValueError(f"Failed to create AI template for {contract_type}. Please try again or contact support.")
            
            # Create session
            session_id = str(uuid.uuid4())
            session_data = {
                "id": session_id,
                "user_id": user_id,
                "contract_type": contract_type,
                "status": "active",
                "current_step": 0,
                "total_steps": len(template["questions"]),
                "contract_data": {},
                "created_at": datetime.utcnow().isoformat(),
                "current_question": template["questions"][0] if template["questions"] else None
            }
            
            # Store session
            await create_entity("contract_creation_sessions", session_data)
            
            return {
                "session_id": session_id,
                "total_steps": len(template["questions"]),
                "current_question": template["questions"][0] if template["questions"] else None
            }
            
        except Exception as e:
            self.logger.error(f"Failed to start AI-powered template session: {e}")
            raise

    def _enhance_ai_template(self, ai_template: Dict[str, Any], contract_type: str) -> Dict[str, Any]:
        """Enhance and validate AI-generated template"""
        try:
            # Ensure required fields are present
            required_fields = ["name", "description", "questions", "template_text", "required_fields", "optional_fields"]
            for field in required_fields:
                if field not in ai_template:
                    self.logger.warning(f"Missing required field '{field}' in AI template, adding default")
                    if field == "name":
                        ai_template[field] = contract_type
                    elif field == "description":
                        ai_template[field] = f"Professional {contract_type} contract template"
                    elif field == "questions":
                        ai_template[field] = []
                    elif field == "template_text":
                        ai_template[field] = f"Professional {contract_type} template with {{field_name}} placeholders"
                    elif field == "required_fields":
                        ai_template[field] = ["parties", "purpose", "scope", "terms", "duration"]
                    elif field == "optional_fields":
                        ai_template[field] = ["payment", "termination"]
            
            # Validate and enhance questions
            if not ai_template.get("questions"):
                # No fallback - fail completely if AI doesn't provide questions
                self.logger.error(f"AI template missing questions for {contract_type}")
                raise ValueError(f"AI failed to generate questions for {contract_type}. Please try again or contact support.")
            
            # Ensure template_text is professional
            if not ai_template.get("template_text"):
                # No fallback - fail completely if AI doesn't provide template text
                self.logger.error(f"AI template missing template_text for {contract_type}")
                raise ValueError(f"AI failed to generate template text for {contract_type}. Please try again or contact support.")
            
            # Check if template_text contains any field placeholders (more flexible validation)
            template_text = ai_template["template_text"]
            self.logger.info(f"Validating template_text for {contract_type}: {template_text[:200]}...")
            
            has_placeholders = any(
                f"{{{field_name}}}" in template_text or 
                f"{{{{{field_name}}}}}" in template_text or
                f"[{field_name}]" in template_text
                for field_name in ["parties", "purpose", "scope", "terms", "duration", "payment", "termination"]
            )
            
            self.logger.info(f"Template has placeholders: {has_placeholders}")
            
            if not has_placeholders:
                self.logger.error(f"AI template missing field placeholders for {contract_type}")
                self.logger.error(f"Template text: {template_text[:200]}...")
                raise ValueError(f"AI failed to generate template with proper field placeholders for {contract_type}. Please try again or contact support.")
            
            return ai_template
            
        except Exception as e:
            self.logger.error(f"Error enhancing AI template: {e}")
            # No fallback - fail completely
            raise ValueError(f"Failed to enhance AI template: {str(e)}")

    async def get_template_structure(self, contract_type: str) -> Dict[str, Any]:
        """Get the AI-generated template structure with placeholder content for immediate display"""
        try:
            internal_type = contract_type.lower().replace(' ', '_').replace('-', '_')
            
            # Ensure template exists
            if internal_type not in self.contract_templates:
                await self.create_dynamic_contract_template(contract_type)
            
            template = self.contract_templates.get(internal_type)
            if not template:
                # No fallback - if AI fails, fail completely
                self.logger.error(f"Failed to create AI template for {contract_type}")
                raise ValueError(f"AI failed to generate template for {contract_type}. Please try again or contact support.")
            
            # Create placeholder structure with sample content
            placeholder_structure = {}
            
            for question in template.get("questions", []):
                field_name = question.get("field_name", "")
                if field_name:
                    # Generate intelligent placeholder content based on field type
                    if field_name == "parties":
                        placeholder_structure[field_name] = "[Party names and company information to be specified]"
                    elif field_name == "purpose":
                        placeholder_structure[field_name] = f"[Purpose and objective of this {contract_type} to be defined]"
                    elif field_name == "scope":
                        placeholder_structure[field_name] = f"[Scope and extent of this {contract_type} to be outlined]"
                    elif field_name == "terms":
                        placeholder_structure[field_name] = "[Key terms and conditions to be specified]"
                    elif field_name == "duration":
                        placeholder_structure[field_name] = "[Duration and term of this agreement to be defined]"
                    elif field_name == "payment":
                        placeholder_structure[field_name] = "[Payment terms, amounts, and schedules to be specified]"
                    elif field_name == "termination":
                        placeholder_structure[field_name] = "[Termination conditions and procedures to be outlined]"
                    else:
                        placeholder_structure[field_name] = f"[{field_name.replace('_', ' ').title()} to be specified]"
            
            # Return complete template structure including questions and placeholder data
            result = {
                "contract_data": placeholder_structure,
                "questions": template.get("questions", [])
            }
            
            self.logger.info(f"Returning template structure for {contract_type}: {result}")
            return result
            
        except Exception as e:
            self.logger.error(f"Error getting template structure for {contract_type}: {e}")
            # No fallback - fail completely
            raise ValueError(f"Failed to get template structure for {contract_type}: {str(e)}")

# Create singleton instance
contract_creation_service = ContractCreationService()
