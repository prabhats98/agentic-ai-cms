import React, { useState, useEffect } from 'react';
import {
  Box,
  Typography,
  Button,
  TextField,
  FormControl,
  InputLabel,
  Select,
  MenuItem,
  ButtonGroup,
  IconButton,
  List,
  ListItem,
  ListItemText,
  ListItemSecondaryAction,
  Paper,
  Divider,
  Alert,
  Accordion,
  AccordionSummary,
  AccordionDetails
} from '@mui/material';
import {
  Add as AddIcon,
  Delete as DeleteIcon,
  ExpandMore as ExpandMoreIcon
} from '@mui/icons-material';
import { AgentTemplate, AgentDefinition } from '../../api/pipelineRecommendation';
import { pipelineRecommendationAPI } from '../../api/pipelineRecommendation';

interface CustomAgentCreatorProps {
  onSave: (agent: AgentDefinition) => void;
  onCancel: () => void;
}

interface ParameterDefinition {
  name: string;
  type: 'string' | 'number' | 'boolean' | 'select' | 'multiselect';
  label: string;
  default_value?: any;
  options?: { label: string; value: any }[];
  required?: boolean;
  description?: string;
}

interface InputOutputDefinition {
  name: string;
  type: string;
  required: boolean;
  description?: string;
}

