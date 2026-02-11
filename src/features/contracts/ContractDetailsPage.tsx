import React, { useState, useEffect, ReactNode } from 'react';
import { useParams } from 'react-router-dom';
import { Box, Card, CardContent, Typography, Table, TableBody, TableCell, TableContainer, TableHead, TableRow, Paper, Stepper, Step, StepLabel, Button, Dialog, DialogTitle, DialogContent, DialogActions, Chip, Tooltip, IconButton, Divider, Tabs, Tab, Grid, Accordion, AccordionSummary, AccordionDetails, TextField, Alert, CircularProgress, Fade, Select, MenuItem, FormControl, InputLabel } from '@mui/material';
import PictureAsPdfIcon from '@mui/icons-material/PictureAsPdf';
import ErrorOutlineIcon from '@mui/icons-material/ErrorOutline';
import InfoOutlinedIcon from '@mui/icons-material/InfoOutlined';
import CloseIcon from '@mui/icons-material/Close';
import ExpandMoreIcon from '@mui/icons-material/ExpandMore';
import CheckCircleIcon from '@mui/icons-material/CheckCircle';
import ScheduleIcon from '@mui/icons-material/Schedule';
import HistoryIcon from '@mui/icons-material/History';
import EditIcon from '@mui/icons-material/Edit';
import RefreshIcon from '@mui/icons-material/Refresh';
import api from '../../api';
import { contractHistoryWebSocket } from '../../services/websocket';
import ChatModal from '../../components/ChatModal';
import { ChatPanel } from '../../components/ChatModal';
import Loader from '../../components/Loader';
import ContractVersionSelector from '../../components/ContractVersionSelector';

const metaData = {
  title: 'LiquidGenVendorAgreement.pdf',
  documentNo: '67cc18838a3d0c571a0d3ca3',
  type: 'Master',
  status: 'success',
  taxonomy: 'Vendor Agreement',
  importedBy: 'Demo',
  importedDate: '2025-03-08 10:14:27',
};

const clauses = [
  {
    name: 'Payment Terms and Royalties',
    value: `10% royalty on Net Sales\nGuaranteed Minimum Royalties: $30,000.00 (Year 1: $10,000.00 within 10 days of execution, $10,000.00 by July 31, 2022; Year 2: $5,000.00 by July 31, 2023; Year 3: $5,000.00 by July 31, 2024)`
  },
  {
    name: 'Channels of Distribution',
    value: `specialty retailers\nmass market\nmid-tier department stores\nDiscount Department stores\ne-commerce\nHot Topic Print on Demand\ndirect to consumer\nAmazon.com\nwww.dumbgood.com\ne-Commerce websites of the foregoing`
  },
  {
    name: 'Territory',
    value: `United States\nits possessions\nterritories\nmilitary bases`
  },
  {
    name: 'Termination Date',
    value: 'December 31, 2024'
  }
];

const agentStates = [
  {
    label: 'ExtractionDecisionAgent',
    description: 'Routes workflow',
    status: 'done',
    details: 'Workflow routed to DocumentAIAgent.'
  },
  {
    label: 'DocumentAIAgent',
    description: 'Processes document structure (optional)',
    status: 'done',
    details: 'Document structure processed.'
  },
  {
    label: 'ClauseExtractionAgent',
    description: 'Extracts relevant clauses',
    status: 'done',
    details: 'Clauses extracted successfully.'
  },
  {
    label: 'ValidatorAgent',
    description: 'Validates extracted content',
    status: 'error',
    error: 'Validation failed: ambiguous clause',
    needsHuman: true,
    details: 'Ambiguous clause detected. Human review required.'
  },
  {
    label: 'ConnectorMapperAgent',
    description: 'Maps to external systems',
    status: 'pending',
    details: 'Waiting for validation.'
  },
  {
    label: 'OrchestratorAgent',
    description: 'Final orchestration and result compilation',
    status: 'pending',
    details: 'Waiting for previous agents.'
  }
];

const agentStateColors = {
  done: '#4caf50', // green for completed
  error: '#d32f2f', // red
  pending: '#bdbdbd', // grey (not started)
  active: '#1976d2', // blue for current in-progress
  skipped: '#9e9e9e', // grey for skipped
};

function TabPanel({ children, value, index, ...other }: { children: ReactNode, value: number, index: number, [key: string]: any }) {
  return (
    <div
      role="tabpanel"
      hidden={value !== index}
      id={`contract-tabpanel-${index}`}
      aria-labelledby={`contract-tab-${index}`}
      {...other}
    >
      {value === index && <Box sx={{ pt: 2 }}>{children}</Box>}
    </div>
  );
}

interface ContractDetailsTabsProps {
  id: string;
  contractName?: string;
  onClose?: () => void;
}

const tabLabels = ['Agentic AI State', 'Clauses', 'PDF', 'Contract Chat', 'Versions'];

