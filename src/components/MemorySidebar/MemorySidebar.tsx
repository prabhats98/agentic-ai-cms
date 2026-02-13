import React, { useState, useEffect, useCallback } from 'react';
import {
  Box,
  Drawer,
  Typography,
  IconButton,
  List,
  ListItem,
  ListItemText,
  ListItemIcon,
  ListItemSecondaryAction,
  Chip,
  Divider,
  TextField,
  InputAdornment,
  Tabs,
  Tab,
  Tooltip,
  CircularProgress,
  Alert,
  Button,
  Collapse,
  Badge,
  ListItemButton,
} from '@mui/material';
import {
  Close as CloseIcon,
  Memory as MemoryIcon,
  AccessTime as ShortTermIcon,
  Storage as LongTermIcon,
  Search as SearchIcon,
  Delete as DeleteIcon,
  Refresh as RefreshIcon,
  ExpandMore as ExpandMoreIcon,
  ExpandLess as ExpandLessIcon,
  Star as ImportantIcon,
  StarBorder as NotImportantIcon,
  Psychology as BrainIcon,
  DeleteSweep as ClearAllIcon,
  History as HistoryIcon,
  OpenInNew as OpenIcon,
  ArrowUpward as PromoteIcon,
} from '@mui/icons-material';
import agentsApi, { MemoryEntry, SessionHistoryEntry } from '../../api/agents';

interface MemorySidebarProps {
  open: boolean;
  onClose: () => void;
  sessionId: string | null;
  width?: number;
  onReopenSession?: (sessionId: string, messages: Array<{ role: string; content: string }>, code?: string) => void;
}

interface TabPanelProps {
  children?: React.ReactNode;
  index: number;
  value: number;
}

function TabPanel(props: TabPanelProps) {
  const { children, value, index, ...other } = props;
  return (
    <div
      role="tabpanel"
      hidden={value !== index}
      id={`memory-tabpanel-${index}`}
      aria-labelledby={`memory-tab-${index}`}
      {...other}
    >
      {value === index && <Box sx={{ pt: 2 }}>{children}</Box>}
    </div>
  );
}

