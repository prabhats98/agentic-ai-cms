export type WebSocketMessage = {
  type: string;
  data: any;
};

export class WebSocketService {
  private socket: WebSocket | null = null;
  private listeners: Map<string, Set<(data: any) => void>> = new Map();
  private reconnectAttempts = 0;
  private maxReconnectAttempts = 5;
  private reconnectDelay = 1000;
  private isConnected = false;
  private currentChannel: string | null = null;
  private isConnecting = false;
  private reconnectTimer: NodeJS.Timeout | null = null;

  connect(channel: string) {
    // Prevent multiple connections to the same channel
    if (this.currentChannel === channel && this.isConnected) {
      console.log(`Already connected to ${channel} channel`);
      return;
    }

    // Prevent connection attempts while already connecting
    if (this.isConnecting) {
      console.log(`Already attempting to connect to ${channel}`);
      return;
    }

    // Clear any existing reconnect timer
    if (this.reconnectTimer) {
      clearTimeout(this.reconnectTimer);
      this.reconnectTimer = null;
    }

    // Disconnect from previous channel if different
    if (this.currentChannel && this.currentChannel !== channel) {
      this.disconnect();
    }

    const baseURL = process.env.REACT_APP_API_BASE_URL || 'http://localhost:8080';
    const wsURL = baseURL.replace('http', 'ws');
    
    try {
      this.isConnecting = true;
      this.currentChannel = channel;
      
      this.socket = new WebSocket(`${wsURL}/ws/${channel}`);
      
      this.socket.onopen = () => {
        console.log(`Connected to ${channel} WebSocket`);
        this.isConnected = true;
        this.isConnecting = false;
        this.reconnectAttempts = 0;
      };
      
      this.socket.onmessage = (event) => {
        try {
          const message: WebSocketMessage = JSON.parse(event.data);
          console.log(`📨 WebSocket message received on channel '${channel}':`, message);
          
          // Extract the data field and pass it along with the event type
          if (message.type && message.data !== undefined) {
            console.log(`📢 Broadcasting event type: ${message.type}`);
            this.notifyListeners(message.type, message.data);
          } else {
            console.warn('⚠️ Invalid WebSocket message format:', message);
          }
        } catch (error) {
          console.error('❌ Error parsing WebSocket message:', error);
        }
      };
      
      this.socket.onclose = (event) => {
        console.log(`Disconnected from ${channel} WebSocket:`, event.code, event.reason);
        this.isConnected = false;
        this.isConnecting = false;
        if (this.currentChannel === channel) {
          this.currentChannel = null;
        }
        
        // Only attempt reconnection if this wasn't a manual disconnect
        if (event.code !== 1000) { // 1000 = Normal closure
          this.attemptReconnect(channel);
        }
      };
      
      this.socket.onerror = (error) => {
        console.error(`WebSocket error for ${channel}:`, error);
        this.isConnected = false;
        this.isConnecting = false;
      };
    } catch (error) {
      console.error(`Failed to create WebSocket connection for ${channel}:`, error);
      this.isConnected = false;
      this.isConnecting = false;
    }
  }

  private attemptReconnect(channel: string) {
    if (this.reconnectAttempts < this.maxReconnectAttempts) {
      this.reconnectAttempts++;
      console.log(`Attempting to reconnect to ${channel} (${this.reconnectAttempts}/${this.maxReconnectAttempts})`);
      
      this.reconnectTimer = setTimeout(() => {
        this.connect(channel);
      }, this.reconnectDelay * this.reconnectAttempts);
    } else {
      console.error(`Max reconnection attempts reached for ${channel}`);
    }
  }

  disconnect() {
    if (this.reconnectTimer) {
      clearTimeout(this.reconnectTimer);
      this.reconnectTimer = null;
    }
    
    if (this.socket) {
      // Use normal closure code to prevent reconnection attempts
      this.socket.close(1000, 'Manual disconnect');
      this.socket = null;
    }
    this.isConnected = false;
    this.isConnecting = false;
    this.currentChannel = null;
    this.reconnectAttempts = 0;
  }

  subscribe(eventType: string, callback: (data: any) => void) {
    if (!this.listeners.has(eventType)) {
      this.listeners.set(eventType, new Set());
    }
    this.listeners.get(eventType)!.add(callback);
    console.log(`Subscribed to event type: ${eventType}, total listeners: ${this.listeners.get(eventType)?.size || 0}`); // Debug log
    
    // Return unsubscribe function
    return () => {
      const callbacks = this.listeners.get(eventType);
      if (callbacks) {
        callbacks.delete(callback);
      }
    };
  }

  private notifyListeners(eventType: string, data: any) {
    const callbacks = this.listeners.get(eventType);
    console.log(`🔔 Notifying listeners for event type: '${eventType}', callbacks: ${callbacks?.size || 0}`);
    if (callbacks) {
      console.log(`📤 Calling ${callbacks.size} callback(s) with data:`, data);
      callbacks.forEach(callback => callback(data));
    } else {
      console.warn(`⚠️ No listeners registered for event type: '${eventType}'`);
    }
  }

  // Send a message to the server (if needed)
  send(message: any) {
    if (this.socket && this.socket.readyState === WebSocket.OPEN) {
      this.socket.send(JSON.stringify(message));
    }
  }

  getConnectionStatus() {
    return this.isConnected;
  }

  getCurrentChannel() {
    return this.currentChannel;
  }
}

// Create singleton instances for different channels
export const contractsWebSocket = new WebSocketService();
export const clausesWebSocket = new WebSocketService();
export const taxonomiesWebSocket = new WebSocketService();
export const connectorsWebSocket = new WebSocketService();
export const hilReviewsWebSocket = new WebSocketService();
export const contractHistoryWebSocket = new WebSocketService();
export const notificationsWebSocket = new WebSocketService();