const ContractDetailsTabs: React.FC<ContractDetailsTabsProps> = ({ id, contractName, onClose }) => {
  const [tab, setTab] = useState(0);
  const [humanDialogOpen, setHumanDialogOpen] = useState(false);
  const [agentDetailIdx, setAgentDetailIdx] = useState<number | null>(null);
  const [hilDialogOpen, setHilDialogOpen] = useState(false);
  const [hilStatus, setHilStatus] = useState<string | null>(null);
  const [hilLoading, setHilLoading] = useState(false);
  const [hilError, setHilError] = useState<string | null>(null);
  const [hilComment, setHilComment] = useState('');
  const [hilCardVisible, setHilCardVisible] = useState(false);
  const [resumeInProgress, setResumeInProgress] = useState(false);
  const [failedAgentError, setFailedAgentError] = useState<string>('');

  // Clauses state
  const [clauses, setClauses] = useState<any[]>([]);
  const [loadingClauses, setLoadingClauses] = useState(false);
  const [errorClauses, setErrorClauses] = useState<string | null>(null);

  // Agentic State state
  const [agenticHistory, setAgenticHistory] = useState<any[]>([]);
  const [loadingAgentic, setLoadingAgentic] = useState(false);
  const [errorAgentic, setErrorAgentic] = useState<string | null>(null);
  const [currentAgentName, setCurrentAgentName] = useState<string | null>(null);
  const [nextAgentName, setNextAgentName] = useState<string | null>(null);
  const [pipelineOrder, setPipelineOrder] = useState<string[] | null>(null);
  const prevEventsLenRef = React.useRef<number>(0);
  const [agentProgressEvents, setAgentProgressEvents] = useState<any[]>([]);
  const [showRawJson, setShowRawJson] = useState<boolean>(false);
  const lastAgenticContractIdRef = React.useRef<string | null>(null);
  const [contractStatus, setContractStatus] = useState<string | null>(null);
  const [hilSubTab, setHilSubTab] = useState<number>(0); // Track which HIL execution sub-tab is selected

  // PDF state
  const [pdfUrl, setPdfUrl] = useState<string | null>(null);
  const [loadingPdf, setLoadingPdf] = useState(false);
  const [errorPdf, setErrorPdf] = useState<string | null>(null);

  // Chat state
  const [chatMessages, setChatMessages] = useState<{ sender: 'user' | 'ai'; text: string }[]>([]);
  const [chatInput, setChatInput] = useState('');
  const [chatLoading, setChatLoading] = useState(false);
  const [chatError, setChatError] = useState<string | null>(null);
  const chatEndRef = React.useRef<HTMLDivElement>(null);

  // Versions state
  const [versionsLoading, setVersionsLoading] = useState(false);
  
  // Debug versions loading state changes
  const handleVersionsLoadingChange = (loading: boolean) => {
    console.log(`[ContractDetailsPage] Versions loading state changing from ${versionsLoading} to ${loading}`);
    setVersionsLoading(loading);
  };

  // Fetch clauses when Clauses tab is selected
  useEffect(() => {
    console.log('Clauses effect running', { tab, id });
    if (tab === 1 && id) {
      setLoadingClauses(true);
      setErrorClauses(null);
      console.log('Firing API call for clauses:', `/contracts/${id}/extracted-clauses`);
      api.get(`/contracts/${id}/extracted-clauses`)
        .then(res => {
          console.log('Clauses API response:', res.data);
          setClauses(res.data.clauses || []);
        })
        .catch(err => {
          console.error('Clauses API error:', err);
          if (err.response?.status === 404) {
            setErrorClauses('Clauses will be available after the Clause Extraction agent has finished running.');
          } else {
            setErrorClauses('We could not load clauses right now. Please check the Agentic AI State or try again in a moment.');
          }
        })
        .finally(() => setLoadingClauses(false));
    }
  }, [tab, id]);

  // Fetch agentic history and subscribe to live updates when Agentic AI State tab is selected
  useEffect(() => {
    console.log('Agentic effect running', { tab, id });
    if (tab === 0 && id) {
      setLoadingAgentic(true);
      setErrorAgentic(null);
      setShowRawJson(false);
      // Only reset granular progress when switching to a different contract.
      if (lastAgenticContractIdRef.current !== id) {
        setAgentProgressEvents([]);
        lastAgenticContractIdRef.current = id;
      }
      
      // Fetch contract to get pipeline order and status
      api.get(`/contracts/${id}`)
        .then(contractRes => {
          const contract = contractRes.data;
          if (contract?.metadata?.pipeline_order) {
            setPipelineOrder(contract.metadata.pipeline_order);
          }
          if (contract?.status) {
            setContractStatus(contract.status);
          }
        })
        .catch(err => console.error('Failed to fetch contract:', err));
      
      // Initial load
      api.get(`/contracts/${id}/history`)
        .then(res => {
          setAgenticHistory(res.data || []);
        })
        .catch(err => {
          setErrorAgentic('Failed to load agentic history');
          console.error('Agentic history API error:', err);
        })
        .finally(() => setLoadingAgentic(false));

      // Subscribe via WebSocket for live updates
      const channel = `contract-history/${id}`;
      contractHistoryWebSocket.connect(channel);
      
      // Also listen to app_notification events to trigger refreshes
      const unsubAppNotification = contractHistoryWebSocket.subscribe('app_notification', (payload) => {
        try {
          console.log('📬 Received app_notification in Contract Details:', payload);
          // When we receive an agent update notification, refresh the agent history
          if (payload?.contractId === id || payload?.data?.contractId === id) {
            console.log('🔄 Contract matches, refreshing agent history...');
            // Refresh both history and contract status
            Promise.all([
              api.get(`/contracts/${id}/history`),
              api.get(`/contracts/${id}`)
            ])
              .then(([historyRes, contractRes]) => {
                console.log('✅ Refreshed agent history:', historyRes.data);
                const events = historyRes.data?.[0]?.agent_events || [];
                console.log(`📋 Total agent events: ${events.length}`);
                events.forEach((ev: any) => {
                  console.log(`  • ${ev.agent}: ${ev.status}`);
                });
                setAgenticHistory(historyRes.data || []);
                
                // Update contract status
                if (contractRes.data?.status) {
                  setContractStatus(contractRes.data.status);
                }
              })
              .catch(err => {
                console.error('❌ Failed to refresh agent history:', err);
              });
          }
        } catch (e) {
          console.error('Error handling app_notification:', e);
        }
      });
      
      const unsubscribeHistory = contractHistoryWebSocket.subscribe('history_update', (payload) => {
        try {
          console.log('🔔 Contract Details received history_update:', payload);
          // Handle both payload.data and direct payload
          const data = payload?.data || payload;
          console.log('📊 Setting agentic history:', data);
          
          // Ensure we have valid data before updating
          if (!data) {
            console.warn('⚠️ No data in history_update payload, skipping update');
            return;
          }
          
          // Update agentic history - ensure it's always an array
          const historyArray = Array.isArray(data) ? data : [data];
          setAgenticHistory(historyArray);
          
          // Update contract status if available in the update
          if (data?.contract_status) {
            console.log('🔄 Updating contract status from WebSocket:', data.contract_status);
            setContractStatus(data.contract_status);
          } else {
            // Fetch contract status separately if not in payload (debounced)
            setTimeout(() => {
              api.get(`/contracts/${id}`)
                .then(contractRes => {
                  const contract = contractRes.data;
                  if (contract?.status) {
                    setContractStatus(contract.status);
                  }
                })
                .catch(err => console.error('Failed to fetch contract status:', err));
            }, 500);
          }
          
          // Update ordered agents if provided by backend
          if (data?.ordered_agents && Array.isArray(data.ordered_agents) && data.ordered_agents.length > 0) {
            console.log('🔄 Updating ordered agents from WebSocket:', data.ordered_agents);
            setOrderedAgentNames(data.ordered_agents);
          }
          
          console.log('📋 Agent events count:', data?.agent_events?.length || 0);
          
          // If backend supplies next_agent, we can optionally highlight it via derive
          const events = data?.agent_events || [];
          
          // Notifications are now handled by the server via WebSocket broadcasts
          // No need for page-specific notification logic
          
          prevEventsLenRef.current = events.length;
          // Derive current and next agents
          deriveCurrentAndNextAgents(events);
        } catch (e) {
          console.error('Error handling history_update:', e);
          // On error, try to refresh from API
          api.get(`/contracts/${id}/history`)
            .then(res => {
              setAgenticHistory(res.data || []);
            })
            .catch(err => console.error('Failed to refresh after WebSocket error:', err));
        }
      });

      // Subscribe to fine-grained agent_progress events for this contract
      const unsubscribeProgress = contractHistoryWebSocket.subscribe('agent_progress', (payload) => {
        try {
          console.log('📡 Contract Details received agent_progress:', payload);
          if (!payload) return;
          // Filter by contract id if backend includes it in the payload
          if (payload.contract_id && payload.contract_id !== id) return;
          setAgentProgressEvents(prev => [...prev, payload]);
        } catch (e) {
          console.error('Error handling agent_progress:', e);
        }
      });

      return () => {
        unsubscribeHistory?.();
        unsubscribeProgress?.();
        unsubAppNotification?.();
      };
    }
  }, [tab, id]);

  // Dynamic ordered agents for pipeline (defaults, overridden by upload response)
  const defaultOrder = [
    'ExtractionDecisionAgent',
    'DocumentAiAgent',  // Note: backend uses "DocumentAIAgent" but UI shows it as "DocumentAiAgent"
    'ClauseExtractionAgent',
    'ContractRenewalAgent',
    'TrainingAgent',
    'ValidatorAgent',
    'OrchestratorAgent'
  ];
  
  const [orderedAgentNames, setOrderedAgentNames] = useState<string[]>(defaultOrder);
  
  // Override with custom pipeline order if available
  useEffect(() => {
    if (pipelineOrder && pipelineOrder.length > 0) {
      // Convert agent_id to agent_name format (e.g., "document_ai" -> "DocumentAIAgent")
      const formattedOrder = pipelineOrder.map(agentId => {
        // Convert snake_case to PascalCase with "Agent" suffix
        const parts = agentId.split('_');
        const capitalized = parts.map(part => part.charAt(0).toUpperCase() + part.slice(1)).join('');
        return capitalized + 'Agent';
      });
      setOrderedAgentNames(formattedOrder);
    }
  }, [pipelineOrder]);

  // Listen for upload broadcast of pipeline agents for this contract
  useEffect(() => {
    const handler = (e: any) => {
      const detail = e?.detail;
      if (!detail) return;
      if (detail.contractId === id && Array.isArray(detail.pipelineAgents) && detail.pipelineAgents.length > 0) {
        const filtered = detail.pipelineAgents.filter((n: string) => n !== 'ExistingValidatorAgent' && n !== 'CustomValidatorAgent');
        setOrderedAgentNames(filtered);
      }
    };
    window.addEventListener('app:pipeline_agents', handler as any);
    return () => window.removeEventListener('app:pipeline_agents', handler as any);
  }, [id]);

  function deriveCurrentAndNextAgents(events: any[]) {
    const statusByAgent: Record<string, string> = {};
    (events || []).forEach((ev: any) => {
      if (ev?.agent && ev?.status) statusByAgent[ev.agent] = ev.status;
    });
    // Current = first in order that is not completed/failed yet
    let current: string | null = null;
    for (const name of orderedAgentNames) {
      const s = statusByAgent[name];
      if (!s || (s !== 'completed' && s !== 'failed' && s !== 'error')) {
        current = name;
        break;
      }
    }
    // If all completed, set current to last and next to null
    if (!current) {
      current = orderedAgentNames[orderedAgentNames.length - 1];
    }
    const nextIdx = Math.min(orderedAgentNames.indexOf(current) + 1, orderedAgentNames.length - 1);
    const next = orderedAgentNames.indexOf(current) < orderedAgentNames.length - 1 ? orderedAgentNames[nextIdx] : null;
    setCurrentAgentName(current);
    setNextAgentName(next);
  }

  // State for connector recommendations
  const [connectorRecommendations, setConnectorRecommendations] = useState<any>(null);
  const [selectedConnectors, setSelectedConnectors] = useState<Record<string, string>>({}); // clause_id -> connector_id
  const [hilReason, setHilReason] = useState<string>('');
  
  // State for unmapped clauses table
  const [unmappedClauses, setUnmappedClauses] = useState<any[]>([]);
  const [loadingUnmappedClauses, setLoadingUnmappedClauses] = useState(false);
  const [allConnectors, setAllConnectors] = useState<any[]>([]);
  const [editingClauseId, setEditingClauseId] = useState<string | null>(null);

  // Fetch all connectors for connector selection dropdown
  useEffect(() => {
    const fetchConnectors = async () => {
      try {
        const response = await api.get('/connectors/?skip=0&limit=100');
        setAllConnectors(response.data || []);
      } catch (error) {
        console.error('Failed to fetch connectors:', error);
      }
    };
    fetchConnectors();
  }, []);

  // Fetch all clauses (both mapped and unmapped) when HIL dialog opens
  useEffect(() => {
    const fetchAllClauses = async () => {
      if (hilDialogOpen && id) {
        setLoadingUnmappedClauses(true);
        try {
          // Fetch all extracted clauses first
          let allExtractedClauses: any[] = [];
          try {
            const clausesRes = await api.get(`/contracts/${id}/extracted-clauses`);
            allExtractedClauses = clausesRes.data?.clauses || [];
          } catch (err) {
            console.warn('Could not fetch extracted clauses:', err);
          }
          
          // If no extracted clauses and no recommendations, show empty
          if (allExtractedClauses.length === 0 && (!connectorRecommendations || Object.keys(connectorRecommendations).length === 0)) {
            setUnmappedClauses([]);
            setLoadingUnmappedClauses(false);
            return;
          }
          
          // Fetch all clause definitions to get clause_id from clause_name
          let clauseNameToIdMap: Record<string, string> = {};
          try {
            const clausesRes = await api.get('/clauses/?skip=0&limit=100');
            const clauseDefinitions = clausesRes.data || [];
            clauseDefinitions.forEach((clause: any) => {
              clauseNameToIdMap[clause.name] = clause.id;
            });
          } catch (err) {
            console.warn('Could not fetch clause definitions:', err);
          }
          
          // Build all clauses from extracted clauses (both mapped and unmapped)
          const allClauses: any[] = [];
          
          // Add all extracted clauses first
          allExtractedClauses.forEach((extractedClause: any) => {
            const clauseName = extractedClause.clause_name;
            const clauseId = clauseNameToIdMap[clauseName] || extractedClause.clause_id;
            
            // Find if there's a recommendation for this clause
            let recommendation = null;
            if (connectorRecommendations && clauseId) {
              recommendation = connectorRecommendations[clauseId];
            }
            // Also try to find by clause_name if clause_id match failed
            if (!recommendation && connectorRecommendations) {
              Object.values(connectorRecommendations).forEach((rec: any) => {
                if (rec?.clause_name === clauseName) {
                  recommendation = rec;
                }
              });
            }
            
            allClauses.push({
              clause_id: clauseId || clauseName, // Use clause_name as fallback
              clause_name: clauseName,
              clause_value: extractedClause.clause_value || 'N/A',
              connector_id: extractedClause.connector_id || null,
              redirect_to_system: extractedClause.redirect_to_system !== false,
              recommendation: recommendation
            });
          });
          
          // Also add any recommendations that don't have extracted clauses yet
          if (connectorRecommendations) {
            Object.entries(connectorRecommendations).forEach(([clauseId, recommendation]: [string, any]) => {
              const clauseName = recommendation?.clause_name || 'Unknown Clause';
              // Check if this clause is already in the list
              const exists = allClauses.some(c => 
                c.clause_id === clauseId || c.clause_name === clauseName
              );
              
              if (!exists) {
                // Find the extracted clause if it exists
                const extractedClause = allExtractedClauses.find(ec => ec.clause_name === clauseName);
                allClauses.push({
                  clause_id: clauseId,
                  clause_name: clauseName,
                  clause_value: extractedClause?.clause_value || 'N/A',
                  connector_id: extractedClause?.connector_id || null,
                  redirect_to_system: extractedClause?.redirect_to_system !== false,
                  recommendation: recommendation
                });
              }
            });
          }
          
          // Sort: unmapped first, then mapped
          allClauses.sort((a, b) => {
            const aUnmapped = !a.connector_id;
            const bUnmapped = !b.connector_id;
            if (aUnmapped && !bUnmapped) return -1;
            if (!aUnmapped && bUnmapped) return 1;
            return 0;
          });
          
          console.log('All clauses (mapped and unmapped):', allClauses);
          setUnmappedClauses(allClauses);
          
          // Auto-select top recommendations for unmapped clauses only
          setSelectedConnectors(prev => {
            const newSelectedConnectors: Record<string, string> = { ...prev };
            let hasNew = false;
            allClauses.forEach((clause: any) => {
              const clauseId = clause.clause_id;
              // Only auto-select for unmapped clauses, and preserve existing mapped ones
              if (!clause.connector_id && !newSelectedConnectors[clauseId]) {
                const topRec = clause.recommendation?.recommendations?.[0];
                if (topRec?.connector_id) {
                  newSelectedConnectors[clauseId] = topRec.connector_id;
                  hasNew = true;
                }
              } else if (clause.connector_id && !newSelectedConnectors[clauseId]) {
                // Preserve existing mapped connectors
                newSelectedConnectors[clauseId] = clause.connector_id;
                hasNew = true;
              }
            });
            return hasNew ? newSelectedConnectors : prev;
          });
        } catch (error) {
          console.error('Failed to fetch clauses:', error);
          setUnmappedClauses([]);
        } finally {
          setLoadingUnmappedClauses(false);
        }
      } else {
        setUnmappedClauses([]);
      }
    };
    
    fetchAllClauses();
  }, [hilDialogOpen, connectorRecommendations, id]);

  // On mount, check if HIL is required from agentic state (pipelineAgents)
  useEffect(() => {
    if (tab === 0 && agenticHistory.length > 0) {
      const pipelineAgents = convertToPipelineFormat(agenticHistory, 0);
      const agentNeedingHil = pipelineAgents.find((a: any) => a.needsHuman);
      
      if (agentNeedingHil) {
        setHilCardVisible(true);
        if (agentNeedingHil.connectorRecommendations) {
          // ClauseExtractionAgent HIL for connectors
          setConnectorRecommendations(agentNeedingHil.connectorRecommendations);
          setHilReason(agentNeedingHil.hilReason || 'Connector selection required');
          setFailedAgentError('');
        } else {
          // ValidatorAgent HIL for errors
          setFailedAgentError(agentNeedingHil.error || 'Agent encountered an error');
          setConnectorRecommendations(null);
          setHilReason('');
        }
      } else {
        setHilCardVisible(false);
        setFailedAgentError('');
        setConnectorRecommendations(null);
        setHilReason('');
        setSelectedConnectors({});
      }
    }
  }, [tab, agenticHistory]);

  // Submit HIL review: call /hil/review, then /restart, then hide HIL card
  const handleHilSubmit = async () => {
    setHilLoading(true);
    setHilError(null);
    // Close the dialog immediately for snappy UX; errors (if any) will be
    // surfaced via the HIL card on the details screen instead of blocking here.
    setHilDialogOpen(false);
    try {
      const reviewData: any = { agent_comments: hilComment };
      
      // If connector recommendations exist, include selected connectors (filter out NONE values)
      if (connectorRecommendations && Object.keys(selectedConnectors).length > 0) {
        const validMappings: Record<string, string> = {};
        Object.entries(selectedConnectors).forEach(([clauseId, connectorId]) => {
          if (connectorId && connectorId !== 'NONE') {
            validMappings[clauseId] = connectorId;
          }
        });
        if (Object.keys(validMappings).length > 0) {
          reviewData.connector_mappings = validMappings;
        }
        reviewData.connector_recommendations = connectorRecommendations;
      }
      
      await api.post(`/contracts/${id}/hil/review`, reviewData);
      await api.post(`/contracts/${id}/hil/resume`, {});
      
      // Reset state on success
      setHilComment('');
      setSelectedConnectors({});
      setResumeInProgress(true);
      // Hide the HIL card immediately for better UX; backend/state history
      // updates will decide whether it needs to reappear.
      setHilCardVisible(false);
      setFailedAgentError('');
      setConnectorRecommendations(null);
      setHilReason('');

      // Immediately refresh agentic history so the details screen reflects
      // the resumed workflow state without waiting only on WebSocket events.
      if (id) {
        try {
          const refreshed = await api.get(`/contracts/${id}/history`);
          setAgenticHistory(refreshed.data || []);
        } catch (refreshErr) {
          console.error('Failed to refresh agentic history after HIL resume:', refreshErr);
        }
      }
    } catch (err: any) {
      console.error('HIL submit error:', err);
      setHilError('Failed to submit review and resume workflow');
      // Keep dialog open on error so user can see the error message
    } finally {
      setHilLoading(false);
    }
  };

  // Fetch PDF when PDF tab is selected
  useEffect(() => {
    console.log('PDF effect running', { tab, id });
    if (tab === 2 && id) {
      setLoadingPdf(true);
      setErrorPdf(null);
      console.log('Firing API call for PDF URL:', `/contracts/${id}/pdf-url`);
      api.get(`/contracts/${id}/pdf-url`)
        .then(res => {
          console.log('PDF URL API response:', res.data);
          if (res.data.url) {
            setPdfUrl(res.data.url);
          } else {
            console.error('No URL in response:', res.data);
            setErrorPdf('No PDF URL received from server');
          }
        })
        .catch(err => {
          console.error('PDF URL API error:', err);
          if (err.response?.status === 404) {
            setErrorPdf('PDF not found for this contract');
          } else if (err.response?.status === 403) {
            setErrorPdf('Access denied to PDF');
          } else {
            setErrorPdf('Failed to load PDF URL');
          }
        })
        .finally(() => setLoadingPdf(false));
    }
  }, [tab, id]);

  // Cleanup PDF URL when component unmounts or tab changes
  useEffect(() => {
    return () => {
      // No need to revoke URL since it's now an external URL, not a blob URL
    };
  }, [pdfUrl]);

  // Effect to scroll to the bottom of the chat messages
  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [chatMessages]);

  // Handle sending chat messages
  const handleSendChat = async () => {
    if (!chatInput.trim()) return;
    setChatMessages(msgs => [...msgs, { sender: 'user', text: chatInput }]);
    setChatLoading(true);
    setChatError(null);
    try {
      const res = await api.post(`/contracts/${id}/chat`, { query: chatInput });
      setChatMessages(msgs => [...msgs, { sender: 'ai', text: res.data.response }]);
    } catch (err) {
      setChatError('Failed to get response from AI.');
    } finally {
      setChatLoading(false);
      setChatInput('');
    }
  };

  // Helper function to get status color
  const getStatusColor = (status: string) => {
    switch (status) {
      case 'completed':
        return '#4caf50'; // green
      case 'error':
        return '#f44336'; // red
      case 'pending':
        return '#ff9800'; // orange
      default:
        return '#9e9e9e'; // grey
    }
  };

  // Helper function to get status icon
  const getStatusIcon = (status: string) => {
    switch (status) {
      case 'completed':
        return <CheckCircleIcon />;
      case 'error':
        return <ErrorOutlineIcon />;
      case 'pending':
        return <ScheduleIcon />;
      default:
        return <InfoOutlinedIcon />;
    }
  };

  // Helper function to format timestamp
  const formatTimestamp = (timestamp: string) => {
    return new Date(timestamp).toLocaleString();
  };

  // Helper function to render agent events
  const renderAgentEvents = (events: any[]) => {
    return events.map((event, idx) => (
      <Accordion key={idx} sx={{ mb: 1 }}>
        <AccordionSummary expandIcon={<ExpandMoreIcon />}>
          <Box sx={{ display: 'flex', alignItems: 'center', width: '100%' }}>
            <Box sx={{ 
              color: getStatusColor(event.status), 
              mr: 1, 
              display: 'flex', 
              alignItems: 'center' 
            }}>
              {getStatusIcon(event.status)}
            </Box>
            <Typography sx={{ flexGrow: 1, fontWeight: 600 }}>
              {event.agent}
            </Typography>
            <Chip 
              label={event.status} 
              size="small" 
              sx={{ 
                bgcolor: getStatusColor(event.status), 
                color: 'white',
                fontWeight: 600
              }} 
            />
          </Box>
        </AccordionSummary>
        <AccordionDetails>
          <Box sx={{ width: '100%' }}>
            {event.result && (
              <Box sx={{ mb: 2 }}>
                <Typography variant="subtitle2" sx={{ mb: 1, fontWeight: 600 }}>
                  Results:
                </Typography>
                <Box component="pre" sx={{ 
                  bgcolor: '#f5f5f5', 
                  p: 1, 
                  borderRadius: 1, 
                  fontSize: '0.875rem',
                  overflow: 'auto',
                  maxHeight: 200
                }}>
                  {JSON.stringify(event.result, null, 2)}
                </Box>
                {/* Display connector recommendations if available */}
                {event.agent === 'ClauseExtractionAgent' && event.result.connector_recommendations && Object.keys(event.result.connector_recommendations).length > 0 && (
                  <Box sx={{ mt: 2 }}>
                    <Typography variant="subtitle2" sx={{ mb: 1, fontWeight: 600, color: 'primary.main' }}>
                      AI Connector Recommendations
                    </Typography>
                    {Object.entries(event.result.connector_recommendations).map(([clauseId, recommendation]: [string, any]) => (
                      <Card key={clauseId} sx={{ mb: 2, p: 2, bgcolor: '#f0f7ff', border: '1px solid #b3d9ff' }}>
                        <Typography variant="body2" sx={{ fontWeight: 600, mb: 1 }}>
                          Clause: {recommendation.clause_name || clauseId}
                        </Typography>
                        {recommendation.recommendations && recommendation.recommendations.length > 0 ? (
                          <Box>
                            {recommendation.recommendations.slice(0, 3).map((rec: any, idx: number) => (
                              <Box key={idx} sx={{ mb: 1, p: 1, bgcolor: 'white', borderRadius: 1 }}>
                                <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', mb: 0.5 }}>
                                  <Typography variant="body2" sx={{ fontWeight: 500 }}>
                                    {rec.connector_name}
                                  </Typography>
                                  <Chip 
                                    label={`${Math.round((rec.confidence_score || 0) * 100)}% match`}
                                    size="small"
                                    color={rec.confidence_score > 0.7 ? 'success' : rec.confidence_score > 0.5 ? 'warning' : 'default'}
                                  />
                                </Box>
                                <Typography variant="caption" color="text.secondary">
                                  {rec.match_reason}
                                </Typography>
                                <Button
                                  size="small"
                                  variant="outlined"
                                  sx={{ mt: 1 }}
                                  onClick={async () => {
                                    try {
                                      await api.post('/pipeline-recommendations/connectors/approve', {
                                        clause_id: clauseId,
                                        connector_id: rec.connector_id,
                                        mapping_config: {
                                          operation: rec.suggested_operation,
                                          field_mappings: rec.field_mapping_suggestions
                                        }
                                      });
                                      alert(`✅ Connector mapping established: ${recommendation.clause_name} → ${rec.connector_name}`);
                                    } catch (err: any) {
                                      alert(`❌ Failed to approve mapping: ${err.response?.data?.detail || err.message}`);
                                    }
                                  }}
                                >
                                  Approve & Map
                                </Button>
                              </Box>
                            ))}
                          </Box>
                        ) : (
                          <Typography variant="body2" color="text.secondary">
                            No recommendations available
                          </Typography>
                        )}
                      </Card>
                    ))}
                  </Box>
                )}
              </Box>
            )}
          </Box>
        </AccordionDetails>
      </Accordion>
    ));
  };

  // Helper function to convert backend agent names to UI names
  const convertAgentNameToUI = (backendName: string): string => {
    // Convert snake_case to PascalCase with "Agent" suffix
    // e.g., "document_ai" -> "DocumentAIAgent"
    const parts = backendName.split('_');
    const capitalized = parts.map(part => part.charAt(0).toUpperCase() + part.slice(1)).join('');
    return capitalized + 'Agent';
  };

  // Helper function to identify HIL execution points from history
  const identifyHilExecutions = React.useCallback((history: any[]): any[] => {
    const hilExecutions: any[] = [];
    
    // Add initial state (before any HIL)
    if (history.length > 0) {
      hilExecutions.push({
        id: 'initial',
        label: 'Initial Processing',
        history: history[0],
        timestamp: history[0]?.timestamp || new Date().toISOString(),
        agentEvents: history[0]?.agent_events || []
      });
    }
    
    // Identify HIL points by looking for agent events that triggered HIL
    history.forEach((hist, idx) => {
      const agentEvents = hist.agent_events || [];
      const hasHilTrigger = agentEvents.some((ev: any) => 
        ev.needsHuman || ev.result?.needs_hil || ev.result?.needs_hil_for_connectors
      );
      
      if (hasHilTrigger && idx > 0) {
        // Find the agent that triggered HIL
        const hilTriggerAgent = agentEvents.find((ev: any) => 
          ev.needsHuman || ev.result?.needs_hil || ev.result?.needs_hil_for_connectors
        );
        
        hilExecutions.push({
          id: `hil-${idx}`,
          label: `HIL ${hilExecutions.length} - ${hilTriggerAgent?.agent || 'Review'}`,
          history: hist,
          timestamp: hist.timestamp || new Date().toISOString(),
          agentEvents: agentEvents,
          hilTriggerAgent: hilTriggerAgent?.agent,
          hilReason: hilTriggerAgent?.result?.hil_reason || 
                    (hilTriggerAgent?.result?.connector_recommendations ? 
                      'Connector selection required' : 
                      'Human review required')
        });
      }
    });
    
    return hilExecutions;
  }, []);

  // Helper function to convert API data to pipeline format
  const convertToPipelineFormat = (history: any[], hilExecutionIndex: number = 0) => {
    // Get the specific HIL execution to display
    const hilExecutions = identifyHilExecutions(history);
    const currentHilExecution = hilExecutions[hilExecutionIndex] || hilExecutions[hilExecutions.length - 1] || { agentEvents: [] };
    const agentEvents = currentHilExecution.agentEvents;
    const eventByAgent: Record<string, any> = {};
    console.log('🔄 Converting agent events:', agentEvents);
    console.log('📋 Events count:', agentEvents.length);
    agentEvents.forEach((ev: any) => {
      if (ev && ev.agent) {
        // Agent names from backend are in class format (e.g., "DocumentAIAgent")
        // Map to UI display names for consistency
        let uiAgentName = ev.agent;
        
        // Special case: "DocumentAIAgent" -> "DocumentAiAgent" for UI consistency
        if (ev.agent === 'DocumentAIAgent') {
          uiAgentName = 'DocumentAiAgent';
        }
        
        console.log(`📝 Agent event: backend="${ev.agent}", UI="${uiAgentName}", status="${ev.status}"`);
        eventByAgent[uiAgentName] = ev;
      }
    });
    
    // Use contractStatus from state
    const currentContractStatus = contractStatus;

    // Always include all agents in a fixed order
    console.log('📊 Current ordered agent names:', orderedAgentNames);
    console.log('🔍 Checking which agents have events:', Object.keys(eventByAgent));
    
    // Check if contract is completed and ValidatorAgent is the last completed agent
    const validatorAgentIdx = orderedAgentNames.indexOf('ValidatorAgent');
    const validatorEvent = eventByAgent['ValidatorAgent'];
    const isValidatorCompleted = validatorEvent?.status === 'completed';
    const isContractCompleted = currentContractStatus === 'completed';
    const workflowHaltedAtValidator = isContractCompleted && isValidatorCompleted && validatorAgentIdx >= 0;
    
    const pipelineAgents = orderedAgentNames.map((agentName, idx) => {
      const event = eventByAgent[agentName];
      let status: 'done' | 'error' | 'pending' | 'skipped' = 'pending';
      let errorMessage: string | undefined = undefined;
      let details = '';

      // If workflow halted at ValidatorAgent, mark subsequent agents as skipped
      if (workflowHaltedAtValidator && idx > validatorAgentIdx) {
        status = 'skipped';
        details = 'Workflow completed successfully after Validator Agent. No clauses mapped with data points (excluding DocuSign).';
      } else if (event) {
        console.log(`✅ Found event for ${agentName}:`, event.status);
        if (event.status === 'completed') {
          status = 'done';
          console.log(`✅ Set ${agentName} to done`);
        } else if (event.status === 'error' || event.status === 'failed') {
          status = 'error';
          if (event.result) {
            errorMessage = event.result.error_message || event.result.error;
          }
        } else {
          status = 'pending';
          console.log(`⏳ Set ${agentName} to pending (status: ${event.status})`);
        }
        details = getAgentDetails(event);
      } else {
        console.log(`⚠️ No event found for ${agentName}`);
      }

      // Special handling for ValidatorAgent when workflow halts
      if (agentName === 'ValidatorAgent' && workflowHaltedAtValidator) {
        details = 'Contract processing successful. No clauses mapped with data points (excluding DocuSign). Workflow completed.';
      }

      // Check if ClauseExtractionAgent needs HIL for connector recommendations
      const clauseExtractionNeedsHil = (
        agentName === 'ClauseExtractionAgent' &&
        event?.result?.needs_hil_for_connectors &&
        event?.result?.connector_recommendations &&
        Object.keys(event.result.connector_recommendations).length > 0
      );
      
      // Check if ValidatorAgent needs HIL
      const validatorNeedsHil = (
        agentName === 'ValidatorAgent' && (
          status === 'error' ||
          (event?.result?.validation_complete && (
            (event?.result?.validation_result?.overall_valid === false) ||
            ((event?.result?.critical_failures ?? 0) > 0)
          ))
        )
      );

      return {
        label: agentName,
        description: getAgentDescription(agentName),
        status,
        details,
        error: errorMessage,
        needsHuman: clauseExtractionNeedsHil || validatorNeedsHil,
        connectorRecommendations: clauseExtractionNeedsHil ? event?.result?.connector_recommendations : undefined,
        hilReason: clauseExtractionNeedsHil ? event?.result?.hil_reason : undefined
      };
    });

    return pipelineAgents;
  };

  // Helper function to get agent description
  const getAgentDescription = (agentName: string) => {
    const descriptions: { [key: string]: string } = {
      'ExtractionDecisionAgent': 'Routes workflow',
      'DocumentAIAgent': 'Processes document structure',
      'ClauseExtractionAgent': 'Extracts relevant clauses',
      'ValidatorAgent': 'Validates extracted content',
      'ConnectorMapperAgent': 'Maps to external systems',
      'OrchestratorAgent': 'Final orchestration and result compilation'
    };
    return descriptions[agentName] || 'Processes contract data';
  };

  // Helper function to get agent details
  const getAgentDetails = (event: any) => {
    if (!event.result) return '';
    
    const details: string[] = [];
    
    if (event.agent === 'ExtractionDecisionAgent' && event.result.decision_made) {
      details.push(`Workflow routed to ${event.result.route}`);
    }
    
    if (event.agent === 'DocumentAIAgent' && event.result.document_ai_extracted) {
      details.push(`Document processed using ${event.result.processor_used}`);
    }
    
    if (event.agent === 'ClauseExtractionAgent' && event.result.clauses_extracted) {
      details.push(`${event.result.saved_clauses_count} clauses extracted`);
      // Add connector recommendations info if available
      if (event.result.connector_recommendations && Object.keys(event.result.connector_recommendations).length > 0) {
        const recCount = Object.keys(event.result.connector_recommendations).length;
        details.push(`${recCount} connector recommendation${recCount > 1 ? 's' : ''} generated`);
      }
    }
    
    if (event.agent === 'ValidatorAgent' && event.result.validation_complete) {
      const isValid = (event.result.validation_result?.overall_valid ?? event.result.validation_result?.valid);
      const critical = event.result.critical_failures ?? 0;
      const nonCritical = event.result.non_critical_failures ?? 0;
      details.push(`Validation ${isValid ? 'passed' : 'failed'}`);
      if (!isValid || critical > 0 || nonCritical > 0) {
        const errs = event.result.specific_errors?.slice(0, 3) || [];
        if (errs.length) {
          details.push(`Issues: ${errs.join(' | ')}`);
        }
      }
    }
    
    return details.join('. ');
  };

  // Identify HIL executions for sub-tabs
  const hilExecutions = React.useMemo(() => {
    return identifyHilExecutions(agenticHistory);
  }, [agenticHistory]);
  
  // Get pipeline data from API / websocket for the selected HIL execution
  const pipelineAgents = convertToPipelineFormat(agenticHistory, hilSubTab);
  const firstPendingIdx = pipelineAgents.findIndex((a: any) => a.status === 'pending');
  const firstErrorIdx = pipelineAgents.findIndex((a: any) => a.status === 'error');
  // If there is a pending agent, that's the current. Else if there's an error, highlight that. Else none.
  const currentIdx = firstPendingIdx !== -1 ? firstPendingIdx : (firstErrorIdx !== -1 ? firstErrorIdx : -1);

  // Track which agent is selected for the granular right-hand detail panel.
  // Default to the current (actively running) agent so the user always sees
  // what is happening right now without having to click.
  const [selectedAgentName, setSelectedAgentName] = useState<string | null>(null);

  useEffect(() => {
    // Whenever the current agent changes, auto-focus the detail panel on it
    if (currentIdx >= 0 && currentIdx < pipelineAgents.length) {
      const currentAgent = pipelineAgents[currentIdx]?.label;
      if (currentAgent && currentAgent !== selectedAgentName) {
        setSelectedAgentName(currentAgent);
      }
    }
  }, [currentIdx, pipelineAgents, selectedAgentName]);

  function AgenticPipeline({ agents, currentIdx, onSelectAgent }: { agents: any[], currentIdx: number, onSelectAgent?: (name: string) => void }) {
    // Professional vertical pipeline: perfectly aligned, icons close to text
    return (
      <Box sx={{ display: 'flex', flexDirection: 'column', alignItems: 'center', width: 340, maxWidth: '100%', py: 2 }}>
        {agents.map((agent, idx) => {
          const isCompleted = agent.status === 'done';
          const isSkipped = agent.status === 'skipped';
          const isCurrent = currentIdx >= 0 && idx === currentIdx;
          const color = isCompleted
            ? agentStateColors.done
            : agent.status === 'error'
            ? agentStateColors.error
            : isSkipped
            ? agentStateColors.skipped
            : isCurrent
            ? agentStateColors.active
            : agentStateColors.pending;
          const isError = agent.status === 'error';
          return (
            <Box
              key={agent.label}
              sx={{ width: '100%', display: 'flex', flexDirection: 'column', alignItems: 'center', minHeight: 70, position: 'relative', mb: 1, cursor: onSelectAgent ? 'pointer' : 'default' }}
              onClick={() => onSelectAgent && onSelectAgent(agent.label)}
            >
              {/* Row: step number | label | icon */}
              <Box sx={{ display: 'flex', flexDirection: 'row', alignItems: 'center', justifyContent: 'center', width: '100%' }}>
                {/* Step number or error icon */}
                <Box sx={{ width: 40, display: 'flex', justifyContent: 'center', alignItems: 'center' }}>
                  <Box sx={{
                    width: 36, height: 36, borderRadius: '50%',
                    bgcolor: color,
                    color: '#fff',
                    display: 'flex', alignItems: 'center', justifyContent: 'center',
                    fontWeight: 700, fontSize: 20,
                    border: isCurrent && !isCompleted ? `3px solid ${agentStateColors.active}` : '2px solid #fff',
                    boxShadow: isCurrent ? '0 0 0 3px rgba(25,118,210,0.15)' : '0 1px 6px 0 rgba(0,0,0,0.08)',
                    transition: 'border 0.2s',
                    zIndex: 1,
                  }}>
                    {isError ? <ErrorOutlineIcon fontSize="medium" /> : isSkipped ? '—' : idx + 1}
                  </Box>
                </Box>
                {/* Label */}
                <Box sx={{ flex: 1, textAlign: 'left', fontSize: 16, color: color, fontWeight: isCurrent ? 700 : 500, wordBreak: 'break-word', whiteSpace: 'normal', lineHeight: 1.2, minHeight: 36, pl: 1, display: 'flex', alignItems: 'center' }}>
                  {agent.label.replace(/([A-Z])/g, ' $1').trim()}
                  {isError ? (
                    <ErrorOutlineIcon color="error" fontSize="small" sx={{ ml: 0.5 }} />
                  ) : (
                    <Tooltip title={agent.description} arrow>
                      <IconButton size="small" sx={{ color: '#888', ml: 0.5, transition: 'color 0.2s', '&:hover': { color: color }, p: 0.5 }}>
                        <InfoOutlinedIcon fontSize="small" />
                      </IconButton>
                    </Tooltip>
                  )}
                  {isCurrent && !isCompleted && (
                    <CircularProgress size={16} sx={{ ml: 1 }} />
                  )}
                </Box>
              </Box>
              {/* Connector line, always centered under step number */}
              {idx < agents.length - 1 && (
                <Box sx={{ width: 40, display: 'flex', justifyContent: 'center', alignItems: 'center' }}>
                  <Box sx={{ width: 2, height: 36, bgcolor: '#e0e0e0', borderRadius: 1 }} />
                </Box>
              )}
            </Box>
          );
        })}
      </Box>
    );
  }

  // New: Horizontal graphical pipeline with responsive fallback
  function PipelineGraph({ agents, currentIdx, onSelectAgent }: { agents: any[], currentIdx: number, onSelectAgent?: (name: string) => void }) {
    // Responsive: horizontal on md+, vertical compact on xs
    return (
      <Box sx={{ width: '100%', px: { xs: 0, md: 1 } }}>
        {/* Horizontal (scrollable) */}
        <Box sx={{ display: { xs: 'none', md: 'block' } }}>
          <Box sx={{
            display: 'flex',
            alignItems: 'center',
            gap: 3,
            overflowX: 'auto',
            pb: 1,
            px: 1,
            '::-webkit-scrollbar': { height: 8 },
            '::-webkit-scrollbar-thumb': { background: '#c5cbe3', borderRadius: 4 }
          }}>
            {agents.map((agent, idx) => {
              const isCompleted = agent.status === 'done';
              const isCurrent = currentIdx >= 0 && idx === currentIdx;
              const color = isCompleted
                ? agentStateColors.done
                : agent.status === 'error'
                ? agentStateColors.error
                : isCurrent
                ? agentStateColors.active
                : agentStateColors.pending;
              const isError = agent.status === 'error';
              return (
                <Box key={agent.label} sx={{ display: 'flex', alignItems: 'center', minHeight: 80 }}>
                  {/* Node */}
                  <Box sx={{ display: 'flex', flexDirection: 'column', alignItems: 'center', minWidth: 140 }}>
                    <Box
                      onClick={() => onSelectAgent && onSelectAgent(agent.label)}
                      sx={{
                      width: 44,
                      height: 44,
                      borderRadius: '50%',
                      bgcolor: color,
                      color: '#fff',
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'center',
                      fontWeight: 700,
                      fontSize: 18,
                      border: isCurrent && !isCompleted ? `3px solid ${agentStateColors.active}` : '2px solid #fff',
                      boxShadow: isCurrent ? '0 0 0 4px rgba(25,118,210,0.15)' : '0 2px 10px rgba(0,0,0,0.08)'
                    }}>
                      {isError ? <ErrorOutlineIcon fontSize="small" /> : idx + 1}
                    </Box>
                    <Typography sx={{ mt: 1, fontWeight: isCurrent ? 700 : 500, color, textAlign: 'center' }}>
                      {agent.label.replace(/([A-Z])/g, ' $1').trim()}
                    </Typography>
                  </Box>
                  {/* Edge */}
                  {idx < agents.length - 1 && (
                    <Box sx={{ width: 60, height: 2, bgcolor: '#e0e0e0', mx: 1 }} />
                  )}
                </Box>
              );
            })}
          </Box>
        </Box>
        {/* Vertical compact fallback */}
        <Box sx={{ display: { xs: 'block', md: 'none' } }}>
          <AgenticPipeline agents={agents} currentIdx={currentIdx} onSelectAgent={onSelectAgent} />
        </Box>
      </Box>
    );
  }

  // Compute which nodes/edges are active based on agent_events and ExtractionDecisionAgent route
  function computeActivePath(events: any[], order: string[]) {
    const route = (events.find((e: any) => e.agent === 'ExtractionDecisionAgent')?.result?.route) || null;
    // Default: follow standard order
    const activeSet = new Set<string>();
    const skippedSet = new Set<string>();

    // If routing explicitly to document_ai, include it; else skip if route === 'clause_extraction'
    order.forEach(name => activeSet.add(name));
    if (route === 'clause_extraction') {
      // In this route, DocumentAIAgent is optional/skip
      skippedSet.add('DocumentAIAgent');
    }
    // If more conditional branches are added later, handle here
    return { activeSet, skippedSet };
  }

  // Vertical pipeline with conditional edges and dimmed skipped nodes
  function ConditionalVerticalPipeline({
    agents,
    currentIdx,
    events,
    orderedAgentNames,
    onSelectAgent,
    progressByAgent,
  }: {
    agents: any[];
    currentIdx: number;
    events: any[];
    orderedAgentNames: string[];
    onSelectAgent?: (name: string) => void;
    progressByAgent?: Record<string, any>;
  }) {
    const { activeSet, skippedSet } = computeActivePath(events, orderedAgentNames);
    return (
      <Box sx={{ display: 'flex', flexDirection: 'column', alignItems: 'center', width: 380, maxWidth: '100%', py: 1 }}>
        {agents.map((agent, idx) => {
          const isCompleted = agent.status === 'done';
          const isCurrent = currentIdx >= 0 && idx === currentIdx;
          const isSkipped = skippedSet.has(agent.label);
          const isInactive = isSkipped || !activeSet.has(agent.label);
          const baseColor = isSkipped ? '#9e9e9e' : isCompleted
            ? agentStateColors.done
            : agent.status === 'error'
            ? agentStateColors.error
            : isCurrent
            ? agentStateColors.active
            : agentStateColors.pending;
          const edgeColor = isInactive ? '#e0e0e0' : '#c5cbe3';

          const normalise = (name: string) => name.toLowerCase().replace(/agent$/, '');
          const latestProgressRaw = progressByAgent ? progressByAgent[normalise(agent.label)] : undefined;
          const latestProgress = latestProgressRaw
            ? {
                ...latestProgressRaw,
                // Friendlier label for the left caption
                friendlyStage:
                  latestProgressRaw.stage === 'page_extraction'
                    ? `Page ${latestProgressRaw.progress?.page ?? ''} · Extracting clauses`
                    : latestProgressRaw.stage === 'connector_analysis'
                    ? 'Analyzing connector readiness'
                    : latestProgressRaw.stage === 'saving_clauses'
                    ? 'Saving extracted clauses'
                    : latestProgressRaw.stage === 'load_clauses'
                    ? 'Loading clauses for validation'
                    : latestProgressRaw.stage === 'prompt_ready'
                    ? 'Preparing validation prompt'
                    : latestProgressRaw.stage === 'llm_response'
                    ? 'Processing validation results'
                    : latestProgressRaw.stage === 'fallback_validation'
                    ? 'Running fallback validation checks'
                    : latestProgressRaw.stage === 'custom_rules_applied'
                    ? 'Applying custom validation rules'
                    : latestProgressRaw.stage || 'In progress',
              }
            : undefined;

          return (
            <Box
              key={agent.label}
              sx={{ width: '100%', display: 'flex', flexDirection: 'column', alignItems: 'center', position: 'relative', mb: 1, cursor: onSelectAgent ? 'pointer' : 'default' }}
              onClick={() => onSelectAgent && onSelectAgent(agent.label)}
            >
              {/* Node */}
              <Box sx={{ display: 'flex', flexDirection: 'row', alignItems: 'center', width: '100%' }}>
                <Box sx={{ width: 42, display: 'flex', justifyContent: 'center', alignItems: 'center' }}>
                  <Box sx={{
                    width: 36,
                    height: 36,
                    borderRadius: '50%',
                    bgcolor: baseColor,
                    color: '#fff',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    fontWeight: 700,
                    fontSize: 18,
                    opacity: isInactive ? 0.5 : 1,
                    border: isCurrent && !isCompleted ? `3px solid ${agentStateColors.active}` : '2px solid #fff',
                    boxShadow: isCurrent ? '0 0 0 4px rgba(25,118,210,0.35)' : '0 1px 6px rgba(0,0,0,0.08)',
                    transition: 'transform 0.25s ease-out, box-shadow 0.25s ease-out',
                    transform: isCurrent ? 'scale(1.05)' : 'scale(1)',
                  }}>
                    {agent.status === 'error' ? <ErrorOutlineIcon fontSize="small" /> : idx + 1}
                  </Box>
                </Box>
                <Box sx={{ flex: 1, display: 'flex', flexDirection: 'column', justifyContent: 'center', minHeight: 36 }}>
                  <Typography sx={{ fontWeight: isCurrent ? 700 : 500, color: baseColor, opacity: isInactive ? 0.6 : 1 }}>
                    {agent.label.replace(/([A-Z])/g, ' $1').trim()}
                  </Typography>
                  {latestProgress && (
                    <Typography
                      variant="caption"
                      color="text.secondary"
                      sx={{
                        mt: 0.25,
                        opacity: isInactive ? 0.5 : 0.9,
                        whiteSpace: 'nowrap',
                        textOverflow: 'ellipsis',
                        overflow: 'hidden',
                        maxWidth: '100%',
                      }}
                    >
                      {latestProgress.friendlyStage}
                    </Typography>
                  )}
                </Box>
              </Box>
              {/* Conditional Edge */}
              {idx < agents.length - 1 && (
                <Box sx={{ width: 42, display: 'flex', justifyContent: 'center', alignItems: 'center' }}>
                  <Box sx={{ width: 2, height: 36, bgcolor: edgeColor, borderRadius: 1, opacity: isInactive ? 0.4 : 1 }} />
                </Box>
              )}
            </Box>
          );
        })}
      </Box>
    );
  }

  // Helper to pull the raw agent_event for the selected agent
  const latestHistory = (agenticHistory && agenticHistory.length > 0) ? agenticHistory[agenticHistory.length - 1] : null;
  const latestAgentEvents: any[] = latestHistory?.agent_events || [];
  const selectedAgentEvent = latestAgentEvents.find(ev => {
    if (!selectedAgentName) return false;
    // Events use backend class names (e.g. "DocumentAIAgent"), while pipelineAgents may
    // use slightly different UI labels (e.g. "DocumentAiAgent"). Normalise both.
    const normalise = (name: string | null | undefined) => (name || '').toLowerCase().replace(/agent$/, '');
    return normalise(ev.agent) === normalise(selectedAgentName);
  });

  // Derive granular, human-friendly bullet points for the right-hand detail panel
  const detailBullets: string[] = React.useMemo(() => {
    if (!selectedAgentEvent) return [];
    const { agent, status, result = {} } = selectedAgentEvent;
    const bullets: string[] = [];

    // Generic, short status bullet
    if (status === 'completed') {
      bullets.push('Step completed successfully.');
    } else if (status === 'failed' || status === 'error') {
      bullets.push('Step failed – see details below.');
    } else if (status === 'pending') {
      bullets.push('Step is currently running.');
    }

    // Agent-specific bullets
    if (agent === 'ClauseExtractionAgent') {
      if (typeof result.saved_clauses_count === 'number') {
        bullets.push(`Extracted ${result.saved_clauses_count} clause${result.saved_clauses_count === 1 ? '' : 's'} from the document.`);
      }
      if (result.connector_compatibility_analysis) {
        const analysis = result.connector_compatibility_analysis as any;
        if (typeof analysis.system_readiness_percentage === 'number') {
          bullets.push(`Connector readiness score: ${analysis.system_readiness_percentage.toFixed(1)}%.`);
        }
        if (typeof analysis.clauses_without_connectors === 'number' && analysis.clauses_without_connectors > 0) {
          bullets.push(`${analysis.clauses_without_connectors} clause${analysis.clauses_without_connectors === 1 ? '' : 's'} still need connector configuration.`);
        }
      }
      if (result.connector_recommendations && Object.keys(result.connector_recommendations).length > 0) {
        bullets.push(`Generated connector recommendations for ${Object.keys(result.connector_recommendations).length} clause(s).`);
      }
      if (result.needs_hil_for_connectors) {
        bullets.push('Awaiting human review to confirm connector selections.');
      }
    } else if (agent === 'ValidatorAgent') {
      const critical = result.critical_failures ?? 0;
      const nonCritical = result.non_critical_failures ?? 0;
      if (result.validation_result) {
        const vr = result.validation_result as any;
        if (typeof vr.total_clauses === 'number') {
        bullets.push(`Validated ${vr.total_clauses} clause${vr.total_clauses === 1 ? '' : 's'} against connector requirements.`);
        }
        if (typeof vr.invalid_clauses === 'number' && vr.invalid_clauses > 0) {
        bullets.push(`${vr.invalid_clauses} clause${vr.invalid_clauses === 1 ? '' : 's'} failed validation checks.`);
        }
      }
      if (critical > 0) {
        bullets.push(`${critical} critical issue${critical === 1 ? '' : 's'} blocking automation.`);
      }
      if (nonCritical > 0) {
        bullets.push(`${nonCritical} non-critical warning${nonCritical === 1 ? '' : 's'} detected.`);
      }
      if (result.hil_used) {
        bullets.push('Human-in-the-Loop corrections were applied.');
      }
      if (result.error_message) {
        bullets.push(result.error_message);
      }
    } else if (agent === 'DocumentAIAgent' || agent === 'DocumentAiAgent') {
      if (result.document_ai_extracted) {
        bullets.push('Document structure has been extracted with Document AI.');
      }
      if (result.processor_used) {
        bullets.push(`Processor used: ${result.processor_used}.`);
      }
    } else if (agent === 'ExtractionDecisionAgent') {
      if (result.decision_made && result.route) {
        bullets.push(`Routed workflow to the ${result.route} path.`);
      }
    } else if (agent === 'OrchestratorAgent') {
      if (result.connector_system_ready_count) {
        bullets.push(`${result.connector_system_ready_count} clause(s) are ready to be pushed to downstream systems.`);
      }
      if (result.summary) {
        bullets.push(result.summary);
      }
    }

    return bullets;
  }, [selectedAgentEvent]);

  // Map fine-grained agent_progress events
  const selectedProgressEvents = React.useMemo(() => {
    if (!selectedAgentName || agentProgressEvents.length === 0) return [];
    const normalise = (name: string | null | undefined) => (name || '').toLowerCase().replace(/agent$/, '');
    return agentProgressEvents
      .filter(ev => normalise(ev.agent) === normalise(selectedAgentName))
      .sort((a, b) => new Date(a.timestamp || 0).getTime() - new Date(b.timestamp || 0).getTime());
  }, [selectedAgentName, agentProgressEvents]);

  // Latest progress per agent for left-side pipeline
  const progressByAgent: Record<string, any> = React.useMemo(() => {
    const map: Record<string, any> = {};
    const normalise = (name: string | null | undefined) => (name || '').toLowerCase().replace(/agent$/, '');
    (agentProgressEvents || []).forEach((ev: any) => {
      const key = normalise(ev.agent);
      // Always keep the most recent event
      if (!map[key] || (ev.timestamp && new Date(ev.timestamp).getTime() > new Date(map[key].timestamp || 0).getTime())) {
        map[key] = ev;
      }
    });
    return map;
  }, [agentProgressEvents]);

  // Before rendering the contract list, filter out duplicates by file name (or id if available)
  const uniqueContracts = clauses.filter((clause, idx, arr) =>
    arr.findIndex(c => c.clause_name === clause.clause_name) === idx
  );

  return (
    <Box sx={{ position: 'relative', p: { xs: 1, md: 3 }, maxWidth: 700, mx: 'auto', width: '100%' }}>
      {/* Debug log outside JSX */}
      {(() => { console.log('Rendering HIL card with status:', hilStatus); return null; })()}
      
      {/* Meta Data Card */}
      <Card sx={{ mb: 3, p: 0, boxShadow: 3, borderRadius: 3 }}>
        <CardContent>
          <Grid container spacing={2} alignItems="center">
            <Grid item xs={12} sm={6}>
              <Typography variant="caption" color="text.secondary">TITLE</Typography>
              <Typography fontWeight={500}>{contractName || 'Contract Document'}</Typography>
            </Grid>
            <Grid item xs={12} sm={6}>
              <Typography variant="caption" color="text.secondary">DOCUMENT NO</Typography>
              <Typography fontWeight={500}>{id}</Typography>
            </Grid>
          </Grid>
        </CardContent>
      </Card>
      {/* Tabs for AI State, Clauses, PDF */}
      <Card sx={{ p: 0, boxShadow: 3, borderRadius: 3 }}>
        <Tabs value={tab} onChange={(_, v) => setTab(v)} variant="fullWidth" sx={{ borderBottom: 1, borderColor: 'divider', px: 2, pt: 2 }}>
          {tabLabels.map((label, idx) => (
            <Tab key={label} label={label.toUpperCase()} sx={{ fontWeight: 600, letterSpacing: 1 }} />
          ))}
        </Tabs>
        <TabPanel value={tab} index={0}>
          <Box sx={{ width: '100%' }}>
            {/* HIL Execution Sub-Tabs */}
            {hilExecutions.length > 1 && (
              <Box sx={{ mb: 2, borderBottom: 1, borderColor: 'divider' }}>
                <Tabs 
                  value={hilSubTab} 
                  onChange={(_, v) => setHilSubTab(v)} 
                  variant="scrollable"
                  scrollButtons="auto"
                  sx={{ minHeight: 48 }}
                >
                  {hilExecutions.map((hilExec, idx) => (
                    <Tab 
                      key={hilExec.id}
                      label={
                        <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
                          <Typography variant="body2" sx={{ fontWeight: 600 }}>
                            {hilExec.label}
                          </Typography>
                          {hilExec.hilTriggerAgent && (
                            <Chip 
                              label="HIL" 
                              size="small" 
                              color="warning"
                              sx={{ height: 20, fontSize: '0.7rem' }}
                            />
                          )}
                        </Box>
                      }
                      sx={{ textTransform: 'none', minHeight: 48 }}
                    />
                  ))}
                </Tabs>
              </Box>
            )}
            
            {/* Show current HIL execution info */}
            {hilExecutions.length > 1 && hilExecutions[hilSubTab] && (
              <Box sx={{ mb: 2, p: 1.5, bgcolor: '#f5f5f5', borderRadius: 1 }}>
                <Typography variant="caption" color="text.secondary">
                  Viewing state at: {new Date(hilExecutions[hilSubTab].timestamp).toLocaleString()}
                  {hilExecutions[hilSubTab].hilReason && ` • ${hilExecutions[hilSubTab].hilReason}`}
                </Typography>
              </Box>
            )}
            
            {/* Header removed per design: let pipeline speak visually */}
            {/* HIL status and review display - always rendered at the top of the tab */}
            {/* Only show HIL card for the latest execution */}
            {hilCardVisible && hilSubTab === hilExecutions.length - 1 && (
              <Card sx={{ mb: 2, p: 2, bgcolor: '#fff3cd', border: '1px solid #ffeaa7' }}>
                <Typography variant="subtitle2" color="warning.main" sx={{ mb: 1, fontWeight: 600 }}>
                  Human-in-the-Loop Required
                </Typography>
                <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
                  {connectorRecommendations 
                    ? hilReason || 'Clauses have been extracted but require connector selection. Please review and select suitable connectors.'
                    : 'The agentic AI workflow has encountered an issue that requires human review. Please provide your feedback to help resolve the problem.'}
                </Typography>
                {resumeInProgress && (
                  <Typography variant="body2" color="primary" sx={{ mb: 2 }}>
                    Workflow is resuming...
                  </Typography>
                )}
                <Button 
                  variant="contained" 
                  color="warning" 
                  onClick={() => setHilDialogOpen(true)}
                  size="medium"
                  disabled={resumeInProgress}
                >
                  {connectorRecommendations ? 'Select Connectors' : 'Submit HIL Review'}
                </Button>
              </Card>
            )}
            {hilError && (
              <Alert severity="error" sx={{ mb: 2 }}>{hilError}</Alert>
            )}
            {/* Pipeline View + granular right-hand detail panel */}
            <Box sx={{ display: 'flex', flexDirection: { xs: 'column', md: 'row' }, gap: 3, alignItems: { xs: 'stretch', md: 'flex-start' }, mb: 3 }}>
              <Box sx={{ display: 'flex', justifyContent: 'center', flexShrink: 0, width: { xs: '100%', md: 360 } }}>
                {loadingAgentic ? (
                  <Typography align="center" sx={{ width: '100%' }}>Loading...</Typography>
                ) : errorAgentic ? (
                  <Typography color="error" align="center" sx={{ width: '100%' }}>{errorAgentic}</Typography>
                ) : (
                  <ConditionalVerticalPipeline
                    agents={pipelineAgents}
                    currentIdx={currentIdx}
                    events={(agenticHistory && agenticHistory[agenticHistory.length - 1]?.agent_events) || []}
                    orderedAgentNames={orderedAgentNames}
                    onSelectAgent={(name) => setSelectedAgentName(name)}
                    progressByAgent={progressByAgent}
                  />
                )}
              </Box>

              {/* Right-side agent detail panel */}
              <Box sx={{ flex: 1, minWidth: 0 }}>
                <Card sx={{ p: 2, boxShadow: 1, borderRadius: 2 }}>
                  <Box sx={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', mb: 1 }}>
                    <Typography variant="subtitle2" sx={{ fontWeight: 700 }}>
                      {selectedAgentName
                        ? selectedAgentName.replace(/([A-Z])/g, ' $1').replace(/ Agent$/i, '').trim()
                        : 'Agent Details'}
                    </Typography>
                    {selectedAgentEvent && (
                      <Chip
                        label={selectedAgentEvent.status || 'pending'}
                        size="small"
                        sx={{
                          textTransform: 'capitalize',
                          bgcolor: getStatusColor(selectedAgentEvent.status || 'pending'),
                          color: '#fff',
                          fontWeight: 600
                        }}
                      />
                    )}
                  </Box>

                  {!selectedAgentName && (
                    <Typography variant="body2" color="text.secondary">
                      Select a step on the left to see what the Agentic workflow is doing.
                    </Typography>
                  )}

                  {selectedAgentName && !selectedAgentEvent && selectedProgressEvents.length === 0 && (
                    <Typography variant="body2" color="text.secondary">
                      Waiting for this step to start. Live updates will appear here as soon as it begins processing.
                    </Typography>
                  )}

                  {selectedAgentEvent && (
                    <Fade in timeout={250}>
                      <Box>
                        {detailBullets.length > 0 ? (
                          <Box component="ul" sx={{ pl: 3, mb: 1, mt: 1 }}>
                            {detailBullets.map((item, idx) => (
                              <li key={idx}>
                                <Typography variant="body2">{item}</Typography>
                              </li>
                            ))}
                          </Box>
                        ) : (
                          <Typography variant="body2" color="text.secondary" sx={{ mt: 1 }}>
                            This agent has finished running. Expand the Detailed History below to inspect full inputs and outputs.
                          </Typography>
                        )}

                        {selectedProgressEvents.length > 0 && (
                          <Box sx={{ mt: 2 }}>
                            <Typography variant="caption" color="text.secondary" sx={{ mb: 0.5, display: 'block' }}>
                              Live activity
                            </Typography>
                            <Box sx={{ maxHeight: 140, overflow: 'auto', pl: 0.5 }}>
                              {selectedProgressEvents.map((ev, idx) => (
                                <Fade in timeout={200} key={idx}>
                                  <Box sx={{ mb: 0.5 }}>
                                    <Typography variant="caption" color="text.secondary">
                                      {new Date(ev.timestamp || ev.time || Date.now()).toLocaleTimeString()} – {ev.stage || 'progress'}
                                    </Typography>
                                    {ev.message && (
                                      <Typography variant="body2">
                                        {ev.message}
                                      </Typography>
                                    )}
                                  </Box>
                                </Fade>
                              ))}
                            </Box>
                          </Box>
                        )}

                        {selectedAgentEvent.result && (
                          <Box sx={{ mt: 2 }}>
                            <Typography
                              variant="caption"
                              color="text.secondary"
                              sx={{ mb: 0.5, display: 'block', cursor: 'pointer' }}
                              onClick={() => setShowRawJson(prev => !prev)}
                            >
                              {showRawJson ? 'Hide raw result' : 'Show raw result'}
                            </Typography>
                            {showRawJson && (
                              <Box
                                component="pre"
                                sx={{
                                  bgcolor: '#f5f5f5',
                                  p: 1,
                                  borderRadius: 1,
                                  fontSize: '0.75rem',
                                  maxHeight: 180,
                                  overflow: 'auto'
                                }}
                              >
                                {JSON.stringify(selectedAgentEvent.result, null, 2)}
                              </Box>
                            )}
                          </Box>
                        )}
                      </Box>
                    </Fade>
                  )}

                  {!selectedAgentEvent && selectedProgressEvents.length > 0 && (
                    <Fade in timeout={250}>
                      <Box sx={{ mt: 1 }}>
                        <Typography variant="caption" color="text.secondary" sx={{ mb: 0.5, display: 'block' }}>
                          Live activity
                        </Typography>
                        <Box sx={{ maxHeight: 140, overflow: 'auto', pl: 0.5 }}>
                          {selectedProgressEvents.map((ev, idx) => (
                            <Fade in timeout={200} key={idx}>
                              <Box sx={{ mb: 0.5 }}>
                                <Typography variant="caption" color="text.secondary">
                                  {new Date(ev.timestamp || ev.time || Date.now()).toLocaleTimeString()} – {ev.stage || 'progress'}
                                </Typography>
                                {ev.message && (
                                  <Typography variant="body2">
                                    {ev.message}
                                  </Typography>
                                )}
                              </Box>
                            </Fade>
                          ))}
                        </Box>
                      </Box>
                    </Fade>
                  )}
                </Card>
              </Box>
            </Box>
            {/* Detailed History */}
            <Divider sx={{ my: 2 }} />
            <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', mb: 2 }}>
              <Typography variant="h6" sx={{ fontWeight: 600 }}>
                Detailed History
              </Typography>
              <Button
                variant="outlined"
                size="small"
                startIcon={<RefreshIcon />}
                onClick={async () => {
                  setLoadingAgentic(true);
                  try {
                    const [historyRes, contractRes] = await Promise.all([
                      api.get(`/contracts/${id}/history`),
                      api.get(`/contracts/${id}`)
                    ]);
                    setAgenticHistory(historyRes.data || []);
                    if (contractRes.data?.status) {
                      setContractStatus(contractRes.data.status);
                    }
                    if (contractRes.data?.metadata?.pipeline_order) {
                      setPipelineOrder(contractRes.data.metadata.pipeline_order);
                    }
                  } catch (err) {
                    console.error('Failed to refresh:', err);
                    setErrorAgentic('Failed to refresh agentic state');
                  } finally {
                    setLoadingAgentic(false);
                  }
                }}
                disabled={loadingAgentic}
              >
                Refresh
              </Button>
            </Box>
            {agenticHistory.map((history, idx) => (
              <Card key={idx} sx={{ mb: 2, p: 2 }}>
                <Box sx={{ display: 'flex', alignItems: 'center', mb: 2 }}>
                  <Box sx={{ 
                    color: getStatusColor(history.status), 
                    mr: 1, 
                    display: 'flex', 
                    alignItems: 'center' 
                  }}>
                    {getStatusIcon(history.status)}
                  </Box>
                  <Typography variant="h6" sx={{ flexGrow: 1 }}>
                    Phase: {history.phase}
                  </Typography>
                  <Chip 
                    label={history.status} 
                    size="small" 
                    sx={{ 
                      bgcolor: getStatusColor(history.status), 
                      color: 'white',
                      fontWeight: 600
                    }} 
                  />
                </Box>
                
                <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
                  Timestamp: {formatTimestamp(history.timestamp)}
                </Typography>

                {history.data && (
                  <Box sx={{ mb: 2 }}>
                    <Typography variant="subtitle2" sx={{ mb: 1, fontWeight: 600 }}>
                      Phase Data:
                    </Typography>
                    <Box component="pre" sx={{ 
                      bgcolor: '#f5f5f5', 
                      p: 1, 
                      borderRadius: 1, 
                      fontSize: '0.875rem',
                      overflow: 'auto',
                      maxHeight: 200
                    }}>
                      {JSON.stringify(history.data, null, 2)}
                    </Box>
                  </Box>
                )}

                {history.agent_events && history.agent_events.length > 0 && (
                  <Box>
                    <Typography variant="subtitle2" sx={{ mb: 1, fontWeight: 600 }}>
                      Agent Events:
                    </Typography>
                    {renderAgentEvents(history.agent_events)}
                  </Box>
                )}

                {history.progress_events && history.progress_events.length > 0 && (
                  <Box sx={{ mt: 2 }}>
                    <Typography variant="subtitle2" sx={{ mb: 1, fontWeight: 600 }}>
                      Agent Progress:
                    </Typography>
                    <Box sx={{ maxHeight: 220, overflow: 'auto' }}>
                      {history.progress_events.map((ev: any, evIdx: number) => (
                        <Box key={evIdx} sx={{ mb: 1.5 }}>
                          <Typography variant="caption" color="text.secondary">
                            {new Date(ev.timestamp || ev.time || Date.now()).toLocaleString()} – {ev.agent} / {ev.stage}
                          </Typography>
                          {ev.message && (
                            <Typography variant="body2">
                              {ev.message}
                            </Typography>
                          )}
                        </Box>
                      ))}
                    </Box>
                  </Box>
                )}
              </Card>
            ))}
          </Box>
        </TabPanel>
        {/* Notifications moved to app bell */}
        <TabPanel value={tab} index={1}>
          <Box sx={{ display: 'flex', justifyContent: 'center', width: '100%' }}>
            <Card sx={{ mb: 0, p: 0, width: '100%', maxWidth: 700, boxShadow: 1, borderRadius: 2 }}>
              <CardContent>
                <Box sx={{ display: 'flex', justifyContent: 'center', width: '100%' }}>
                  {loadingClauses ? (
                    <Typography align="center" sx={{ width: '100%' }}>Loading...</Typography>
                  ) : errorClauses ? (
                    <Typography color="error" align="center" sx={{ width: '100%' }}>{errorClauses}</Typography>
                  ) : uniqueContracts.length === 0 ? (
                    <Typography align="center" sx={{ width: '100%' }}>No clauses found.</Typography>
                  ) : (
                    <TableContainer component={Paper} sx={{ width: '100%' }}>
                      <Table size="small" stickyHeader>
                        <TableHead>
                          <TableRow>
                            <TableCell>Clause Name</TableCell>
                            <TableCell>Clause Value</TableCell>
                            <TableCell>Associated Connector</TableCell>
                            <TableCell>Validations</TableCell>
                          </TableRow>
                        </TableHead>
                        <TableBody>
                          {uniqueContracts.map((clause, idx) => (
                            <TableRow key={idx}>
                              <TableCell sx={{ fontWeight: 600 }}>{clause.clause_name}</TableCell>
                              <TableCell style={{ whiteSpace: 'pre-line' }}>{clause.clause_value}</TableCell>
                              <TableCell>
                                {clause.connector_id
                                  ? clause.connector_id
                                  : 'Not mapped'}
                              </TableCell>
                              <TableCell>
                                {/* For now we infer basic validation intent; this can be enriched when backend exposes more detail */}
                                {clause.redirect_to_system === false
                                  ? 'Informational only'
                                  : 'Standard connector validation'}
                              </TableCell>
                            </TableRow>
                          ))}
                        </TableBody>
                      </Table>
                    </TableContainer>
                  )}
                </Box>
              </CardContent>
            </Card>
          </Box>
        </TabPanel>
        <TabPanel value={tab} index={2}>
          <Card sx={{ p: 0, mb: 0, width: '100%', boxShadow: 1, borderRadius: 2, display: 'flex', flexDirection: 'column', alignItems: 'center', minHeight: 400, justifyContent: 'center' }}>
            <CardContent sx={{ display: 'flex', flexDirection: 'column', alignItems: 'center', width: '100%' }}>
              {loadingPdf ? (
                <Typography align="center" sx={{ width: '100%' }}>Loading PDF...</Typography>
              ) : errorPdf ? (
                <Typography color="error" align="center" sx={{ width: '100%' }}>{errorPdf}</Typography>
              ) : pdfUrl ? (
                <Box sx={{ width: '100%', height: '100%', minHeight: 400 }}>
                  <iframe
                    src={pdfUrl}
                    width="100%"
                    height="400px"
                    style={{
                      width: '100%',
                      height: '400px',
                      border: 'none',
                      borderRadius: '8px'
                    }}
                    title="Contract PDF"
                    allowFullScreen
                    allow="fullscreen"
                  />
                  <Box sx={{ mt: 2 }}>
                    <Button
                      href={pdfUrl}
                      target="_blank"
                      rel="noopener noreferrer"
                      variant="outlined"
                    >
                      Open PDF in New Tab
                    </Button>
                  </Box>
                </Box>
              ) : (
                <Box sx={{ display: 'flex', flexDirection: 'column', alignItems: 'center', minHeight: 300 }}>
                  <PictureAsPdfIcon sx={{ fontSize: 64, color: 'text.secondary', mb: 2 }} />
                  <Typography variant="h6" color="text.secondary" align="center">
                    PDF Viewer
                  </Typography>
                  <Typography variant="body2" color="text.secondary" align="center">
                    Select the PDF tab to load the contract document
                  </Typography>
                </Box>
              )}
            </CardContent>
          </Card>
        </TabPanel>
        <TabPanel value={tab} index={3}>
          <ChatPanel
            apiEndpoint={`/contracts/${id}/chat`}
            title="Contract Q&A"
            subtitle="Ask questions about this contract."
          />
        </TabPanel>
        <TabPanel value={tab} index={4}>
          <Box sx={{ p: 2 }}>
            {(() => {
              console.log(`[ContractDetailsPage] Rendering Versions tab, versionsLoading: ${versionsLoading}, contractId: ${id}`);
              return null;
            })()}
            <Typography variant="h6" sx={{ mb: 2, display: 'flex', alignItems: 'center', gap: 1 }}>
              <HistoryIcon />
              Contract Versions
            </Typography>
             <Typography variant="body2" color="text.secondary" sx={{ mb: 3 }}>
               Download different versions of this contract
             </Typography>
            {versionsLoading && (
              <Box sx={{ display: 'flex', flexDirection: 'column', justifyContent: 'center', alignItems: 'center', py: 4, gap: 2 }}>
                <Loader />
                <Typography variant="body2" color="text.secondary">
                  Loading contract versions...
                </Typography>
              </Box>
            )}
            <ContractVersionSelector
              contractId={id}
              displayOnly={false} // Allow full functionality in dedicated tab
              onLoadingChange={handleVersionsLoadingChange}
            />
          </Box>
        </TabPanel>
      </Card>
      {/* Human in the Loop Dialog */}
      <Dialog open={humanDialogOpen} onClose={() => setHumanDialogOpen(false)}>
        <DialogTitle>Human in the Loop: Resolve Agent Issue</DialogTitle>
        <DialogContent>
          <Typography color="error" sx={{ mb: 2 }}>
            Validation failed: ambiguous clause. Please review and resolve.
          </Typography>
          <Typography>
            (This is a placeholder for human intervention UI. You can add controls to edit, approve, or comment on the agent's output.)
          </Typography>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setHumanDialogOpen(false)}>Cancel</Button>
          <Button variant="contained" onClick={() => setHumanDialogOpen(false)}>Resolve</Button>
        </DialogActions>
      </Dialog>
      {/* HIL Review Dialog */}
      <Dialog 
        open={hilDialogOpen} 
        onClose={() => {
          setHilDialogOpen(false);
          setEditingClauseId(null);
        }} 
        maxWidth="lg" 
        fullWidth
      >
        <DialogTitle>Submit Human-in-the-Loop Review</DialogTitle>
        <DialogContent>
          {failedAgentError && (
            <Box sx={{ p: 2, bgcolor: '#fff3cd', borderRadius: 1, mb: 2, border: '1px solid #ffeaa7' }}>
              <Typography variant="subtitle2" color="warning.main" sx={{ mb: 1, fontWeight: 600 }}>
                Validation Error:
              </Typography>
              <Typography variant="body2" color="text.secondary">
                {failedAgentError}
              </Typography>
            </Box>
          )}
          
          {connectorRecommendations && Object.keys(connectorRecommendations).length > 0 && (
            <Box sx={{ mb: 3 }}>
              <Box sx={{ p: 2, bgcolor: '#e3f2fd', borderRadius: 1, mb: 2, border: '1px solid #90caf9' }}>
                <Typography variant="subtitle2" color="primary.main" sx={{ mb: 1, fontWeight: 600 }}>
                  Connector Selection Required
                </Typography>
                <Typography variant="body2" color="text.secondary">
                  {hilReason || 'The following clauses have been extracted but do not have connectors assigned. Please select suitable connectors from the recommendations below or map a new connector.'}
                </Typography>
              </Box>
              
              {loadingUnmappedClauses ? (
                <Box sx={{ display: 'flex', justifyContent: 'center', py: 4 }}>
                  <CircularProgress />
                </Box>
              ) : unmappedClauses.length === 0 ? (
                <Typography variant="body2" color="text.secondary" align="center" sx={{ py: 3 }}>
                  No clauses found.
                </Typography>
              ) : (
                <TableContainer component={Paper} sx={{ width: '100%', maxHeight: 500 }}>
                  <Table size="small" stickyHeader>
                    <TableHead>
                      <TableRow>
                        <TableCell sx={{ fontWeight: 600 }}>Status</TableCell>
                        <TableCell sx={{ fontWeight: 600 }}>Clause Name</TableCell>
                        <TableCell sx={{ fontWeight: 600 }}>Clause Value</TableCell>
                        <TableCell sx={{ fontWeight: 600 }}>Recommended Connector</TableCell>
                        <TableCell sx={{ fontWeight: 600 }}>Actions</TableCell>
                      </TableRow>
                    </TableHead>
                    <TableBody>
                      {unmappedClauses.map((clause) => {
                        const clauseId = clause.clause_id;
                        const recommendation = clause.recommendation;
                        const topRecommendation = recommendation?.recommendations?.[0];
                        const isEditing = editingClauseId === clauseId;
                        const isMapped = !!clause.connector_id;
                        const selectedConnectorId = selectedConnectors[clauseId] || clause.connector_id;
                        const displayConnectorId = selectedConnectorId || topRecommendation?.connector_id;
                        const displayRecommendation = selectedConnectorId && selectedConnectorId !== 'NONE'
                          ? recommendation?.recommendations?.find((r: any) => r.connector_id === selectedConnectorId) || topRecommendation
                          : topRecommendation;
                        
                        return (
                          <TableRow 
                            key={clauseId} 
                            sx={{ 
                              '&:hover': { bgcolor: '#f5f5f5' },
                              bgcolor: isMapped && !isEditing ? '#f0f7ff' : 'inherit'
                            }}
                          >
                            <TableCell>
                              {isMapped ? (
                                <Chip 
                                  label="Mapped" 
                                  size="small" 
                                  color="success" 
                                  sx={{ fontWeight: 600 }}
                                />
                              ) : (
                                <Chip 
                                  label="Unmapped" 
                                  size="small" 
                                  color="warning" 
                                  sx={{ fontWeight: 600 }}
                                />
                              )}
                            </TableCell>
                            <TableCell sx={{ fontWeight: 600 }}>{clause.clause_name || recommendation?.clause_name || clauseId}</TableCell>
                            <TableCell style={{ whiteSpace: 'pre-line', maxWidth: 300 }}>
                              {clause.clause_value && clause.clause_value !== 'N/A' ? clause.clause_value : 'Clause value not available'}
                            </TableCell>
                            <TableCell>
                              {isEditing ? (
                                <FormControl fullWidth size="small" sx={{ minWidth: 200 }}>
                                  <InputLabel>Select Connector</InputLabel>
                                  <Select
                                    value={selectedConnectorId === 'NONE' || !selectedConnectorId ? 'NONE' : selectedConnectorId}
                                    label="Select Connector"
                                    onChange={(e) => {
                                      const newValue = e.target.value;
                                      setSelectedConnectors(prev => ({
                                        ...prev,
                                        [clauseId]: newValue === 'NONE' || !newValue ? 'NONE' : newValue
                                      }));
                                    }}
                                  >
                                    {/* Option to skip mapping */}
                                    <MenuItem value="NONE">
                                      <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, width: '100%' }}>
                                        <Typography sx={{ fontStyle: 'italic', color: 'text.secondary' }}>
                                          None - Skip mapping
                                        </Typography>
                                      </Box>
                                    </MenuItem>
                                    {recommendation?.recommendations && recommendation.recommendations.length > 0 && (
                                      <>
                                        <Divider sx={{ my: 0.5 }} />
                                        {/* Show recommended connectors */}
                                        {recommendation.recommendations.map((rec: any, idx: number) => (
                                          <MenuItem key={rec.connector_id} value={rec.connector_id}>
                                            <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, width: '100%' }}>
                                              <Typography>{rec.connector_name}</Typography>
                                              <Chip 
                                                label={`${Math.round((rec.confidence_score || 0) * 100)}%`}
                                                size="small"
                                                color={rec.confidence_score > 0.7 ? 'success' : rec.confidence_score > 0.5 ? 'warning' : 'default'}
                                              />
                                              <Typography variant="caption" color="text.secondary">
                                                (Recommended)
                                              </Typography>
                                            </Box>
                                          </MenuItem>
                                        ))}
                                      </>
                                    )}
                                    {allConnectors.filter(conn => !recommendation?.recommendations?.some((r: any) => r.connector_id === conn.id)).length > 0 && (
                                      <Divider sx={{ my: 0.5 }} />
                                    )}
                                    {/* Show all other connectors */}
                                    {allConnectors
                                      .filter(conn => !recommendation?.recommendations?.some((r: any) => r.connector_id === conn.id))
                                      .map((connector) => (
                                        <MenuItem key={connector.id} value={connector.id}>
                                          {connector.name || connector.id}
                                        </MenuItem>
                                      ))}
                                  </Select>
                                </FormControl>
                              ) : selectedConnectorId === 'NONE' ? (
                                <Box>
                                  <Typography variant="body2" sx={{ fontStyle: 'italic', color: 'text.secondary' }}>
                                    Skipped - No connector mapping
                                  </Typography>
                                </Box>
                              ) : selectedConnectorId && !recommendation?.recommendations?.find((r: any) => r.connector_id === selectedConnectorId) ? (
                                <Box>
                                  <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, mb: 0.5 }}>
                                    <Typography variant="body2" sx={{ fontWeight: 500 }}>
                                      {allConnectors.find(c => c.id === selectedConnectorId)?.name || selectedConnectorId}
                                    </Typography>
                                    {isMapped && (
                                      <CheckCircleIcon sx={{ color: '#4caf50', fontSize: 18 }} />
                                    )}
                                  </Box>
                                  <Typography variant="caption" color="text.secondary" sx={{ display: 'block' }}>
                                    Currently mapped connector
                                  </Typography>
                                </Box>
                              ) : displayRecommendation ? (
                                <Box>
                                  <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, mb: 0.5 }}>
                                    <Typography variant="body2" sx={{ fontWeight: 500 }}>
                                      {displayRecommendation.connector_name}
                                    </Typography>
                                    <Chip 
                                      label={`${Math.round((displayRecommendation.confidence_score || 0) * 100)}% match`}
                                      size="small"
                                      color={displayRecommendation.confidence_score > 0.7 ? 'success' : displayRecommendation.confidence_score > 0.5 ? 'warning' : 'default'}
                                    />
                                    {selectedConnectorId && selectedConnectorId !== 'NONE' && (
                                      <CheckCircleIcon sx={{ color: '#4caf50', fontSize: 18 }} />
                                    )}
                                  </Box>
                                  {displayRecommendation.match_reason && (
                                    <Typography variant="caption" color="text.secondary" sx={{ display: 'block' }}>
                                      {displayRecommendation.match_reason}
                                    </Typography>
                                  )}
                                </Box>
                              ) : (
                                <Typography variant="body2" color="text.secondary">
                                  No recommendation available
                                </Typography>
                              )}
                            </TableCell>
                            <TableCell>
                              {isEditing ? (
                                <Button
                                  size="small"
                                  variant="contained"
                                  color="primary"
                                  onClick={() => {
                                    // Preserve the current selection (which may be auto-selected recommendation)
                                    const currentSelection = displayConnectorId && displayConnectorId !== 'NONE' ? displayConnectorId : null;
                                    if (currentSelection && !selectedConnectorId) {
                                      setSelectedConnectors(prev => ({
                                        ...prev,
                                        [clauseId]: currentSelection
                                      }));
                                    } else if (!currentSelection && selectedConnectorId && selectedConnectorId !== 'NONE') {
                                      // If user cleared selection, set to NONE
                                      setSelectedConnectors(prev => ({
                                        ...prev,
                                        [clauseId]: 'NONE'
                                      }));
                                    }
                                    setEditingClauseId(null);
                                  }}
                                >
                                  Done
                                </Button>
                              ) : (
                                <Button
                                  size="small"
                                  variant="outlined"
                                  startIcon={<EditIcon />}
                                  onClick={() => setEditingClauseId(clauseId)}
                                >
                                  {selectedConnectorId ? 'Change' : 'Map'}
                                </Button>
                              )}
                            </TableCell>
                          </TableRow>
                        );
                      })}
                    </TableBody>
                  </Table>
                </TableContainer>
              )}
              
              {/* Show additional recommendations info if available */}
              {unmappedClauses.length > 0 && (
                <Box sx={{ mt: 2 }}>
                  <Typography variant="caption" color="text.secondary">
                    💡 Click "Map" or "Change" to select a recommended connector, choose from all available connectors, or skip mapping. Mapped clauses are shown with a green status badge.
                  </Typography>
                </Box>
              )}
            </Box>
          )}
          
          {!connectorRecommendations && (
            <Typography sx={{ mb: 2 }}>
              The ValidatorAgent has detected an issue that requires human review. Please provide your comments or corrections below.
            </Typography>
          )}
          
          <TextField
            label={connectorRecommendations ? "Additional Comments (Optional)" : "Your Comments or Corrections"}
            value={hilComment}
            onChange={e => setHilComment(e.target.value)}
            fullWidth
            multiline
            minRows={4}
            placeholder={connectorRecommendations ? "Add any additional comments or notes..." : "Please describe the issue you found or provide corrections to the extracted data..."}
            sx={{ mb: 2 }}
          />
          {hilError && (
            <Box sx={{ p: 2, bgcolor: '#ffebee', borderRadius: 1, mb: 2 }}>
              <Typography color="error" variant="body2">
                {hilError}
              </Typography>
            </Box>
          )}
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setHilDialogOpen(false)}>Cancel</Button>
          <Button 
            variant="contained" 
            onClick={handleHilSubmit} 
            disabled={hilLoading}
            color="warning"
          >
            {hilLoading ? 'Submitting...' : 'Submit Review'}
          </Button>
        </DialogActions>
      </Dialog>
      {/* Agent Details Dialog */}
      <Dialog open={agentDetailIdx !== null} onClose={() => setAgentDetailIdx(null)}>
        <DialogTitle>Agent Details</DialogTitle>
        <DialogContent>
          {agentDetailIdx !== null && agentStates[agentDetailIdx] && (
            <>
              <Typography variant="subtitle2" sx={{ mb: 1 }}>{agentStates[agentDetailIdx].label}</Typography>
              <Typography variant="body2" sx={{ mb: 1 }}>{agentStates[agentDetailIdx].description}</Typography>
              <Typography variant="body2" color="text.secondary">Status: {agentStates[agentDetailIdx].status}</Typography>
              {agentStates[agentDetailIdx].details && (
                <Typography variant="body2" sx={{ mt: 1 }}>{agentStates[agentDetailIdx].details}</Typography>
              )}
              {agentStates[agentDetailIdx].error && (
                <Typography variant="body2" color="error" sx={{ mt: 1 }}>{agentStates[agentDetailIdx].error}</Typography>
              )}
            </>
          )}
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setAgentDetailIdx(null)}>Close</Button>
        </DialogActions>
      </Dialog>
    </Box>
  );
};

export default ContractDetailsTabs; 