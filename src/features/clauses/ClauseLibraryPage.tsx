import React, { useState, useEffect } from 'react';
import { useWebSocketData } from '../../hooks/useWebSocketData';
import { clausesWebSocket } from '../../services/websocket';
import { Clause } from '../../types/clause';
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
import styles from './ClauseLibraryPage.module.css';

export const ClauseLibraryPage: React.FC = () => {
    const [hasLoaded, setHasLoaded] = useState(false);
    const [dialogOpen, setDialogOpen] = useState(false);
    const [editingClause, setEditingClause] = useState<Clause | null>(null);
    const [saving, setSaving] = useState(false);
    const [connectors, setConnectors] = useState<any[]>([]);
    const [formError, setFormError] = useState<string | null>(null);
    const [clauseForm, setClauseForm] = useState({
        name: '',
        description: '',
        connector_id: '',
        redirect_to_system: false,
        content_type: '',
        is_signature_clause: false
    });

    // Use WebSocket data with proper loading state
    const { data: clauses, loading: wsLoading, setData: setClauses } = useWebSocketData<Clause>(
        clausesWebSocket,
        'clauses',
        ['clause_created', 'clause_updated', 'clause_deleted'],
        []
    );

    // Fetch initial clauses data when component mounts
    React.useEffect(() => {
        const fetchClauses = async () => {
            if (hasLoaded) return; // Prevent multiple fetches
            
            try {
                const response = await api.get('/clauses/?skip=0&limit=100');
                setClauses(response.data);
                setHasLoaded(true);
            } catch (error) {
                console.error('Failed to fetch clauses:', error);
                setHasLoaded(true);
            }
        };
        
        fetchClauses();
    }, [setClauses, hasLoaded]);

    // Fetch connectors for form
    React.useEffect(() => {
        const fetchConnectors = async () => {
            try {
                const response = await api.get('/connectors/?skip=0&limit=100');
                setConnectors(response.data);
            } catch (error) {
                console.error('Failed to fetch connectors:', error);
            }
        };
        
        fetchConnectors();
    }, []);

    // Handle create new clause
    const handleCreateClause = () => {
        setEditingClause(null);
        setClauseForm({
            name: '',
            description: '',
            connector_id: '',
            redirect_to_system: false,
            content_type: '',
            is_signature_clause: false
        });
        setFormError(null);
        setDialogOpen(true);
    };

    // Handle edit clause
    const handleEditClause = (clause: Clause) => {
        setEditingClause(clause);
        setClauseForm({
            name: clause.name,
            description: clause.description,
            connector_id: clause.connector_id || '',
            redirect_to_system: clause.redirect_to_system || false,
            content_type: clause.content_type || '',
            is_signature_clause: clause.is_signature_clause || false
        });
        setFormError(null);
        setDialogOpen(true);
    };

    // Handle view clause
    const handleViewClause = (clause: Clause) => {
        // TODO: Implement view functionality - could open a detailed view dialog
        console.log('Viewing clause:', clause);
    };

    // Handle save clause
    const handleSaveClause = async () => {
        if (!clauseForm.name || !clauseForm.description) {
            setFormError('Name and description are required');
            return;
        }

        setSaving(true);
        setFormError(null);

        try {
            if (editingClause) {
                // Update existing clause
                await api.put(`/clauses/${editingClause.id}`, clauseForm);
            } else {
                // Create new clause
                await api.post('/clauses/', clauseForm);
            }

            // Reset form and close dialog
            setClauseForm({
                name: '',
                description: '',
                connector_id: '',
                redirect_to_system: false,
                content_type: '',
                is_signature_clause: false
            });
            setDialogOpen(false);
            setEditingClause(null);
            // The WebSocket will handle the update
        } catch (error: any) {
            console.error('Save failed:', error);
            setFormError(error.response?.data?.detail || 'Save failed. Please try again.');
        } finally {
            setSaving(false);
        }
    };

    // Handle delete clause
    const handleDeleteClause = async (clauseId: string) => {
        if (window.confirm('Are you sure you want to delete this clause?')) {
            try {
                await api.delete(`/clauses/${clauseId}`);
                // The WebSocket will handle the update
            } catch (error) {
                console.error('Failed to delete clause:', error);
            }
        }
    };

    // Show loading state while initial data is being fetched
    if (!hasLoaded) {
        return (
            <div className={styles['clause-library-page']}>
                <div className={styles['loading-container']}>
                    <Loader size="large" fullPage message="Loading clauses..." />
                </div>
            </div>
        );
    }

    return (
        <div className={styles['clause-library-page']}>
            <div className={styles['page-header']}>
                <Typography variant="h4" component="h1">
                    Clause Library
                </Typography>
                <Button 
                    variant="contained" 
                    startIcon={<AddIcon />}
                    onClick={handleCreateClause}
                >
                    Create Clause
                </Button>
            </div>

            {clauses.length === 0 && hasLoaded ? (
                <div className={styles['no-data']}>
                    <p>No clauses found.</p>
                </div>
            ) : (
                <TableContainer component={Paper} className={styles['clauses-table']}>
                    <Table>
                        <TableHead>
                            <TableRow>
                                <TableCell>Clause Name</TableCell>
                                <TableCell>Description</TableCell>
                                <TableCell>Connector</TableCell>
                                <TableCell>Content Type</TableCell>
                                <TableCell>Actions</TableCell>
                            </TableRow>
                        </TableHead>
                        <TableBody>
                            {clauses.map((clause) => (
                                <TableRow key={clause.id} hover>
                                    <TableCell>{clause.name}</TableCell>
                                    <TableCell>{clause.description}</TableCell>
                                    <TableCell>{clause.connector_id || 'None'}</TableCell>
                                    <TableCell>{clause.content_type || 'N/A'}</TableCell>
                                    <TableCell>
                                        <IconButton 
                                            size="small" 
                                            onClick={() => handleViewClause(clause)}
                                            title="View"
                                        >
                                            <ViewIcon />
                                        </IconButton>
                                        <IconButton 
                                            size="small" 
                                            onClick={() => handleEditClause(clause)}
                                            title="Edit"
                                            color="primary"
                                        >
                                            <EditIcon />
                                        </IconButton>
                                        <IconButton 
                                            size="small" 
                                            onClick={() => handleDeleteClause(clause.id)}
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
                    {editingClause ? 'Edit Clause' : 'Create New Clause'}
                </DialogTitle>
                <DialogContent>
                    <Box sx={{ display: 'flex', flexDirection: 'column', gap: 2, mt: 1 }}>
                        <TextField
                            label="Clause Name"
                            value={clauseForm.name}
                            onChange={(e) => setClauseForm(prev => ({ ...prev, name: e.target.value }))}
                            fullWidth
                            required
                        />
                        
                        <TextField
                            label="Description"
                            value={clauseForm.description}
                            onChange={(e) => setClauseForm(prev => ({ ...prev, description: e.target.value }))}
                            fullWidth
                            multiline
                            rows={3}
                            required
                        />

                        <FormControl fullWidth>
                            <InputLabel>Connector</InputLabel>
                            <Select
                                value={clauseForm.connector_id}
                                onChange={(e) => setClauseForm(prev => ({ ...prev, connector_id: e.target.value }))}
                                label="Connector"
                            >
                                <MenuItem value="">None</MenuItem>
                                {connectors.map((connector) => (
                                    <MenuItem key={connector.id} value={connector.id}>
                                        {connector.name}
                                    </MenuItem>
                                ))}
                            </Select>
                        </FormControl>

                        <TextField
                            label="Content Type"
                            value={clauseForm.content_type}
                            onChange={(e) => setClauseForm(prev => ({ ...prev, content_type: e.target.value }))}
                            fullWidth
                            placeholder="e.g., text, html, markdown"
                        />

                        <FormControlLabel
                            control={
                                <Switch
                                    checked={clauseForm.redirect_to_system}
                                    onChange={(e) => setClauseForm(prev => ({ ...prev, redirect_to_system: e.target.checked }))}
                                />
                            }
                            label="Redirect to System"
                        />

                        <FormControlLabel
                            control={
                                <Switch
                                    checked={clauseForm.is_signature_clause}
                                    onChange={(e) => setClauseForm(prev => ({ ...prev, is_signature_clause: e.target.checked }))}
                                />
                            }
                            label="Is Signature Clause"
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
                        onClick={handleSaveClause} 
                        variant="contained" 
                        disabled={saving || !clauseForm.name || !clauseForm.description}
                        startIcon={saving ? <Loader size="small" /> : <AddIcon />}
                    >
                        {saving ? 'Saving...' : (editingClause ? 'Update' : 'Create')}
                    </Button>
                </DialogActions>
            </Dialog>
        </div>
    );
}; 