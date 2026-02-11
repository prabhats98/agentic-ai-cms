import React, { useState, useEffect } from 'react';
import {
  Box,
  Paper,
  Typography,
  Button,
  Alert,
  CircularProgress,
  Chip,
  Grid,
  Card,
  CardContent,
  CardActions,
  Dialog,
  DialogTitle,
  DialogContent,
  DialogActions,
  TextField,
  FormControl,
  InputLabel,
  Select,
  MenuItem,
  Switch,
  FormControlLabel,
  Accordion,
  AccordionSummary,
  AccordionDetails,
  List,
  ListItem,
  ListItemText,
  ListItemIcon,
  Divider
} from '@mui/material';
import {
  ExpandMore as ExpandMoreIcon,
  PlayArrow as PlayIcon,
  Edit as EditIcon,
  Add as AddIcon,
  CheckCircle as CheckCircleIcon,
  Warning as WarningIcon,
  Info as InfoIcon
} from '@mui/icons-material';
import { pipelineRecommendationAPI, PipelineRecommendation as PipelineRecommendationType, RecommendedAgent, AgentDefinition } from '../../api/pipelineRecommendation';
import AgentSequenceEditor from './AgentSequenceEditor';
import CustomAgentCreator from './CustomAgentCreator';

interface PipelineRecommendationProps {
  contractType: string;
  taxonomyId?: string;
  contractMetadata?: Record<string, any>;
  onPipelineSelected: (pipeline: PipelineRecommendationType) => void;
  onClose?: () => void;
}

