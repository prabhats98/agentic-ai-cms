import React, { useState, useEffect, useContext } from 'react';
import { useDispatch, useSelector } from 'react-redux';
import { RootState } from '../../store/store';
import { setContracts } from './contractsSlice';
import { Contract, ContractRenewalRequest, ContractRenewalSettings } from '../../types/contract';
import { api } from '../../api';
import { useWebSocketData } from '../../hooks/useWebSocketData';
import { contractsWebSocket } from '../../services/websocket';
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
  Checkbox,
  IconButton,
  TextField,
  InputAdornment,
  Box,
  Typography,
  Dialog,
  DialogTitle,
  DialogContent,
  DialogActions,
  FormControl,
  InputLabel,
  Select,
  MenuItem,
  Alert,
  Chip,
  Grid,
  Switch,
  FormControlLabel,
  useTheme
} from '@mui/material';
import { 
  CloudUpload as UploadIcon,
  Search as SearchIcon,
  Description as ViewIcon,
  Delete as DeleteIcon,
  Add as AddIcon,
  Chat as ChatIcon,
  Refresh as RefreshIcon,
  Settings as SettingsIcon
} from '@mui/icons-material';
import { Snackbar, Alert as MuiAlert } from '@mui/material';
import { useNavigate } from 'react-router-dom';
import { DarkModeContext } from '../../layouts/MainLayout';
import styles from './ContractListPage.module.css';
import ContractDetailsTabs from './ContractDetailsPage';
import PipelineRecommendation from '../../components/PipelineRecommendation/PipelineRecommendation';

