import os
from typing import List, Dict, Any
import logging
import json
import uuid
from datetime import datetime
import re

import vertexai
from vertexai.generative_models import GenerativeModel
from vertexai.language_models import TextEmbeddingModel
from pydantic import BaseModel
from google.auth import default

from app.config import settings
from app.services.storage_service import StorageService
from app.logger import get_logger, time_step
from app.services.model_armor_service import model_armor_service, SanitizationResult

# Module-level logger used across this module (uses shared logging config)
logger = get_logger("VertexAIService")

class ClauseMatch(BaseModel):
    clause_name: str
    value: str
    page_number: int

class VertexAIService:
    def __init__(self, project_id=None, location=None, model_name=None):
        """Initializes the VertexAIService with JSON service account credentials."""
        from app.auth_service import auth_service
        self.project_id = project_id or auth_service.project_id
        self.location = location or os.getenv("VERTEX_LOCATION", "us-central1")
        # Use gemini-2.0-flash-001 for faster responses (same as agent creation)
        self.model_name = model_name or os.getenv("VERTEX_MODEL", "gemini-2.0-flash-001")
        auth_service.initialize_vertexai(location=self.location)
        self.embedding_model = TextEmbeddingModel.from_pretrained("text-embedding-005")

    def extract_relevant_clauses(self, clauses: List[Dict[str, Any]], blocks: List[Dict], page_number: int = 1) -> List[Dict[str, Any]]:
        prompt = self._build_prompt(clauses, blocks, page_number)
        logger.info("[VertexAIService] Prompt sent to Vertex AI (first 1000 chars): %s", prompt[:1000])
        if not self.model_name or self.model_name == "stub":
            logger.warning("[VertexAIService] Model name is not set or is 'stub'. Using stubbed response.")
            if clauses and blocks:
                return [
                    {
                        "clause_name": clauses[0]["name"],
                        "matches": [
                            {"value": "Stub value from Vertex AI", "page_number": page_number}
                        ],
                    }
                ]
            return []

        with time_step(
            "vertexai",
            "extract_relevant_clauses",
            logger=logger,
            extra={"clauses_count": len(clauses or []), "page_number": page_number},
        ):
            try:
                model = GenerativeModel(self.model_name)
                response = model.generate_content(prompt)
                logger.info(
                    "[VertexAIService] Raw LLM response: %s",
                    getattr(response, "text", str(response))[:1000],
                )
                try:
                    raw_text = response.text.strip()
                    if raw_text.startswith("```json"):
                        raw_text = raw_text[len("```json") :].strip()
                    if raw_text.startswith("```"):
                        raw_text = raw_text[len("```") :].strip()
                    if raw_text.endswith("```"):
                        raw_text = raw_text[:-3].strip()
                    matches = json.loads(raw_text)
                    # Aggregate matches for clauses that appear on multiple pages
                    clause_map = {}
                    for item in matches:
                        try:
                            match = ClauseMatch(**item)

                            if match.clause_name not in clause_map:
                                clause_map[match.clause_name] = {
                                    "clause_name": match.clause_name,
                                    "matches": [
                                        {"value": match.value, "page_number": match.page_number}
                                    ],
                                }
                            else:
                                # Check if this value is already present (avoid exact duplicates)
                                existing_values = [
                                    m["value"]
                                    for m in clause_map[match.clause_name]["matches"]
                                ]
                                if match.value not in existing_values:
                                    # Add as a separate match object
                                    clause_map[match.clause_name]["matches"].append(
                                        {
                                            "value": match.value,
                                            "page_number": match.page_number,
                                        }
                                    )

                            # Sort matches by page number
                            clause_map[match.clause_name]["matches"] = sorted(
                                clause_map[match.clause_name]["matches"],
                                key=lambda x: x["page_number"],
                            )

                        except Exception as e:
                            logger.warning("Invalid ClauseMatch item: %s, error: %s", item, e)

                    aggregated = list(clause_map.values())
                    return aggregated
                except Exception as e:
                    logger.error("Failed to parse LLM response as JSON: %s", e)
                    return []
            except Exception as e:
                logger.error("[VertexAIService] Error calling Vertex AI LLM: %s", e, exc_info=True)
                return []

    async def get_contract_type_suggestions(self) -> List[str]:
        """Get contract type suggestions from AI model"""
        try:
            if not self.model_name or self.model_name == "stub":
                logger.warning("[VertexAIService] Model name is not set or is 'stub'. Using stubbed response.")
                return []
            
            prompt = """
            You are a legal contract expert. Please suggest 10-15 common contract types that businesses and individuals frequently need.
            
            Return ONLY a JSON array of contract type strings, using snake_case format.
            Example: ["service_agreement", "nda", "employment_contract"]
            
            Focus on practical, commonly used contract types in business, employment, real estate, and partnerships.
            """
            
            with time_step("vertexai", "get_contract_type_suggestions", logger=logger):
                model = GenerativeModel(self.model_name)
                response = model.generate_content(prompt)
            
            try:
                raw_text = response.text.strip()
                if raw_text.startswith("```json"):
                    raw_text = raw_text[len("```json"):].strip()
                if raw_text.startswith("```"):
                    raw_text = raw_text[len("```"):].strip()
                if raw_text.endswith("```"):
                    raw_text = raw_text[:-3].strip()
                
                contract_types = json.loads(raw_text)
                if isinstance(contract_types, list):
                    return contract_types
                else:
                    logger.warning(f"Unexpected response format from AI: {contract_types}")
                    return []
                    
            except Exception as e:
                logger.error(f"Failed to parse AI contract type suggestions: {e}")
                return []
                
        except Exception as e:
            logger.error(f"Failed to get contract type suggestions from AI: {e}")
            return []

    async def generate_contract_template(self, prompt: str) -> Dict[str, Any]:
        """Generate a contract template using AI"""
        try:
            if not self.model_name or self.model_name == "stub":
                logger.warning("[VertexAIService] Model name is not set or is 'stub'. Using stubbed response.")
                return None
            
            with time_step("vertexai", "generate_contract_template", logger=logger):
                model = GenerativeModel(self.model_name)
                response = model.generate_content(prompt)
            
            try:
                raw_text = response.text.strip()
                if raw_text.startswith("```json"):
                    raw_text = raw_text[len("```json"):].strip()
                if raw_text.startswith("```"):
                    raw_text = raw_text[len("```"):].strip()
                if raw_text.endswith("```"):
                    raw_text = raw_text[:-3].strip()
                
                template = json.loads(raw_text)
                if isinstance(template, dict):
                    return template
                else:
                    logger.warning(f"Unexpected template format from AI: {template}")
                    return None
                    
            except Exception as e:
                logger.error(f"Failed to parse AI contract template: {e}")
                return None
                
        except Exception as e:
            logger.error(f"Failed to generate contract template from AI: {e}")
            return None

    def _build_prompt(self, clauses, blocks, page_number):
        clause_names = ", ".join([c["name"] for c in clauses if c])
        
        # Extract text from blocks for this single page
        block_texts = []
        if blocks and isinstance(blocks, list) and isinstance(blocks[0], dict):
            # Extract text from blocks
            for block in blocks:
                if isinstance(block, dict):
                    if 'textBlock' in block and isinstance(block['textBlock'], dict) and 'text' in block['textBlock']:
                        block_texts.append(block['textBlock']['text'])
                    elif 'text' in block:
                        block_texts.append(block['text'])
                    else:
                        block_texts.append(str(block))
                else:
                    block_texts.append(str(block))
        else:
            block_texts = [str(block) for block in blocks] if blocks else []
        
        page_text = "\n".join(block_texts)
        doc_text = f"=== PAGE {page_number} ===\n{page_text}"
        
        prompt = f"""You are a contract clause extraction assistant. Extract only the following clauses: {clause_names}.

CRITICAL EXTRACTION RULES:
1. For each clause, return a JSON object: {{"clause_name": string, "value": string, "page_number": integer}}
2. Return a JSON array of objects, one for each clause found. If a clause is not found, omit it from the array.
3. EXTRACT ONLY THE PURE CLAUSE CONTENT:
   - DO NOT include section numbers (e.g., "3. Fees and Payment Terms" → extract only the content after)
   - DO NOT include clause headings or titles in the value
   - DO NOT include "Exhibit A:", "Section X:", or similar prefixes
   - DO NOT include bullet points, dashes, or formatting markers
   - DO include the actual contractual terms, obligations, and conditions
4. MAINTAIN PROPER PUNCTUATION AND SENTENCE STRUCTURE:
   - Preserve periods, commas, and other punctuation
   - Keep sentences properly separated
   - Maintain the original meaning and readability
5. USE CORRECT PAGE NUMBERS:
   - Set page_number to {page_number} (the current page being processed)
6. EXTRACT COMPLETE CLAUSE SECTIONS:
   - If a clause spans multiple sentences or paragraphs, extract them together
   - Don't split related content into separate entries
   - Group related information under the same clause entry

SPECIFIC CLAUSE EXTRACTION GUIDELINES:
- "Payment Terms": Extract payment amounts, schedules, methods, and due dates
- "Confidentiality and Data Protection": Extract confidentiality obligations, data security requirements, and client contact information
- "Termination and Dispute Resolution": Extract termination conditions, dispute processes, and liability limitations

EXAMPLES OF WHAT TO EXTRACT:
- Instead of "3. Fees and Payment Terms\n(a) Monthly fees as per Service Order" → extract "Monthly fees as per Service Order."
- Instead of "Definitions:\n\"Affiliate\" means..." → extract "\"Affiliate\" means an entity controlling, controlled by, or under common control with a Party."
- Instead of "Exhibit A: Service Order\nPartner: AlphaPay..." → extract "Partner: AlphaPay Solutions. Billing Contact: John Doe. Billing Address: 123 Business Rd, Silicon City, CA 94016. Country: USA."

Document text:
{doc_text}

Return only valid JSON array:"""
        return prompt

    # def _call_vertex_llm(self, prompt):
    #     # Example for text-bison model
    #     prediction = aiplatform.TextGenerationModel(self.model_name).predict(prompt)
    #     return prediction.text

    # def _parse_llm_response(self, response):
    #     # Implement parsing logic based on your prompt/response format
    #     return []

    def upload_clause_extraction_results(self, matched_clauses: List[Dict[str, Any]], contract_id: str = None) -> Dict[str, Any]:
        """Upload final aggregated clause extraction results to GCS"""
        try:
            with time_step(
                "gcs",
                "upload_clause_extraction_results",
                logger=logger,
                extra={
                    "contract_id": contract_id,
                    "total_matches": len(matched_clauses or []),
                },
            ):
                # Prepare the upload data
                upload_data = {
                    "contract_id": contract_id,
                    "extraction_timestamp": datetime.now().isoformat(),
                    "total_matches": len(matched_clauses),
                    "matched_clauses": matched_clauses,
                }

                # Upload to GCS
                storage_service = StorageService()
                filename = (
                    f"{contract_id}_clause_extraction_results.json"
                    if contract_id
                    else f"{uuid.uuid4()}_clause_extraction_results.json"
                )
                blob_path = f"clause_extraction/{filename}"

                bucket_name = settings.CLAUSE_EXTRACTION_BUCKET
                bucket = storage_service.client.bucket(bucket_name)
                blob = bucket.blob(blob_path)

                # Upload JSON data
                blob.upload_from_string(
                    json.dumps(upload_data, indent=2),
                    content_type="application/json",
                )

                gcs_uri = f"gs://{bucket_name}/{blob_path}"
                logger.info("[VertexAIService] Uploaded clause extraction results to: %s", gcs_uri)

                return {
                    "success": True,
                    "gcs_uri": gcs_uri,
                    "total_matches": len(matched_clauses),
                }

        except Exception as e:
            logger.error("[VertexAIService] Error uploading clause extraction results: %s", e, exc_info=True)
            return {
                "success": False,
                "error": str(e),
            }

    def generate_text(
        self, 
        prompt: str, 
        system_instruction: str = None,
        temperature: float = 0.7,
        max_output_tokens: int = 1024,
        use_fast_model: bool = True,
        skip_model_armor: bool = False
    ) -> str:
        """Generate text using Vertex AI LLM with optimized settings for low latency.
        
        Args:
            prompt: The user prompt
            system_instruction: Optional system instruction for the model
            temperature: Controls randomness (0.0-1.0)
            max_output_tokens: Maximum tokens in response
            use_fast_model: If True, uses gemini-1.5-flash for faster responses
            skip_model_armor: If True, skip Model Armor sanitization (for internal/trusted prompts)
        """
        try:
            if not self.model_name or self.model_name == "stub":
                logger.warning("[VertexAIService] Model name is not set or is 'stub'. Using stubbed response.")
                return "Stub response from Vertex AI"

            # Model Armor: Sanitize user prompt before sending to LLM
            if not skip_model_armor:
                logger.info("[ModelArmor] 🛡️ Scanning prompt before LLM call (first 100 chars): %s...", prompt[:100] if len(prompt) > 100 else prompt)
                armor_result = model_armor_service.sanitize_user_prompt(prompt)
                if not armor_result.is_safe:
                    logger.warning("[ModelArmor] ❌ BLOCKED - Threats detected: %s", armor_result.threats_detected)
                    return f"Request blocked by security policy. Detected threats: {list(armor_result.threats_detected.keys()) if armor_result.threats_detected else ['unknown']}"
                if armor_result.result == SanitizationResult.WARNING:
                    logger.warning("[ModelArmor] ⚠️ WARNING - Threats detected but allowed: %s", armor_result.threats_detected)
                else:
                    logger.info("[ModelArmor] ✅ PASSED - Prompt is safe, proceeding to LLM")

            # Use gemini-2.0-flash-001 for both fast and quality responses
            model_to_use = "gemini-2.0-flash-001"
            
            with time_step("vertexai", "generate_text", logger=logger):
                from vertexai.generative_models import GenerationConfig
                
                # Create model with system instruction if provided
                if system_instruction:
                    model = GenerativeModel(
                        model_to_use,
                        system_instruction=system_instruction
                    )
                else:
                    model = GenerativeModel(model_to_use)
                
                # Configure generation for speed
                generation_config = GenerationConfig(
                    temperature=temperature,
                    max_output_tokens=max_output_tokens,
                    top_p=0.95,
                    top_k=40,
                )
                
                response = model.generate_content(
                    prompt,
                    generation_config=generation_config
                )

            response_text = ""
            if hasattr(response, "text"):
                response_text = response.text.strip()
            else:
                response_text = str(response)

            # Model Armor: Optionally sanitize model response (disabled by default for performance)
            # Uncomment below to enable response sanitization
            # if not skip_model_armor:
            #     response_armor = model_armor_service.sanitize_model_response(response_text)
            #     if not response_armor.is_safe:
            #         logger.warning("[VertexAIService] Model Armor blocked response")
            #         return "Response blocked by security policy."

            return response_text

        except Exception as e:
            logger.error("[VertexAIService] Error generating text: %s", e, exc_info=True)
            return f"Error generating text: {str(e)}"

    def generate_embeddings(self, texts: List[str]) -> List[Any]:
        """Generate embeddings for a list of texts using Vertex AI"""
        try:
            logger.info("[VertexAIService] Generating embeddings for %d texts", len(texts))
            with time_step(
                "vertexai",
                "generate_embeddings",
                logger=logger,
                extra={"texts_count": len(texts or [])},
            ):
                embeddings = self.embedding_model.get_embeddings(texts)
            logger.info("[VertexAIService] Successfully generated %d embeddings", len(embeddings))
            return embeddings
        except Exception as e:
            logger.error("[VertexAIService] Error generating embeddings: %s", e, exc_info=True)
            return []

vertexai_service = VertexAIService() 