const CustomAgentCreator: React.FC<CustomAgentCreatorProps> = ({
  onSave,
  onCancel
}) => {
  const [templates, setTemplates] = useState<AgentTemplate[]>([]);
  const [selectedTemplate, setSelectedTemplate] = useState<string>('');
  const [agentForm, setAgentForm] = useState({
    name: '',
    type: '',
    description: '',
    category: '',
    configurable: true
  });
  const [inputs, setInputs] = useState<InputOutputDefinition[]>([]);
  const [outputs, setOutputs] = useState<InputOutputDefinition[]>([]);
  const [parameters, setParameters] = useState<ParameterDefinition[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    loadTemplates();
  }, []);

  const loadTemplates = async () => {
    try {
      const templatesData = await pipelineRecommendationAPI.getAgentTemplates();
      setTemplates(templatesData);
    } catch (err) {
      console.error('Failed to load templates:', err);
    }
  };

  const handleTemplateSelect = (templateId: string) => {
    const template = templates.find(t => t.name === templateId);
    if (template) {
      setAgentForm({
        name: template.name,
        type: template.type,
        description: template.description,
        category: template.category,
        configurable: true
      });
      // Map inputs to add required field
      setInputs((template.inputs || []).map(input => ({
        ...input,
        required: input.required !== undefined ? input.required : false
      })));
      // Map outputs to add required field (required defaults to false for outputs)
      setOutputs((template.outputs || []).map(output => ({
        ...output,
        required: false
      })));
      setParameters(template.parameters || []);
    }
  };

  const handleAddInput = () => {
    setInputs([...inputs, { name: '', type: 'string', required: false, description: '' }]);
  };

  const handleRemoveInput = (index: number) => {
    setInputs(inputs.filter((_, i) => i !== index));
  };

  const handleUpdateInput = (index: number, field: keyof InputOutputDefinition, value: any) => {
    const updated = [...inputs];
    updated[index] = { ...updated[index], [field]: value };
    setInputs(updated);
  };

  const handleAddOutput = () => {
    setOutputs([...outputs, { name: '', type: 'string', required: false, description: '' }]);
  };

  const handleRemoveOutput = (index: number) => {
    setOutputs(outputs.filter((_, i) => i !== index));
  };

  const handleUpdateOutput = (index: number, field: keyof InputOutputDefinition, value: any) => {
    const updated = [...outputs];
    updated[index] = { ...updated[index], [field]: value };
    setOutputs(updated);
  };

  const handleAddParameter = () => {
    setParameters([...parameters, {
      name: '',
      type: 'string',
      label: '',
      required: false,
      description: ''
    }]);
  };

  const handleRemoveParameter = (index: number) => {
    setParameters(parameters.filter((_, i) => i !== index));
  };

  const handleUpdateParameter = (index: number, field: keyof ParameterDefinition, value: any) => {
    const updated = [...parameters];
    updated[index] = { ...updated[index], [field]: value };
    setParameters(updated);
  };

  const handleSave = async () => {
    try {
      setLoading(true);
      setError(null);

      // Validate form
      if (!agentForm.name || !agentForm.type || !agentForm.description) {
        setError('Please fill in all required fields');
        return;
      }

      const agentDefinition: Partial<AgentDefinition> = {
        name: agentForm.name,
        type: agentForm.type,
        description: agentForm.description,
        category: agentForm.category,
        inputs: inputs.filter(input => input.name && input.type),
        outputs: outputs.filter(output => output.name && output.type),
        configurable: agentForm.configurable,
        parameters: parameters.filter(param => param.name && param.type)
      };

      const createdAgent = await pipelineRecommendationAPI.createCustomAgent(agentDefinition);
      onSave(createdAgent);
    } catch (err: any) {
      setError(err.message || 'Failed to create agent');
    } finally {
      setLoading(false);
    }
  };

  return (
    <Box>
      <Typography variant="h6" gutterBottom>
        Create Custom Agent
      </Typography>

      {error && (
        <Alert severity="error" sx={{ mb: 2 }}>
          {error}
        </Alert>
      )}

      {/* Template Selection */}
      <FormControl fullWidth sx={{ mb: 3 }}>
        <InputLabel>Start from Template (Optional)</InputLabel>
        <Select
          value={selectedTemplate}
          onChange={(e) => {
            setSelectedTemplate(e.target.value);
            handleTemplateSelect(e.target.value);
          }}
        >
          <MenuItem value="">Start from scratch</MenuItem>
          {templates.map((template) => (
            <MenuItem key={template.name} value={template.name}>
              {template.name} - {template.description}
            </MenuItem>
          ))}
        </Select>
      </FormControl>

      {/* Basic Information */}
      <Paper sx={{ p: 2, mb: 2 }}>
        <Typography variant="h6" gutterBottom>
          Basic Information
        </Typography>
        <Box display="flex" gap={2} mb={2}>
          <TextField
            label="Agent Name"
            value={agentForm.name}
            onChange={(e) => setAgentForm({ ...agentForm, name: e.target.value })}
            fullWidth
            required
          />
          <TextField
            label="Agent Type"
            value={agentForm.type}
            onChange={(e) => setAgentForm({ ...agentForm, type: e.target.value })}
            fullWidth
            required
          />
        </Box>
        <Box display="flex" gap={2} mb={2}>
          <TextField
            label="Category"
            value={agentForm.category}
            onChange={(e) => setAgentForm({ ...agentForm, category: e.target.value })}
            fullWidth
          />
          <FormControl fullWidth>
            <InputLabel>Category</InputLabel>
            <Select
              value={agentForm.category}
              onChange={(e) => setAgentForm({ ...agentForm, category: e.target.value })}
            >
              <MenuItem value="extraction">Extraction</MenuItem>
              <MenuItem value="validation">Validation</MenuItem>
              <MenuItem value="orchestration">Orchestration</MenuItem>
              <MenuItem value="integration">Integration</MenuItem>
              <MenuItem value="analysis">Analysis</MenuItem>
              <MenuItem value="renewal">Renewal</MenuItem>
            </Select>
          </FormControl>
        </Box>
        <TextField
          label="Description"
          value={agentForm.description}
          onChange={(e) => setAgentForm({ ...agentForm, description: e.target.value })}
          fullWidth
          multiline
          rows={3}
          required
        />
      </Paper>

      {/* Inputs */}
      <Accordion>
        <AccordionSummary expandIcon={<ExpandMoreIcon />}>
          <Typography variant="h6">Inputs ({inputs.length})</Typography>
        </AccordionSummary>
        <AccordionDetails>
          <List>
            {inputs.map((input, index) => (
              <ListItem key={index} sx={{ border: '1px solid #e0e0e0', mb: 1, borderRadius: 1 }}>
                <Box sx={{ display: 'flex', gap: 2, width: '100%', alignItems: 'center' }}>
                  <TextField
                    label="Name"
                    value={input.name}
                    onChange={(e) => handleUpdateInput(index, 'name', e.target.value)}
                    size="small"
                    sx={{ flex: 1 }}
                  />
                  <TextField
                    label="Type"
                    value={input.type}
                    onChange={(e) => handleUpdateInput(index, 'type', e.target.value)}
                    size="small"
                    sx={{ flex: 1 }}
                  />
                  <TextField
                    label="Description"
                    value={input.description || ''}
                    onChange={(e) => handleUpdateInput(index, 'description', e.target.value)}
                    size="small"
                    sx={{ flex: 2 }}
                  />
                  <IconButton onClick={() => handleRemoveInput(index)} color="error">
                    <DeleteIcon />
                  </IconButton>
                </Box>
              </ListItem>
            ))}
          </List>
          <Button
            variant="outlined"
            startIcon={<AddIcon />}
            onClick={handleAddInput}
            sx={{ mt: 1 }}
          >
            Add Input
          </Button>
        </AccordionDetails>
      </Accordion>

      {/* Outputs */}
      <Accordion>
        <AccordionSummary expandIcon={<ExpandMoreIcon />}>
          <Typography variant="h6">Outputs ({outputs.length})</Typography>
        </AccordionSummary>
        <AccordionDetails>
          <List>
            {outputs.map((output, index) => (
              <ListItem key={index} sx={{ border: '1px solid #e0e0e0', mb: 1, borderRadius: 1 }}>
                <Box sx={{ display: 'flex', gap: 2, width: '100%', alignItems: 'center' }}>
                  <TextField
                    label="Name"
                    value={output.name}
                    onChange={(e) => handleUpdateOutput(index, 'name', e.target.value)}
                    size="small"
                    sx={{ flex: 1 }}
                  />
                  <TextField
                    label="Type"
                    value={output.type}
                    onChange={(e) => handleUpdateOutput(index, 'type', e.target.value)}
                    size="small"
                    sx={{ flex: 1 }}
                  />
                  <TextField
                    label="Description"
                    value={output.description || ''}
                    onChange={(e) => handleUpdateOutput(index, 'description', e.target.value)}
                    size="small"
                    sx={{ flex: 2 }}
                  />
                  <IconButton onClick={() => handleRemoveOutput(index)} color="error">
                    <DeleteIcon />
                  </IconButton>
                </Box>
              </ListItem>
            ))}
          </List>
          <Button
            variant="outlined"
            startIcon={<AddIcon />}
            onClick={handleAddOutput}
            sx={{ mt: 1 }}
          >
            Add Output
          </Button>
        </AccordionDetails>
      </Accordion>

      {/* Parameters */}
      <Accordion>
        <AccordionSummary expandIcon={<ExpandMoreIcon />}>
          <Typography variant="h6">Parameters ({parameters.length})</Typography>
        </AccordionSummary>
        <AccordionDetails>
          <List>
            {parameters.map((param, index) => (
              <ListItem key={index} sx={{ border: '1px solid #e0e0e0', mb: 1, borderRadius: 1 }}>
                <Box sx={{ display: 'flex', gap: 2, width: '100%', alignItems: 'center' }}>
                  <TextField
                    label="Name"
                    value={param.name}
                    onChange={(e) => handleUpdateParameter(index, 'name', e.target.value)}
                    size="small"
                    sx={{ flex: 1 }}
                  />
                  <FormControl size="small" sx={{ flex: 1 }}>
                    <InputLabel>Type</InputLabel>
                    <Select
                      value={param.type}
                      onChange={(e) => handleUpdateParameter(index, 'type', e.target.value)}
                    >
                      <MenuItem value="string">String</MenuItem>
                      <MenuItem value="number">Number</MenuItem>
                      <MenuItem value="boolean">Boolean</MenuItem>
                      <MenuItem value="select">Select</MenuItem>
                      <MenuItem value="multiselect">Multi-select</MenuItem>
                    </Select>
                  </FormControl>
                  <TextField
                    label="Label"
                    value={param.label}
                    onChange={(e) => handleUpdateParameter(index, 'label', e.target.value)}
                    size="small"
                    sx={{ flex: 1 }}
                  />
                  <IconButton onClick={() => handleRemoveParameter(index)} color="error">
                    <DeleteIcon />
                  </IconButton>
                </Box>
              </ListItem>
            ))}
          </List>
          <Button
            variant="outlined"
            startIcon={<AddIcon />}
            onClick={handleAddParameter}
            sx={{ mt: 1 }}
          >
            Add Parameter
          </Button>
        </AccordionDetails>
      </Accordion>

      <Box display="flex" justifyContent="flex-end" gap={2} mt={3}>
        <Button variant="outlined" onClick={onCancel}>
          Cancel
        </Button>
        <Button
          variant="contained"
          onClick={handleSave}
          disabled={loading}
        >
          {loading ? 'Creating...' : 'Create Agent'}
        </Button>
      </Box>
    </Box>
  );
};

export default CustomAgentCreator;
