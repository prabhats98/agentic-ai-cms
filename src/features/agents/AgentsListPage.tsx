import React, { useEffect, useState, useCallback } from 'react';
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
  Divider,
  Link,
  Accordion,
  AccordionSummary,
  AccordionDetails,
  IconButton,
  Tooltip,
} from '@mui/material';
import {
  Refresh as RefreshIcon,
  OpenInNew as OpenInNewIcon,
  ExpandMore as ExpandMoreIcon,
  ContentCopy as CopyIcon,
} from '@mui/icons-material';
import agentsApi, { Agent } from '../../api/agents';

const AgentsListPage: React.FC = () => {
  const [agents, setAgents] = useState<Agent[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadAgents = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const agentsList = await agentsApi.listAgents();
      setAgents(agentsList);
    } catch (err: any) {
      setError(err.response?.data?.detail || err.message || 'Failed to load agents');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadAgents();
  }, [loadAgents]);

  const getAgentDeploymentUrl = (agent: Agent): string | null => {
    // Check various possible locations for the deployment URL
    // Priority: endpoints.http_base_url (most explicit) > deployment.url > deploymentInfo.url
    if (agent.endpoints?.http_base_url) {
      return agent.endpoints.http_base_url;
    }
    if (agent.deployment?.url) {
      return agent.deployment.url;
    }
    if (agent.deploymentInfo?.url) {
      return agent.deploymentInfo.url;
    }
    return null;
  };

  const getSampleApiRequest = (agent: Agent): string => {
    const baseUrl = process.env.REACT_APP_API_BASE_URL || 'http://localhost:8080';
    const requestBody = {
      agent_id: agent.id,
      contract_id: 'optional_contract_id',
      input_data: {},
    };
    return `POST ${baseUrl}/agents/${agent.id}/execute

Headers:
Content-Type: application/json
Authorization: Bearer <your_token>

Body:
${JSON.stringify(requestBody, null, 2)}`;
  };

  const copyToClipboard = async (text: string) => {
    try {
      await navigator.clipboard.writeText(text);
      // You could add a toast notification here if desired
    } catch (err) {
      console.error('Failed to copy:', err);
    }
  };

  return (
    <Box sx={{ p: 3, minHeight: '100vh', background: 'linear-gradient(180deg, #f8fafc 0%, #f1f5f9 100%)' }}>
      {/* Enterprise Page Header */}
      <Box sx={{ 
        display: 'flex', 
        justifyContent: 'space-between', 
        alignItems: 'center', 
        mb: 4,
        flexWrap: 'wrap',
        gap: 2,
      }}>
        <Box>
          <Typography 
            variant="h4" 
            sx={{ 
              fontWeight: 700, 
              color: '#1e293b',
              fontSize: { xs: '1.5rem', sm: '1.75rem', md: '2rem' },
            }}
          >
            Agents Dictionary
          </Typography>
          <Typography variant="body2" color="text.secondary" sx={{ mt: 0.5 }}>
            View and manage all your deployed AI agents
          </Typography>
        </Box>
        <Button
          startIcon={<RefreshIcon />}
          onClick={loadAgents}
          disabled={loading}
          variant="contained"
          sx={{
            borderRadius: 2.5,
            background: 'linear-gradient(135deg, #3d5a80 0%, #5c7caa 100%)',
            fontWeight: 600,
            px: 3,
            boxShadow: '0 4px 14px rgba(61, 90, 128, 0.4)',
            '&:hover': {
              background: 'linear-gradient(135deg, #2d4a70 0%, #4c6c9a 100%)',
              boxShadow: '0 6px 20px rgba(61, 90, 128, 0.5)',
            },
          }}
        >
          Refresh
        </Button>
      </Box>

      {error && (
        <Alert severity="error" onClose={() => setError(null)} sx={{ mb: 2 }}>
          {error}
        </Alert>
      )}

      {loading ? (
        <Box sx={{ display: 'flex', justifyContent: 'center', py: 4 }}>
          <CircularProgress />
        </Box>
      ) : agents.length === 0 ? (
        <Alert severity="info">
          No custom agents found. Create a new agent using the "Agent Creation" page.
        </Alert>
      ) : (
        <Grid container spacing={2}>
          {agents.map((agent) => {
            const deploymentUrl = getAgentDeploymentUrl(agent);
            const sampleRequest = getSampleApiRequest(agent);
            const isDeployed = agent.status === 'deployed' || agent.status === 'deploy_complete' || deploymentUrl !== null;

            return (
              <Grid item xs={12} key={agent.id}>
                <Card variant="outlined">
                  <CardContent>
                    <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', mb: 2 }}>
                      <Box>
                        <Typography variant="h6" gutterBottom>
                          {agent.name}
                        </Typography>
                        {agent.description && (
                          <Typography variant="body2" color="text.secondary" paragraph>
                            {agent.description}
                          </Typography>
                        )}
                      </Box>
                      <Box sx={{ display: 'flex', gap: 1, alignItems: 'center' }}>
                        <Chip
                          label={agent.status || 'unknown'}
                          color={isDeployed ? 'success' : 'default'}
                          size="small"
                        />
                        {agent.provider && (
                          <Chip label={agent.provider} size="small" variant="outlined" />
                        )}
                      </Box>
                    </Box>

                    <Divider sx={{ my: 2 }} />

                    {/* Agent Details */}
                    <Box sx={{ mb: 2 }}>
                      <Typography variant="subtitle2" gutterBottom>
                        Agent ID: <code>{agent.id}</code>
                      </Typography>
                      {agent.goal && (
                        <Typography variant="body2" color="text.secondary" sx={{ mt: 1 }}>
                          <strong>Goal:</strong> {agent.goal}
                        </Typography>
                      )}
                    </Box>

                    {/* Deployed Agent Link */}
                    {deploymentUrl && (
                      <Box sx={{ mb: 2 }}>
                        <Typography variant="subtitle2" gutterBottom>
                          Deployed Agent URL:
                        </Typography>
                        <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
                          <Link
                            href={deploymentUrl}
                            target="_blank"
                            rel="noopener noreferrer"
                            sx={{ display: 'flex', alignItems: 'center', gap: 0.5 }}
                          >
                            {deploymentUrl}
                            <OpenInNewIcon sx={{ fontSize: 16 }} />
                          </Link>
                        </Box>
                      </Box>
                    )}

                    {/* Sample API Request */}
                    <Accordion>
                      <AccordionSummary expandIcon={<ExpandMoreIcon />}>
                        <Typography variant="subtitle2">Sample API Request to Invoke Agent</Typography>
                      </AccordionSummary>
                      <AccordionDetails>
                        <Box>
                          <Box sx={{ display: 'flex', justifyContent: 'flex-end', mb: 1 }}>
                            <Tooltip title="Copy to clipboard">
                              <IconButton
                                size="small"
                                onClick={() => copyToClipboard(sampleRequest)}
                                sx={{ mb: 1 }}
                              >
                                <CopyIcon fontSize="small" />
                              </IconButton>
                            </Tooltip>
                          </Box>
                          <Paper
                            variant="outlined"
                            sx={{
                              p: 2,
                              bgcolor: 'grey.50',
                              fontFamily: 'monospace',
                              fontSize: '0.875rem',
                              whiteSpace: 'pre-wrap',
                              overflow: 'auto',
                              maxHeight: 300,
                            }}
                          >
                            {sampleRequest}
                          </Paper>
                        </Box>
                      </AccordionDetails>
                    </Accordion>
                  </CardContent>
                </Card>
              </Grid>
            );
          })}
        </Grid>
      )}
    </Box>
  );
};

export default AgentsListPage;

