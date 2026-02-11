import React, { useEffect, useState, useCallback, useMemo } from 'react';
import {
  Box,
  Paper,
  Typography,
  List,
  ListItem,
  ListItemText,
  Chip,
  CircularProgress,
  Alert,
  Accordion,
  AccordionSummary,
  AccordionDetails,
  Tooltip,
  IconButton,
  TextField,
  InputAdornment,
  Fade,
  Badge,
} from '@mui/material';
import ExpandMoreIcon from '@mui/icons-material/ExpandMore';
import DragIndicatorIcon from '@mui/icons-material/DragIndicator';
import RefreshIcon from '@mui/icons-material/Refresh';
import SearchIcon from '@mui/icons-material/Search';
import ClearIcon from '@mui/icons-material/Clear';
import AutoAwesomeIcon from '@mui/icons-material/AutoAwesome';
import { AgentDefinition } from '../../../types/pipeline';
import pipelineApi from '../../../api/pipeline';
import agentsApi from '../../../api/agents';

const AgentPool: React.FC = () => {
  const [agents, setAgents] = useState<AgentDefinition[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [searchQuery, setSearchQuery] = useState('');
  const [expandedCategories, setExpandedCategories] = useState<Record<string, boolean>>({});

  const loadAgents = useCallback(async () => {
    try {
      setLoading(true);
      // Load agents from updated endpoint that groups by category
      const agentPoolData = await pipelineApi.getAgentPool();
      
      // Extract built-in and custom agents
      const builtInAgents = agentPoolData.built_in || [];
      const customAgents = agentPoolData.custom || [];
      
      // Add agent_category to distinguish them
      const allAgents: AgentDefinition[] = [
        ...builtInAgents.map(agent => ({ ...agent, agent_category: 'built_in' })),
        ...customAgents.map(agent => ({ ...agent, agent_category: 'custom' }))
      ];
      
      setAgents(allAgents);
      setError(null);
    } catch (err: any) {
      setError(err.message || 'Failed to load agents');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadAgents();
    
    // Auto-refresh every 30 seconds to keep agents in sync
    const refreshInterval = setInterval(() => {
      loadAgents();
    }, 30000);
    
    return () => clearInterval(refreshInterval);
  }, [loadAgents]);

  // Filter agents based on search query
  const filteredAgents = useMemo(() => {
    if (!searchQuery.trim()) return agents;
    const query = searchQuery.toLowerCase();
    return agents.filter(agent => 
      agent.name.toLowerCase().includes(query) ||
      agent.description?.toLowerCase().includes(query) ||
      agent.category?.toLowerCase().includes(query)
    );
  }, [agents, searchQuery]);

  // Group filtered agents by category
  const agentsByCategory = useMemo(() => {
    const grouped = filteredAgents.reduce((acc, agent) => {
      const category = (agent as any).agent_category === 'custom' ? 'custom' : agent.category;
      if (!acc[category]) {
        acc[category] = [];
      }
      acc[category].push(agent);
      return acc;
    }, {} as Record<string, AgentDefinition[]>);
    
    // Ensure custom category appears separately if it exists
    const customAgents = filteredAgents.filter(a => (a as any).agent_category === 'custom');
    if (customAgents.length > 0 && !grouped['custom']) {
      grouped['custom'] = customAgents;
    }
    
    return grouped;
  }, [filteredAgents]);

  // Initialize expanded categories
  useEffect(() => {
    const categories = Object.keys(agentsByCategory);
    const initialExpanded: Record<string, boolean> = {};
    categories.forEach(cat => {
      initialExpanded[cat] = true; // All categories expanded by default
    });
    setExpandedCategories(initialExpanded);
  }, [agentsByCategory]);

  const handleCategoryToggle = (category: string) => {
    setExpandedCategories(prev => ({
      ...prev,
      [category]: !prev[category]
    }));
  };


  const onDragStart = (event: React.DragEvent, agent: AgentDefinition) => {
    event.dataTransfer.setData('application/reactflow', JSON.stringify(agent));
    event.dataTransfer.effectAllowed = 'move';
  };


  const getCategoryColor = (category: string) => {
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
      custom: '#9e9e9e', // Gray for custom agents
    };
    return colors[category] || '#757575';
  };

  if (loading) {
    return (
      <Paper sx={{ width: 280, p: 2, display: 'flex', justifyContent: 'center', alignItems: 'center', minHeight: 400 }}>
        <CircularProgress />
      </Paper>
    );
  }

  if (error) {
    return (
      <Paper sx={{ width: 280, p: 2 }}>
        <Alert severity="error">{error}</Alert>
      </Paper>
    );
  }

  const customAgentsCount = agents.filter(a => (a as any).agent_category === 'custom').length;

  return (
    <Paper 
      sx={{ 
        width: 320,
        minWidth: 280,
        maxWidth: 360,
        height: '100%',
        p: 2, 
        overflowY: 'auto', 
        overflowX: 'hidden',
        borderRadius: 2,
        boxShadow: '0 2px 12px rgba(0,0,0,0.08)',
        border: '1px solid #e0e0e0',
        display: 'flex',
        flexDirection: 'column',
      }}
    >
      <Box 
        sx={{ 
          display: 'flex', 
          justifyContent: 'space-between', 
          alignItems: 'center', 
          mb: 2,
          flexShrink: 0,
        }}
      >
        <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
          <AutoAwesomeIcon sx={{ color: '#2196f3', fontSize: 24 }} />
          <Typography variant="h6" sx={{ fontWeight: 700, color: '#1976d2' }}>
            Agent Pool
          </Typography>
        </Box>
        <Tooltip title="Refresh agent list">
          <IconButton
            size="small"
            onClick={loadAgents}
            disabled={loading}
            sx={{ 
              ml: 1,
              '&:hover': { bgcolor: '#e3f2fd' }
            }}
          >
            <RefreshIcon fontSize="small" />
          </IconButton>
        </Tooltip>
      </Box>

      {/* Search Bar */}
      <Box sx={{ flexShrink: 0, mb: 2 }}>
        <TextField
          fullWidth
          size="small"
          placeholder="Search agents..."
          value={searchQuery}
          onChange={(e) => setSearchQuery(e.target.value)}
          InputProps={{
            startAdornment: (
              <InputAdornment position="start">
                <SearchIcon fontSize="small" sx={{ color: 'text.secondary' }} />
              </InputAdornment>
            ),
            endAdornment: searchQuery && (
              <InputAdornment position="end">
                <IconButton
                  size="small"
                  onClick={() => setSearchQuery('')}
                  sx={{ p: 0.5 }}
                >
                  <ClearIcon fontSize="small" />
                </IconButton>
              </InputAdornment>
            ),
          }}
          sx={{ 
            '& .MuiOutlinedInput-root': {
              borderRadius: 2,
              bgcolor: '#fafafa',
              '&:hover': {
                bgcolor: '#f5f5f5',
              },
              '&.Mui-focused': {
                bgcolor: 'white',
              },
            },
          }}
        />
      </Box>

      <Typography 
        variant="caption" 
        color="text.secondary" 
        sx={{ 
          display: 'block', 
          mb: 2, 
          fontStyle: 'italic',
          flexShrink: 0,
        }}
      >
        💡 Drag agents onto the canvas to build your pipeline
      </Typography>

      <Box sx={{ flex: 1, overflowY: 'auto', overflowX: 'hidden', minHeight: 0 }}>
        {searchQuery && filteredAgents.length === 0 && (
          <Alert severity="info" sx={{ mb: 2, borderRadius: 2 }}>
            No agents found matching "{searchQuery}"
          </Alert>
        )}

        {Object.keys(agentsByCategory).length === 0 && !loading && (
          <Alert severity="warning" sx={{ mb: 2, borderRadius: 2 }}>
            No agents available. Create custom agents in the Agent Creation page.
          </Alert>
        )}

        {Object.entries(agentsByCategory).map(([category, categoryAgents]) => {
        const isCustomCategory = category === 'custom';
        const categoryLabel = isCustomCategory ? 'CUSTOM AGENTS' : category.toUpperCase().replace('_', ' ');
        const isExpanded = expandedCategories[category] !== false;
        
        return (
          <Fade in key={category}>
            <Accordion 
              expanded={isExpanded}
              onChange={() => handleCategoryToggle(category)}
              sx={{
                mb: 1,
                borderRadius: 2,
                boxShadow: 'none',
                border: '1px solid #e0e0e0',
                '&:before': { display: 'none' },
                '&.Mui-expanded': {
                  border: `1px solid ${getCategoryColor(category)}`,
                  boxShadow: `0 2px 8px ${getCategoryColor(category)}20`,
                },
              }}
            >
              <AccordionSummary 
                expandIcon={<ExpandMoreIcon sx={{ color: getCategoryColor(category) }} />}
                sx={{
                  bgcolor: isExpanded ? `${getCategoryColor(category)}08` : 'transparent',
                  borderRadius: 2,
                  '&:hover': {
                    bgcolor: `${getCategoryColor(category)}12`,
                  },
                  '&.Mui-expanded': {
                    minHeight: 48,
                  },
                }}
              >
                <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, width: '100%' }}>
                  <Chip
                    label={categoryLabel}
                    size="small"
                    sx={{
                      bgcolor: getCategoryColor(category),
                      color: 'white',
                      fontWeight: 700,
                      fontSize: '0.7rem',
                      height: '24px',
                      boxShadow: `0 2px 4px ${getCategoryColor(category)}40`,
                    }}
                  />
                  <Badge 
                    badgeContent={categoryAgents.length} 
                    color="primary"
                    sx={{
                      '& .MuiBadge-badge': {
                        bgcolor: getCategoryColor(category),
                        fontWeight: 600,
                      },
                    }}
                  >
                    <Box />
                  </Badge>
                  {isCustomCategory && (
                    <Chip
                      icon={<AutoAwesomeIcon sx={{ fontSize: '0.9rem !important' }} />}
                      label="Custom"
                      size="small"
                      sx={{
                        bgcolor: '#9e9e9e',
                        color: 'white',
                        fontSize: '0.65rem',
                        height: '20px',
                        ml: 'auto',
                      }}
                    />
                  )}
                </Box>
              </AccordionSummary>
              <AccordionDetails sx={{ p: 1.5, pt: 0 }}>
                <List dense sx={{ py: 0 }}>
                  {categoryAgents.map((agent, idx) => {
                    const isCustom = (agent as any).agent_category === 'custom';
                    return (
                      <Fade in timeout={300} key={agent.id} style={{ transitionDelay: `${idx * 50}ms` }}>
                        <ListItem
                          draggable
                          onDragStart={(e) => onDragStart(e, agent)}
                          sx={{
                            cursor: 'grab',
                            border: `1.5px solid ${isCustom ? '#9e9e9e' : '#e0e0e0'}`,
                            borderRadius: 2,
                            mb: 1,
                            bgcolor: isCustom ? '#fafafa' : 'white',
                            borderLeft: `4px solid ${isCustom ? '#9e9e9e' : getCategoryColor(agent.category)}`,
                            transition: 'all 0.2s ease',
                            boxShadow: '0 1px 3px rgba(0,0,0,0.05)',
                            '&:hover': {
                              bgcolor: isCustom ? '#f0f0f0' : '#f8f9fa',
                              borderColor: getCategoryColor(agent.category),
                              transform: 'translateX(4px)',
                              boxShadow: `0 4px 12px ${getCategoryColor(agent.category)}30`,
                            },
                            '&:active': {
                              cursor: 'grabbing',
                              transform: 'scale(0.98)',
                            },
                          }}
                        >
                          <DragIndicatorIcon 
                            sx={{ 
                              mr: 1.5, 
                              color: getCategoryColor(agent.category), 
                              fontSize: 20,
                              opacity: 0.6,
                            }} 
                          />
                          <Tooltip 
                            title={
                              <Box sx={{ p: 0.5 }}>
                                <Typography variant="body2" sx={{ fontWeight: 600, mb: 0.5 }}>
                                  {agent.name}
                                </Typography>
                                <Typography variant="caption">{agent.description}</Typography>
                                {agent.inputs && agent.inputs.length > 0 && (
                                  <Box sx={{ mt: 1 }}>
                                    <Typography variant="caption" sx={{ fontWeight: 600 }}>Inputs:</Typography>
                                    {agent.inputs.map((input, idx) => (
                                      <Typography key={idx} variant="caption" display="block">
                                        • {input.name} ({input.type})
                                      </Typography>
                                    ))}
                                  </Box>
                                )}
                                {agent.outputs && agent.outputs.length > 0 && (
                                  <Box sx={{ mt: 1 }}>
                                    <Typography variant="caption" sx={{ fontWeight: 600 }}>Outputs:</Typography>
                                    {agent.outputs.map((output, idx) => (
                                      <Typography key={idx} variant="caption" display="block">
                                        • {output.name} ({output.type})
                                      </Typography>
                                    ))}
                                  </Box>
                                )}
                              </Box>
                            } 
                            placement="right"
                            arrow
                          >
                            <ListItemText
                              primary={
                                <Box sx={{ display: 'flex', alignItems: 'center', gap: 0.5 }}>
                                  <Typography variant="body2" sx={{ fontWeight: 600, color: '#333' }}>
                                    {agent.name}
                                  </Typography>
                                  {isCustom && (
                                    <Chip
                                      label="Custom"
                                      size="small"
                                      sx={{
                                        height: '18px',
                                        fontSize: '0.6rem',
                                        bgcolor: '#9e9e9e',
                                        color: 'white',
                                        fontWeight: 500,
                                      }}
                                    />
                                  )}
                                </Box>
                              }
                              secondary={
                                <Typography 
                                  variant="caption" 
                                  color="text.secondary" 
                                  sx={{ 
                                    display: '-webkit-box',
                                    WebkitLineClamp: 2,
                                    WebkitBoxOrient: 'vertical',
                                    overflow: 'hidden',
                                    lineHeight: 1.3,
                                  }}
                                >
                                  {agent.description}
                                </Typography>
                              }
                            />
                          </Tooltip>
                        </ListItem>
                      </Fade>
                    );
                  })}
                </List>
              </AccordionDetails>
            </Accordion>
          </Fade>
        );
        })}
      </Box>
    </Paper>
  );
};

export default AgentPool;