const PipelineRecommendation: React.FC<PipelineRecommendationProps> = ({
  contractType,
  taxonomyId,
  contractMetadata,
  onPipelineSelected,
  onClose
}) => {
  const [recommendation, setRecommendation] = useState<PipelineRecommendationType | null>(null);
  const [availableAgents, setAvailableAgents] = useState<AgentDefinition[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [editingSequence, setEditingSequence] = useState(false);
  const [creatingAgent, setCreatingAgent] = useState(false);
  const [selectedAgents, setSelectedAgents] = useState<RecommendedAgent[]>([]);

  useEffect(() => {
    loadRecommendation();
  }, [contractType, taxonomyId, contractMetadata]);

  const loadRecommendation = async () => {
    try {
      setLoading(true);
      setError(null);
      
      const [recommendationData, agentsData] = await Promise.all([
        pipelineRecommendationAPI.recommendPipeline(contractType, taxonomyId, contractMetadata),
        pipelineRecommendationAPI.getAvailableAgents()
      ]);
      
      setRecommendation(recommendationData);
      setAvailableAgents(agentsData);
      setSelectedAgents(recommendationData.recommended_agents);
    } catch (err: any) {
      setError(err.message || 'Failed to load pipeline recommendation');
    } finally {
      setLoading(false);
    }
  };

  const handleSequenceEdit = () => {
    setEditingSequence(true);
  };

  const handleSequenceSave = (updatedAgents: RecommendedAgent[]) => {
    setSelectedAgents(updatedAgents);
    setEditingSequence(false);
  };

  const handleCreateAgent = () => {
    setCreatingAgent(true);
  };

  const handleAgentCreated = async (newAgent: AgentDefinition) => {
    // Reload available agents to include the new one
    try {
      const agents = await pipelineRecommendationAPI.getAvailableAgents();
      setAvailableAgents(agents);
    } catch (err) {
      console.error('Failed to reload agents:', err);
    }
    setCreatingAgent(false);
  };

  const handlePipelineSelect = () => {
    if (recommendation) {
      const updatedRecommendation = {
        ...recommendation,
        recommended_agents: selectedAgents
      };
      onPipelineSelected(updatedRecommendation);
    }
  };

  if (loading) {
    return (
      <Box display="flex" justifyContent="center" alignItems="center" minHeight="400px">
        <CircularProgress />
        <Typography variant="body1" sx={{ ml: 2 }}>
          Analyzing contract and generating pipeline recommendation...
        </Typography>
      </Box>
    );
  }

  if (error) {
    return (
      <Alert severity="error" sx={{ mb: 2 }}>
        {error}
      </Alert>
    );
  }

  if (!recommendation) {
    return (
      <Alert severity="warning">
        No pipeline recommendation available for this contract type.
      </Alert>
    );
  }

  return (
    <Box>
      <Paper sx={{ p: 3, mb: 2 }}>
        <Box display="flex" justifyContent="space-between" alignItems="center" mb={2}>
          <Typography variant="h5" component="h2">
            Recommended Pipeline
          </Typography>
          <Box>
            <Button
              variant="outlined"
              startIcon={<EditIcon />}
              onClick={handleSequenceEdit}
              sx={{ mr: 1 }}
            >
              Edit Sequence
            </Button>
            <Button
              variant="outlined"
              startIcon={<AddIcon />}
              onClick={handleCreateAgent}
            >
              Create Agent
            </Button>
          </Box>
        </Box>

        <Grid container spacing={2} mb={2}>
          <Grid item xs={12} md={6}>
            <Typography variant="h6" gutterBottom>
              {recommendation.pipeline_name}
            </Typography>
            <Typography variant="body2" color="text.secondary" paragraph>
              {recommendation.pipeline_description}
            </Typography>
            <Box display="flex" gap={1} mb={2}>
              <Chip 
                label={`Confidence: ${Math.round(recommendation.confidence_score * 100)}%`}
                color="primary"
                size="small"
              />
              <Chip 
                label={`Duration: ${recommendation.estimated_duration}`}
                color="secondary"
                size="small"
              />
            </Box>
          </Grid>
          <Grid item xs={12} md={6}>
            <Typography variant="h6" gutterBottom>
              Pipeline Overview
            </Typography>
            <Typography variant="body2" color="text.secondary">
              This pipeline is optimized for {contractType} contracts and includes {selectedAgents.length} processing agents.
            </Typography>
          </Grid>
        </Grid>

        <Accordion>
          <AccordionSummary expandIcon={<ExpandMoreIcon />}>
            <Typography variant="h6">Recommended Agents ({selectedAgents.length})</Typography>
          </AccordionSummary>
          <AccordionDetails>
            <List>
              {selectedAgents
                .sort((a, b) => a.sequence_order - b.sequence_order)
                .map((agent, index) => (
                  <ListItem key={agent.agent_id} sx={{ pl: 0 }}>
                    <ListItemIcon>
                      <Box
                        sx={{
                          width: 32,
                          height: 32,
                          borderRadius: '50%',
                          backgroundColor: 'primary.main',
                          color: 'white',
                          display: 'flex',
                          alignItems: 'center',
                          justifyContent: 'center',
                          fontSize: '0.875rem',
                          fontWeight: 'bold'
                        }}
                      >
                        {agent.sequence_order}
                      </Box>
                    </ListItemIcon>
                    <ListItemText
                      primary={agent.agent_name}
                      secondary={
                        <Box>
                          <Typography variant="body2" color="text.secondary">
                            {agent.reasoning}
                          </Typography>
                          {Object.keys(agent.configuration).length > 0 && (
                            <Box mt={1}>
                              <Typography variant="caption" color="text.secondary">
                                Configuration: {JSON.stringify(agent.configuration, null, 2)}
                              </Typography>
                            </Box>
                          )}
                        </Box>
                      }
                    />
                  </ListItem>
                ))}
            </List>
          </AccordionDetails>
        </Accordion>

        {recommendation.alternative_agents.length > 0 && (
          <Accordion sx={{ mt: 2 }}>
            <AccordionSummary expandIcon={<ExpandMoreIcon />}>
              <Typography variant="h6">Alternative Agents</Typography>
            </AccordionSummary>
            <AccordionDetails>
              <List>
                {recommendation.alternative_agents.map((agent: { agent_id: string; agent_name: string; reason: string }) => (
                  <ListItem key={agent.agent_id}>
                    <ListItemIcon>
                      <InfoIcon color="action" />
                    </ListItemIcon>
                    <ListItemText
                      primary={agent.agent_name}
                      secondary={agent.reason}
                    />
                  </ListItem>
                ))}
              </List>
            </AccordionDetails>
          </Accordion>
        )}
      </Paper>

      <Box display="flex" justifyContent="flex-end" gap={2}>
        {onClose && (
          <Button variant="outlined" onClick={onClose}>
            Cancel
          </Button>
        )}
        <Button
          variant="contained"
          startIcon={<PlayIcon />}
          onClick={handlePipelineSelect}
          size="large"
        >
          Use This Pipeline
        </Button>
      </Box>

      {/* Agent Sequence Editor Dialog */}
      <Dialog
        open={editingSequence}
        onClose={() => setEditingSequence(false)}
        maxWidth="lg"
        fullWidth
      >
        <DialogTitle>Edit Agent Sequence</DialogTitle>
        <DialogContent>
          <AgentSequenceEditor
            agents={selectedAgents}
            availableAgents={availableAgents}
            onSave={handleSequenceSave}
            onCancel={() => setEditingSequence(false)}
          />
        </DialogContent>
      </Dialog>

      {/* Custom Agent Creator Dialog */}
      <Dialog
        open={creatingAgent}
        onClose={() => setCreatingAgent(false)}
        maxWidth="md"
        fullWidth
      >
        <DialogTitle>Create Custom Agent</DialogTitle>
        <DialogContent>
          <CustomAgentCreator
            onSave={handleAgentCreated}
            onCancel={() => setCreatingAgent(false)}
          />
        </DialogContent>
      </Dialog>
    </Box>
  );
};

export default PipelineRecommendation;
