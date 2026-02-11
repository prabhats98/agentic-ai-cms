import React, { useState, useEffect } from 'react';
import {
  Box,
  Typography,
  Button,
  List,
  ListItem,
  ListItemText,
  ListItemSecondaryAction,
  IconButton,
  Dialog,
  DialogTitle,
  DialogContent,
  DialogActions,
  TextField,
  FormControl,
  InputLabel,
  Select,
  MenuItem,
  Chip,
  Alert,
  Divider,
  Paper
} from '@mui/material';
import {
  DragIndicator as DragIcon,
  Delete as DeleteIcon,
  Add as AddIcon,
  Edit as EditIcon,
  ArrowUpward as ArrowUpIcon,
  ArrowDownward as ArrowDownIcon
} from '@mui/icons-material';
import { RecommendedAgent, AgentDefinition } from '../../api/pipelineRecommendation';
import { pipelineRecommendationAPI } from '../../api/pipelineRecommendation';

interface AgentSequenceEditorProps {
  agents: RecommendedAgent[];
  availableAgents: AgentDefinition[];
  onSave: (agents: RecommendedAgent[]) => void;
  onCancel: () => void;
}

const AgentSequenceEditor: React.FC<AgentSequenceEditorProps> = ({
  agents,
  availableAgents,
  onSave,
  onCancel
}) => {
  const [editedAgents, setEditedAgents] = useState<RecommendedAgent[]>([]);
  const [addAgentDialog, setAddAgentDialog] = useState(false);
  const [selectedAgentType, setSelectedAgentType] = useState('');
  const [validationResults, setValidationResults] = useState<any>(null);

  useEffect(() => {
    setEditedAgents([...agents]);
  }, [agents]);

  const handleMoveUp = (index: number) => {
    if (index > 0) {
      const newAgents = [...editedAgents];
      [newAgents[index - 1], newAgents[index]] = [newAgents[index], newAgents[index - 1]];
      // Update sequence orders
      newAgents.forEach((agent, i) => {
        agent.sequence_order = i + 1;
      });
      setEditedAgents(newAgents);
    }
  };

  const handleMoveDown = (index: number) => {
    if (index < editedAgents.length - 1) {
      const newAgents = [...editedAgents];
      [newAgents[index], newAgents[index + 1]] = [newAgents[index + 1], newAgents[index]];
      // Update sequence orders
      newAgents.forEach((agent, i) => {
        agent.sequence_order = i + 1;
      });
      setEditedAgents(newAgents);
    }
  };

  const handleRemoveAgent = (index: number) => {
    const newAgents = editedAgents.filter((_, i) => i !== index);
    // Update sequence orders
    newAgents.forEach((agent, i) => {
      agent.sequence_order = i + 1;
    });
    setEditedAgents(newAgents);
  };

  const handleAddAgent = () => {
    if (selectedAgentType) {
      const agentTemplate = availableAgents.find(a => a.id === selectedAgentType);
      if (agentTemplate) {
        const newAgent: RecommendedAgent = {
          agent_id: agentTemplate.id,
          agent_name: agentTemplate.name,
          sequence_order: editedAgents.length + 1,
          configuration: {},
          reasoning: `Added ${agentTemplate.name} for ${agentTemplate.description}`
        };
        setEditedAgents([...editedAgents, newAgent]);
        setAddAgentDialog(false);
        setSelectedAgentType('');
      }
    }
  };

  const handleValidateSequence = async () => {
    try {
      const validation = await pipelineRecommendationAPI.validateAgentSequence(editedAgents);
      setValidationResults(validation);
    } catch (error) {
      console.error('Validation failed:', error);
    }
  };

  const handleSave = () => {
    onSave(editedAgents);
  };

  const getAgentDefinition = (agentId: string): AgentDefinition | undefined => {
    return availableAgents.find(a => a.id === agentId);
  };

  return (
    <Box>
      <Box display="flex" justifyContent="space-between" alignItems="center" mb={2}>
        <Typography variant="h6">Agent Sequence</Typography>
        <Box>
          <Button
            variant="outlined"
            startIcon={<AddIcon />}
            onClick={() => setAddAgentDialog(true)}
            sx={{ mr: 1 }}
          >
            Add Agent
          </Button>
          <Button
            variant="outlined"
            onClick={handleValidateSequence}
          >
            Validate
          </Button>
        </Box>
      </Box>

      {validationResults && (
        <Alert 
          severity={validationResults.valid ? "success" : "warning"} 
          sx={{ mb: 2 }}
        >
          {validationResults.valid ? "Sequence is valid" : "Sequence has issues"}
          {validationResults.validation_results.map((result: any, index: number) => (
            <Box key={index} mt={1}>
              <Typography variant="body2">
                <strong>{result.agent_id}:</strong> {result.warning}
              </Typography>
            </Box>
          ))}
        </Alert>
      )}

      <List>
        {editedAgents
          .sort((a, b) => a.sequence_order - b.sequence_order)
          .map((agent, index) => {
            const agentDef = getAgentDefinition(agent.agent_id);
            return (
              <ListItem key={`${agent.agent_id}-${index}`} sx={{ border: '1px solid #e0e0e0', mb: 1, borderRadius: 1 }}>
                <Box sx={{ display: 'flex', alignItems: 'center', width: '100%' }}>
                  <Box sx={{ display: 'flex', flexDirection: 'column', mr: 2 }}>
                    <IconButton
                      size="small"
                      onClick={() => handleMoveUp(index)}
                      disabled={index === 0}
                    >
                      <ArrowUpIcon />
                    </IconButton>
                    <IconButton
                      size="small"
                      onClick={() => handleMoveDown(index)}
                      disabled={index === editedAgents.length - 1}
                    >
                      <ArrowDownIcon />
                    </IconButton>
                  </Box>
                  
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
                      fontWeight: 'bold',
                      mr: 2
                    }}
                  >
                    {agent.sequence_order}
                  </Box>
                  
                  <ListItemText
                    primary={agent.agent_name}
                    secondary={
                      <Box>
                        <Typography variant="body2" color="text.secondary">
                          {agentDef?.description || 'No description available'}
                        </Typography>
                        <Box mt={1}>
                          <Chip 
                            label={agentDef?.category || 'Unknown'} 
                            size="small" 
                            color="secondary"
                            sx={{ mr: 1 }}
                          />
                          <Chip 
                            label={agentDef?.type || 'Unknown'} 
                            size="small" 
                            variant="outlined"
                          />
                        </Box>
                      </Box>
                    }
                  />
                  
                  <ListItemSecondaryAction>
                    <IconButton
                      edge="end"
                      onClick={() => handleRemoveAgent(index)}
                      color="error"
                    >
                      <DeleteIcon />
                    </IconButton>
                  </ListItemSecondaryAction>
                </Box>
              </ListItem>
            );
          })}
      </List>

      {editedAgents.length === 0 && (
        <Paper sx={{ p: 3, textAlign: 'center' }}>
          <Typography variant="body1" color="text.secondary">
            No agents in sequence. Click "Add Agent" to get started.
          </Typography>
        </Paper>
      )}

      <Box display="flex" justifyContent="flex-end" gap={2} mt={3}>
        <Button variant="outlined" onClick={onCancel}>
          Cancel
        </Button>
        <Button variant="contained" onClick={handleSave}>
          Save Sequence
        </Button>
      </Box>

      {/* Add Agent Dialog */}
      <Dialog
        open={addAgentDialog}
        onClose={() => setAddAgentDialog(false)}
        maxWidth="sm"
        fullWidth
      >
        <DialogTitle>Add Agent to Sequence</DialogTitle>
        <DialogContent>
          <FormControl fullWidth sx={{ mt: 2 }}>
            <InputLabel>Select Agent</InputLabel>
            <Select
              value={selectedAgentType}
              onChange={(e) => setSelectedAgentType(e.target.value)}
            >
              {availableAgents.map((agent) => (
                <MenuItem key={agent.id} value={agent.id}>
                  <Box>
                    <Typography variant="body1">{agent.name}</Typography>
                    <Typography variant="body2" color="text.secondary">
                      {agent.description}
                    </Typography>
                  </Box>
                </MenuItem>
              ))}
            </Select>
          </FormControl>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setAddAgentDialog(false)}>Cancel</Button>
          <Button onClick={handleAddAgent} variant="contained">
            Add Agent
          </Button>
        </DialogActions>
      </Dialog>
    </Box>
  );
};

export default AgentSequenceEditor;