export const ContractListPage: React.FC = () => {
  const dispatch = useDispatch();
  const navigate = useNavigate();
  const theme = useTheme();
  const { darkMode } = useContext(DarkModeContext);
  const [hasLoaded, setHasLoaded] = useState(false);
  const [searchTerm, setSearchTerm] = useState('');
  const [selectedContracts, setSelectedContracts] = useState<string[]>([]);
  const [uploadDialogOpen, setUploadDialogOpen] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [searching, setSearching] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [uploadForm, setUploadForm] = useState({
    name: '',
    file: null as File | null,
    taxonomy_id: ''
  });
  const [taxonomies, setTaxonomies] = useState<any[]>([]);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [showPipelineRecommendation, setShowPipelineRecommendation] = useState(false);
  const [selectedPipeline, setSelectedPipeline] = useState<any>(null);
  const [uploadConfirmed, setUploadConfirmed] = useState(false);
  const [pendingUploadName, setPendingUploadName] = useState<string | null>(null);
  const [detailsDialogOpen, setDetailsDialogOpen] = useState(false);
  const [selectedContractIdForDetails, setSelectedContractIdForDetails] = useState<string | null>(null);
  const [selectedContractNameForDetails, setSelectedContractNameForDetails] = useState<string | null>(null);
  const [toastOpen, setToastOpen] = useState(false);
  const [toastMessage, setToastMessage] = useState('');
  const [lastUploadedContractId, setLastUploadedContractId] = useState<string | null>(null);
  const [lastUploadedContractName, setLastUploadedContractName] = useState<string | null>(null);

  // Renewal-related state
  const [renewalDialogOpen, setRenewalDialogOpen] = useState(false);
  const [renewalSettingsDialogOpen, setRenewalSettingsDialogOpen] = useState(false);
  const [selectedContractForRenewal, setSelectedContractForRenewal] = useState<Contract | null>(null);
  const [renewalForm, setRenewalForm] = useState<Partial<ContractRenewalRequest>>({
    renewal_type: 'renewal',
    renewal_date: '',
    renewal_frequency: 'yearly',
    reason: '',
    changes: {}
  });
  const [renewalSettings, setRenewalSettings] = useState<Partial<ContractRenewalSettings>>({
    renewal_enabled: false,
    renewal_frequency: 'yearly',
    auto_renewal: false,
    notification_days: 30
  });
  const [renewalLoading, setRenewalLoading] = useState(false);
  const [renewalError, setRenewalError] = useState<string | null>(null);

  // Amendment-related state
  const [amendmentForm, setAmendmentForm] = useState({
    changes_summary: '',
    detailed_changes: [] as Array<{
      section: string;
      original_text: string;
      new_text: string;
      change_type: 'addition' | 'deletion' | 'modification';
      reason: string;
    }>
  });

  // Use WebSocket data with proper loading state
  const { data: contracts, loading: wsLoading, setData: setContracts } = useWebSocketData<Contract>(
    contractsWebSocket,
    'contracts',
    ['contract_created', 'contract_updated', 'contract_deleted'],
    []
  );

  // Remove debug WebSocket logs

  // Fetch initial contracts data when component mounts
  React.useEffect(() => {
    const fetchContracts = async () => {
      if (hasLoaded) return; // Prevent multiple fetches
      
      try {
        setSearching(true);
        const response = await api.get('/contracts/?skip=0&limit=100');
        setContracts(response.data);
        setHasLoaded(true);
      } catch (error) {
        console.error('Failed to fetch contracts:', error);
        setHasLoaded(true);
      } finally {
        setSearching(false);
      }
    };
    
    fetchContracts();
  }, [setContracts, hasLoaded]);

  // Fetch taxonomies for upload form
  React.useEffect(() => {
    const fetchTaxonomies = async () => {
      try {
        setSearching(true);
        const response = await api.get('/taxonomies/?skip=0&limit=100');
        setTaxonomies(response.data);
      } catch (error) {
        console.error('Failed to fetch taxonomies:', error);
      } finally {
        setSearching(false);
      }
    };
    
    fetchTaxonomies();
  }, []);

  // Listen for WebSocket contract creation to confirm processing completion
  React.useEffect(() => {
    if (pendingUploadName && contracts.length > 0) {
      console.log('Checking for pending upload processing:', pendingUploadName);
      console.log('Current contracts:', contracts.map(c => ({ name: c.name, id: c.id, status: c.status })));
      
      // Check if the newly uploaded contract appears in the list
      const newContract = contracts.find(contract => 
        contract.name === pendingUploadName
      );
      
      if (newContract) {
        console.log('Contract processing confirmed via WebSocket:', newContract.name, 'Status:', newContract.status);
        
        // Send enhanced notifications for processing completion
        if (newContract.status === 'completed') {
          // Send success notification
          window.dispatchEvent(new CustomEvent('app:notify', {
            detail: {
              id: `complete_${newContract.id}`,
              message: `"${pendingUploadName}" has completed processing successfully.`,
              type: 'success',
              title: 'Processing Complete',
              contractId: newContract.id,
              contractName: pendingUploadName,
              action: 'view_contract'
            }
          }));
          
          setToastMessage(`Processing completed for "${pendingUploadName}"`);
          setToastOpen(true);
          setPendingUploadName(null);
        } else if (newContract.status === 'failed') {
          // Send error notification
          window.dispatchEvent(new CustomEvent('app:notify', {
            detail: {
              id: `failed_${newContract.id}`,
              message: `"${pendingUploadName}" processing failed. Please check the contract details for more information.`,
              type: 'error',
              title: 'Processing Failed',
              contractId: newContract.id,
              contractName: pendingUploadName,
              action: 'view_contract'
            }
          }));
          
          setToastMessage(`Processing failed for "${pendingUploadName}"`);
          setToastOpen(true);
          setPendingUploadName(null);
        } else if (newContract.status === 'processing') {
          // Still processing, keep showing the processing message
          console.log('Contract still processing...');
        }

      } else {
        console.log('Contract not found yet, still waiting...');
      }
    }
  }, [contracts, pendingUploadName]);

  // Add timeout fallback for processing confirmation
  React.useEffect(() => {
    if (pendingUploadName) {
      const timeout = setTimeout(() => {
        console.log('Processing confirmation timeout - clearing pending status');
        setPendingUploadName(null);
        
        // Success notification now handled by in-app notification bell
      }, 60000); // 60 second timeout for processing

      return () => clearTimeout(timeout);
    }
  }, [pendingUploadName]);

  // Add periodic refresh when upload is pending
  React.useEffect(() => {
    if (pendingUploadName) {
      const interval = setInterval(async () => {
        console.log('Periodic refresh: checking for new contract...');
        try {
          const response = await api.get('/contracts/?skip=0&limit=100');
          const newContracts = response.data;
          
          // Check if our pending upload appears in the new data
          const newContract = newContracts.find((contract: any) => 
            contract.name === pendingUploadName
          );
          
          if (newContract) {
            console.log('✅ Contract found via periodic refresh:', newContract.name);
            clearInterval(interval);
            
            // Update the contracts data
            setContracts(newContracts);
            
            // Close modal and show success
            setUploadDialogOpen(false);
            setUploadConfirmed(true);
            setPendingUploadName(null);
            
            // Reset form
            setUploadForm({ name: '', file: null, taxonomy_id: '' });
            
            // Success notification now handled by in-app notification bell
            setUploadConfirmed(false);
          } else {
            console.log('❌ Contract still not found, will check again in 2 seconds...');
          }
        } catch (error) {
          console.error('Periodic refresh failed:', error);
        }
      }, 2000); // Check every 2 seconds

      return () => clearInterval(interval);
    }
  }, [pendingUploadName, setContracts]);

  // Debounced search effect
  React.useEffect(() => {
    const timer = setTimeout(() => {
      if (searchTerm.trim()) {
        setSearching(true);
        // Simulate a small delay to show loading state
        setTimeout(() => setSearching(false), 200);
      } else {
        setSearching(false);
      }
    }, 300);

    return () => clearTimeout(timer);
  }, [searchTerm]);

  // Filter contracts based on search term
  const filteredContracts = React.useMemo(() => {
    return contracts.filter(contract =>
      contract.name.toLowerCase().includes(searchTerm.toLowerCase()) ||
      contract.filename.toLowerCase().includes(searchTerm.toLowerCase()) ||
      (contract.taxonomy_name && contract.taxonomy_name.toLowerCase().includes(searchTerm.toLowerCase()))
    );
  }, [contracts, searchTerm]);

  // Handle contract selection
  const handleSelectContract = (contractId: string) => {
    setSelectedContracts(prev => 
      prev.includes(contractId) 
        ? prev.filter(id => id !== contractId)
        : [...prev, contractId]
    );
  };

  // Handle select all
  const handleSelectAll = () => {
    if (selectedContracts.length === filteredContracts.length) {
      setSelectedContracts([]);
    } else {
      setSelectedContracts(filteredContracts.map(c => c.id));
    }
  };

  // Handle view contract
  const handleViewContract = async (contractId: string) => {
    try {
      setSearching(true);
      const found = contracts.find(c => c.id === contractId);
      setSelectedContractIdForDetails(contractId);
      setSelectedContractNameForDetails(found ? found.name : null);
      setDetailsDialogOpen(true);
    } catch (error) {
      console.error('Failed to open contract details:', error);
    } finally {
      setSearching(false);
    }
  };

  // Handle delete contract
  const handleDeleteContract = async (contractId: string) => {
    if (window.confirm('Are you sure you want to delete this contract?')) {
      try {
        setDeleting(true);
        await api.delete(`/contracts/${contractId}`);
        // The WebSocket will handle the update
      } catch (error) {
        console.error('Failed to delete contract:', error);
      } finally {
        setDeleting(false);
      }
    }
  };

  // Handle bulk delete
  const handleBulkDelete = async () => {
    if (selectedContracts.length === 0) return;
    
    if (window.confirm(`Are you sure you want to delete ${selectedContracts.length} contract(s)?`)) {
      try {
        setDeleting(true);
        await Promise.all(selectedContracts.map(id => api.delete(`/contracts/${id}`)));
        setSelectedContracts([]);
        // The WebSocket will handle the updates
      } catch (error) {
        console.error('Failed to delete contracts:', error);
      } finally {
        setDeleting(false);
      }
    }
  };

  // Handle file selection
  const handleFileSelect = async (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    if (file) {
      // Quick validation (extension and size)
      const { quickValidatePDFFile } = await import('../../utils/pdfValidator');
      const quickValidation = quickValidatePDFFile(file);
      
      if (!quickValidation.isValid) {
        setUploadError(quickValidation.error || 'Invalid PDF file');
        setUploadForm(prev => ({ ...prev, file: null }));
        // Clear the file input
        event.target.value = '';
        return;
      }
      
      // Full validation (magic bytes)
      const { validatePDFFile } = await import('../../utils/pdfValidator');
      const validation = await validatePDFFile(file);
      
      if (!validation.isValid) {
        setUploadError(validation.error || 'Invalid PDF file');
        setUploadForm(prev => ({ ...prev, file: null }));
        // Clear the file input
        event.target.value = '';
        return;
      }
      
      setUploadForm(prev => ({ ...prev, file }));
      setUploadError(null);
    }
  };

  const handleGetPipelineRecommendation = () => {
    if (uploadForm.taxonomy_id) {
      const selectedTaxonomy = taxonomies.find(t => t.id === uploadForm.taxonomy_id);
      setShowPipelineRecommendation(true);
    }
  };

  const handlePipelineSelected = (pipeline: any) => {
    setSelectedPipeline(pipeline);
    setShowPipelineRecommendation(false);
  };

  const handlePipelineRecommendationClose = () => {
    setShowPipelineRecommendation(false);
  };

  // Handle upload
  const handleUpload = async () => {
    if (!uploadForm.name || !uploadForm.file || !uploadForm.taxonomy_id) {
      setUploadError('Please fill in all fields and select a file');
      return;
    }

    // Final PDF validation before upload
    if (uploadForm.file) {
      const { validatePDFFile } = await import('../../utils/pdfValidator');
      const validation = await validatePDFFile(uploadForm.file);
      
      if (!validation.isValid) {
        setUploadError(validation.error || 'Invalid PDF file. Please select a valid PDF document.');
        return;
      }
    }

    setUploading(true);
    setUploadError(null);
    setUploadConfirmed(false);

    try {
      const formData = new FormData();
      formData.append('file', uploadForm.file);
      formData.append('name', uploadForm.name);
      formData.append('taxonomy_id', uploadForm.taxonomy_id);
      
      // Add selected pipeline configuration if available
      if (selectedPipeline) {
        formData.append('pipeline_config', JSON.stringify(selectedPipeline));
      }

      const response = await api.post('/contracts/upload/', formData, {
        headers: {
          'Content-Type': 'multipart/form-data',
        },
        timeout: 300000, // 5 minutes timeout for large file uploads
        maxContentLength: Infinity,
        maxBodyLength: Infinity,
      });

      // API call succeeded - show enhanced notification
      const { name, contract_id, pipeline_agents } = response.data;
      // Broadcast pipeline agents for this contract so details view can render sequence immediately
      try {
        window.dispatchEvent(new CustomEvent('app:pipeline_agents', { detail: { contractId: contract_id, pipelineAgents: pipeline_agents } }));
      } catch {}
      setLastUploadedContractId(contract_id);
      setLastUploadedContractName(name);
      
      // Send enhanced notification to the global notification system
      window.dispatchEvent(new CustomEvent('app:notify', {
        detail: {
          id: `upload_${contract_id}`,
          message: `"${name}" uploaded successfully and is now processing in the background.`,
          type: 'success',
          title: 'Contract Uploaded',
          contractId: contract_id,
          contractName: name,
          action: 'view_contract'
        }
      }));
      
      // Also show local toast for immediate feedback
      setToastMessage(`"${name}" uploaded. Processing in background.`);
      setToastOpen(true);
      
      // Close the upload dialog immediately
      setUploadDialogOpen(false);
      
      // Reset form
      setUploadForm({ name: '', file: null, taxonomy_id: '' });
      
      // Set pending upload name to track processing status via WebSocket
      setPendingUploadName(name);
      
      // The WebSocket will handle the data update in the background
      // and we can show processing status
    } catch (error: any) {
      console.error('Upload failed:', error);
      
      // Enhanced error handling for different error types
      let errorMessage = 'Upload failed. Please try again.';
      
      // Check for network errors (no response from server)
      if (error.code === 'ERR_NETWORK' || error.message === 'Network Error') {
        errorMessage = 'Network Error: Unable to connect to the server. Please check if the backend server is running at http://localhost:8080';
      } else if (error.code === 'ECONNABORTED' || error.message?.includes('timeout')) {
        errorMessage = 'Request timed out. The file may be too large or the server is busy. Please try again.';
      } else if (error.response?.data) {
        if (typeof error.response.data === 'string') {
          errorMessage = error.response.data;
        } else if (error.response.data.detail) {
          if (typeof error.response.data.detail === 'string') {
            errorMessage = error.response.data.detail;
          } else if (error.response.data.detail.message) {
            errorMessage = error.response.data.detail.message;
          } else if (error.response.data.detail.error) {
            errorMessage = error.response.data.detail.error;
          }
        } else if (error.response.data.message) {
          errorMessage = error.response.data.message;
        }
      } else if (error.message) {
        errorMessage = error.message;
      }
      
      setUploadError(errorMessage);
      setPendingUploadName(null);
    } finally {
      setUploading(false);
    }
  };

  // Renewal Functions
  const openRenewalDialog = (contract: Contract) => {
    setSelectedContractForRenewal(contract);
    setRenewalForm({
      renewal_type: 'renewal',
      renewal_date: '',
      renewal_frequency: 'yearly',
      reason: '',
      changes: {}
    });
    setAmendmentForm({
      changes_summary: '',
      detailed_changes: []
    });
    setRenewalDialogOpen(true);
    setRenewalError(null);
  };

  const openRenewalSettingsDialog = async (contract: Contract) => {
    setSelectedContractForRenewal(contract);
    try {
      const response = await api.get(`/contracts/${contract.id}/renewal-settings`);
      setRenewalSettings(response.data);
    } catch (error) {
      // If no settings exist, use defaults
      setRenewalSettings({
        renewal_enabled: false,
        renewal_frequency: 'yearly',
        auto_renewal: false,
        notification_days: 30
      });
    }
    setRenewalSettingsDialogOpen(true);
    setRenewalError(null);
  };

  const handleRenewalSubmit = async () => {
    if (!selectedContractForRenewal || !renewalForm.renewal_date) {
      setRenewalError('Please fill in all required fields');
      return;
    }

    // For amendments, validate amendment-specific fields
    if (renewalForm.renewal_type === 'amendment') {
      if (!amendmentForm.changes_summary.trim()) {
        setRenewalError('Please provide a changes summary for the amendment');
        return;
      }
      if (amendmentForm.detailed_changes.length === 0) {
        setRenewalError('Please add at least one detailed change for the amendment');
        return;
      }
      // Validate each change
      for (const change of amendmentForm.detailed_changes) {
        if (!change.section.trim() || !change.new_text.trim() || !change.reason.trim()) {
          setRenewalError('Please fill in all required fields for each change');
          return;
        }
      }
    }

    setRenewalLoading(true);
    setRenewalError(null);

    try {
      let changes = renewalForm.changes;
      
      // For amendments, format the changes properly
      if (renewalForm.renewal_type === 'amendment') {
        changes = {
          changes_summary: amendmentForm.changes_summary,
          detailed_changes: amendmentForm.detailed_changes
        };
      }

      const renewalRequest: ContractRenewalRequest = {
        contract_id: selectedContractForRenewal.id,
        renewal_type: renewalForm.renewal_type || 'renewal',
        renewal_date: renewalForm.renewal_date,
        renewal_frequency: renewalForm.renewal_frequency,
        renewal_terms: renewalForm.renewal_terms,
        user_id: 'current_user', // Replace with actual user ID
        reason: renewalForm.reason,
        changes: changes
      };

      const response = await api.post(`/contracts/${selectedContractForRenewal.id}/renewal`, renewalRequest);
      
      setToastMessage('Renewal request created successfully');
      setToastOpen(true);
      setRenewalDialogOpen(false);
      
      // Reset forms
      setRenewalForm({
        renewal_type: 'renewal',
        renewal_date: '',
        renewal_frequency: 'yearly',
        reason: '',
        changes: {}
      });
      setAmendmentForm({
        changes_summary: '',
        detailed_changes: []
      });
      
      // Refresh contracts list
      const contractsResponse = await api.get('/contracts/?skip=0&limit=100');
      setContracts(contractsResponse.data);
      
    } catch (error: any) {
      setRenewalError(error.response?.data?.detail || 'Failed to create renewal request');
    } finally {
      setRenewalLoading(false);
    }
  };

  const handleRenewalSettingsSave = async () => {
    if (!selectedContractForRenewal) return;

    setRenewalLoading(true);
    setRenewalError(null);

    try {
      const settings: ContractRenewalSettings = {
        contract_id: selectedContractForRenewal.id,
        renewal_enabled: renewalSettings.renewal_enabled || false,
        renewal_frequency: renewalSettings.renewal_frequency,
        renewal_terms: renewalSettings.renewal_terms,
        auto_renewal: renewalSettings.auto_renewal || false,
        notification_days: renewalSettings.notification_days || 30,
        renewal_template: renewalSettings.renewal_template
      };

      await api.put(`/contracts/${selectedContractForRenewal.id}/renewal-settings`, settings);
      
      setToastMessage('Renewal settings updated successfully');
      setToastOpen(true);
      setRenewalSettingsDialogOpen(false);
      
      // Refresh contracts list
      const contractsResponse = await api.get('/contracts/?skip=0&limit=100');
      setContracts(contractsResponse.data);
      
    } catch (error: any) {
      setRenewalError(error.response?.data?.detail || 'Failed to update renewal settings');
    } finally {
      setRenewalLoading(false);
    }
  };

  const formatRenewalDate = (dateString: string) => {
    if (!dateString) return 'Not set';
    try {
      return new Date(dateString).toLocaleDateString();
    } catch {
      return 'Invalid date';
    }
  };

  const getRenewalStatusChip = (contract: Contract) => {
    if (!contract.renewal_enabled) {
      return <Chip label="No Renewal" size="small" color="default" />;
    }
    
    if (contract.renewal_date) {
      const renewalDate = new Date(contract.renewal_date);
      const today = new Date();
      const daysUntilRenewal = Math.ceil((renewalDate.getTime() - today.getTime()) / (1000 * 60 * 60 * 24));
      
      if (daysUntilRenewal < 0) {
        return <Chip label="Overdue" size="small" color="error" />;
      } else if (daysUntilRenewal <= 30) {
        return <Chip label={`Due in ${daysUntilRenewal} days`} size="small" color="warning" />;
      } else {
        return <Chip label={`Due ${formatRenewalDate(contract.renewal_date)}`} size="small" color="success" />;
      }
    }
    
    return <Chip label="Renewal Enabled" size="small" color="info" />;
  };

  // Amendment Helper Functions
  const addAmendmentChange = () => {
    setAmendmentForm(prev => ({
      ...prev,
      detailed_changes: [...prev.detailed_changes, {
        section: '',
        original_text: '',
        new_text: '',
        change_type: 'modification' as const,
        reason: ''
      }]
    }));
  };

  const updateAmendmentChange = (index: number, field: string, value: string) => {
    setAmendmentForm(prev => ({
      ...prev,
      detailed_changes: prev.detailed_changes.map((change, i) => 
        i === index ? { ...change, [field]: value } : change
      )
    }));
  };

  const removeAmendmentChange = (index: number) => {
    setAmendmentForm(prev => ({
      ...prev,
      detailed_changes: prev.detailed_changes.filter((_, i) => i !== index)
    }));
  };

  // Show loading state while initial data is being fetched
  if (!hasLoaded) {
    return (
      <div className={styles['contract-list-page']}>
        <div className={styles['loading-container']}>
          <Loader size="large" fullPage message="Loading contracts..." />
        </div>
      </div>
    );
  }

  return (
    <div className={styles['contract-list-page']} style={{ 
      background: darkMode 
        ? 'transparent'
        : 'transparent',
    }}>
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
            component="h1"
            sx={{ 
              fontWeight: 700, 
              color: darkMode ? '#f1f5f9' : '#1e293b',
              fontSize: { xs: '1.5rem', sm: '1.75rem', md: '2rem' },
            }}
          >
            Contract List
          </Typography>
          <Typography variant="body2" sx={{ mt: 0.5, color: darkMode ? '#94a3b8' : 'text.secondary' }}>
            Manage and track all your contracts in one place
          </Typography>
        </Box>
        <Box sx={{ display: 'flex', gap: 1.5 }}>
          <Button 
            variant="outlined" 
            startIcon={<ChatIcon />}
            onClick={() => navigate('/contract-creation')}
            sx={{
              borderRadius: 2.5,
              borderWidth: 2,
              borderColor: darkMode ? '#818cf8' : '#3d5a80',
              color: darkMode ? '#818cf8' : '#3d5a80',
              fontWeight: 600,
              px: 3,
              '&:hover': {
                borderWidth: 2,
                borderColor: darkMode ? '#a5b4fc' : '#3d5a80',
                backgroundColor: darkMode ? 'rgba(129, 140, 248, 0.1)' : 'rgba(61, 90, 128, 0.08)',
              },
            }}
          >
            Create Contract
          </Button>
          <Button 
            variant="contained" 
            startIcon={<UploadIcon />}
            onClick={() => {
              setUploadDialogOpen(true);
              setPendingUploadName(null);
              setUploadConfirmed(false);
            }}
            sx={{
              borderRadius: 2.5,
              background: darkMode 
                ? 'linear-gradient(135deg, #667eea 0%, #764ba2 100%)'
                : 'linear-gradient(135deg, #3d5a80 0%, #5c7caa 100%)',
              fontWeight: 600,
              px: 3,
              boxShadow: darkMode 
                ? '0 4px 14px rgba(102, 126, 234, 0.4)'
                : '0 4px 14px rgba(61, 90, 128, 0.4)',
              '&:hover': {
                background: darkMode 
                  ? 'linear-gradient(135deg, #5a67d8 0%, #6b46c1 100%)'
                  : 'linear-gradient(135deg, #2d4a70 0%, #4c6c9a 100%)',
                boxShadow: darkMode 
                  ? '0 6px 20px rgba(102, 126, 234, 0.5)'
                  : '0 6px 20px rgba(61, 90, 128, 0.5)',
              },
            }}
          >
            Upload
          </Button>
        </Box>
      </Box>

      <Box sx={{ mb: 3 }}>
        <TextField
          fullWidth
          placeholder="Search Documents"
          value={searchTerm}
          onChange={(e) => setSearchTerm(e.target.value)}
          InputProps={{
            startAdornment: (
              <InputAdornment position="start">
                {searching ? <Loader size="small" /> : <SearchIcon sx={{ color: darkMode ? '#94a3b8' : '#64748b' }} />}
              </InputAdornment>
            ),
            endAdornment: searchTerm && (
              <InputAdornment position="end">
                {searching ? <Loader size="small" /> : null}
              </InputAdornment>
            ),
          }}
          sx={{ 
            maxWidth: 600,
            '& .MuiOutlinedInput-root': {
              borderRadius: 3,
              backgroundColor: darkMode ? 'rgba(30, 41, 59, 0.8)' : '#fff',
              backdropFilter: darkMode ? 'blur(10px)' : 'none',
              color: darkMode ? '#f1f5f9' : 'inherit',
              '& .MuiOutlinedInput-notchedOutline': {
                borderColor: darkMode ? 'rgba(148, 163, 184, 0.3)' : 'rgba(0, 0, 0, 0.23)',
              },
              '&:hover .MuiOutlinedInput-notchedOutline': {
                borderColor: darkMode ? '#818cf8' : '#3d5a80',
              },
              '&.Mui-focused .MuiOutlinedInput-notchedOutline': {
                borderColor: darkMode ? '#818cf8' : '#3d5a80',
                borderWidth: 2,
              },
            },
            '& .MuiInputBase-input::placeholder': {
              color: darkMode ? '#94a3b8' : '#64748b',
              opacity: 1,
            },
          }}
        />

        {/* Enterprise Stats Dashboard */}
        <Box sx={{ mt: 4 }}>
          <Grid container spacing={3}>
            <Grid item xs={12} sm={6} md={4}>
              <Paper 
                sx={{ 
                  p: 3, 
                  borderRadius: 3,
                  border: '1px solid',
                  borderColor: darkMode ? 'rgba(251, 191, 36, 0.3)' : 'rgba(245, 158, 11, 0.3)',
                  background: darkMode 
                    ? 'linear-gradient(135deg, rgba(251, 191, 36, 0.1) 0%, rgba(245, 158, 11, 0.05) 100%)'
                    : 'linear-gradient(135deg, #ffffff 0%, #fffbeb 100%)',
                  backdropFilter: darkMode ? 'blur(10px)' : 'none',
                  transition: 'all 0.3s ease',
                  '&:hover': {
                    transform: 'translateY(-4px)',
                    boxShadow: darkMode 
                      ? '0 12px 24px rgba(251, 191, 36, 0.2)'
                      : '0 12px 24px rgba(245, 158, 11, 0.15)',
                  },
                }}
              >
                <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start' }}>
                  <Box>
                    <Typography 
                      variant="h3" 
                      sx={{ 
                        fontWeight: 700, 
                        color: '#fbbf24',
                        fontSize: { xs: '2rem', md: '2.5rem' },
                        lineHeight: 1,
                      }}
                    >
                      {contracts.filter(c => c.renewal_enabled && c.renewal_date && new Date(c.renewal_date) <= new Date(Date.now() + 30 * 24 * 60 * 60 * 1000)).length}
                    </Typography>
                    <Typography variant="body2" sx={{ mt: 1, fontWeight: 500, color: darkMode ? '#94a3b8' : 'text.secondary' }}>
                      Due for Renewal (30 days)
                    </Typography>
                  </Box>
                  <Box sx={{ 
                    width: 48, 
                    height: 48, 
                    borderRadius: 2, 
                    background: 'linear-gradient(135deg, #f59e0b 0%, #fbbf24 100%)',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    boxShadow: '0 4px 12px rgba(245, 158, 11, 0.3)',
                  }}>
                    <RefreshIcon sx={{ color: '#fff', fontSize: 24 }} />
                  </Box>
                </Box>
              </Paper>
            </Grid>
            <Grid item xs={12} sm={6} md={4}>
              <Paper 
                sx={{ 
                  p: 3, 
                  borderRadius: 3,
                  border: '1px solid',
                  borderColor: darkMode ? 'rgba(248, 113, 113, 0.3)' : 'rgba(239, 68, 68, 0.3)',
                  background: darkMode 
                    ? 'linear-gradient(135deg, rgba(248, 113, 113, 0.1) 0%, rgba(239, 68, 68, 0.05) 100%)'
                    : 'linear-gradient(135deg, #ffffff 0%, #fef2f2 100%)',
                  backdropFilter: darkMode ? 'blur(10px)' : 'none',
                  transition: 'all 0.3s ease',
                  '&:hover': {
                    transform: 'translateY(-4px)',
                    boxShadow: darkMode 
                      ? '0 12px 24px rgba(248, 113, 113, 0.2)'
                      : '0 12px 24px rgba(239, 68, 68, 0.15)',
                  },
                }}
              >
                <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start' }}>
                  <Box>
                    <Typography 
                      variant="h3" 
                      sx={{ 
                        fontWeight: 700, 
                        color: '#f87171',
                        fontSize: { xs: '2rem', md: '2.5rem' },
                        lineHeight: 1,
                      }}
                    >
                      {contracts.filter(c => c.renewal_enabled && c.renewal_date && new Date(c.renewal_date) < new Date()).length}
                    </Typography>
                    <Typography variant="body2" color="text.secondary" sx={{ mt: 1, fontWeight: 500 }}>
                      Overdue for Renewal
                    </Typography>
                  </Box>
                  <Box sx={{ 
                    width: 48, 
                    height: 48, 
                    borderRadius: 2, 
                    background: 'linear-gradient(135deg, #ef4444 0%, #f87171 100%)',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    boxShadow: '0 4px 12px rgba(239, 68, 68, 0.3)',
                  }}>
                    <SettingsIcon sx={{ color: '#fff', fontSize: 24 }} />
                  </Box>
                </Box>
              </Paper>
            </Grid>
            <Grid item xs={12} sm={6} md={4}>
              <Paper 
                sx={{ 
                  p: 3, 
                  borderRadius: 3,
                  border: '1px solid',
                  borderColor: darkMode ? 'rgba(52, 211, 153, 0.3)' : 'rgba(16, 185, 129, 0.3)',
                  background: darkMode 
                    ? 'linear-gradient(135deg, rgba(52, 211, 153, 0.1) 0%, rgba(16, 185, 129, 0.05) 100%)'
                    : 'linear-gradient(135deg, #ffffff 0%, #ecfdf5 100%)',
                  backdropFilter: darkMode ? 'blur(10px)' : 'none',
                  transition: 'all 0.3s ease',
                  '&:hover': {
                    transform: 'translateY(-4px)',
                    boxShadow: darkMode 
                      ? '0 12px 24px rgba(52, 211, 153, 0.2)'
                      : '0 12px 24px rgba(16, 185, 129, 0.15)',
                  },
                }}
              >
                <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start' }}>
                  <Box>
                    <Typography 
                      variant="h3" 
                      sx={{ 
                        fontWeight: 700, 
                        color: '#34d399',
                        fontSize: { xs: '2rem', md: '2.5rem' },
                        lineHeight: 1,
                      }}
                    >
                      {contracts.filter(c => c.renewal_enabled).length}
                    </Typography>
                    <Typography variant="body2" sx={{ mt: 1, fontWeight: 500, color: darkMode ? '#94a3b8' : 'text.secondary' }}>
                      Total Renewal Enabled
                    </Typography>
                  </Box>
                  <Box sx={{ 
                    width: 48, 
                    height: 48, 
                    borderRadius: 2, 
                    background: 'linear-gradient(135deg, #10b981 0%, #34d399 100%)',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    boxShadow: '0 4px 12px rgba(16, 185, 129, 0.3)',
                  }}>
                    <ViewIcon sx={{ color: '#fff', fontSize: 24 }} />
                  </Box>
                </Box>
              </Paper>
            </Grid>
          </Grid>
        </Box>
        
        <Snackbar
          open={toastOpen}
          autoHideDuration={5000}
          onClose={() => setToastOpen(false)}
          anchorOrigin={{ vertical: 'top', horizontal: 'right' }}
        >
          <MuiAlert elevation={6} variant="filled" severity="success" onClose={() => setToastOpen(false)} sx={{ alignItems: 'center' }}>
            {toastMessage}
            {lastUploadedContractId && (
              <Button
                size="small"
                sx={{ ml: 2, color: 'inherit', textDecoration: 'underline' }}
                onClick={() => {
                  const id = lastUploadedContractId;
                  const found = contracts.find(c => c.id === id);
                  setSelectedContractIdForDetails(id);
                  setSelectedContractNameForDetails(found ? found.name : lastUploadedContractName);
                  setDetailsDialogOpen(true);
                }}
              >
                View
              </Button>
            )}
          </MuiAlert>
        </Snackbar>
        
        {/* Renewal Dialog */}
        <Dialog 
          open={renewalDialogOpen} 
          onClose={() => setRenewalDialogOpen(false)}
          maxWidth="md"
          fullWidth
        >
          <DialogTitle>Renew Contract</DialogTitle>
          <DialogContent>
            {renewalError && (
              <Alert severity="error" sx={{ mb: 2 }}>
                {renewalError}
              </Alert>
            )}
            <Grid container spacing={2} sx={{ mt: 1 }}>
              <Grid item xs={12} md={6}>
                <TextField
                  fullWidth
                  label="Renewal Type"
                  select
                  value={renewalForm.renewal_type}
                  onChange={(e) => setRenewalForm(prev => ({ ...prev, renewal_type: e.target.value }))}
                  margin="normal"
                >
                  <MenuItem value="renewal">Renewal</MenuItem>
                  <MenuItem value="amendment">Amendment</MenuItem>
                  <MenuItem value="extension">Extension</MenuItem>
                </TextField>
              </Grid>
              <Grid item xs={12} md={6}>
                <TextField
                  fullWidth
                  label="Renewal Date"
                  type="date"
                  value={renewalForm.renewal_date}
                  onChange={(e) => setRenewalForm(prev => ({ ...prev, renewal_date: e.target.value }))}
                  margin="normal"
                  InputLabelProps={{ shrink: true }}
                  required
                />
              </Grid>
              <Grid item xs={12} md={6}>
                <TextField
                  fullWidth
                  label="Renewal Frequency"
                  select
                  value={renewalForm.renewal_frequency}
                  onChange={(e) => setRenewalForm(prev => ({ ...prev, renewal_frequency: e.target.value }))}
                  margin="normal"
                >
                  <MenuItem value="monthly">Monthly</MenuItem>
                  <MenuItem value="quarterly">Quarterly</MenuItem>
                  <MenuItem value="yearly">Yearly</MenuItem>
                  <MenuItem value="custom">Custom</MenuItem>
                </TextField>
              </Grid>
              <Grid item xs={12}>
                <TextField
                  fullWidth
                  label="Reason for Renewal"
                  multiline
                  rows={3}
                  value={renewalForm.reason}
                  onChange={(e) => setRenewalForm(prev => ({ ...prev, reason: e.target.value }))}
                  margin="normal"
                  placeholder="Explain why this contract needs to be renewed..."
                />
              </Grid>
              {/* Show different fields based on renewal type */}
              {renewalForm.renewal_type === 'amendment' ? (
                <>
                  <Grid item xs={12}>
                    <TextField
                      fullWidth
                      label="Changes Summary"
                      multiline
                      rows={3}
                      value={amendmentForm.changes_summary}
                      onChange={(e) => setAmendmentForm(prev => ({ ...prev, changes_summary: e.target.value }))}
                      margin="normal"
                      placeholder="Brief summary of what is being changed..."
                      required
                    />
                  </Grid>
                  
                  <Grid item xs={12}>
                    <Typography variant="h6" sx={{ mt: 2, mb: 1 }}>
                      Detailed Changes
                    </Typography>
                    {amendmentForm.detailed_changes.map((change, index) => (
                      <Box key={index} sx={{ mb: 2, p: 2, border: '1px solid #e0e0e0', borderRadius: 1 }}>
                        <Grid container spacing={2}>
                          <Grid item xs={12} md={6}>
                            <TextField
                              fullWidth
                              label="Section"
                              value={change.section}
                              onChange={(e) => updateAmendmentChange(index, 'section', e.target.value)}
                              margin="normal"
                              required
                            />
                          </Grid>
                          <Grid item xs={12} md={6}>
                            <TextField
                              fullWidth
                              label="Change Type"
                              select
                              value={change.change_type}
                              onChange={(e) => updateAmendmentChange(index, 'change_type', e.target.value)}
                              margin="normal"
                              required
                            >
                              <MenuItem value="addition">Addition</MenuItem>
                              <MenuItem value="deletion">Deletion</MenuItem>
                              <MenuItem value="modification">Modification</MenuItem>
                            </TextField>
                          </Grid>
                          <Grid item xs={12}>
                            <TextField
                              fullWidth
                              label="Original Text"
                              multiline
                              rows={2}
                              value={change.original_text}
                              onChange={(e) => updateAmendmentChange(index, 'original_text', e.target.value)}
                              margin="normal"
                              placeholder="Text being changed (leave empty for additions)"
                            />
                          </Grid>
                          <Grid item xs={12}>
                            <TextField
                              fullWidth
                              label="New Text"
                              multiline
                              rows={2}
                              value={change.new_text}
                              onChange={(e) => updateAmendmentChange(index, 'new_text', e.target.value)}
                              margin="normal"
                              placeholder="New or modified text"
                              required
                            />
                          </Grid>
                          <Grid item xs={12}>
                            <TextField
                              fullWidth
                              label="Reason for Change"
                              value={change.reason}
                              onChange={(e) => updateAmendmentChange(index, 'reason', e.target.value)}
                              margin="normal"
                              placeholder="Why is this change being made?"
                              required
                            />
                          </Grid>
                        </Grid>
                        <Button
                          onClick={() => removeAmendmentChange(index)}
                          color="error"
                          size="small"
                          sx={{ mt: 1 }}
                        >
                          Remove Change
                        </Button>
                      </Box>
                    ))}
                    <Button
                      onClick={addAmendmentChange}
                      variant="outlined"
                      startIcon={<AddIcon />}
                      sx={{ mt: 1 }}
                    >
                      Add Change
                    </Button>
                  </Grid>
                </>
              ) : renewalForm.renewal_type === 'renewal' ? (
                <Grid item xs={12}>
                  <TextField
                    fullWidth
                    label="Renewal Details"
                    multiline
                    rows={4}
                    value={renewalForm.changes?.renewal_details || ''}
                    onChange={(e) => setRenewalForm(prev => ({ 
                      ...prev, 
                      changes: { 
                        ...prev.changes, 
                        renewal_details: e.target.value 
                      } 
                    }))}
                    margin="normal"
                    placeholder="Describe any specific terms or conditions for this renewal..."
                    helperText="Optional: Add any specific renewal terms or conditions"
                  />
                </Grid>
              ) : renewalForm.renewal_type === 'extension' ? (
                <Grid item xs={12}>
                  <TextField
                    fullWidth
                    label="Extension Details"
                    multiline
                    rows={4}
                    value={renewalForm.changes?.extension_details || ''}
                    onChange={(e) => setRenewalForm(prev => ({ 
                      ...prev, 
                      changes: { 
                        ...prev.changes, 
                        extension_details: e.target.value 
                      } 
                    }))}
                    margin="normal"
                    placeholder="Describe the extension period and any modified terms..."
                    helperText="Optional: Specify extension period and any modified terms"
                  />
                </Grid>
              ) : null}
            </Grid>
          </DialogContent>
          <DialogActions>
            <Button onClick={() => setRenewalDialogOpen(false)}>Cancel</Button>
            <Button 
              onClick={handleRenewalSubmit} 
              variant="contained" 
              disabled={renewalLoading || !renewalForm.renewal_date}
            >
              {renewalLoading ? 'Creating...' : 'Create Renewal Request'}
            </Button>
          </DialogActions>
        </Dialog>

        {/* Renewal Settings Dialog */}
        <Dialog 
          open={renewalSettingsDialogOpen} 
          onClose={() => setRenewalSettingsDialogOpen(false)}
          maxWidth="md"
          fullWidth
        >
          <DialogTitle>Renewal Settings</DialogTitle>
          <DialogContent>
            {renewalError && (
              <Alert severity="error" sx={{ mb: 2 }}>
                {renewalError}
              </Alert>
            )}
            <Grid container spacing={2} sx={{ mt: 1 }}>
              <Grid item xs={12}>
                <FormControlLabel
                  control={
                    <Switch
                      checked={renewalSettings.renewal_enabled || false}
                      onChange={(e) => setRenewalSettings(prev => ({ ...prev, renewal_enabled: e.target.checked }))}
                    />
                  }
                  label="Enable Contract Renewal"
                />
              </Grid>
              <Grid item xs={12} md={6}>
                <TextField
                  fullWidth
                  label="Renewal Frequency"
                  select
                  value={renewalSettings.renewal_frequency || 'yearly'}
                  onChange={(e) => setRenewalSettings(prev => ({ ...prev, renewal_frequency: e.target.value }))}
                  margin="normal"
                  disabled={!renewalSettings.renewal_enabled}
                >
                  <MenuItem value="monthly">Monthly</MenuItem>
                  <MenuItem value="quarterly">Quarterly</MenuItem>
                  <MenuItem value="yearly">Yearly</MenuItem>
                  <MenuItem value="custom">Custom</MenuItem>
                </TextField>
              </Grid>
              <Grid item xs={12} md={6}>
                <TextField
                  fullWidth
                  label="Notification Days"
                  type="number"
                  value={renewalSettings.notification_days || 30}
                  onChange={(e) => setRenewalSettings(prev => ({ ...prev, notification_days: parseInt(e.target.value) }))}
                  margin="normal"
                  disabled={!renewalSettings.renewal_enabled}
                  helperText="Days before renewal to send notification"
                />
              </Grid>
              <Grid item xs={12}>
                <FormControlLabel
                  control={
                    <Switch
                      checked={renewalSettings.auto_renewal || false}
                      onChange={(e) => setRenewalSettings(prev => ({ ...prev, auto_renewal: e.target.checked }))}
                      disabled={!renewalSettings.renewal_enabled}
                    />
                  }
                  label="Enable Auto-Renewal"
                />
              </Grid>
              <Grid item xs={12}>
                <TextField
                  fullWidth
                  label="Custom Renewal Terms Template"
                  multiline
                  rows={4}
                  value={renewalSettings.renewal_template || ''}
                  onChange={(e) => setRenewalSettings(prev => ({ ...prev, renewal_template: e.target.value }))}
                  margin="normal"
                  disabled={!renewalSettings.renewal_enabled}
                  placeholder="Enter custom renewal terms or leave empty for default terms..."
                  helperText="This template will be used when creating renewal contracts"
                />
              </Grid>
            </Grid>
          </DialogContent>
          <DialogActions>
            <Button onClick={() => setRenewalSettingsDialogOpen(false)}>Cancel</Button>
            <Button 
              onClick={handleRenewalSettingsSave} 
              variant="contained" 
              disabled={renewalLoading}
            >
              {renewalLoading ? 'Saving...' : 'Save Settings'}
            </Button>
          </DialogActions>
        </Dialog>

        {/* Debug WebSocket Test removed */}
      </Box>

             {contracts.length === 0 && hasLoaded ? (
         <div className={styles['no-data']}>
           <p>No contracts found.</p>
         </div>
       ) : !hasLoaded ? (
         <div className={styles['loading-container']}>
           <Loader size="large" message="Loading contracts..." />
         </div>
       ) : (
        <TableContainer component={Paper} className={styles['contracts-table']}>
          <Table>
            <TableHead>
              <TableRow>
                <TableCell padding="checkbox">
                  <Checkbox
                    indeterminate={selectedContracts.length > 0 && selectedContracts.length < contracts.length}
                    checked={contracts.length > 0 && selectedContracts.length === contracts.length}
                    onChange={handleSelectAll}
                  />
                </TableCell>
                <TableCell>Contract Name</TableCell>
                <TableCell>File Name</TableCell>
                <TableCell>Taxonomy</TableCell>
                <TableCell>Upload Date</TableCell>
                <TableCell>Renewal Status</TableCell>
                <TableCell>Actions</TableCell>
              </TableRow>
            </TableHead>
                           <TableBody>
                 {searching && filteredContracts.length === 0 ? (
                   // Show skeleton rows when searching
                   Array.from({ length: 5 }).map((_, index) => (
                     <TableRow key={`skeleton-${index}`}>
                       <TableCell padding="checkbox">
                         <Checkbox disabled />
                       </TableCell>
                       <TableCell>
                         <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
                           <Loader size="small" />
                           <span>Loading...</span>
                         </Box>
                       </TableCell>
                       <TableCell>Loading...</TableCell>
                       <TableCell>Loading...</TableCell>
                       <TableCell>Loading...</TableCell>
                       <TableCell>
                         <Box sx={{ display: 'flex', gap: 1 }}>
                           <Loader size="small" />
                           <Loader size="small" />
                         </Box>
                       </TableCell>
                     </TableRow>
                   ))
                 ) : (
                   filteredContracts.map((contract) => (
                     <TableRow key={contract.id} hover>
                       <TableCell padding="checkbox">
                         <Checkbox
                           checked={selectedContracts.includes(contract.id)}
                           onChange={() => handleSelectContract(contract.id)}
                           disabled={searching || deleting}
                         />
                       </TableCell>
                       <TableCell>
                         <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
                           <span>{contract.name}</span>
                           {contract.version_info?.has_renewals && (
                             <Chip
                               size="small"
                               label="Has versions"
                               color="info"
                               variant="outlined"
                               sx={{ fontSize: '0.7rem', height: '20px' }}
                             />
                           )}
                           {contract.version_info?.version_type === 'renewal' && (
                             <Chip
                               size="small"
                               label={`v${contract.version_info.version}`}
                               color="secondary"
                               variant="outlined"
                               sx={{ fontSize: '0.7rem', height: '20px' }}
                             />
                           )}
                         </Box>
                       </TableCell>
                       <TableCell>{contract.filename}</TableCell>
                       <TableCell>{contract.taxonomy_name}</TableCell>
                       <TableCell>{new Date(contract.uploaded_at).toLocaleDateString()}</TableCell>
                       <TableCell>{getRenewalStatusChip(contract)}</TableCell>
                       <TableCell>
                         <IconButton 
                           onClick={() => {
                             setSelectedContractIdForDetails(contract.id);
                             setSelectedContractNameForDetails(contract.name);
                             setDetailsDialogOpen(true);
                           }}
                           size="small"
                           title="View Details"
                         >
                           <ViewIcon />
                         </IconButton>
                         <IconButton
                           onClick={() => openRenewalDialog(contract)}
                           size="small"
                           title="Renew Contract"
                           color="primary"
                         >
                           <RefreshIcon />
                         </IconButton>
                         <IconButton
                           onClick={() => openRenewalSettingsDialog(contract)}
                           size="small"
                           title="Renewal Settings"
                           color="secondary"
                         >
                           <SettingsIcon />
                         </IconButton>
                         <IconButton
                           onClick={() => handleDeleteContract(contract.id)}
                           size="small"
                           title="Delete Contract"
                           color="error"
                         >
                           <DeleteIcon />
                         </IconButton>
                       </TableCell>
                     </TableRow>
                   ))
                 )}
               </TableBody>
          </Table>
        </TableContainer>
      )}

      {selectedContracts.length > 0 && (
        <Box sx={{ mt: 2, display: 'flex', gap: 2, alignItems: 'center' }}>
          <Typography variant="body2" color="text.secondary">
            {selectedContracts.length} contract(s) selected
          </Typography>
                     <Button 
             variant="outlined" 
             color="error" 
             onClick={handleBulkDelete}
             disabled={deleting}
             startIcon={deleting ? <Loader size="small" /> : <DeleteIcon />}
           >
             {deleting ? 'Deleting...' : 'Delete Selected'}
           </Button>
        </Box>
      )}

      {/* Upload Dialog */}
      <Dialog 
        open={uploadDialogOpen} 
        onClose={() => {
          setUploadDialogOpen(false);
          setPendingUploadName(null);
          setUploadConfirmed(false);
        }} 
        maxWidth="sm" 
        fullWidth
      >
        <DialogTitle>Upload New Contract</DialogTitle>
        <DialogContent>
          <Box sx={{ display: 'flex', flexDirection: 'column', gap: 2, mt: 1 }}>
                         <TextField
               label="Contract Name"
               value={uploadForm.name}
               onChange={(e) => setUploadForm(prev => ({ ...prev, name: e.target.value }))}
               fullWidth
               required
               disabled={uploading || !!pendingUploadName}
             />
            
                         <FormControl fullWidth required>
               <InputLabel>Taxonomy</InputLabel>
               <Select
                 value={uploadForm.taxonomy_id}
                 onChange={(e) => setUploadForm(prev => ({ ...prev, taxonomy_id: e.target.value }))}
                 label="Taxonomy"
                 disabled={uploading || !!pendingUploadName || searching}
               >
                 {searching ? (
                   <MenuItem disabled>
                     <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
                       <Loader size="small" />
                       <span>Loading taxonomies...</span>
                     </Box>
                   </MenuItem>
                 ) : (
                   taxonomies.map((taxonomy) => (
                     <MenuItem key={taxonomy.id} value={taxonomy.id}>
                       {taxonomy.name}
                     </MenuItem>
                   ))
                 )}
               </Select>
             </FormControl>

             {/* Pipeline Recommendation Button */}
             {uploadForm.taxonomy_id && (
               <Box sx={{ display: 'flex', justifyContent: 'center', mb: 2 }}>
                 <Button
                   variant="outlined"
                   color="primary"
                   onClick={handleGetPipelineRecommendation}
                   disabled={uploading || !!pendingUploadName}
                   sx={{ minWidth: 200 }}
                 >
                   Get Recommended Pipeline
                 </Button>
               </Box>
             )}

             {selectedPipeline && (
               <Alert severity="success" sx={{ mb: 2 }}>
                 Pipeline selected: {selectedPipeline.pipeline_name}
               </Alert>
             )}

                         <Box>
               <input
                 accept=".pdf,application/pdf"
                 style={{ display: 'none' }}
                 id="contract-file-input"
                 type="file"
                 onChange={handleFileSelect}
                 disabled={uploading || !!pendingUploadName}
               />
               <label htmlFor="contract-file-input">
                 <Button
                   variant="outlined"
                   component="span"
                   startIcon={uploading ? <Loader size="small" /> : <UploadIcon />}
                   fullWidth
                   disabled={uploading || !!pendingUploadName}
                 >
                   {uploading ? 'Processing...' : uploadForm.file ? uploadForm.file.name : 'Select File'}
                 </Button>
               </label>
             </Box>

            {uploadError && (
              <Alert severity="error" onClose={() => setUploadError(null)}>
                {uploadError}
              </Alert>
            )}
            {/* Upload success notifications now handled by in-app notification bell */}
                         {/* Processing status now handled by in-app notification bell */}
          </Box>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setUploadDialogOpen(false)} disabled={uploading || !!pendingUploadName}>
            Cancel
          </Button>
                     <Button 
             onClick={handleUpload} 
             variant="contained" 
             disabled={uploading || !uploadForm.name || !uploadForm.file || !uploadForm.taxonomy_id || !!pendingUploadName}
             startIcon={uploading ? <Loader size="small" /> : <UploadIcon />}
           >
             {uploading ? 'Uploading...' : pendingUploadName ? 'Processing...' : 'Upload'}
           </Button>
        </DialogActions>
      </Dialog>

      {/* Details Dialog */}
      <Dialog
        open={detailsDialogOpen}
        onClose={() => {
          setDetailsDialogOpen(false);
          setSelectedContractIdForDetails(null);
          setSelectedContractNameForDetails(null);
        }}
        maxWidth="md"
        fullWidth
      >
        <DialogTitle>
          <Box sx={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
            <span>Contract Details</span>
            {selectedContractIdForDetails && (
              <Chip
                label="Contract Analysis"
                color="info"
                variant="outlined"
                size="small"
              />
            )}
          </Box>
        </DialogTitle>
        <DialogContent dividers>
          {selectedContractIdForDetails && (
            <ContractDetailsTabs
              id={selectedContractIdForDetails}
              contractName={selectedContractNameForDetails || undefined}
              onClose={() => setDetailsDialogOpen(false)}
            />
          )}
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setDetailsDialogOpen(false)}>Close</Button>
        </DialogActions>
      </Dialog>

      {/* Pipeline Recommendation Dialog */}
      <Dialog
        open={showPipelineRecommendation}
        onClose={handlePipelineRecommendationClose}
        maxWidth="lg"
        fullWidth
      >
        <DialogTitle>Recommended Pipeline</DialogTitle>
        <DialogContent>
          {uploadForm.taxonomy_id && (
            <PipelineRecommendation
              contractType={uploadForm.name || 'Contract'}
              taxonomyId={uploadForm.taxonomy_id}
              contractMetadata={{
                filename: uploadForm.file?.name,
                fileSize: uploadForm.file?.size,
                fileType: uploadForm.file?.type
              }}
              onPipelineSelected={handlePipelineSelected}
              onClose={handlePipelineRecommendationClose}
            />
          )}
        </DialogContent>
      </Dialog>
    </div>
  );
}; 