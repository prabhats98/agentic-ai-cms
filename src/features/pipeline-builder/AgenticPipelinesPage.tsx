import React, { useEffect, useState, useCallback } from 'react';
import {
  Box,
  Paper,
  Typography,
  Button,
  IconButton,
  Chip,
  List,
  ListItem,
  ListItemText,
  ListItemSecondaryAction,
  CircularProgress,
  Dialog,
  DialogTitle,
  DialogContent,
  DialogContentText,
  DialogActions,
  Alert,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  Accordion,
  AccordionSummary,
  AccordionDetails,
  Divider,
  Badge,
  Tooltip,
  Tabs,
  Tab,
} from '@mui/material';
import EditIcon from '@mui/icons-material/Edit';
import DeleteIcon from '@mui/icons-material/Delete';
import RefreshIcon from '@mui/icons-material/Refresh';
import AddIcon from '@mui/icons-material/Add';
import HistoryIcon from '@mui/icons-material/History';
import VisibilityIcon from '@mui/icons-material/Visibility';
import CheckCircleIcon from '@mui/icons-material/CheckCircle';
import ErrorIcon from '@mui/icons-material/Error';
import PlayArrowIcon from '@mui/icons-material/PlayArrow';
import CancelIcon from '@mui/icons-material/Cancel';
import ExpandMoreIcon from '@mui/icons-material/ExpandMore';
import { useNavigate } from 'react-router-dom';
import pipelineApi from '../../api/pipeline';
import { Pipeline, PipelineExecution } from '../../types/pipeline';

