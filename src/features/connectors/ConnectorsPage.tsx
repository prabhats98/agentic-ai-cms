import React, { useState, useEffect } from 'react';
import { useWebSocketData } from '../../hooks/useWebSocketData';
import { connectorsWebSocket } from '../../services/websocket';
import { Connector } from '../../types/connector';
import { api } from '../../api';
import { Button } from '../../components/Button/Button';
import { Loader } from '../../components/Loader';
import { 
  Table, 
  TableBody, 
  TableCell, 
  TableContainer, 
  TableHead, 
  TableRow, 
  Paper,
  IconButton,
  Typography,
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
  Alert,
  Box
} from '@mui/material';
import { 
  Description as ViewIcon,
  Delete as DeleteIcon,
  Add as AddIcon,
  Edit as EditIcon
} from '@mui/icons-material';
import styles from './ConnectorsPage.module.css';

export const ConnectorsPage: React.FC = () => {
  const [hasLoaded, setHasLoaded] = useState(false);
  const [dialogOpen, setDialogOpen] = useState(false);
  const [editingConnector, setEditingConnector] = useState<Connector | null>(null);
  const [saving, setSaving] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [connectorForm, setConnectorForm] = useState({
    name: '',
    endpoint: '',
    status: 'inactive',
    type: '',
    description: '',
    headers: {} as Record<string, string>,
    field_mappings: {} as Record<string, string>,
    operations: [] as string[]
  });

  // Use WebSocket data with proper loading state
  const { data: connectors, loading: wsLoading, setData: setConnectors } = useWebSocketData<Connector>(
    connectorsWebSocket,
    'connectors',
    ['connector_created', 'connector_updated', 'connector_deleted'],
    []
  );

  // Fetch initial connectors data when component mounts
  React.useEffect(() => {
    const fetchConnectors = async () => {
      if (hasLoaded) return; // Prevent multiple fetches
      
      try {
        const response = await api.get('/connectors/?skip=0&limit=100');
        setConnectors(response.data);
        setHasLoaded(true);
      } catch (error) {
        console.error('Failed to fetch connectors:', error);
        setHasLoaded(true);
      }
    };
    
    fetchConnectors();
  }, [setConnectors, hasLoaded]);

  // Handle create new connector
  const handleCreateConnector = () => {
    setEditingConnector(null);
    setConnectorForm({
      name: '',
      endpoint: '',
      status: 'inactive',
      type: '',
      description: '',
      headers: {},
      field_mappings: {},
      operations: []
    });
    setFormError(null);
    setDialogOpen(true);
  };

  // Handle edit connector
  const handleEditConnector = (connector: Connector) => {
    setEditingConnector(connector);
    setConnectorForm({
      name: connector.name,
      endpoint: connector.endpoint,
      status: connector.status || 'inactive',
      type: connector.type || '',
      description: connector.description || '',
      headers: connector.headers || {},
      field_mappings: connector.field_mappings || {},
      operations: connector.operations || []
    });
    setFormError(null);
    setDialogOpen(true);
  };

  // Handle view connector
  const handleViewConnector = (connector: Connector) => {
    // TODO: Implement view functionality - could open a detailed view dialog
    console.log('Viewing connector:', connector);
  };

  // Handle save connector
  const handleSaveConnector = async () => {
    if (!connectorForm.name || !connectorForm.endpoint) {
      setFormError('Name and endpoint are required');
      return;
    }

    setSaving(true);
    setFormError(null);

    try {
      if (editingConnector) {
        // Update existing connector
        await api.put(`/connectors/${editingConnector.id}`, connectorForm);
      } else {
        // Create new connector
        await api.post('/connectors/', connectorForm);
      }

      // Reset form and close dialog
      setConnectorForm({
        name: '',
        endpoint: '',
        status: 'inactive',
        type: '',
        description: '',
        headers: {},
        field_mappings: {},
        operations: []
      });
      setDialogOpen(false);
      setEditingConnector(null);
      // The WebSocket will handle the update
    } catch (error: any) {
      console.error('Save failed:', error);
      setFormError(error.response?.data?.detail || 'Save failed. Please try again.');
    } finally {
      setSaving(false);
    }
  };

  // Handle delete connector
  const handleDeleteConnector = async (connectorId: string) => {
    if (window.confirm('Are you sure you want to delete this connector?')) {
      try {
        await api.delete(`/connectors/${connectorId}`);
        // The WebSocket will handle the update
      } catch (error) {
        console.error('Failed to delete connector:', error);
      }
    }
  };

  // Show loading state while initial data is being fetched
  if (!hasLoaded) {
    return (
      <div className={styles['connectors-page']}>
        <div className={styles['loading-container']}>
          <Loader size="large" fullPage message="Loading connectors..." />
        </div>
      </div>
    );
  }

  return (
    <div className={styles['connectors-page']}>
      <div className={styles['page-header']}>
        <Typography variant="h4" component="h1">
          Connectors
        </Typography>
        <Button 
          variant="contained" 
          startIcon={<AddIcon />}
          onClick={handleCreateConnector}
        >
          Create Connector
        </Button>
      </div>

      {connectors.length === 0 && hasLoaded ? (
        <div className={styles['no-data']}>
          <p>No connectors found.</p>
        </div>
      ) : (
        <TableContainer component={Paper} className={styles['connectors-table']}>
          <Table>
            <TableHead>
              <TableRow>
                <TableCell>Connector Name</TableCell>
                <TableCell>Endpoint</TableCell>
                <TableCell>Status</TableCell>
                <TableCell>Type</TableCell>
                <TableCell>Actions</TableCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {connectors.map((connector) => (
                <TableRow key={connector.id} hover>
                  <TableCell>{connector.name}</TableCell>
                  <TableCell>{connector.endpoint}</TableCell>
                  <TableCell>{connector.status || 'Unknown'}</TableCell>
                  <TableCell>{connector.type || 'Unknown'}</TableCell>
                  <TableCell>
                    <IconButton 
                      size="small" 
                      onClick={() => handleViewConnector(connector)}
                      title="View"
                    >
                      <ViewIcon />
                    </IconButton>
                    <IconButton 
                      size="small" 
                      onClick={() => handleEditConnector(connector)}
                      title="Edit"
                      color="primary"
                    >
                      <EditIcon />
                    </IconButton>
                    <IconButton 
                      size="small" 
                      onClick={() => handleDeleteConnector(connector.id)}
                      title="Delete"
                      color="error"
                    >
                      <DeleteIcon />
                    </IconButton>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </TableContainer>
      )}

      {/* Create/Edit Dialog */}
      <Dialog open={dialogOpen} onClose={() => setDialogOpen(false)} maxWidth="md" fullWidth>
        <DialogTitle>
          {editingConnector ? 'Edit Connector' : 'Create New Connector'}
        </DialogTitle>
        <DialogContent>
          <Box sx={{ display: 'flex', flexDirection: 'column', gap: 2, mt: 1 }}>
            <TextField
              label="Connector Name"
              value={connectorForm.name}
              onChange={(e) => setConnectorForm(prev => ({ ...prev, name: e.target.value }))}
              fullWidth
              required
            />
            
            <TextField
              label="Endpoint"
              value={connectorForm.endpoint}
              onChange={(e) => setConnectorForm(prev => ({ ...prev, endpoint: e.target.value }))}
              fullWidth
              required
              placeholder="https://api.example.com/endpoint"
            />

            <TextField
              label="Description"
              value={connectorForm.description}
              onChange={(e) => setConnectorForm(prev => ({ ...prev, description: e.target.value }))}
              fullWidth
              multiline
              rows={2}
            />

            <FormControl fullWidth>
              <InputLabel>Status</InputLabel>
              <Select
                value={connectorForm.status}
                onChange={(e) => setConnectorForm(prev => ({ ...prev, status: e.target.value }))}
                label="Status"
              >
                <MenuItem value="active">Active</MenuItem>
                <MenuItem value="inactive">Inactive</MenuItem>
                <MenuItem value="pending">Pending</MenuItem>
              </Select>
            </FormControl>

            <TextField
              label="Type"
              value={connectorForm.type}
              onChange={(e) => setConnectorForm(prev => ({ ...prev, type: e.target.value }))}
              fullWidth
              placeholder="e.g., REST, SOAP, GraphQL"
            />

            {formError && (
              <Alert severity="error" onClose={() => setFormError(null)}>
                {formError}
              </Alert>
            )}
          </Box>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setDialogOpen(false)} disabled={saving}>
            Cancel
          </Button>
          <Button 
            onClick={handleSaveConnector} 
            variant="contained" 
            disabled={saving || !connectorForm.name || !connectorForm.endpoint}
            startIcon={saving ? <Loader size="small" /> : <AddIcon />}
          >
            {saving ? 'Saving...' : (editingConnector ? 'Update' : 'Create')}
          </Button>
        </DialogActions>
      </Dialog>
    </div>
  );
}; 