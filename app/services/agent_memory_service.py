"""
Agent Memory Service - Short-term and Long-term Memory Management (GCS-based)

This service provides:
- Short-term memory: User-wide, stored in GCS, expires after 1 day
- Long-term memory: Persistent storage in GCS, never expires
- Session history: Track all sessions for reopening
- Memory retrieval and search capabilities
- Memory consolidation (moving important short-term to long-term)

ALL DATA IS STORED IN GCS - No in-memory storage.
"""

import os
import json
import hashlib
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional
from uuid import uuid4
from google.cloud import storage
from app.logger import get_logger
from app.config import settings

logger = get_logger("agent_memory_service")

# GCS bucket for memory storage - use RAW_BUCKET as fallback
MEMORY_BUCKET = os.getenv("MEMORY_BUCKET", os.getenv("RAW_BUCKET", "contract-raw-bucket-upload"))


class MemoryEntry:
    """Represents a single memory entry."""
    
    # Short-term memory expires after 1 day
    SHORT_TERM_EXPIRY_HOURS = 24
    
    def __init__(
        self,
        content: str,
        memory_type: str = "short_term",  # "short_term" or "long_term"
        metadata: Optional[Dict[str, Any]] = None,
        memory_id: Optional[str] = None,
        created_at: Optional[str] = None,
        importance: float = 0.5,  # 0.0 to 1.0
        tags: Optional[List[str]] = None,
        expires_at: Optional[str] = None,
    ):
        self.memory_id = memory_id or str(uuid4())
        self.content = content
        self.memory_type = memory_type
        self.metadata = metadata or {}
        self.created_at = created_at or datetime.utcnow().isoformat()
        self.importance = importance
        self.tags = tags or []
        self.access_count = 0
        self.last_accessed = self.created_at
        
        # Set expiration for short-term memories (1 day)
        if memory_type == "short_term" and not expires_at:
            expiry_time = datetime.utcnow() + timedelta(hours=self.SHORT_TERM_EXPIRY_HOURS)
            self.expires_at = expiry_time.isoformat()
        else:
            self.expires_at = expires_at  # Long-term memories don't expire
    
    def is_expired(self) -> bool:
        """Check if the memory has expired."""
        if self.memory_type == "long_term":
            return False  # Long-term memories never expire
        if not self.expires_at:
            return False
        try:
            expiry = datetime.fromisoformat(self.expires_at.replace('Z', '+00:00'))
            return datetime.utcnow() > expiry.replace(tzinfo=None)
        except:
            return False
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "memory_id": self.memory_id,
            "content": self.content,
            "memory_type": self.memory_type,
            "metadata": self.metadata,
            "created_at": self.created_at,
            "importance": self.importance,
            "tags": self.tags,
            "expires_at": self.expires_at,
            "is_expired": self.is_expired(),
            "access_count": self.access_count,
            "last_accessed": self.last_accessed,
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "MemoryEntry":
        entry = cls(
            content=data.get("content", ""),
            memory_type=data.get("memory_type", "short_term"),
            metadata=data.get("metadata", {}),
            expires_at=data.get("expires_at"),
            memory_id=data.get("memory_id"),
            created_at=data.get("created_at"),
            importance=data.get("importance", 0.5),
            tags=data.get("tags", []),
        )
        entry.access_count = data.get("access_count", 0)
        entry.last_accessed = data.get("last_accessed", entry.created_at)
        return entry


