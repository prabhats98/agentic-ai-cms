# NOTE: FAISS functionality is temporarily disabled until embeddings are properly implemented
# This prevents startup errors related to missing generate_embeddings method
import logging
import json
import numpy as np
# import faiss
faiss = None

from typing import List, Dict, Any, Optional
from app.services.vertexai_service import vertexai_service
from app.services.storage_service import StorageService
from app.crud import get_contract_extracted_clauses, list_contracts
from app.config import settings
from datetime import datetime

logger = logging.getLogger("RAGService")

class RAGService:
    def __init__(self):
        self.global_faiss_index = None
        self.global_clause_metadata = []
        self.storage_service = StorageService()
        self.faiss_bucket = settings.FAISS_UPLOAD_BUCKET
        
        # FAISS initialization disabled for now - will be enabled when embeddings are properly implemented
        # try:
        #     self.load_global_faiss_index()
        # except Exception as e:
        #     logger.warning(f"Could not load global FAISS index during initialization: {e}")
        #     # Don't fail initialization, just log the warning

    def load_global_faiss_index(self) -> bool:
        """Load global FAISS index for all contracts from GCS if present; else start fresh."""
        try:
            bucket = self.storage_service.client.bucket(self.faiss_bucket)
            index_blob = bucket.blob("global_faiss_index/index.faiss")
            metadata_blob = bucket.blob("global_faiss_index/metadata.json")

            if not index_blob.exists() or not metadata_blob.exists():
                logger.info("No existing FAISS index found in GCS; will initialize on first add.")
                self.global_faiss_index = None
                self.global_clause_metadata = []
                return True

            import tempfile, os, json as pyjson
            with tempfile.TemporaryDirectory() as tmpdir:
                index_path = os.path.join(tmpdir, "index.faiss")
                metadata_path = os.path.join(tmpdir, "metadata.json")
                index_blob.download_to_filename(index_path)
                metadata_blob.download_to_filename(metadata_path)
                self.global_faiss_index = faiss.read_index(index_path)
                with open(metadata_path, "r", encoding="utf-8") as f:
                    loaded = pyjson.load(f)
                    # Normalize to a list
                    if isinstance(loaded, list):
                        # Keep only dict entries
                        self.global_clause_metadata = [x for x in loaded if isinstance(x, dict)]
                    elif isinstance(loaded, dict):
                        # Try common keys or fall back to values list
                        self.global_clause_metadata = (
                            loaded.get("metadata")
                            or loaded.get("items")
                            or loaded.get("clauses")
                            or loaded.get("data")
                            or list(loaded.values())
                        )
                        if not isinstance(self.global_clause_metadata, list):
                            self.global_clause_metadata = []
                        else:
                            self.global_clause_metadata = [x for x in self.global_clause_metadata if isinstance(x, dict)]
                    else:
                        self.global_clause_metadata = []

            logger.info("Loaded global FAISS index and metadata from GCS")
            return True
        except Exception as e:
            logger.error(f"Failed to load global FAISS index: {e}")
            self.global_faiss_index = None
            self.global_clause_metadata = []
            return False

    def _create_global_faiss_index(self) -> bool:
        """Create a new empty global FAISS index with a default dimension (reset on first add)."""
        try:
            # We will set the correct dimension when first embeddings are added.
            self.global_faiss_index = None
            self.global_clause_metadata = []
            logger.info("Initialized empty FAISS index (dimension to be set on first add)")
            return True
        except Exception as e:
            logger.error(f"Failed to initialize FAISS index: {e}")
            return False

    def _rebuild_global_faiss_index(self) -> bool:
        """Rebuild global FAISS index from all contracts (simple clear for now)."""
        return self._create_global_faiss_index()

    def _prepare_clause_text(self, clause: Dict[str, Any]) -> str:
        """Prepare clause text for embedding"""
        clause_name = clause.get("clause_name", "Unknown")
        clause_value = clause.get("clause_value", "")
        connector_id = clause.get("connector_id", "")
        
        text = f"Clause: {clause_name}\nValue: {clause_value}"
        if connector_id:
            text += f"\nConnector: {connector_id}"
        
        return text

    def _save_global_faiss_index(self):
        """Save global FAISS index and metadata to GCS."""
        try:
            if self.global_faiss_index is None:
                logger.info("No FAISS index to save yet")
                return
            import tempfile, os, json as pyjson
            bucket = self.storage_service.client.bucket(self.faiss_bucket)
            index_blob = bucket.blob("global_faiss_index/index.faiss")
            metadata_blob = bucket.blob("global_faiss_index/metadata.json")
            with tempfile.TemporaryDirectory() as tmpdir:
                index_path = os.path.join(tmpdir, "index.faiss")
                metadata_path = os.path.join(tmpdir, "metadata.json")
                faiss.write_index(self.global_faiss_index, index_path)
                with open(metadata_path, "w", encoding="utf-8") as f:
                    pyjson.dump(self.global_clause_metadata, f)
                index_blob.upload_from_filename(index_path)
                metadata_blob.upload_from_filename(metadata_path)
            logger.info("Saved global FAISS index and metadata to GCS")
        except Exception as e:
            logger.error(f"Failed to save FAISS index: {e}")
            return

    def search_similar_clauses(self, query: str, top_k: int = 3) -> List[Dict[str, Any]]:
        """Search for similar clauses using semantic search across all contracts - DISABLED FOR NOW"""
        logger.info("FAISS semantic search is disabled - returning empty list")
        return []

    def generate_chat_response(self, query: str, contract_id: str) -> str:
        """Generate a chat response using only the contract's extracted clauses (no FAISS)"""
        try:
            # Get extracted clauses for the specific contract
            contract_clauses = get_contract_extracted_clauses(contract_id)
            if not contract_clauses or not contract_clauses.get("clauses"):
                return "No extracted clauses found for this contract. Please ensure the contract has been processed."
            
            # Prepare context from contract clauses
            context_clauses = []
            for clause in contract_clauses.get("clauses", []):
                context_clauses.append({
                    "clause_name": clause.get("clause_name", "Unknown"),
                    "clause_value": clause.get("clause_value", ""),
                    "connector_id": clause.get("connector_id")
                })
            
            # Prepare context for LLM
            context_text = self._prepare_context(context_clauses)
            
            # Generate response using Vertex AI
            prompt = self._build_chat_prompt(query, context_text, contract_id)
            response = vertexai_service.generate_text(prompt)
            
            return response
            
        except Exception as e:
            logger.error(f"Error generating chat response: {e}")
            return f"I apologize, but I encountered an error while processing your request: {str(e)}"

    def generate_global_chat_response(self, query: str) -> str:
        """Generate a chat response using the global FAISS index context - DISABLED FOR NOW"""
        return "Global chat functionality is temporarily disabled due to FAISS being disabled."

    def _prepare_global_context(self, clauses: List[Dict[str, Any]]) -> str:
        """Prepare context from relevant clauses across all contracts"""
        if not clauses:
            return "No relevant clauses found across all contracts."
        
        context_parts = []
        context_parts.append("=== RELEVANT CLAUSES FROM MULTIPLE CONTRACTS ===")
        
        for i, clause in enumerate(clauses, 1):
            contract_id = clause.get("contract_id", "Unknown")
            contract_name = clause.get("contract_name", "Unknown")
            clause_name = clause.get("clause_name", "Unknown")
            clause_value = clause.get("clause_value", "")
            similarity = clause.get("similarity_score", 0.0)
            
            context_parts.append(f"CLAUSE #{i}")
            context_parts.append(f"Contract: {contract_name}")
            context_parts.append(f"Contract ID: {contract_id}")
            context_parts.append(f"Clause Type: {clause_name}")
            context_parts.append(f"Relevance Score: {similarity:.3f}")
            context_parts.append(f"Clause Content:")
            context_parts.append(f"{clause_value}")
            context_parts.append("---")
        
        return "\n".join(context_parts)

    def _build_global_chat_prompt(self, query: str, context: str) -> str:
        """Production-grade, structured, and concise prompt for global chat."""
        return f"""You are a professional contract analysis assistant. Given the extracted clauses below, answer the user's question in a clear, concise, and structured manner.

Instructions:
- Start with a one-sentence summary if possible.
- Use bullet points for details.
- Keep the answer under 100 words unless more detail is absolutely necessary.
- Use only plain text (no markdown, no asterisks, no bold/italics, no headings).
- If the answer is not available, say 'Not specified in the contract clauses.'
- Be direct, avoid repetition, and focus only on the most relevant information.

Extracted Clauses:
{context}

User Question: {query}

Your concise answer:"""

    def _prepare_context(self, clauses: List[Dict[str, Any]]) -> str:
        """Prepare context from relevant clauses"""
        if not clauses:
            return "No relevant clauses found."
        
        context_parts = []
        context_parts.append("=== RELEVANT CLAUSES FROM CONTRACT ===")
        
        for i, clause in enumerate(clauses, 1):
            clause_name = clause.get("clause_name", "Unknown")
            clause_value = clause.get("clause_value", "")
            similarity = clause.get("similarity_score", 0.0)
            
            context_parts.append(f"CLAUSE #{i}")
            context_parts.append(f"Clause Type: {clause_name}")
            context_parts.append(f"Relevance Score: {similarity:.3f}")
            context_parts.append(f"Clause Content:")
            context_parts.append(f"{clause_value}")
            context_parts.append("---")
        
        return "\n".join(context_parts)

    def _build_chat_prompt(self, query: str, context: str, contract_id: str) -> str:
        """Production-grade, structured, and concise prompt for contract chat."""
        return f"""You are a professional contract analysis assistant. Given the extracted clauses below, answer the user's question in a clear, concise, and structured manner.

Instructions:
- Start with a one-sentence summary if possible.
- Use bullet points for details.
- Keep the answer under 100 words unless more detail is absolutely necessary.
- Use only plain text (no markdown, no asterisks, no bold/italics, no headings).
- If the answer is not available, say 'Not specified in the contract clauses.'
- Be direct, avoid repetition, and focus only on the most relevant information.

Extracted Clauses:
{context}

User Question: {query}

Your concise answer:"""



    def chat_with_contract(self, contract_id: str, query: str) -> Dict[str, Any]:
        """Main chat interface for contract queries (uses only contract's extracted clauses)"""
        try:
            # Check if contract has extracted clauses
            contract_clauses = get_contract_extracted_clauses(contract_id)
            if not contract_clauses or not contract_clauses.get("clauses"):
                return {
                    "success": False,
                    "error": f"No extracted clauses found for contract {contract_id}. Please ensure the contract has been processed through the workflow.",
                    "contract_id": contract_id,
                    "query": query
                }
            
            # Generate response using only the contract's clauses
            response = self.generate_chat_response(query, contract_id)
            
            return {
                "success": True,
                "contract_id": contract_id,
                "query": query,
                "response": response,
                "clauses_used": len(contract_clauses.get("clauses", [])),
                "timestamp": datetime.utcnow().isoformat()
            }
            
        except Exception as e:
            logger.error(f"Error in chat_with_contract: {e}")
            return {
                "success": False,
                "error": str(e),
                "contract_id": contract_id,
                "query": query
            }

    def initialize_global_faiss_index(self) -> Dict[str, Any]:
        """Initialize global FAISS index from all existing contracts with extracted clauses"""
        try:
            logger.info("Initializing global FAISS index from existing contracts...")
            
            # Get all contracts
            contracts = list_contracts()
            logger.info(f"Found {len(contracts)} contracts in system")
            
            if not contracts:
                return {
                    "success": False,
                    "error": "No contracts found in the system. Please upload contracts first.",
                    "contracts_processed": 0,
                    "clauses_added": 0
                }
            
            # Check which contracts have extracted clauses
            contracts_with_clauses = []
            total_clauses = 0
            
            for contract in contracts:
                contract_id = contract.get("id")
                contract_clauses = get_contract_extracted_clauses(contract_id)
                
                if contract_clauses and contract_clauses.get("clauses"):
                    clauses = contract_clauses.get("clauses", [])
                    contracts_with_clauses.append({
                        "contract_id": contract_id,
                        "contract_name": contract.get("name", "Unknown"),
                        "clauses": clauses
                    })
                    total_clauses += len(clauses)
                    logger.info(f"Contract {contract_id} has {len(clauses)} extracted clauses")
                else:
                    logger.info(f"Contract {contract_id} has no extracted clauses")
            
            if not contracts_with_clauses:
                return {
                    "success": False,
                    "error": "No contracts have extracted clauses. Please process contracts through the workflow first.",
                    "contracts_processed": 0,
                    "clauses_added": 0,
                    "total_contracts": len(contracts)
                }
            
            # Create global FAISS index from all available clauses
            all_clauses = []
            for contract_data in contracts_with_clauses:
                for clause in contract_data["clauses"]:
                    clause_data = {
                        "contract_id": contract_data["contract_id"],
                        "contract_name": contract_data["contract_name"],
                        "clause_name": clause.get("clause_name", "Unknown"),
                        "clause_value": clause.get("clause_value", ""),
                        "connector_id": clause.get("connector_id"),
                        "timestamp": datetime.utcnow().isoformat()
                    }
                    all_clauses.append(clause_data)
            
            # Generate embeddings
            clause_texts = [self._prepare_clause_text(clause) for clause in all_clauses]
            embeddings = vertexai_service.generate_embeddings(clause_texts)
            
            if not embeddings:
                logger.error("Failed to generate embeddings for global index")
                return {
                    "success": False,
                    "error": "Failed to generate embeddings for clauses",
                    "contracts_processed": len(contracts_with_clauses),
                    "clauses_added": 0
                }
            
            # Create FAISS index
            embedding_dim = len(embeddings[0].values)
            self.global_faiss_index = faiss.IndexFlatL2(embedding_dim)
            
            # Add embeddings to index
            embeddings_array = np.array([emb.values for emb in embeddings], dtype=np.float32)
            self.global_faiss_index.add(embeddings_array)
            
            # Store metadata
            self.global_clause_metadata = all_clauses
            
            # Save to GCS
            self._save_global_faiss_index()
            
            logger.info(f"Successfully initialized global FAISS index with {len(all_clauses)} clauses from {len(contracts_with_clauses)} contracts")
            
            return {
                "success": True,
                "message": f"Global FAISS index initialized successfully",
                "contracts_processed": len(contracts_with_clauses),
                "clauses_added": len(all_clauses),
                "total_contracts": len(contracts),
                "index_size": self.global_faiss_index.ntotal,
                "timestamp": datetime.utcnow().isoformat()
            }
            
        except Exception as e:
            logger.error(f"Error initializing global FAISS index: {e}")
            return {
                "success": False,
                "error": f"Failed to initialize global FAISS index: {str(e)}",
                "contracts_processed": 0,
                "clauses_added": 0
            }

    def global_chat(self, query: str) -> Dict[str, Any]:
        """Global chat interface that uses FAISS index context across all contracts"""
        try:
            # Always ensure global FAISS index is loaded
            if self.global_faiss_index is None:
                if not self.load_global_faiss_index():
                    # Try to initialize the index from existing contracts
                    init_result = self.initialize_global_faiss_index()
                    if not init_result.get("success"):
                        return {
                            "success": False,
                            "error": init_result.get("error", "No global FAISS index found and initialization failed."),
                            "query": query,
                            "suggestion": "Please upload contracts and ensure they are processed through the workflow to create the global FAISS index.",
                            "initialization_attempted": True,
                            "contracts_available": init_result.get("total_contracts", 0),
                            "contracts_with_clauses": init_result.get("contracts_processed", 0)
                        }
                    else:
                        logger.info("Successfully initialized global FAISS index from existing contracts")
            
            # Ensure we have clauses to work with
            if not self.global_clause_metadata:
                return {
                    "success": False,
                    "error": "No clauses available in global FAISS index",
                    "query": query,
                    "suggestion": "Please ensure contracts have been processed and clauses have been extracted."
                }
            
            # Search for relevant clauses across all contracts
            relevant_clauses = self.search_similar_clauses(query, top_k=5)
            
            # Generate response using global context
            response = self.generate_global_chat_response(query)
            
            return {
                "success": True,
                "query": query,
                "response": response,
                "relevant_clauses": relevant_clauses,
                "total_clauses_searched": len(self.global_clause_metadata),
                "clauses_used": len(relevant_clauses),
                "timestamp": datetime.utcnow().isoformat()
            }
            
        except Exception as e:
            logger.error(f"Error in global_chat: {e}")
            return {
                "success": False,
                "error": str(e),
                "query": query
            }

    def get_contract_summary(self, contract_id: str) -> Dict[str, Any]:
        """Get a summary of available clauses for a contract"""
        try:
            # Get contract clauses
            contract_clauses = get_contract_extracted_clauses(contract_id)
            if not contract_clauses or not contract_clauses.get("clauses"):
                return {
                    "success": False,
                    "error": f"No extracted clauses found for contract {contract_id}"
                }
            
            clauses = contract_clauses.get("clauses", [])
            
            # Get unique clause types
            clause_types = {}
            for clause in clauses:
                clause_name = clause.get("clause_name", "Unknown")
                if clause_name not in clause_types:
                    clause_types[clause_name] = {
                        "count": 1,
                        "example_value": clause.get("clause_value", "")[:100] + "..." if clause.get("clause_value") else ""
                    }
                else:
                    clause_types[clause_name]["count"] += 1
            
            return {
                "success": True,
                "contract_id": contract_id,
                "total_clauses": len(clauses),
                "clause_types": clause_types,
                "contract_name": contract_clauses.get("contract_name", "Unknown")
            }
            
        except Exception as e:
            logger.error(f"Error getting contract summary: {e}")
            return {
                "success": False,
                "error": str(e),
                "contract_id": contract_id
            }

    def add_contract_to_global_index(self, contract_id: str) -> bool:
        """Add a contract's clauses to the global FAISS index"""
        try:
            # Get contract clauses
            contract_clauses = get_contract_extracted_clauses(contract_id)
            if not contract_clauses or not contract_clauses.get("clauses"):
                logger.warning(f"No clauses found for contract {contract_id}")
                return False
            
            # Load global FAISS index if not loaded
            if self.global_faiss_index is None:
                if not self.load_global_faiss_index():
                    logger.error("Failed to load global FAISS index")
                    return False
            
            # Prepare new clauses for the contract
            new_clauses = []
            for clause in contract_clauses.get("clauses", []):
                clause_data = {
                    "contract_id": contract_id,
                    "contract_name": contract_clauses.get("contract_name", "Unknown"),
                    "clause_name": clause.get("clause_name", "Unknown"),
                    "clause_value": clause.get("clause_value", ""),
                    "connector_id": clause.get("connector_id"),
                    "timestamp": datetime.utcnow().isoformat()
                }
                new_clauses.append(clause_data)
            
            if not new_clauses:
                logger.warning(f"No valid clauses found for contract {contract_id}")
                return False
            
            # Generate embeddings for new clauses
            clause_texts = [self._prepare_clause_text(clause) for clause in new_clauses]
            embeddings = vertexai_service.generate_embeddings(clause_texts)
            
            if not embeddings:
                logger.error("Failed to generate embeddings for new clauses")
                return False
            
            # Add embeddings to global FAISS index
            embeddings_array = np.array([emb.values for emb in embeddings], dtype=np.float32)
            # Initialize index if needed with correct dimension
            if self.global_faiss_index is None:
                dim = embeddings_array.shape[1]
                self.global_faiss_index = faiss.IndexFlatL2(dim)
                logger.info(f"Initialized FAISS index with dimension {dim}")
            self.global_faiss_index.add(embeddings_array)
            
            # Add metadata to global clause metadata (normalize to list)
            if not isinstance(self.global_clause_metadata, list):
                logger.warning("Metadata store was not a list; reinitializing to empty list")
                self.global_clause_metadata = []
            self.global_clause_metadata.extend(new_clauses)
            
            # Save updated global FAISS index
            self._save_global_faiss_index()
            
            logger.info(f"Added {len(new_clauses)} clauses from contract {contract_id} to global FAISS index")
            return True
            
        except Exception as e:
            logger.error(f"Error adding contract {contract_id} to global FAISS index: {e}")
            return False

    def get_global_index_stats(self) -> Dict[str, Any]:
        """Get statistics about the global FAISS index"""
        try:
            if self.global_faiss_index is None:
                if not self.load_global_faiss_index():
                    return {
                        "success": False,
                        "error": "Failed to load global FAISS index"
                    }
            
            # Count clauses by contract
            contract_counts = {}
            for clause in self.global_clause_metadata:
                if isinstance(clause, dict):
                    contract_id = clause.get("contract_id", "Unknown")
                    contract_counts[contract_id] = contract_counts.get(contract_id, 0) + 1
            
            return {
                "success": True,
                "total_clauses": len(self.global_clause_metadata),
                "total_contracts": len(contract_counts),
                "index_size": self.global_faiss_index.ntotal if self.global_faiss_index else 0,
                "contract_counts": contract_counts,
                "last_updated": datetime.utcnow().isoformat()
            }
            
        except Exception as e:
            logger.error(f"Error getting global index stats: {e}")
            return {
                "success": False,
                "error": str(e)
            }

    def clear_and_recreate_global_faiss_index(self) -> Dict[str, Any]:
        """Clear existing global FAISS index and recreate it from contracts"""
        try:
            logger.info("Clearing and recreating global FAISS index...")
            
            # Clear existing index
            self.global_faiss_index = None
            self.global_clause_metadata = []
            
            # Try to delete existing files from GCS
            try:
                bucket = self.storage_service.client.bucket(self.faiss_bucket)
                index_blob = bucket.blob("global_faiss_index/index.faiss")
                metadata_blob = bucket.blob("global_faiss_index/metadata.json")
                
                if index_blob.exists():
                    index_blob.delete()
                    logger.info("Deleted existing FAISS index file")
                
                if metadata_blob.exists():
                    metadata_blob.delete()
                    logger.info("Deleted existing metadata file")
                    
            except Exception as delete_error:
                logger.warning(f"Could not delete existing files: {delete_error}")
            
            # Create new index
            success = self._create_global_faiss_index()
            
            if success:
                return {
                    "success": True,
                    "message": "Global FAISS index cleared and recreated successfully",
                    "clauses_added": len(self.global_clause_metadata),
                    "index_size": self.global_faiss_index.ntotal if self.global_faiss_index else 0,
                    "timestamp": datetime.utcnow().isoformat()
                }
            else:
                return {
                    "success": False,
                    "error": "Failed to recreate global FAISS index",
                    "timestamp": datetime.utcnow().isoformat()
                }
                
        except Exception as e:
            logger.error(f"Error clearing and recreating global FAISS index: {e}")
            return {
                "success": False,
                "error": f"Failed to clear and recreate global FAISS index: {str(e)}",
                "timestamp": datetime.utcnow().isoformat()
            }

    def force_recreate_faiss_index(self) -> Dict[str, Any]:
        """Force recreate the global FAISS index by clearing corrupted files"""
        try:
            logger.info("Force recreating global FAISS index...")
            
            # Clear existing index in memory
            self.global_faiss_index = None
            self.global_clause_metadata = []
            
            # Delete corrupted files from GCS
            bucket = self.storage_service.client.bucket(self.faiss_bucket)
            index_blob = bucket.blob("global_faiss_index/index.faiss")
            metadata_blob = bucket.blob("global_faiss_index/metadata.json")
            
            deleted_files = []
            if index_blob.exists():
                index_blob.delete()
                deleted_files.append("index.faiss")
                logger.info("Deleted corrupted FAISS index file")
            
            if metadata_blob.exists():
                metadata_blob.delete()
                deleted_files.append("metadata.json")
                logger.info("Deleted corrupted metadata file")
            
            # Create new index
            success = self._create_global_faiss_index()
            
            if success:
                return {
                    "success": True,
                    "message": "Global FAISS index force recreated successfully",
                    "deleted_files": deleted_files,
                    "clauses_added": len(self.global_clause_metadata),
                    "index_size": self.global_faiss_index.ntotal if self.global_faiss_index else 0,
                    "timestamp": datetime.utcnow().isoformat()
                }
            else:
                return {
                    "success": False,
                    "error": "Failed to recreate global FAISS index",
                    "deleted_files": deleted_files,
                    "timestamp": datetime.utcnow().isoformat()
                }
                
        except Exception as e:
            logger.error(f"Error force recreating global FAISS index: {e}")
            return {
                "success": False,
                "error": f"Failed to force recreate global FAISS index: {str(e)}",
                "timestamp": datetime.utcnow().isoformat()
            }

# Global instance
rag_service = RAGService() 