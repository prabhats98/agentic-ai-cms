import asyncio
import json
from typing import Dict, Set, Any, Optional
from fastapi import WebSocket
from app.logger import get_logger

logger = get_logger("websocket_service")

class WebSocketService:
    def __init__(self):
        self.active_connections: Dict[str, Set[WebSocket]] = {
            "contracts": set(),
            "clauses": set(),
            "taxonomies": set(),
            "connectors": set(),
            "hil_reviews": set(),
            "general": set()
        }
        # Maximum connections per channel to prevent resource exhaustion
        self.max_connections_per_channel = 10
        # Main asyncio loop reference for thread-safe broadcasts
        self.loop: Optional[asyncio.AbstractEventLoop] = None
    
    async def connect(self, websocket: WebSocket, client_type: str = "general"):
        """Connect a new WebSocket client"""
        # Capture the running loop for thread-safe operations later
        try:
            self.loop = asyncio.get_event_loop()
        except RuntimeError:
            # No loop available; will set later
            pass

        # Support dynamic channels by creating them on demand
        if client_type not in self.active_connections:
            logger.info(f"Creating dynamic WebSocket channel: {client_type}")
            self.active_connections[client_type] = set()
        
        # Check connection limit
        current_connections = len(self.active_connections[client_type])
        if current_connections >= self.max_connections_per_channel:
            logger.warning(f"Connection limit reached for {client_type} channel. Max: {self.max_connections_per_channel}, Current: {current_connections}")
            return False
        
        try:
            await websocket.accept()
            self.active_connections[client_type].add(websocket)
            logger.info(f"Client connected to {client_type} channel. Total connections: {len(self.active_connections[client_type])}")
            return True
        except Exception as e:
            logger.error(f"Error accepting WebSocket connection for {client_type}: {e}")
            return False
    
    async def disconnect(self, websocket: WebSocket, client_type: str = "general"):
        """Disconnect a WebSocket client"""
        if client_type in self.active_connections:
            self.active_connections[client_type].discard(websocket)
            logger.info(f"Client disconnected from {client_type} channel. Total connections: {len(self.active_connections[client_type])}")
        else:
            logger.warning(f"Unknown client type for disconnect: {client_type}")
    
    async def broadcast_to_channel(self, channel: str, message: Dict[str, Any]):
        """Broadcast message to all clients in a specific channel"""
        if channel in self.active_connections:
            disconnected = set()
            total_clients = len(self.active_connections[channel])
            logger.info(f"Broadcasting to {channel} channel. Total clients: {total_clients}")
            
            for connection in self.active_connections[channel]:
                try:
                    await connection.send_text(json.dumps(message))
                except Exception as e:
                    logger.error(f"Error sending message to client: {e}")
                    disconnected.add(connection)
            
            # Remove disconnected clients
            for connection in disconnected:
                self.active_connections[channel].discard(connection)
            
            if disconnected:
                logger.info(f"Removed {len(disconnected)} disconnected clients from {channel} channel")
        else:
            logger.warning(f"Channel {channel} not found in active connections")

    def broadcast_threadsafe(self, channel: str, message: Dict[str, Any]):
        """Broadcast from non-async or background threads using the stored event loop."""
        if self.loop is None:
            logger.warning("Event loop not set; cannot broadcast thread-safely yet")
            return
        try:
            asyncio.run_coroutine_threadsafe(self.broadcast_to_channel(channel, message), self.loop)
        except Exception as e:
            logger.error(f"Error scheduling thread-safe broadcast: {e}")
    
    async def broadcast_to_all(self, message: Dict[str, Any]):
        """Broadcast message to all connected clients"""
        total_connections = sum(len(connections) for connections in self.active_connections.values())
        logger.info(f"Broadcasting to all channels. Total connections: {total_connections}")
        
        for channel in self.active_connections.values():
            await self.broadcast_to_channel(channel, message)
    
    def get_connection_stats(self):
        """Get statistics about current connections"""
        stats = {}
        for channel, connections in self.active_connections.items():
            stats[channel] = len(connections)
        return stats
    
    def cleanup_dead_connections(self):
        """Clean up any dead connections"""
        for channel, connections in list(self.active_connections.items()):
            dead_connections = set()
            for connection in connections:
                try:
                    # Try to send a ping to check if connection is alive
                    if hasattr(connection, '_transport') and connection._transport.is_closing():
                        dead_connections.add(connection)
                except Exception:
                    dead_connections.add(connection)
            
            if dead_connections:
                logger.info(f"Cleaning up {len(dead_connections)} dead connections from {channel} channel")
                for connection in dead_connections:
                    connections.discard(connection)

# Global instance
websocket_service = WebSocketService()