const MemorySidebar: React.FC<MemorySidebarProps> = ({
  open,
  onClose,
  sessionId,
  width = 360,
  onReopenSession,
}) => {
  const [tabValue, setTabValue] = useState(0);
  const [shortTermMemories, setShortTermMemories] = useState<MemoryEntry[]>([]);
  const [longTermMemories, setLongTermMemories] = useState<MemoryEntry[]>([]);
  const [sessionHistory, setSessionHistory] = useState<SessionHistoryEntry[]>([]);
  const [searchQuery, setSearchQuery] = useState('');
  const [searchResults, setSearchResults] = useState<MemoryEntry[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [expandedSessions, setExpandedSessions] = useState<Record<string, boolean>>({});
  const [allSessions, setAllSessions] = useState<string[]>([]);

  const fetchMemories = useCallback(async () => {
    if (!sessionId) return;
    
    setLoading(true);
    setError(null);
    
    try {
      const data = await agentsApi.getSessionMemories(sessionId);
      setShortTermMemories(data.short_term || []);
      setLongTermMemories(data.long_term || []);
    } catch (err: any) {
      console.error('Failed to fetch memories:', err);
      setError(err.message || 'Failed to load memories');
    } finally {
      setLoading(false);
    }
  }, [sessionId]);

  const fetchAllUserMemories = useCallback(async () => {
    setLoading(true);
    setError(null);
    
    try {
      const data = await agentsApi.getAllUserMemories();
      setShortTermMemories(data.short_term || []);
      setLongTermMemories(data.long_term || []);
      setSessionHistory(data.sessions || []);
    } catch (err: any) {
      console.error('Failed to fetch all memories:', err);
      setError(err.message || 'Failed to load memories');
    } finally {
      setLoading(false);
    }
  }, []);

  const fetchSessionHistory = useCallback(async () => {
    try {
      const data = await agentsApi.getSessionHistory(20);
      setSessionHistory(data.sessions || []);
    } catch (err: any) {
      console.error('Failed to fetch session history:', err);
    }
  }, []);

  useEffect(() => {
    if (open) {
      fetchAllUserMemories();
      fetchSessionHistory();
    }
  }, [open, fetchAllUserMemories, fetchSessionHistory]);

  const handleSearch = async () => {
    if (!searchQuery.trim()) {
      setSearchResults([]);
      return;
    }
    
    setLoading(true);
    try {
      const data = await agentsApi.searchMemories(searchQuery, sessionId || undefined);
      setSearchResults(data.results || []);
      setTabValue(2); // Switch to search results tab
    } catch (err: any) {
      console.error('Search failed:', err);
      setError(err.message || 'Search failed');
    } finally {
      setLoading(false);
    }
  };

  const handleDeleteMemory = async (memoryId: string, memoryType: string) => {
    try {
      if (memoryType === 'long_term') {
        await agentsApi.deleteLongTermMemory(memoryId, sessionId || undefined);
        setLongTermMemories(prev => prev.filter(m => m.memory_id !== memoryId));
      }
    } catch (err: any) {
      console.error('Failed to delete memory:', err);
      setError(err.message || 'Failed to delete memory');
    }
  };

  const handleClearShortTerm = async () => {
    try {
      await agentsApi.clearShortTermMemory(sessionId || '');
      setShortTermMemories([]);
    } catch (err: any) {
      console.error('Failed to clear short-term memory:', err);
      setError(err.message || 'Failed to clear memory');
    }
  };

  const handlePromoteMemory = async (memoryId: string) => {
    try {
      const result = await agentsApi.promoteToLongTerm(memoryId);
      if (result.status === 'success') {
        // Add to long-term memories
        setLongTermMemories(prev => [...prev, result.memory]);
        // Refresh to update UI
        fetchAllUserMemories();
      }
    } catch (err: any) {
      console.error('Failed to promote memory:', err);
      setError(err.message || 'Failed to promote memory');
    }
  };

  const handleReopenSession = async (historySessionId: string) => {
    if (!onReopenSession) return;
    
    setLoading(true);
    try {
      const sessionData = await agentsApi.getSessionData(historySessionId);
      if (sessionData) {
        onReopenSession(historySessionId, sessionData.messages || [], sessionData.code);
        onClose();
      } else {
        setError('Session data not found');
      }
    } catch (err: any) {
      console.error('Failed to reopen session:', err);
      setError(err.message || 'Failed to reopen session');
    } finally {
      setLoading(false);
    }
  };

  const formatTimestamp = (timestamp: string) => {
    const date = new Date(timestamp);
    const now = new Date();
    const diffMs = now.getTime() - date.getTime();
    const diffMins = Math.floor(diffMs / 60000);
    const diffHours = Math.floor(diffMs / 3600000);
    const diffDays = Math.floor(diffMs / 86400000);
    
    if (diffMins < 1) return 'Just now';
    if (diffMins < 60) return `${diffMins}m ago`;
    if (diffHours < 24) return `${diffHours}h ago`;
    if (diffDays < 7) return `${diffDays}d ago`;
    return date.toLocaleDateString();
  };

  const getImportanceColor = (importance: number) => {
    if (importance >= 0.8) return 'error';
    if (importance >= 0.6) return 'warning';
    if (importance >= 0.4) return 'info';
    return 'default';
  };

  const renderMemoryItem = (memory: MemoryEntry, showDelete: boolean = true) => (
    <ListItem
      key={memory.memory_id}
      sx={{
        bgcolor: memory.memory_type === 'long_term' ? 'rgba(156, 39, 176, 0.05)' : 'rgba(33, 150, 243, 0.05)',
        borderRadius: 1,
        mb: 1,
        border: '1px solid',
        borderColor: memory.memory_type === 'long_term' ? 'rgba(156, 39, 176, 0.2)' : 'rgba(33, 150, 243, 0.2)',
      }}
    >
      <ListItemIcon sx={{ minWidth: 36 }}>
        {memory.importance >= 0.7 ? (
          <ImportantIcon sx={{ color: 'warning.main', fontSize: 20 }} />
        ) : (
          <NotImportantIcon sx={{ color: 'text.secondary', fontSize: 20 }} />
        )}
      </ListItemIcon>
      <ListItemText
        primary={
          <Typography variant="body2" sx={{ wordBreak: 'break-word' }}>
            {memory.content.length > 100 ? `${memory.content.substring(0, 100)}...` : memory.content}
          </Typography>
        }
        secondary={
          <Box sx={{ display: 'flex', alignItems: 'center', gap: 0.5, mt: 0.5, flexWrap: 'wrap' }}>
            <Typography variant="caption" color="text.secondary">
              {formatTimestamp(memory.created_at)}
            </Typography>
            <Chip
              size="small"
              label={memory.memory_type === 'long_term' ? 'Long-term' : 'Short-term'}
              color={memory.memory_type === 'long_term' ? 'secondary' : 'primary'}
              sx={{ height: 18, fontSize: '0.65rem' }}
            />
            {memory.importance >= 0.5 && (
              <Chip
                size="small"
                label={`${Math.round(memory.importance * 100)}%`}
                color={getImportanceColor(memory.importance)}
                sx={{ height: 18, fontSize: '0.65rem' }}
              />
            )}
            {memory.tags?.slice(0, 2).map(tag => (
              <Chip
                key={tag}
                size="small"
                label={tag}
                variant="outlined"
                sx={{ height: 18, fontSize: '0.6rem' }}
              />
            ))}
          </Box>
        }
      />
      <ListItemSecondaryAction>
        {/* Promote button for short-term memories */}
        {memory.memory_type === 'short_term' && (
          <Tooltip title="Promote to Long-term">
            <IconButton
              edge="end"
              size="small"
              onClick={() => handlePromoteMemory(memory.memory_id)}
              sx={{ mr: 0.5 }}
            >
              <PromoteIcon fontSize="small" color="secondary" />
            </IconButton>
          </Tooltip>
        )}
        {/* Delete button for long-term memories */}
        {showDelete && memory.memory_type === 'long_term' && (
          <IconButton
            edge="end"
            size="small"
            onClick={() => handleDeleteMemory(memory.memory_id, memory.memory_type)}
          >
            <DeleteIcon fontSize="small" />
          </IconButton>
        )}
      </ListItemSecondaryAction>
    </ListItem>
  );

  return (
    <Drawer
      anchor="left"
      open={open}
      onClose={onClose}
      sx={{
        '& .MuiDrawer-paper': {
          width,
          boxSizing: 'border-box',
        },
      }}
    >
      <Box sx={{ height: '100%', display: 'flex', flexDirection: 'column' }}>
        {/* Header */}
        <Box
          sx={{
            p: 2,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            borderBottom: '1px solid',
            borderColor: 'divider',
            background: 'linear-gradient(135deg, #667eea 0%, #764ba2 100%)',
            color: 'white',
          }}
        >
          <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
            <BrainIcon />
            <Typography variant="h6">Memory</Typography>
            <Badge
              badgeContent={shortTermMemories.length + longTermMemories.length}
              color="secondary"
              sx={{ ml: 1 }}
            />
          </Box>
          <Box>
            <Tooltip title="Refresh">
              <IconButton
                size="small"
                onClick={sessionId ? fetchMemories : fetchAllUserMemories}
                sx={{ color: 'white' }}
              >
                <RefreshIcon />
              </IconButton>
            </Tooltip>
            <IconButton size="small" onClick={onClose} sx={{ color: 'white' }}>
              <CloseIcon />
            </IconButton>
          </Box>
        </Box>

        {/* Search */}
        <Box sx={{ p: 2, borderBottom: '1px solid', borderColor: 'divider' }}>
          <TextField
            fullWidth
            size="small"
            placeholder="Search memories..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            onKeyPress={(e) => e.key === 'Enter' && handleSearch()}
            InputProps={{
              startAdornment: (
                <InputAdornment position="start">
                  <SearchIcon fontSize="small" />
                </InputAdornment>
              ),
              endAdornment: searchQuery && (
                <InputAdornment position="end">
                  <IconButton size="small" onClick={handleSearch}>
                    <SearchIcon fontSize="small" color="primary" />
                  </IconButton>
                </InputAdornment>
              ),
            }}
          />
        </Box>

        {/* Error */}
        {error && (
          <Alert severity="error" onClose={() => setError(null)} sx={{ m: 1 }}>
            {error}
          </Alert>
        )}

        {/* Tabs */}
        <Tabs
          value={tabValue}
          onChange={(_, newValue) => setTabValue(newValue)}
          variant="fullWidth"
          sx={{ borderBottom: '1px solid', borderColor: 'divider' }}
        >
          <Tab
            icon={<ShortTermIcon fontSize="small" />}
            label={`Short (${shortTermMemories.length})`}
            sx={{ minHeight: 48, fontSize: '0.75rem' }}
          />
          <Tab
            icon={<LongTermIcon fontSize="small" />}
            label={`Long (${longTermMemories.length})`}
            sx={{ minHeight: 48, fontSize: '0.75rem' }}
          />
        </Tabs>

        {/* Content */}
        <Box sx={{ flex: 1, overflow: 'auto', p: 1 }}>
          {loading ? (
            <Box sx={{ display: 'flex', justifyContent: 'center', py: 4 }}>
              <CircularProgress />
            </Box>
          ) : (
            <>
              {/* Short-term memories */}
              <TabPanel value={tabValue} index={0}>
                {shortTermMemories.length === 0 ? (
                  <Box sx={{ textAlign: 'center', py: 4, color: 'text.secondary' }}>
                    <ShortTermIcon sx={{ fontSize: 48, opacity: 0.3 }} />
                    <Typography variant="body2" sx={{ mt: 1 }}>
                      No short-term memories yet
                    </Typography>
                    <Typography variant="caption">
                      Memories from this session will appear here
                    </Typography>
                  </Box>
                ) : (
                  <>
                    <Box sx={{ display: 'flex', justifyContent: 'flex-end', mb: 1 }}>
                      <Button
                        size="small"
                        startIcon={<ClearAllIcon />}
                        onClick={handleClearShortTerm}
                        color="error"
                      >
                        Clear All
                      </Button>
                    </Box>
                    <List dense disablePadding>
                      {shortTermMemories.map(memory => renderMemoryItem(memory, false))}
                    </List>
                  </>
                )}
              </TabPanel>

              {/* Long-term memories */}
              <TabPanel value={tabValue} index={1}>
                {longTermMemories.length === 0 ? (
                  <Box sx={{ textAlign: 'center', py: 4, color: 'text.secondary' }}>
                    <LongTermIcon sx={{ fontSize: 48, opacity: 0.3 }} />
                    <Typography variant="body2" sx={{ mt: 1 }}>
                      No long-term memories yet
                    </Typography>
                    <Typography variant="caption">
                      Important memories will be saved here
                    </Typography>
                  </Box>
                ) : (
                  <List dense disablePadding>
                    {longTermMemories.map(memory => renderMemoryItem(memory, true))}
                  </List>
                )}
              </TabPanel>

            </>
          )}
        </Box>

        {/* Footer */}
        <Box
          sx={{
            p: 1.5,
            borderTop: '1px solid',
            borderColor: 'divider',
            bgcolor: 'grey.50',
          }}
        >
          <Typography variant="caption" color="text.secondary" sx={{ display: 'block', textAlign: 'center' }}>
            {sessionId ? `Session: ${sessionId.substring(0, 8)}...` : 'All Sessions'}
          </Typography>
        </Box>
      </Box>
    </Drawer>
  );
};

export default MemorySidebar;