const AgenticPipelinesPage: React.FC = () => {
  const [pipelines, setPipelines] = useState<Pipeline[]>([]);
  const [loading, setLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<Pipeline | null>(null);
  const [selectedPipeline, setSelectedPipeline] = useState<Pipeline | null>(null);
  const [executions, setExecutions] = useState<PipelineExecution[]>([]);
  const [executionsLoading, setExecutionsLoading] = useState<boolean>(false);
  const [executionDetail, setExecutionDetail] = useState<PipelineExecution | null>(null);
  const [detailDialogOpen, setDetailDialogOpen] = useState<boolean>(false);
  const [tabValue, setTabValue] = useState<number>(0);
  const [executionCounts, setExecutionCounts] = useState<Record<string, number>>({});
  const navigate = useNavigate();

  const loadPipelines = useCallback(async () => {
    try {
      setLoading(true);
      setError(null);
      const data = await pipelineApi.listPipelines();
      setPipelines(data);
      
      // Load execution counts for each pipeline
      const counts: Record<string, number> = {};
      await Promise.all(
        data.map(async (pipeline) => {
          try {
            const executions = await pipelineApi.listPipelineExecutions(pipeline.id);
            counts[pipeline.id] = executions.length;
          } catch {
            counts[pipeline.id] = 0;
          }
        })
      );
      setExecutionCounts(counts);
    } catch (err: any) {
      setError(err?.message || 'Failed to load pipelines');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadPipelines();
  }, [loadPipelines]);

  const handleEdit = (pipeline: Pipeline) => {
    // Navigate to pipeline builder and load this pipeline by query param
    navigate(`/pipeline-builder?pipelineId=${encodeURIComponent(pipeline.id)}`);
  };

  const handleDelete = async () => {
    if (!deleteTarget) return;
    try {
      await pipelineApi.deletePipeline(deleteTarget.id);
      setDeleteTarget(null);
      await loadPipelines();
    } catch (err: any) {
      setError(err?.message || 'Failed to delete pipeline');
    }
  };

  const formatDate = (iso?: string) => {
    if (!iso) return '';
    try {
      return new Date(iso).toLocaleString();
    } catch {
      return iso;
    }
  };

  const formatDuration = (startTime?: string, endTime?: string) => {
    if (!startTime) return 'N/A';
    try {
      const start = new Date(startTime);
      const end = endTime ? new Date(endTime) : new Date();
      const diffMs = end.getTime() - start.getTime();
      const diffSecs = Math.floor(diffMs / 1000);
      const diffMins = Math.floor(diffSecs / 60);
      const diffHours = Math.floor(diffMins / 60);
      
      if (diffHours > 0) {
        return `${diffHours}h ${diffMins % 60}m`;
      } else if (diffMins > 0) {
        return `${diffMins}m ${diffSecs % 60}s`;
      } else {
        return `${diffSecs}s`;
      }
    } catch {
      return 'N/A';
    }
  };

  const handleViewExecutions = async (pipeline: Pipeline) => {
    setSelectedPipeline(pipeline);
    setTabValue(0);
    await loadExecutions(pipeline.id);
  };

  const loadExecutions = async (pipelineId: string) => {
    try {
      setExecutionsLoading(true);
      const data = await pipelineApi.listPipelineExecutions(pipelineId);
      setExecutions(data);
    } catch (err: any) {
      setError(err?.message || 'Failed to load executions');
    } finally {
      setExecutionsLoading(false);
    }
  };

  const handleViewExecutionDetail = async (execution: PipelineExecution) => {
    try {
      const detail = await pipelineApi.getExecution(execution.id);
      setExecutionDetail(detail);
      setDetailDialogOpen(true);
    } catch (err: any) {
      setError(err?.message || 'Failed to load execution details');
    }
  };

  const getStatusColor = (status: string) => {
    switch (status) {
      case 'completed':
        return 'success';
      case 'failed':
        return 'error';
      case 'running':
        return 'info';
      case 'cancelled':
        return 'default';
      default:
        return 'warning';
    }
  };

  const getStatusIcon = (status: string): React.ReactElement | undefined => {
    switch (status) {
      case 'completed':
        return <CheckCircleIcon fontSize="small" />;
      case 'failed':
        return <ErrorIcon fontSize="small" />;
      case 'running':
        return <PlayArrowIcon fontSize="small" />;
      case 'cancelled':
        return <CancelIcon fontSize="small" />;
      default:
        return undefined;
    }
  };

  return (
    <Box sx={{ p: 3 }}>
      <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', mb: 3 }}>
        <Box>
          <Typography variant="h5" sx={{ fontWeight: 600 }} gutterBottom>
            Agentic Pipelines
          </Typography>
          <Typography variant="body2" color="text.secondary">
            View, edit, and manage your saved agentic pipelines.
          </Typography>
        </Box>
        <Box sx={{ display: 'flex', gap: 1 }}>
          <Button
            variant="outlined"
            startIcon={<RefreshIcon />}
            onClick={loadPipelines}
            disabled={loading}
          >
            Refresh
          </Button>
          <Button
            variant="contained"
            startIcon={<AddIcon />}
            onClick={() => navigate('/pipeline-builder')}
          >
            New Pipeline
          </Button>
        </Box>
      </Box>

      {error && (
        <Alert severity="error" sx={{ mb: 2 }}>
          {error}
        </Alert>
      )}

      <Paper sx={{ p: 2, minHeight: 200 }}>
        {loading ? (
          <Box sx={{ display: 'flex', justifyContent: 'center', alignItems: 'center', minHeight: 200 }}>
            <CircularProgress />
          </Box>
        ) : pipelines.length === 0 ? (
          <Box sx={{ textAlign: 'center', py: 4 }}>
            <Typography variant="body1" color="text.secondary">
              No pipelines found. Create your first agentic pipeline from the Pipeline Builder.
            </Typography>
          </Box>
        ) : (
          <List>
            {pipelines.map((pipeline) => (
              <ListItem
                key={pipeline.id}
                divider
                sx={{
                  '&:hover': {
                    bgcolor: '#fafafa',
                  },
                }}
              >
                <ListItemText
                  primary={
                    <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, flexWrap: 'wrap' }}>
                      <Typography variant="subtitle1" sx={{ fontWeight: 600 }}>
                        {pipeline.name || 'Untitled Pipeline'}
                      </Typography>
                      <Chip
                        label={pipeline.status || 'draft'}
                        size="small"
                        color={pipeline.status === 'active' ? 'success' : pipeline.status === 'archived' ? 'default' : 'warning'}
                        sx={{ textTransform: 'capitalize' }}
                      />
                      {executionCounts[pipeline.id] !== undefined && (
                        <Badge badgeContent={executionCounts[pipeline.id]} color="primary" showZero>
                          <Chip
                            icon={<HistoryIcon />}
                            label="Executions"
                            size="small"
                            variant="outlined"
                          />
                        </Badge>
                      )}
                    </Box>
                  }
                  secondary={
                    <>
                      {pipeline.description && (
                        <Typography variant="body2" color="text.secondary">
                          {pipeline.description}
                        </Typography>
                      )}
                      <Typography variant="caption" color="text.secondary" display="block">
                        Created: {formatDate(pipeline.created_at)} • Updated: {formatDate(pipeline.updated_at)}
                      </Typography>
                    </>
                  }
                />
                <ListItemSecondaryAction>
                  <Tooltip title="View Execution History">
                    <IconButton 
                      edge="end" 
                      aria-label="history" 
                      onClick={() => handleViewExecutions(pipeline)} 
                      sx={{ mr: 1 }}
                    >
                      <HistoryIcon />
                    </IconButton>
                  </Tooltip>
                  <Tooltip title="Edit Pipeline">
                    <IconButton edge="end" aria-label="edit" onClick={() => handleEdit(pipeline)} sx={{ mr: 1 }}>
                      <EditIcon />
                    </IconButton>
                  </Tooltip>
                  <Tooltip title="Delete Pipeline">
                    <IconButton
                      edge="end"
                      aria-label="delete"
                      onClick={() => setDeleteTarget(pipeline)}
                    >
                      <DeleteIcon />
                    </IconButton>
                  </Tooltip>
                </ListItemSecondaryAction>
              </ListItem>
            ))}
          </List>
        )}
      </Paper>

      <Dialog
        open={Boolean(deleteTarget)}
        onClose={() => setDeleteTarget(null)}
      >
        <DialogTitle>Delete Pipeline</DialogTitle>
        <DialogContent>
          <DialogContentText>
            Are you sure you want to delete the pipeline{' '}
            <strong>{deleteTarget?.name || deleteTarget?.id}</strong>? This action cannot be undone.
          </DialogContentText>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setDeleteTarget(null)}>Cancel</Button>
          <Button onClick={handleDelete} color="error" variant="contained">
            Delete
          </Button>
        </DialogActions>
      </Dialog>

      {/* Execution History Dialog */}
      <Dialog
        open={Boolean(selectedPipeline)}
        onClose={() => {
          setSelectedPipeline(null);
          setExecutions([]);
        }}
        maxWidth="lg"
        fullWidth
      >
        <DialogTitle>
          <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <Box>
              <Typography variant="h6" sx={{ fontWeight: 600 }}>
                Execution History
              </Typography>
              <Typography variant="body2" color="text.secondary">
                {selectedPipeline?.name || 'Pipeline'}
              </Typography>
            </Box>
            <IconButton
              onClick={() => {
                if (selectedPipeline) {
                  loadExecutions(selectedPipeline.id);
                }
              }}
              disabled={executionsLoading}
            >
              <RefreshIcon />
            </IconButton>
          </Box>
        </DialogTitle>
        <DialogContent>
          <Tabs value={tabValue} onChange={(_, newValue) => setTabValue(newValue)} sx={{ mb: 2 }}>
            <Tab label="Execution History" />
            <Tab label="Current State" />
          </Tabs>

          {tabValue === 0 && (
            <Box>
              {executionsLoading ? (
                <Box sx={{ display: 'flex', justifyContent: 'center', p: 3 }}>
                  <CircularProgress />
                </Box>
              ) : executions.length === 0 ? (
                <Alert severity="info">
                  No executions found for this pipeline. Execute the pipeline to see execution history.
                </Alert>
              ) : (
                <TableContainer>
                  <Table>
                    <TableHead>
                      <TableRow>
                        <TableCell>Status</TableCell>
                        <TableCell>Start Time</TableCell>
                        <TableCell>End Time</TableCell>
                        <TableCell>Duration</TableCell>
                        <TableCell>Contract ID</TableCell>
                        <TableCell>Actions</TableCell>
                      </TableRow>
                    </TableHead>
                    <TableBody>
                      {executions.map((execution) => (
                        <TableRow key={execution.id} hover>
                          <TableCell>
                            <Chip
                              icon={getStatusIcon(execution.status) || undefined}
                              label={execution.status}
                              color={getStatusColor(execution.status) as any}
                              size="small"
                            />
                          </TableCell>
                          <TableCell>{formatDate(execution.start_time)}</TableCell>
                          <TableCell>{formatDate(execution.end_time)}</TableCell>
                          <TableCell>
                            {formatDuration(execution.start_time, execution.end_time)}
                          </TableCell>
                          <TableCell>
                            {execution.contract_id ? (
                              <Typography variant="body2" sx={{ fontFamily: 'monospace', fontSize: '0.75rem' }}>
                                {execution.contract_id.substring(0, 8)}...
                              </Typography>
                            ) : (
                              <Typography variant="body2" color="text.secondary">
                                N/A
                              </Typography>
                            )}
                          </TableCell>
                          <TableCell>
                            <Button
                              size="small"
                              startIcon={<VisibilityIcon />}
                              onClick={() => handleViewExecutionDetail(execution)}
                            >
                              View Details
                            </Button>
                          </TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                </TableContainer>
              )}
            </Box>
          )}

          {tabValue === 1 && (
            <Box>
              {executionsLoading ? (
                <Box sx={{ display: 'flex', justifyContent: 'center', p: 3 }}>
                  <CircularProgress />
                </Box>
              ) : (
                <Box>
                  {executions.length === 0 ? (
                    <Alert severity="info">
                      No executions found. Execute the pipeline to see current state.
                    </Alert>
                  ) : executions.filter(e => e.status === 'running').length === 0 ? (
                    <Alert severity="info">
                      No running executions. All executions have completed. Check the Execution History tab for details.
                    </Alert>
                  ) : (
                    <Box>
                      <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
                        {executions.filter(e => e.status === 'running').length} execution(s) currently running
                      </Typography>
                      {executions
                        .filter(e => e.status === 'running')
                        .map((execution) => (
                          <Accordion key={execution.id} defaultExpanded sx={{ mb: 2 }}>
                            <AccordionSummary expandIcon={<ExpandMoreIcon />}>
                              <Box sx={{ display: 'flex', alignItems: 'center', gap: 2, width: '100%' }}>
                                <Chip
                                  icon={getStatusIcon(execution.status) || undefined}
                                  label="Running"
                                  color="info"
                                  size="small"
                                />
                                <Typography variant="body2" color="text.secondary">
                                  Started: {formatDate(execution.start_time)}
                                </Typography>
                                <Typography variant="body2" color="text.secondary">
                                  Duration: {formatDuration(execution.start_time)}
                                </Typography>
                              </Box>
                            </AccordionSummary>
                            <AccordionDetails>
                              <Box sx={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
                                <Box>
                                  <Typography variant="body2" sx={{ mb: 1 }}>
                                    <strong>Execution ID:</strong> {execution.id}
                                  </Typography>
                                  {execution.contract_id && (
                                    <Typography variant="body2" sx={{ mb: 1 }}>
                                      <strong>Contract ID:</strong> {execution.contract_id}
                                    </Typography>
                                  )}
                                </Box>
                                <Button
                                  variant="outlined"
                                  size="small"
                                  startIcon={<VisibilityIcon />}
                                  onClick={() => handleViewExecutionDetail(execution)}
                                  sx={{ alignSelf: 'flex-start' }}
                                >
                                  View Current State Details
                                </Button>
                                <Alert severity="info">
                                  Execution is currently running. Click "View Current State Details" to see real-time progress.
                                </Alert>
                              </Box>
                            </AccordionDetails>
                          </Accordion>
                        ))}
                    </Box>
                  )}
                </Box>
              )}
            </Box>
          )}
        </DialogContent>
        <DialogActions>
          <Button onClick={() => {
            setSelectedPipeline(null);
            setExecutions([]);
          }}>
            Close
          </Button>
        </DialogActions>
      </Dialog>

      {/* Execution Detail Dialog */}
      <Dialog
        open={detailDialogOpen}
        onClose={() => {
          setDetailDialogOpen(false);
          setExecutionDetail(null);
        }}
        maxWidth="md"
        fullWidth
      >
        {executionDetail && (
          <>
            <DialogTitle>
              <Box sx={{ display: 'flex', alignItems: 'center', gap: 2 }}>
                <Chip
                  icon={getStatusIcon(executionDetail.status) || undefined}
                  label={executionDetail.status}
                  color={getStatusColor(executionDetail.status) as any}
                />
                <Typography variant="h6">Execution Details</Typography>
              </Box>
            </DialogTitle>
            <DialogContent>
              <Box sx={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
                <Box>
                  <Typography variant="subtitle2" sx={{ fontWeight: 600, mb: 1 }}>
                    Execution Information
                  </Typography>
                  <Box sx={{ pl: 2 }}>
                    <Typography variant="body2">
                      <strong>Execution ID:</strong> {executionDetail.id}
                    </Typography>
                    <Typography variant="body2">
                      <strong>Pipeline ID:</strong> {executionDetail.pipeline_id}
                    </Typography>
                    {executionDetail.contract_id && (
                      <Typography variant="body2">
                        <strong>Contract ID:</strong> {executionDetail.contract_id}
                      </Typography>
                    )}
                    <Typography variant="body2">
                      <strong>Start Time:</strong> {formatDate(executionDetail.start_time)}
                    </Typography>
                    {executionDetail.end_time && (
                      <Typography variant="body2">
                        <strong>End Time:</strong> {formatDate(executionDetail.end_time)}
                      </Typography>
                    )}
                    <Typography variant="body2">
                      <strong>Duration:</strong> {formatDuration(executionDetail.start_time, executionDetail.end_time)}
                    </Typography>
                  </Box>
                </Box>

                {executionDetail.error && (
                  <Alert severity="error">
                    <Typography variant="subtitle2" sx={{ fontWeight: 600, mb: 0.5 }}>
                      Error
                    </Typography>
                    <Typography variant="body2">{executionDetail.error}</Typography>
                  </Alert>
                )}

                {executionDetail.results && (
                  <Accordion>
                    <AccordionSummary expandIcon={<ExpandMoreIcon />}>
                      <Typography variant="subtitle2" sx={{ fontWeight: 600 }}>
                        Execution Results
                      </Typography>
                    </AccordionSummary>
                    <AccordionDetails>
                      <Box sx={{ maxHeight: 400, overflowY: 'auto' }}>
                        <pre style={{ 
                          fontSize: '0.75rem', 
                          margin: 0,
                          padding: '8px',
                          backgroundColor: '#f5f5f5',
                          borderRadius: '4px',
                          overflow: 'auto'
                        }}>
                          {JSON.stringify(executionDetail.results, null, 2)}
                        </pre>
                      </Box>
                    </AccordionDetails>
                  </Accordion>
                )}

                {executionDetail.current_state && (
                  <Accordion defaultExpanded>
                    <AccordionSummary expandIcon={<ExpandMoreIcon />}>
                      <Typography variant="subtitle2" sx={{ fontWeight: 600 }}>
                        Current State
                      </Typography>
                    </AccordionSummary>
                    <AccordionDetails>
                      <Box>
                        {executionDetail.current_state.contract_status && (
                          <Box sx={{ mb: 2 }}>
                            <Typography variant="body2" sx={{ fontWeight: 600, mb: 0.5 }}>
                              Contract Status:
                            </Typography>
                            <Chip 
                              label={executionDetail.current_state.contract_status} 
                              size="small"
                              color={executionDetail.current_state.contract_status === 'completed' ? 'success' : 'info'}
                            />
                          </Box>
                        )}
                        
                        {executionDetail.current_state.latest_state && (
                          <Box sx={{ mb: 2 }}>
                            <Typography variant="body2" sx={{ fontWeight: 600, mb: 0.5 }}>
                              Latest State:
                            </Typography>
                            <Box sx={{ 
                              p: 1, 
                              bgcolor: '#f5f5f5', 
                              borderRadius: 1,
                              maxHeight: 200,
                              overflowY: 'auto'
                            }}>
                              <pre style={{ fontSize: '0.75rem', margin: 0 }}>
                                {JSON.stringify(executionDetail.current_state.latest_state, null, 2)}
                              </pre>
                            </Box>
                          </Box>
                        )}

                        {executionDetail.current_state.state_history && 
                         executionDetail.current_state.state_history.length > 0 && (
                          <Box>
                            <Typography variant="body2" sx={{ fontWeight: 600, mb: 1 }}>
                              State History:
                            </Typography>
                            <List dense>
                              {executionDetail.current_state.state_history.map((state: any, index: number) => (
                                <ListItem key={index} divider>
                                  <ListItemText
                                    primary={
                                      <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
                                        <Typography variant="body2" sx={{ fontWeight: 600 }}>
                                          {state.status || state.state || 'Unknown'}
                                        </Typography>
                                        {state.timestamp && (
                                          <Typography variant="caption" color="text.secondary">
                                            {formatDate(state.timestamp)}
                                          </Typography>
                                        )}
                                      </Box>
                                    }
                                    secondary={
                                      state.message && (
                                        <Typography variant="caption" color="text.secondary">
                                          {state.message}
                                        </Typography>
                                      )
                                    }
                                  />
                                </ListItem>
                              ))}
                            </List>
                          </Box>
                        )}
                      </Box>
                    </AccordionDetails>
                  </Accordion>
                )}

                {executionDetail.results?.agent_events && executionDetail.results.agent_events.length > 0 && (
                  <Accordion>
                    <AccordionSummary expandIcon={<ExpandMoreIcon />}>
                      <Typography variant="subtitle2" sx={{ fontWeight: 600 }}>
                        Agent Events ({executionDetail.results.agent_events.length})
                      </Typography>
                    </AccordionSummary>
                    <AccordionDetails>
                      <List dense>
                        {executionDetail.results.agent_events.map((event: any, index: number) => (
                          <ListItem key={index} divider>
                            <ListItemText
                              primary={
                                <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
                                  <Typography variant="body2" sx={{ fontWeight: 600 }}>
                                    {event.agent || 'Unknown Agent'}
                                  </Typography>
                                  <Chip
                                    label={event.status || 'unknown'}
                                    size="small"
                                    color={
                                      event.status === 'completed' ? 'success' :
                                      event.status === 'failed' ? 'error' : 'default'
                                    }
                                  />
                                </Box>
                              }
                              secondary={
                                event.result && (
                                  <Typography variant="caption" color="text.secondary" component="div">
                                    {typeof event.result === 'string' 
                                      ? event.result 
                                      : JSON.stringify(event.result, null, 2)}
                                  </Typography>
                                )
                              }
                            />
                          </ListItem>
                        ))}
                      </List>
                    </AccordionDetails>
                  </Accordion>
                )}
              </Box>
            </DialogContent>
            <DialogActions>
              <Button onClick={() => {
                setDetailDialogOpen(false);
                setExecutionDetail(null);
              }}>
                Close
              </Button>
            </DialogActions>
          </>
        )}
      </Dialog>
    </Box>
  );
};

export default AgenticPipelinesPage;