class AgentMemoryService:
    """
    Service for managing agent memory (short-term and long-term).
    
    ALL DATA IS STORED IN GCS:
    - Short-term memory: User-wide (not session-wise), expires after 1 day
    - Long-term memory: Persistent, never expires
    - Session history: Track all sessions for reopening
    """
    
    def __init__(self):
        self._storage_client = None
        self._bucket = None
        self._initialized = False
    
    def _ensure_initialized(self):
        """Lazy initialization of GCS client."""
        if self._initialized:
            return
        
        try:
            self._storage_client = storage.Client()
            # Try primary bucket first, then fallback
            try:
                self._bucket = self._storage_client.get_bucket(MEMORY_BUCKET)
            except Exception:
                # Try RAW_BUCKET as fallback
                fallback = os.getenv("RAW_BUCKET", "contract-raw-bucket-upload")
                logger.warning(f"Memory bucket {MEMORY_BUCKET} not found, using fallback: {fallback}")
                self._bucket = self._storage_client.get_bucket(fallback)
            self._initialized = True
            logger.info(f"Memory service initialized with bucket: {self._bucket.name}")
        except Exception as e:
            logger.error(f"Failed to initialize GCS for memory service: {e}")
            self._initialized = False
    
    def _get_gcs_path(self, user_id: str, path_type: str, session_id: Optional[str] = None) -> str:
        """Generate GCS path for memory storage."""
        base = f"agent_memories/{user_id}"
        if path_type == "short_term":
            return f"{base}/short_term.json"  # User-wide, not session-wise
        elif path_type == "long_term":
            return f"{base}/long_term.json"
        elif path_type == "sessions":
            return f"{base}/sessions.json"
        elif path_type == "session_data" and session_id:
            return f"{base}/sessions/{session_id}.json"
        return f"{base}/{path_type}.json"
    
    # ==================== Short-Term Memory (GCS, User-wide) ====================
    
    def _load_short_term_memories(self, user_id: str) -> List[MemoryEntry]:
        """Load short-term memories from GCS (user-wide)."""
        self._ensure_initialized()
        if not self._bucket:
            return []
        
        try:
            gcs_path = self._get_gcs_path(user_id, "short_term")
            blob = self._bucket.blob(gcs_path)
            
            if not blob.exists():
                return []
            
            content = blob.download_as_text()
            data = json.loads(content)
            
            memories = [MemoryEntry.from_dict(m) for m in data.get("memories", [])]
            # Filter out expired memories
            memories = [m for m in memories if not m.is_expired()]
            return memories
        except Exception as e:
            logger.error(f"Failed to load short-term memories: {e}")
            return []
    
    def _save_short_term_memories(self, user_id: str, memories: List[MemoryEntry]) -> bool:
        """Save short-term memories to GCS (user-wide)."""
        self._ensure_initialized()
        if not self._bucket:
            return False
        
        try:
            gcs_path = self._get_gcs_path(user_id, "short_term")
            blob = self._bucket.blob(gcs_path)
            
            data = {
                "user_id": user_id,
                "updated_at": datetime.utcnow().isoformat(),
                "memories": [m.to_dict() for m in memories],
            }
            
            blob.upload_from_string(
                json.dumps(data, indent=2),
                content_type="application/json"
            )
            return True
        except Exception as e:
            logger.error(f"Failed to save short-term memories: {e}")
            return False
    
    def add_short_term_memory(
        self,
        user_id: str,
        session_id: str,
        content: str,
        metadata: Optional[Dict[str, Any]] = None,
        importance: float = 0.5,
        tags: Optional[List[str]] = None,
    ) -> MemoryEntry:
        """Add a short-term memory entry for a user (user-wide, stored in GCS)."""
        self._ensure_initialized()
        
        # Include session_id in metadata for tracking
        entry_metadata = metadata or {}
        entry_metadata["session_id"] = session_id
        
        entry = MemoryEntry(
            content=content,
            memory_type="short_term",
            metadata=entry_metadata,
            importance=importance,
            tags=tags,
        )
        
        # Load existing memories, add new one, save back to GCS
        memories = self._load_short_term_memories(user_id)
        memories.append(entry)
        
        # Keep only last 100 memories
        if len(memories) > 100:
            memories = memories[-100:]
        
        saved = self._save_short_term_memories(user_id, memories)
        logger.info(f"[Memory] Added short-term memory for user {user_id}, saved={saved}, importance={importance}")
        
        # Auto-promote high-importance memories to long-term
        if importance >= 0.7:
            long_term_entry = self.add_long_term_memory(
                user_id=user_id,
                content=content,
                metadata=entry_metadata,
                importance=importance,
                tags=tags,
                session_id=session_id,
            )
            logger.info(f"[Memory] Auto-promoted to long-term: {long_term_entry.memory_id}")
        
        return entry
    
    def get_short_term_memories(
        self,
        user_id: str,
        session_id: Optional[str] = None,
        limit: int = 20,
    ) -> List[MemoryEntry]:
        """Get short-term memories for a user (user-wide, filters out expired ones)."""
        memories = self._load_short_term_memories(user_id)
        
        # Optionally filter by session_id
        if session_id:
            memories = [m for m in memories if m.metadata.get("session_id") == session_id]
        
        # Return most recent memories
        return memories[-limit:]
    
    def clear_short_term_memory(self, user_id: str, session_id: Optional[str] = None) -> bool:
        """Clear short-term memory for a user (or specific session)."""
        self._ensure_initialized()
        
        if session_id:
            # Clear only memories for this session
            memories = self._load_short_term_memories(user_id)
            memories = [m for m in memories if m.metadata.get("session_id") != session_id]
            return self._save_short_term_memories(user_id, memories)
        else:
            # Clear all short-term memories
            if not self._bucket:
                return False
            try:
                gcs_path = self._get_gcs_path(user_id, "short_term")
                blob = self._bucket.blob(gcs_path)
                if blob.exists():
                    blob.delete()
                logger.info(f"Cleared short-term memory for user {user_id}")
                return True
            except Exception as e:
                logger.error(f"Failed to clear short-term memory: {e}")
                return False
    
    # ==================== Long-Term Memory (GCS, Persistent) ====================
    
    def _load_long_term_memories(self, user_id: str) -> List[MemoryEntry]:
        """Load long-term memories from GCS."""
        self._ensure_initialized()
        if not self._bucket:
            return []
        
        try:
            gcs_path = self._get_gcs_path(user_id, "long_term")
            blob = self._bucket.blob(gcs_path)
            
            if not blob.exists():
                return []
            
            content = blob.download_as_text()
            data = json.loads(content)
            
            return [MemoryEntry.from_dict(m) for m in data.get("memories", [])]
        except Exception as e:
            logger.error(f"Failed to load long-term memories: {e}")
            return []
    
    def _save_long_term_memories(self, user_id: str, memories: List[MemoryEntry]) -> bool:
        """Save long-term memories to GCS."""
        self._ensure_initialized()
        if not self._bucket:
            return False
        
        try:
            gcs_path = self._get_gcs_path(user_id, "long_term")
            blob = self._bucket.blob(gcs_path)
            
            data = {
                "user_id": user_id,
                "updated_at": datetime.utcnow().isoformat(),
                "memories": [m.to_dict() for m in memories],
            }
            
            blob.upload_from_string(
                json.dumps(data, indent=2),
                content_type="application/json"
            )
            
            logger.debug(f"Saved {len(memories)} long-term memories for user {user_id}")
            return True
        except Exception as e:
            logger.error(f"Failed to save long-term memories: {e}")
            return False
    
    def add_long_term_memory(
        self,
        user_id: str,
        content: str,
        metadata: Optional[Dict[str, Any]] = None,
        importance: float = 0.7,
        tags: Optional[List[str]] = None,
        session_id: Optional[str] = None,
    ) -> MemoryEntry:
        """Add a long-term memory entry for a user (persistent, never expires)."""
        self._ensure_initialized()
        
        # Include session_id in metadata for tracking
        entry_metadata = metadata or {}
        if session_id:
            entry_metadata["session_id"] = session_id
        
        entry = MemoryEntry(
            content=content,
            memory_type="long_term",
            metadata=entry_metadata,
            importance=importance,
            tags=tags,
        )
        
        # Load existing memories, add new one, save back to GCS
        memories = self._load_long_term_memories(user_id)
        memories.append(entry)
        
        self._save_long_term_memories(user_id, memories)
        
        logger.info(f"Added long-term memory for user {user_id}")
        return entry
    
    def get_long_term_memories(
        self,
        user_id: str,
        session_id: Optional[str] = None,
        limit: int = 50,
        tags: Optional[List[str]] = None,
        min_importance: float = 0.0,
    ) -> List[MemoryEntry]:
        """Get long-term memories for a user."""
        memories = self._load_long_term_memories(user_id)
        
        # Optionally filter by session_id
        if session_id:
            memories = [m for m in memories if m.metadata.get("session_id") == session_id]
        
        # Filter by tags if provided
        if tags:
            memories = [m for m in memories if any(t in m.tags for t in tags)]
        
        # Filter by importance
        memories = [m for m in memories if m.importance >= min_importance]
        
        # Sort by importance and recency
        memories.sort(key=lambda m: (m.importance, m.created_at), reverse=True)
        
        return memories[:limit]
    
    def delete_long_term_memory(
        self,
        user_id: str,
        memory_id: str,
        session_id: Optional[str] = None,
    ) -> bool:
        """Delete a specific long-term memory."""
        self._ensure_initialized()
        
        memories = self._load_long_term_memories(user_id)
        original_count = len(memories)
        memories = [m for m in memories if m.memory_id != memory_id]
        
        if len(memories) < original_count:
            self._save_long_term_memories(user_id, memories)
            logger.info(f"Deleted memory {memory_id} for user {user_id}")
            return True
        
        return False
    
    # ==================== Session History (for reopening sessions) ====================
    
    def _save_session_history(self, user_id: str, session_id: str, content: str) -> bool:
        """Save session to history for later reopening."""
        self._ensure_initialized()
        if not self._bucket:
            return False
        
        try:
            # Load existing sessions
            sessions = self._load_session_history(user_id)
            
            # Check if session already exists
            existing = next((s for s in sessions if s.get("session_id") == session_id), None)
            
            if existing:
                # Update existing session
                existing["last_activity"] = datetime.utcnow().isoformat()
                existing["message_count"] = existing.get("message_count", 0) + 1
                existing["last_message"] = content[:100] if content else ""
            else:
                # Add new session
                sessions.append({
                    "session_id": session_id,
                    "created_at": datetime.utcnow().isoformat(),
                    "last_activity": datetime.utcnow().isoformat(),
                    "message_count": 1,
                    "last_message": content[:100] if content else "",
                    "title": content[:50] if content else f"Session {session_id[:8]}",
                })
            
            # Keep only last 50 sessions
            sessions = sorted(sessions, key=lambda s: s.get("last_activity", ""), reverse=True)[:50]
            
            # Save to GCS
            gcs_path = self._get_gcs_path(user_id, "sessions")
            blob = self._bucket.blob(gcs_path)
            
            data = {
                "user_id": user_id,
                "updated_at": datetime.utcnow().isoformat(),
                "sessions": sessions,
            }
            
            blob.upload_from_string(
                json.dumps(data, indent=2),
                content_type="application/json"
            )
            return True
        except Exception as e:
            logger.error(f"Failed to save session history: {e}")
            return False
    
    def _load_session_history(self, user_id: str) -> List[Dict[str, Any]]:
        """Load session history from GCS."""
        self._ensure_initialized()
        if not self._bucket:
            return []
        
        try:
            gcs_path = self._get_gcs_path(user_id, "sessions")
            blob = self._bucket.blob(gcs_path)
            
            if not blob.exists():
                return []
            
            content = blob.download_as_text()
            data = json.loads(content)
            return data.get("sessions", [])
        except Exception as e:
            logger.error(f"Failed to load session history: {e}")
            return []
    
    def get_session_history(self, user_id: str, limit: int = 20) -> List[Dict[str, Any]]:
        """Get session history for a user (for reopening sessions)."""
        sessions = self._load_session_history(user_id)
        # Sort by last activity, most recent first
        sessions = sorted(sessions, key=lambda s: s.get("last_activity", ""), reverse=True)
        return sessions[:limit]
    
    def save_session_data(
        self,
        user_id: str,
        session_id: str,
        messages: List[Dict[str, str]],
        code: Optional[str] = None,
        plan: Optional[Dict[str, Any]] = None,
    ) -> bool:
        """Save full session data for reopening later."""
        self._ensure_initialized()
        if not self._bucket:
            return False
        
        try:
            gcs_path = self._get_gcs_path(user_id, "session_data", session_id)
            blob = self._bucket.blob(gcs_path)
            
            data = {
                "user_id": user_id,
                "session_id": session_id,
                "updated_at": datetime.utcnow().isoformat(),
                "messages": messages,
                "code": code,
                "plan": plan,
            }
            
            blob.upload_from_string(
                json.dumps(data, indent=2),
                content_type="application/json"
            )
            
            logger.info(f"Saved session data for user {user_id}, session {session_id}")
            return True
        except Exception as e:
            logger.error(f"Failed to save session data: {e}")
            return False
    
    def load_session_data(self, user_id: str, session_id: str) -> Optional[Dict[str, Any]]:
        """Load full session data for reopening."""
        self._ensure_initialized()
        if not self._bucket:
            return None
        
        try:
            gcs_path = self._get_gcs_path(user_id, "session_data", session_id)
            blob = self._bucket.blob(gcs_path)
            
            if not blob.exists():
                return None
            
            content = blob.download_as_text()
            return json.loads(content)
        except Exception as e:
            logger.error(f"Failed to load session data: {e}")
            return None
    
    # ==================== Memory Consolidation ====================
    
    def consolidate_session(
        self,
        user_id: str,
        session_id: str,
        summary: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Consolidate all important memories from a session to long-term storage.
        Called when a session ends.
        """
        self._ensure_initialized()
        
        short_term = self.get_short_term_memories(user_id, session_id, limit=100)
        
        consolidated_count = 0
        for memory in short_term:
            if memory.importance >= 0.5:
                self.add_long_term_memory(
                    user_id=user_id,
                    content=memory.content,
                    metadata=memory.metadata,
                    importance=memory.importance,
                    tags=memory.tags,
                    session_id=session_id,
                )
                consolidated_count += 1
        
        # Add session summary if provided
        if summary:
            self.add_long_term_memory(
                user_id=user_id,
                content=f"Session Summary: {summary}",
                metadata={"type": "session_summary", "session_id": session_id},
                importance=0.9,
                tags=["session_summary"],
                session_id=session_id,
            )
        
        return {
            "consolidated_count": consolidated_count,
            "session_id": session_id,
            "summary_added": summary is not None,
        }
    
    # ==================== Memory Search ====================
    
    def search_memories(
        self,
        user_id: str,
        query: str,
        session_id: Optional[str] = None,
        include_short_term: bool = True,
        include_long_term: bool = True,
        limit: int = 10,
    ) -> List[MemoryEntry]:
        """Search memories by content (simple keyword matching)."""
        results = []
        query_lower = query.lower()
        
        # Search short-term memories
        if include_short_term and session_id:
            short_term = self.get_short_term_memories(user_id, session_id, limit=100)
            for memory in short_term:
                if query_lower in memory.content.lower():
                    results.append(memory)
        
        # Search long-term memories
        if include_long_term:
            long_term = self.get_long_term_memories(user_id, session_id, limit=100)
            for memory in long_term:
                if query_lower in memory.content.lower():
                    results.append(memory)
        
        # Sort by relevance (simple: importance + recency)
        results.sort(key=lambda m: (m.importance, m.created_at), reverse=True)
        
        return results[:limit]
    
    # ==================== Memory Context for Agents ====================
    
    def get_memory_context(
        self,
        user_id: str,
        session_id: str,
        max_tokens: int = 2000,
    ) -> str:
        """
        Get formatted memory context for agent prompts.
        Combines short-term and long-term memories.
        """
        context_parts = []
        
        # Get recent short-term memories
        short_term = self.get_short_term_memories(user_id, session_id, limit=10)
        if short_term:
            context_parts.append("## Recent Context (This Session)")
            for m in short_term[-5:]:
                context_parts.append(f"- {m.content}")
        
        # Get relevant long-term memories
        long_term = self.get_long_term_memories(user_id, limit=10, min_importance=0.5)
        if long_term:
            context_parts.append("\n## Relevant Past Context")
            for m in long_term[:5]:
                context_parts.append(f"- {m.content}")
        
        context = "\n".join(context_parts)
        
        # Truncate if too long (rough estimate: 4 chars per token)
        max_chars = max_tokens * 4
        if len(context) > max_chars:
            context = context[:max_chars] + "..."
        
        return context
    
    # ==================== User Memory Management ====================
    
    def get_all_user_memories(
        self,
        user_id: str,
        include_sessions: bool = True,
    ) -> Dict[str, Any]:
        """Get all memories for a user (for sidebar display)."""
        self._ensure_initialized()
        
        result = {
            "user_id": user_id,
            "short_term": [],
            "long_term": [],
            "sessions": [],
        }
        
        # Get short-term memories (user-wide)
        short_term = self.get_short_term_memories(user_id, limit=50)
        result["short_term"] = [m.to_dict() for m in short_term]
        
        # Get long-term memories
        long_term = self.get_long_term_memories(user_id, limit=100)
        result["long_term"] = [m.to_dict() for m in long_term]
        
        # Get session history
        if include_sessions:
            result["sessions"] = self.get_session_history(user_id, limit=20)
        
        return result
    
    def clear_all_user_memories(self, user_id: str) -> bool:
        """Clear all memories for a user."""
        self._ensure_initialized()
        
        if not self._bucket:
            return False
        
        try:
            prefix = f"agent_memories/{user_id}/"
            blobs = self._bucket.list_blobs(prefix=prefix)
            for blob in blobs:
                blob.delete()
            logger.info(f"Cleared all memories for user {user_id}")
            return True
        except Exception as e:
            logger.error(f"Failed to clear user memories: {e}")
            return False


# Singleton instance
agent_memory_service = AgentMemoryService()
