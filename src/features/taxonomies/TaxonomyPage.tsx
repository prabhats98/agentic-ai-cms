import React, { useState, useEffect } from 'react';
import { useWebSocketData } from '../../hooks/useWebSocketData';
import { taxonomiesWebSocket } from '../../services/websocket';
import { Taxonomy } from '../../types/taxonomy';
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
  Chip,
  Box,
  Alert
} from '@mui/material';
import { 
  Description as ViewIcon,
  Delete as DeleteIcon,
  Add as AddIcon,
  Edit as EditIcon
} from '@mui/icons-material';
import styles from './TaxonomyPage.module.css';

export const TaxonomyPage: React.FC = () => {
    const [hasLoaded, setHasLoaded] = useState(false);
    const [dialogOpen, setDialogOpen] = useState(false);
    const [editingTaxonomy, setEditingTaxonomy] = useState<Taxonomy | null>(null);
    const [saving, setSaving] = useState(false);
    const [clauses, setClauses] = useState<any[]>([]);
    const [formError, setFormError] = useState<string | null>(null);
    const [taxonomyForm, setTaxonomyForm] = useState({
        name: '',
        description: '',
        clause_ids: [] as string[]
    });

    // Use WebSocket data with proper loading state
    const { data: taxonomies, loading: wsLoading, setData: setTaxonomies } = useWebSocketData<Taxonomy>(
        taxonomiesWebSocket,
        'taxonomies',
        ['taxonomy_created', 'taxonomy_updated', 'taxonomy_deleted'],
        []
    );

    // Fetch initial taxonomies data when component mounts
    React.useEffect(() => {
        const fetchTaxonomies = async () => {
            if (hasLoaded) return; // Prevent multiple fetches
            
            try {
                const response = await api.get('/taxonomies/?skip=0&limit=100');
                setTaxonomies(response.data);
                setHasLoaded(true);
            } catch (error) {
                console.error('Failed to fetch taxonomies:', error);
                setHasLoaded(true);
            }
        };
        
        fetchTaxonomies();
    }, [setTaxonomies, hasLoaded]);

    // Fetch clauses for form
    React.useEffect(() => {
        const fetchClauses = async () => {
            try {
                const response = await api.get('/clauses/?skip=0&limit=100');
                setClauses(response.data);
            } catch (error) {
                console.error('Failed to fetch clauses:', error);
            }
        };
        
        fetchClauses();
    }, []);

    // Handle create new taxonomy
    const handleCreateTaxonomy = () => {
        setEditingTaxonomy(null);
        setTaxonomyForm({
            name: '',
            description: '',
            clause_ids: []
        });
        setFormError(null);
        setDialogOpen(true);
    };

    // Handle edit taxonomy
    const handleEditTaxonomy = (taxonomy: Taxonomy) => {
        setEditingTaxonomy(taxonomy);
        setTaxonomyForm({
            name: taxonomy.name,
            description: taxonomy.description,
            clause_ids: taxonomy.clause_ids || []
        });
        setFormError(null);
        setDialogOpen(true);
    };

    // Handle view taxonomy
    const handleViewTaxonomy = (taxonomy: Taxonomy) => {
        // TODO: Implement view functionality - could open a detailed view dialog
        console.log('Viewing taxonomy:', taxonomy);
    };

    // Handle save taxonomy
    const handleSaveTaxonomy = async () => {
        if (!taxonomyForm.name || !taxonomyForm.description) {
            setFormError('Name and description are required');
            return;
        }

        setSaving(true);
        setFormError(null);

        try {
            if (editingTaxonomy) {
                // Update existing taxonomy
                await api.put(`/taxonomies/${editingTaxonomy.id}`, taxonomyForm);
            } else {
                // Create new taxonomy
                await api.post('/taxonomies/', taxonomyForm);
            }

            // Reset form and close dialog
            setTaxonomyForm({
                name: '',
                description: '',
                clause_ids: []
            });
            setDialogOpen(false);
            setEditingTaxonomy(null);
            // The WebSocket will handle the update
        } catch (error: any) {
            console.error('Save failed:', error);
            setFormError(error.response?.data?.detail || 'Save failed. Please try again.');
        } finally {
            setSaving(false);
        }
    };

    // Handle delete taxonomy
    const handleDeleteTaxonomy = async (taxonomyId: string) => {
        if (window.confirm('Are you sure you want to delete this taxonomy?')) {
            try {
                await api.delete(`/taxonomies/${taxonomyId}`);
                // The WebSocket will handle the update
            } catch (error) {
                console.error('Failed to delete taxonomy:', error);
            }
        }
    };

    // Show loading state while initial data is being fetched
    if (!hasLoaded) {
        return (
            <div className={styles['taxonomy-page']}>
                <div className={styles['loading-container']}>
                    <Loader size="large" fullPage message="Loading taxonomies..." />
                </div>
            </div>
        );
    }

    return (
        <div className={styles['taxonomy-page']}>
            <div className={styles['page-header']}>
                <Typography variant="h4" component="h1">
                    Taxonomies
                </Typography>
                <Button 
                    variant="contained" 
                    startIcon={<AddIcon />}
                    onClick={handleCreateTaxonomy}
                >
                    Create Taxonomy
                </Button>
            </div>

            {taxonomies.length === 0 && hasLoaded ? (
                <div className={styles['no-data']}>
                    <p>No taxonomies found.</p>
                </div>
            ) : (
                <TableContainer component={Paper} className={styles['taxonomies-table']}>
                    <Table>
                        <TableHead>
                            <TableRow>
                                <TableCell>Taxonomy Name</TableCell>
                                <TableCell>Description</TableCell>
                                <TableCell>Clause Count</TableCell>
                                <TableCell>Actions</TableCell>
                            </TableRow>
                        </TableHead>
                        <TableBody>
                            {taxonomies.map((taxonomy) => (
                                <TableRow key={taxonomy.id} hover>
                                    <TableCell>{taxonomy.name}</TableCell>
                                    <TableCell>{taxonomy.description}</TableCell>
                                    <TableCell>{taxonomy.clause_ids?.length || 0}</TableCell>
                                    <TableCell>
                                        <IconButton 
                                            size="small" 
                                            onClick={() => handleViewTaxonomy(taxonomy)}
                                            title="View"
                                        >
                                            <ViewIcon />
                                        </IconButton>
                                        <IconButton 
                                            size="small" 
                                            onClick={() => handleEditTaxonomy(taxonomy)}
                                            title="Edit"
                                            color="primary"
                                        >
                                            <EditIcon />
                                        </IconButton>
                                        <IconButton 
                                            size="small" 
                                            onClick={() => handleDeleteTaxonomy(taxonomy.id)}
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
                    {editingTaxonomy ? 'Edit Taxonomy' : 'Create New Taxonomy'}
                </DialogTitle>
                <DialogContent>
                    <Box sx={{ display: 'flex', flexDirection: 'column', gap: 2, mt: 1 }}>
                        <TextField
                            label="Taxonomy Name"
                            value={taxonomyForm.name}
                            onChange={(e) => setTaxonomyForm(prev => ({ ...prev, name: e.target.value }))}
                            fullWidth
                            required
                        />
                        
                        <TextField
                            label="Description"
                            value={taxonomyForm.description}
                            onChange={(e) => setTaxonomyForm(prev => ({ ...prev, description: e.target.value }))}
                            fullWidth
                            multiline
                            rows={3}
                            required
                        />

                        <FormControl fullWidth>
                            <InputLabel>Clauses</InputLabel>
                            <Select
                                multiple
                                value={taxonomyForm.clause_ids}
                                onChange={(e) => setTaxonomyForm(prev => ({ ...prev, clause_ids: typeof e.target.value === 'string' ? [] : e.target.value }))}
                                label="Clauses"
                                renderValue={(selected) => (
                                    <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 0.5 }}>
                                        {selected.map((value) => {
                                            const clause = clauses.find(c => c.id === value);
                                            return (
                                                <Chip key={value} label={clause?.name || value} size="small" />
                                            );
                                        })}
                                    </Box>
                                )}
                            >
                                {clauses.map((clause) => (
                                    <MenuItem key={clause.id} value={clause.id}>
                                        {clause.name}
                                    </MenuItem>
                                ))}
                            </Select>
                        </FormControl>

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
                        onClick={handleSaveTaxonomy} 
                        variant="contained" 
                        disabled={saving || !taxonomyForm.name || !taxonomyForm.description}
                        startIcon={saving ? <Loader size="small" /> : <AddIcon />}
                    >
                        {saving ? 'Saving...' : (editingTaxonomy ? 'Update' : 'Create')}
                    </Button>
                </DialogActions>
            </Dialog>
        </div>
    );
}; 