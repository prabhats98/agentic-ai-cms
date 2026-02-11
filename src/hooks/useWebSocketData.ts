import React, { useState, useEffect, useCallback, useRef } from 'react';
import { WebSocketService } from '../services/websocket';

export function useWebSocketData<T>(
  webSocketService: WebSocketService,
  channel: string,
  eventTypes: string[], // Changed from single eventType to array
  initialData: T[] = []
) {
  const [data, setData] = useState<T[]>(initialData);
  const [loading, setLoading] = useState(false);
  const [isInitialized, setIsInitialized] = useState(false);
  const hasConnected = useRef(false);

  const updateData = useCallback((newData: any, eventType: string) => {
    console.log(`Updating data for event: ${eventType}`, newData);
    
    setData(prevData => {
      // Handle different event types
      switch (eventType) {
        case 'contract_created':
        case 'clause_created':
        case 'taxonomy_created':
        case 'connector_created':
        case 'hil_review_created':
          // Add new record only if it doesn't already exist
          const exists = prevData.some((item: any) => (item as any).id === newData.id);
          if (!exists) {
            console.log(`Adding new ${eventType} record:`, newData);
            return [newData, ...prevData];
          }
          console.log(`Record already exists, not adding duplicate`);
          return prevData;

        case 'contract_updated':
        case 'clause_updated':
        case 'taxonomy_updated':
        case 'connector_updated':
        case 'hil_review_updated':
          // Update existing record
          console.log(`Updating existing ${eventType} record:`, newData);
          return prevData.map((item: any) => 
            (item as any).id === newData.id ? newData : item
          );

        case 'contract_deleted':
        case 'clause_deleted':
        case 'taxonomy_deleted':
        case 'connector_deleted':
        case 'hil_review_deleted':
          // Remove deleted record
          console.log(`Removing deleted ${eventType} record:`, newData);
          return prevData.filter((item: any) => (item as any).id !== newData.id);

        default:
          // For unknown event types, replace the entire data
          console.log(`Unknown event type ${eventType}, replacing data with:`, newData);
          return [newData];
      }
    });
  }, []);

  useEffect(() => {
    if (!webSocketService || !channel || !eventTypes.length) return;

    // Only connect if we haven't connected to this channel yet
    if (!hasConnected.current || webSocketService.getCurrentChannel() !== channel) {
      setLoading(true);
      hasConnected.current = true;
      
      // Connect to WebSocket
      webSocketService.connect(channel);
    }

    // Subscribe to multiple event types
    const unsubscribes = eventTypes.map(eventType => 
      webSocketService.subscribe(eventType, (newData) => {
        console.log(`WebSocket event received: ${eventType}`, newData);
        updateData(newData, eventType);
      })
    );

    // Set initialized after a short delay to prevent flickering
    const timer = setTimeout(() => {
      setIsInitialized(true);
      setLoading(false);
    }, 100);

    // Cleanup on unmount
    return () => {
      clearTimeout(timer);
      unsubscribes.forEach(unsubscribe => unsubscribe());
      // Don't disconnect here - let the service manage connections
    };
  }, [channel, eventTypes, updateData]); // Removed webSocketService from dependencies

  return { 
    data, 
    loading: loading || !isInitialized, 
    setData,
    isInitialized 
  };
}
