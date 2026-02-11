import React, { useState, useCallback, useEffect } from 'react';
import { Box, Paper, Dialog, DialogTitle, DialogContent, List, ListItem, ListItemText, Button, Alert, Snackbar } from '@mui/material';
import ReactFlow, {
  Background,
  Controls,
  ConnectionMode,
  MiniMap,
  addEdge,
  Connection,
  Edge,
  Node,
  useNodesState,
  useEdgesState,
  BackgroundVariant,
  NodeTypes,
} from 'reactflow';
import 'reactflow/dist/style.css';
import AgentPool from './components/AgentPool';
import AgentConfigPanel from './components/AgentConfigPanel';
import PipelineToolbar from './components/PipelineToolbar';
import CustomNode from './components/CustomNode';
import { validatePipeline } from './utils/pipelineValidation';
import { autoConfigureMappings } from './utils/autoMapping';
import pipelineApi from '../../api/pipeline';
import { Pipeline } from '../../types/pipeline';
import styles from './PipelineBuilderPage.module.css';
import { useSearchParams } from 'react-router-dom';

const nodeTypes: NodeTypes = {
  default: CustomNode,
};

export default function PipelineBuilderPage() {
  const [nodes, setNodes, onNodesChange] = useNodesState([]);
  const [edges, setEdges, onEdgesChange] = useEdgesState([]);
  const [selectedNode, setSelectedNode] = useState<Node | null>(null);
  const [loadDialogOpen, setLoadDialogOpen] = useState(false);
  const [pipelines, setPipelines] = useState<Pipeline[]>([]);
  const [currentPipeline, setCurrentPipeline] = useState<Pipeline | null>(null);
  const [snackbar, setSnackbar] = useState({ open: false, message: '', severity: 'success' as 'success' | 'error' | 'info' });
  const [validationResult, setValidationResult] = useState<any>(null);
  const [searchParams] = useSearchParams();

  useEffect(() => {
    // On initial mount, nothing special; we load pipelines explicitly for the load dialog.
  }, []);

  const showSnackbar = (message: string, severity: 'success' | 'error' | 'info') => {
    setSnackbar({ open: true, message, severity });
  };

  const onConnect = useCallback(
    (params: Connection | Edge) => {
      setEdges((eds) => addEdge(params, eds));
      // Clear validation results when pipeline changes
      setValidationResult(null);
      setNodes((nds) => nds.map((n) => ({ ...n, data: { ...n.data, isInvalid: false } })));
    },
    [setEdges]
  );

  const onDragOver = useCallback((event: React.DragEvent) => {
    event.preventDefault();
    event.dataTransfer.dropEffect = 'move';
  }, []);

  const onDrop = useCallback(
    (event: React.DragEvent) => {
      event.preventDefault();
      const agentData = event.dataTransfer.getData('application/reactflow');
      if (!agentData) return;

      const agent = JSON.parse(agentData);
      const reactFlowBounds = (event.target as HTMLElement).getBoundingClientRect();
      
      const position = {
        x: event.clientX - reactFlowBounds.left - 90,
        y: event.clientY - reactFlowBounds.top - 40,
      };

      const newNode: Node = {
        id: `${agent.type}-${Date.now()}`,
        type: 'default',
        position,
        data: {
          label: agent.name,
          agentType: agent.type,
          category: agent.category || 'custom',
          description: agent.description,
          parameters: agent.parameters || [],
          inputs: agent.inputs || [],
          outputs: agent.outputs || [],
          inputMapping: {},
          outputMapping: {},
        },
      };

      // Auto-configure mappings for the new node
      const nodesWithNew = nodes.concat(newNode);
      const autoConfiguredNodes = autoConfigureMappings(nodesWithNew, edges);
      // Auto-configure mappings for the new node
      setNodes((prevNodes) =>
        autoConfigureMappings([...prevNodes, newNode], edges)
      );

      // Clear validation results when pipeline changes
      setValidationResult(null);

      // Clear validation results when pipeline changes
      setValidationResult(null);
    },
    [setNodes]
  );

  const handleSave = async (name: string, description: string) => {
    try {
      const pipelineData = {
        name,
        description,
        nodes: nodes.map(node => ({
          id: node.id,
          type: node.type || 'default',
          position: node.position,
          data: node.data,
        })),
        edges: edges.map(edge => ({
          id: edge.id,
          source: edge.source,
          target: edge.target,
          type: edge.type,
          animated: edge.animated,
          // Persist condition from edge.data if present
          condition: (edge.data as any)?.condition,
        })),
      };

      if (currentPipeline) {
        await pipelineApi.updatePipeline(currentPipeline.id, pipelineData);
        showSnackbar('Pipeline updated successfully', 'success');
      } else {
        const saved = await pipelineApi.createPipeline(pipelineData);
        setCurrentPipeline(saved);
        showSnackbar('Pipeline saved successfully', 'success');
      }
      
      // Refresh local cache of pipelines (used by load dialog)
      try {
        const data = await pipelineApi.listPipelines();
        setPipelines(data);
      } catch {
        // Non-fatal if refresh fails; main save already succeeded
      }
    } catch (error: any) {
      showSnackbar(error.message || 'Failed to save pipeline', 'error');
    }
  };

  const handleLoad = () => {
    setLoadDialogOpen(true);
    // Load list of pipelines for the dialog
    (async () => {
      try {
        const data = await pipelineApi.listPipelines();
        setPipelines(data);
      } catch (error: any) {
        showSnackbar('Failed to load pipelines', 'error');
      }
    })();
  };

  const handleLoadPipeline = async (pipeline: Pipeline) => {
    try {
      const data = await pipelineApi.getPipeline(pipeline.id);
      
      setNodes(data.nodes as Node[]);
      setEdges(data.edges as Edge[]);
      setCurrentPipeline(data);
      setLoadDialogOpen(false);
      showSnackbar('Pipeline loaded successfully', 'success');
    } catch (error: any) {
      showSnackbar(error.message || 'Failed to load pipeline', 'error');
    }
  };

  const handleClear = () => {
    if (nodes.length > 0) {
      if (window.confirm('Are you sure you want to clear the canvas?')) {
        setNodes([]);
        setEdges([]);
        setCurrentPipeline(null);
        setSelectedNode(null);
        setValidationResult(null);
      }
    }
  };

  // Auto-load pipeline when pipelineId is provided in query params (e.g., from Agentic Pipelines page)
  useEffect(() => {
    const pipelineId = searchParams.get('pipelineId');
    if (!pipelineId) return;

    // Avoid reloading if already loaded
    if (currentPipeline && currentPipeline.id === pipelineId) {
      return;
    }

    (async () => {
      try {
        const data = await pipelineApi.getPipeline(pipelineId);
        setNodes(data.nodes as Node[]);
        setEdges(data.edges as Edge[]);
        setCurrentPipeline(data);
        showSnackbar('Pipeline loaded from Agentic Pipelines', 'success');
      } catch (error: any) {
        showSnackbar(error.message || 'Failed to load pipeline', 'error');
      }
    })();
  }, [searchParams, currentPipeline]);

  const handleExecute = async () => {
    if (!currentPipeline) {
      showSnackbar('Please save the pipeline before executing', 'info');
      return;
    }

    try {
      // For now, execute without a specific contract
      await pipelineApi.executePipeline(currentPipeline.id);
      showSnackbar('Pipeline execution started', 'success');
    } catch (error: any) {
      showSnackbar(error.message || 'Failed to execute pipeline', 'error');
    }
  };

  const handleNodeClick = (_: React.MouseEvent, node: Node) => {
    setSelectedNode(node);
  };

  const handleUpdateNodeConfig = (config: Record<string, any>) => {
    if (!selectedNode) return;

    setNodes((nds) =>
      nds.map((n) =>
        n.id === selectedNode.id
          ? { 
              ...n, 
              data: { 
                ...n.data, 
                config: config.config || config,
                inputMapping: config.inputMapping || n.data.inputMapping || {},
                outputMapping: config.outputMapping || n.data.outputMapping || {},
              } 
            }
          : n
      )
    );
    
    showSnackbar('Configuration updated', 'success');
  };

  const handleValidate = () => {
    const result = validatePipeline(nodes, edges);
    setValidationResult(result);
    
    // Highlight invalid nodes
    if (result.nodeErrors && Object.keys(result.nodeErrors).length > 0) {
      setNodes((nds) =>
        nds.map((n) => ({
          ...n,
          data: {
            ...n.data,
            isInvalid: result.nodeErrors[n.id] !== undefined,
          },
        }))
      );
    } else {
      // Clear invalid markers
      setNodes((nds) =>
        nds.map((n) => ({
          ...n,
          data: {
            ...n.data,
            isInvalid: false,
          },
        }))
      );
    }
    
    return result;
  };

  const handleAutoConfigureMappings = () => {
    const updatedNodes = autoConfigureMappings(nodes, edges);
    setNodes(updatedNodes);
    showSnackbar('Input/output mappings configured automatically', 'success');
    
    // Re-validate after auto-configuration
    setTimeout(() => {
      const result = validatePipeline(updatedNodes, edges);
      setValidationResult(result);
    }, 100);
  };

  return (
    <Box className={styles.container}>
      <PipelineToolbar
        nodes={nodes}
        edges={edges}
        onSave={handleSave}
        onLoad={handleLoad}
        onClear={handleClear}
        onExecute={handleExecute}
        onValidate={handleValidate}
        onAutoConfigureMappings={handleAutoConfigureMappings}
        pipelineName={currentPipeline?.name || 'Untitled Pipeline'}
      />
      
      <Box className={styles.content}>
        <AgentPool />
        
        <Paper 
          className={styles.canvas}
          sx={{
            borderRadius: 2,
            overflow: 'hidden',
            boxShadow: '0 4px 16px rgba(0,0,0,0.1)',
            border: '1px solid #e0e0e0',
            position: 'relative',
          }}
        >
          <ReactFlow
            nodes={nodes}
            nodeTypes={nodeTypes}
            style={{ width: '100%', height: '100%' }}
            edges={edges.map(edge => {
              const condition = (edge.data as any)?.condition;
              const edgeId = edge.id || `${edge.source}-${edge.target}`;
              const isInvalid = validationResult?.edgeErrors?.[edgeId] !== undefined;
              
              const getEdgeColor = () => {
                if (isInvalid) return '#f44336';
                if (condition === 'success') return '#4caf50';
                if (condition === 'failure') return '#f44336';
                if (condition?.startsWith('custom_')) return '#ff9800';
                return '#2196f3';
              };
              const edgeColor = getEdgeColor();
              
              return {
                ...edge,
                style: {
                  stroke: isInvalid ? '#f44336' : (condition ? edgeColor : '#b1b1b7'),
                  strokeWidth: isInvalid ? 4 : (condition ? 3 : 2.5),
                  strokeDasharray: isInvalid ? '5,5' : undefined,
                  transition: 'all 0.2s ease',
                },
                label: condition
                  ? `${condition === 'success' ? '✓' : condition === 'failure' ? '✗' : '⚡'} ${condition.replace('custom_', '')}`
                  : undefined,
                labelStyle: {
                  fill: edgeColor,
                  fontWeight: 700,
                  fontSize: '11px',
                },
                labelBgStyle: {
                  fill: 'white',
                  fillOpacity: 0.95,
                  stroke: edgeColor,
                  strokeWidth: 1,
                },
                animated: !condition || condition === 'success',
              };
            })}
            onNodesChange={onNodesChange}
            onEdgesChange={onEdgesChange}
            onConnect={onConnect}
            onDrop={onDrop}
            onDragOver={onDragOver}
            connectionMode={ConnectionMode.Loose}
            onNodeClick={handleNodeClick}
            onEdgeClick={(_, edge) => {
              // Allow editing edge condition on click
              const currentCondition = (edge.data as any)?.condition || '';
              const condition = prompt(
                'Enter edge condition:\n- "success" for success path\n- "failure" for failure path\n- "custom_X" for custom condition\n- Leave empty for parallel execution',
                currentCondition
              );
              if (condition !== null) {
                const trimmed = condition.trim();
                setEdges((eds) =>
                  eds.map((e) =>
                    e.id === edge.id
                      ? {
                          ...e,
                          data: {
                            ...(e.data || {}),
                            condition: trimmed || undefined,
                          },
                        }
                      : e
                  )
                );
                showSnackbar('Edge condition updated', 'success');
              }
            }}
            fitView
            fitViewOptions={{ padding: 0.2, maxZoom: 1.5 }}
            defaultEdgeOptions={{
              type: 'smoothstep',
              animated: false,
            }}
            minZoom={0.1}
            maxZoom={2}
          >
            <Background 
              variant={BackgroundVariant.Dots} 
              gap={20} 
              size={1.5}
              color="#e0e0e0"
            />
            <Controls 
              style={{
                boxShadow: '0 2px 8px rgba(0,0,0,0.1)',
                borderRadius: 8,
              }}
            />
            <MiniMap 
              style={{
                backgroundColor: '#fafafa',
                border: '1px solid #e0e0e0',
                borderRadius: 8,
              }}
              nodeColor={(node) => {
                const category = node.data?.category || 'custom';
                const colors: Record<string, string> = {
                  extraction: '#4caf50',
                  analysis: '#2196f3',
                  validation: '#ff9800',
                  automation: '#9c27b0',
                  integration: '#f44336',
                  ml: '#00bcd4',
                  orchestration: '#9c27b0',
                  renewal: '#e91e63',
                  mapping: '#795548',
                  custom: '#9e9e9e',
                };
                return colors[category] || '#757575';
              }}
            />
          </ReactFlow>
        </Paper>
        
        {selectedNode && (
          <Box
            sx={{
              position: 'absolute',
              right: 16,
              top: 16,
              bottom: 16,
              zIndex: 1000,
              pointerEvents: 'none',
            }}
          >
            <Box sx={{ pointerEvents: 'auto', height: '100%' }}>
              <AgentConfigPanel
                node={selectedNode}
                onClose={() => setSelectedNode(null)}
                onUpdate={handleUpdateNodeConfig}
                allNodes={nodes}
              />
            </Box>
          </Box>
        )}
      </Box>

      {/* Load Pipeline Dialog */}
      <Dialog 
        open={loadDialogOpen} 
        onClose={() => setLoadDialogOpen(false)}
        maxWidth="sm"
        fullWidth
      >
        <DialogTitle>Load Pipeline</DialogTitle>
        <DialogContent>
          {pipelines.length === 0 ? (
            <Alert severity="info">No saved pipelines found</Alert>
          ) : (
            <List>
              {pipelines.map((pipeline: Pipeline) => (
                <ListItem
                  key={pipeline.id}
                  button
                  onClick={() => handleLoadPipeline(pipeline)}
                  sx={{
                    border: '1px solid #e0e0e0',
                    borderRadius: 1,
                    mb: 1,
                    '&:hover': {
                      bgcolor: '#f5f5f5',
                    },
                  }}
                >
                  <ListItemText
                    primary={pipeline.name}
                    secondary={
                      <>
                        {pipeline.description && <span>{pipeline.description}<br /></span>}
                        <span>Nodes: {pipeline.nodes.length}, Edges: {pipeline.edges.length}</span>
                        <br />
                        <span>Updated: {new Date(pipeline.updated_at).toLocaleString()}</span>
                      </>
                    }
                  />
                </ListItem>
              ))}
            </List>
          )}
          <Box sx={{ mt: 2, display: 'flex', justifyContent: 'flex-end' }}>
            <Button onClick={() => setLoadDialogOpen(false)}>Close</Button>
          </Box>
        </DialogContent>
      </Dialog>

      {/* Snackbar for notifications */}
      <Snackbar
        open={snackbar.open}
        autoHideDuration={4000}
        onClose={() => setSnackbar({ ...snackbar, open: false })}
        anchorOrigin={{ vertical: 'bottom', horizontal: 'right' }}
      >
        <Alert severity={snackbar.severity} sx={{ width: '100%' }}>
          {snackbar.message}
        </Alert>
      </Snackbar>
    </Box>
  );
}

