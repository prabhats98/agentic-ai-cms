import React, { useState, useEffect } from 'react';
import {
  Box,
  Paper,
  Typography,
  IconButton,
  TextField,
  Switch,
  FormControlLabel,
  Select,
  MenuItem,
  Button,
  Divider,
  Accordion,
  AccordionSummary,
  AccordionDetails,
  Chip,
  Autocomplete,
} from '@mui/material';
import ExpandMoreIcon from '@mui/icons-material/ExpandMore';
import CloseIcon from '@mui/icons-material/Close';
import { Node } from 'reactflow';

interface AgentConfigPanelProps {
  node: Node | null;
  onClose: () => void;
  onUpdate: (config: Record<string, any>) => void;
  allNodes?: Node[];
}

const AgentConfigPanel: React.FC<AgentConfigPanelProps> = ({
  node,
  onClose,
  onUpdate,
  allNodes = [],
}) => {
  const [config, setConfig] = useState<Record<string, any>>({});
  const [inputMapping, setInputMapping] = useState<Record<string, string>>({});
  const [outputMapping, setOutputMapping] = useState<Record<string, string>>({});

  useEffect(() => {
    if (node?.data?.config) setConfig(node.data.config);
    else setConfig({});

    setInputMapping(node?.data?.inputMapping || {});
    setOutputMapping(node?.data?.outputMapping || {});
  }, [node]);

  if (!node) return null;

  const handleConfigChange = (key: string, value: any) => {
    setConfig({ ...config, [key]: value });
  };

  const handleApply = () => {
    onUpdate({
      ...config,
      inputMapping,
      outputMapping,
    });
  };

  const getAvailableDataSources = () => {
    const sources: string[] = [
      'shared_data.contract_text',
      'shared_data.matched_clauses',
      'shared_data.extracted_clauses',
      'shared_data.validation_results',
    ];

    const currentNodeIndex = allNodes.findIndex((n) => n.id === node.id);
    const previousNodes = allNodes.slice(0, currentNodeIndex);

    previousNodes.forEach((prevNode) => {
      const id = prevNode.id;
      sources.push(`agent_outputs.${id}.result`);
      sources.push(`agent_outputs.${id}.output`);
      sources.push(`agent_outputs.${id}.validation_results`);
    });

    return sources;
  };

  const agentInputs = node.data?.inputs || [];
  const agentOutputs = node.data?.outputs || [];
  const parameters = node.data?.parameters || [];

  return (
    <Paper
      sx={{
        width: 320,
        height: '100%',
        overflowY: 'auto',
        flexShrink: 0,
      }}
    >
      {/* HEADER */}
      <Box
        sx={{
          p: 2,
          borderBottom: '1px solid #e0e0e0',
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          position: 'sticky',
          top: 0,
          bgcolor: 'white',
          zIndex: 10,
        }}
      >
        <Typography variant="h6" fontWeight={600}>
          Configure Agent
        </Typography>
        <IconButton size="small" onClick={onClose}>
          <CloseIcon />
        </IconButton>
      </Box>

      {/* 🌈 ANIMATED WELCOME HEADING */}
      <Box sx={{ px: 2, pt: 1, textAlign: 'center' }}>
        <Typography
          sx={{
            fontSize: '0.95rem',
            fontWeight: 700,
            background: 'linear-gradient(90deg, #7b1fa2, #2196f3, #00e5ff)',
            backgroundSize: '300% 300%',
            WebkitBackgroundClip: 'text',
            WebkitTextFillColor: 'transparent',
            animation: 'gradientMove 4s ease infinite',
            '@keyframes gradientMove': {
              '0%': { backgroundPosition: '0% 50%' },
              '50%': { backgroundPosition: '100% 50%' },
              '100%': { backgroundPosition: '0% 50%' },
            },
          }}
        >
          Welcome to KrElixir – No-Code / Low-Code AI Platform 🚀
        </Typography>
      </Box>

      <Box sx={{ p: 2 }}>
        <Divider sx={{ my: 2 }} />

        <Typography variant="subtitle2" fontWeight={600}>
          Agent Information
        </Typography>
        <Typography variant="body2">
          <strong>Name:</strong> {node.data?.label}
        </Typography>
        <Typography variant="body2">
          <strong>Type:</strong> {node.data?.agentType}
        </Typography>
        <Typography variant="body2" mb={2}>
          <strong>Node ID:</strong> {node.id}
        </Typography>

        <Divider sx={{ my: 2 }} />

        {parameters.length > 0 ? (
          <>
            <Typography variant="subtitle2" fontWeight={600} mb={1}>
              Parameters
            </Typography>

            {parameters.map((param: any) => (
              <Box key={param.name} mb={2}>
                <TextField
                  fullWidth
                  size="small"
                  type={param.type === 'number' ? 'number' : 'text'}
                  label={param.label}
                  value={config[param.name] ?? param.default_value ?? ''}
                  onChange={(e) =>
                    handleConfigChange(param.name, e.target.value)
                  }
                  helperText={param.description}
                />
              </Box>
            ))}

            <Button fullWidth variant="contained" onClick={handleApply}>
              Apply Configuration
            </Button>
          </>
        ) : (
          <Typography fontStyle="italic" color="text.secondary">
            No configurable parameters.
          </Typography>
        )}

        {(agentInputs.length > 0 || agentOutputs.length > 0) && (
          <>
            <Divider sx={{ my: 2 }} />

            {agentInputs.length > 0 && (
              <Accordion defaultExpanded>
                <AccordionSummary expandIcon={<ExpandMoreIcon />}>
                  <Typography fontWeight={600}>Input Mapping</Typography>
                </AccordionSummary>
                <AccordionDetails>
                  {agentInputs.map((input: any) => (
                    <Autocomplete
                      key={input.name}
                      freeSolo
                      options={getAvailableDataSources()}
                      value={inputMapping[input.name] || ''}
                      onChange={(_, v) =>
                        setInputMapping({
                          ...inputMapping,
                          [input.name]: v || '',
                        })
                      }
                      renderInput={(params) => (
                        <TextField
                          {...params}
                          label={input.name}
                          size="small"
                          fullWidth
                        />
                      )}
                    />
                  ))}
                </AccordionDetails>
              </Accordion>
            )}

            {agentOutputs.length > 0 && (
              <Accordion defaultExpanded>
                <AccordionSummary expandIcon={<ExpandMoreIcon />}>
                  <Typography fontWeight={600}>Output Mapping</Typography>
                </AccordionSummary>
                <AccordionDetails>
                  {agentOutputs.map((output: any) => (
                    <Autocomplete
                      key={output.name}
                      freeSolo
                      options={[
                        `shared_data.${output.name}`,
                        `agent_outputs.${node.id}.${output.name}`,
                      ]}
                      value={
                        outputMapping[output.name] ||
                        `shared_data.${output.name}`
                      }
                      onChange={(_, v) =>
                        setOutputMapping({
                          ...outputMapping,
                          [output.name]:
                            v || `shared_data.${output.name}`,
                        })
                      }
                      renderInput={(params) => (
                        <TextField
                          {...params}
                          label={output.name}
                          size="small"
                          fullWidth
                        />
                      )}
                    />
                  ))}
                </AccordionDetails>
              </Accordion>
            )}

            <Button
              sx={{ mt: 2 }}
              fullWidth
              variant="contained"
              onClick={handleApply}
            >
              Apply All Changes
            </Button>
          </>
        )}
      </Box>
    </Paper>
  );
};

export default AgentConfigPanel;
