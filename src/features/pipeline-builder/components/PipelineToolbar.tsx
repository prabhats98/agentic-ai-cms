import React, { useState } from 'react';
import {
  Box,
  Button,
  TextField,
  Dialog,
  DialogTitle,
  DialogContent,
  DialogActions,
  IconButton,
  Tooltip,
  Typography,
} from '@mui/material';
import SaveIcon from '@mui/icons-material/Save';
import PlayArrowIcon from '@mui/icons-material/PlayArrow';
import DeleteIcon from '@mui/icons-material/Delete';
import FolderOpenIcon from '@mui/icons-material/FolderOpen';
import AddIcon from '@mui/icons-material/Add';
import CheckCircleIcon from '@mui/icons-material/CheckCircle';
import ErrorIcon from '@mui/icons-material/Error';
import WarningIcon from '@mui/icons-material/Warning';
import AutoFixHighIcon from '@mui/icons-material/AutoFixHigh';
import { Edge } from 'reactflow';
import { PipelineNode } from '../../../types/pipeline';

interface PipelineToolbarProps {
  nodes: PipelineNode[];
  edges: Edge[];
  onSave: (name: string, description: string) => void;
  onLoad: () => void;
  onClear: () => void;
  onExecute: () => void;
  onValidate?: (validationResult: any) => void;
  onAutoConfigureMappings?: () => void;
  pipelineName?: string;
}

interface ValidationDialogProps {
  open: boolean;
  onClose: () => void;
  validationResult: any;
  onAutoFix?: () => void;
}

const PipelineToolbar: React.FC<PipelineToolbarProps> = ({
  nodes,
  edges,
  onSave,
  onLoad,
  onClear,
  onExecute,
  onValidate,
  onAutoConfigureMappings,
  pipelineName = 'Untitled Pipeline',
}) => {
  const [saveDialogOpen, setSaveDialogOpen] = useState(false);
  const [validationDialogOpen, setValidationDialogOpen] = useState(false);
  const [validationResult, setValidationResult] = useState<any>(null);
  const [name, setName] = useState(pipelineName);
  const [description, setDescription] = useState('');

  const handleSave = () => {
    if (name.trim()) {
      onSave(name, description);
      setSaveDialogOpen(false);
    }
  };

  const handleValidate = () => {
    if (onValidate) {
      const result = onValidate(null);
      setValidationResult(result);
      setValidationDialogOpen(true);
    }
  };

  return (
    <>
      <Box
        sx={{
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          p: 2,
          bgcolor: 'white',
          borderBottom: '2px solid #e0e0e0',
          boxShadow: '0 2px 8px rgba(0,0,0,0.05)',
          flexShrink: 0,
          zIndex: 10,
          position: 'relative',
        }}
      >
        <Box sx={{ display: 'flex', alignItems: 'center', gap: 2 }}>
          <Typography 
            variant="h6" 
            sx={{ 
              fontWeight: 700,
              background: 'linear-gradient(135deg, #2196f3 0%, #1976d2 100%)',
              WebkitBackgroundClip: 'text',
              WebkitTextFillColor: 'transparent',
              backgroundClip: 'text',
            }}
          >
            {pipelineName}
          </Typography>
          <Box 
            sx={{ 
              display: 'flex', 
              gap: 1,
              alignItems: 'center',
              px: 1.5,
              py: 0.5,
              borderRadius: 2,
              bgcolor: '#f5f5f5',
            }}
          >
            <Typography variant="caption" sx={{ fontWeight: 600, color: '#666' }}>
              {nodes.length} {nodes.length === 1 ? 'node' : 'nodes'}
            </Typography>
            <Box sx={{ width: 1, height: 16, bgcolor: '#ddd', mx: 0.5 }} />
            <Typography variant="caption" sx={{ fontWeight: 600, color: '#666' }}>
              {edges.length} {edges.length === 1 ? 'connection' : 'connections'}
            </Typography>
          </Box>
        </Box>

        <Box sx={{ display: 'flex', gap: 1.5 }}>
          <Tooltip title="New Pipeline">
            <Button
              variant="outlined"
              startIcon={<AddIcon />}
              onClick={onClear}
              size="medium"
              sx={{
                borderRadius: 2,
                textTransform: 'none',
                fontWeight: 600,
                borderColor: '#e0e0e0',
                '&:hover': {
                  borderColor: '#2196f3',
                  bgcolor: '#e3f2fd',
                },
              }}
            >
              New
            </Button>
          </Tooltip>

          <Tooltip title="Load Pipeline">
            <Button
              variant="outlined"
              startIcon={<FolderOpenIcon />}
              onClick={onLoad}
              size="medium"
              sx={{
                borderRadius: 2,
                textTransform: 'none',
                fontWeight: 600,
                borderColor: '#e0e0e0',
                '&:hover': {
                  borderColor: '#2196f3',
                  bgcolor: '#e3f2fd',
                },
              }}
            >
              Load
            </Button>
          </Tooltip>

          {onAutoConfigureMappings && (
            <Tooltip title="Auto-configure input/output mappings for all agents">
              <Button
                variant="outlined"
                startIcon={<AutoFixHighIcon />}
                onClick={onAutoConfigureMappings}
                disabled={nodes.length === 0}
                size="medium"
                sx={{
                  borderRadius: 2,
                  textTransform: 'none',
                  fontWeight: 600,
                  borderColor: '#9c27b0',
                  color: '#9c27b0',
                  '&:hover': {
                    borderColor: '#7b1fa2',
                    bgcolor: '#f3e5f5',
                  },
                  '&:disabled': {
                    borderColor: '#e0e0e0',
                    color: '#9e9e9e',
                  },
                }}
              >
                Auto-Map
              </Button>
            </Tooltip>
          )}

          <Tooltip title="Validate Pipeline">
            <Button
              variant="outlined"
              startIcon={<CheckCircleIcon />}
              onClick={handleValidate}
              disabled={nodes.length === 0}
              size="medium"
              sx={{
                borderRadius: 2,
                textTransform: 'none',
                fontWeight: 600,
                borderColor: '#ff9800',
                color: '#ff9800',
                '&:hover': {
                  borderColor: '#f57c00',
                  bgcolor: '#fff3e0',
                },
                '&:disabled': {
                  borderColor: '#e0e0e0',
                  color: '#9e9e9e',
                },
              }}
            >
              Validate
            </Button>
          </Tooltip>

          <Tooltip title="Save Pipeline">
            <Button
              variant="contained"
              startIcon={<SaveIcon />}
              onClick={() => setSaveDialogOpen(true)}
              disabled={nodes.length === 0}
              size="medium"
              sx={{
                borderRadius: 2,
                textTransform: 'none',
                fontWeight: 600,
                bgcolor: '#2196f3',
                boxShadow: '0 4px 12px rgba(33, 150, 243, 0.3)',
                '&:hover': {
                  bgcolor: '#1976d2',
                  boxShadow: '0 6px 16px rgba(33, 150, 243, 0.4)',
                },
                '&:disabled': {
                  bgcolor: '#e0e0e0',
                  color: '#9e9e9e',
                },
              }}
            >
              Save
            </Button>
          </Tooltip>

          <Tooltip title="Execute Pipeline">
            <Button
              variant="contained"
              color="success"
              startIcon={<PlayArrowIcon />}
              onClick={onExecute}
              disabled={nodes.length === 0}
              size="medium"
              sx={{
                borderRadius: 2,
                textTransform: 'none',
                fontWeight: 600,
                bgcolor: '#4caf50',
                boxShadow: '0 4px 12px rgba(76, 175, 80, 0.3)',
                '&:hover': {
                  bgcolor: '#45a049',
                  boxShadow: '0 6px 16px rgba(76, 175, 80, 0.4)',
                },
                '&:disabled': {
                  bgcolor: '#e0e0e0',
                  color: '#9e9e9e',
                },
              }}
            >
              Execute
            </Button>
          </Tooltip>

          <Tooltip title="Clear Canvas">
            <IconButton
              onClick={onClear}
              color="error"
              size="medium"
              disabled={nodes.length === 0}
              sx={{
                borderRadius: 2,
                '&:hover': {
                  bgcolor: '#ffebee',
                },
                '&:disabled': {
                  color: '#e0e0e0',
                },
              }}
            >
              <DeleteIcon />
            </IconButton>
          </Tooltip>
        </Box>
      </Box>

      {/* Save Dialog */}
      <Dialog open={saveDialogOpen} onClose={() => setSaveDialogOpen(false)} maxWidth="sm" fullWidth>
        <DialogTitle>Save Pipeline</DialogTitle>
        <DialogContent>
          <TextField
            autoFocus
            margin="dense"
            label="Pipeline Name"
            fullWidth
            value={name}
            onChange={(e) => setName(e.target.value)}
            required
          />
          <TextField
            margin="dense"
            label="Description (optional)"
            fullWidth
            multiline
            rows={3}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
          />
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setSaveDialogOpen(false)}>Cancel</Button>
          <Button onClick={handleSave} variant="contained" disabled={!name.trim()}>
            Save
          </Button>
        </DialogActions>
      </Dialog>

      {/* Validation Results Dialog */}
      <Dialog 
        open={validationDialogOpen} 
        onClose={() => setValidationDialogOpen(false)} 
        maxWidth="md" 
        fullWidth
      >
        <DialogTitle>
          <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
            {validationResult?.valid ? (
              <>
                <CheckCircleIcon sx={{ color: '#4caf50', fontSize: 28 }} />
                <Typography variant="h6" sx={{ fontWeight: 700, color: '#4caf50' }}>
                  Pipeline Validation Passed
                </Typography>
              </>
            ) : (
              <>
                <ErrorIcon sx={{ color: '#f44336', fontSize: 28 }} />
                <Typography variant="h6" sx={{ fontWeight: 700, color: '#f44336' }}>
                  Pipeline Validation Failed
                </Typography>
              </>
            )}
          </Box>
        </DialogTitle>
        <DialogContent>
          {validationResult && (
            <Box>
              {/* Errors */}
              {validationResult.errors && validationResult.errors.length > 0 && (
                <Box sx={{ mb: 3 }}>
                  <Typography variant="subtitle1" sx={{ fontWeight: 700, mb: 1, color: '#f44336' }}>
                    Errors ({validationResult.errors.length})
                  </Typography>
                  <Box sx={{ bgcolor: '#ffebee', borderRadius: 2, p: 2 }}>
                    {validationResult.errors.map((error: string, index: number) => (
                      <Box key={index} sx={{ display: 'flex', alignItems: 'flex-start', mb: 1 }}>
                        <ErrorIcon sx={{ color: '#f44336', fontSize: 20, mr: 1, mt: 0.25 }} />
                        <Typography variant="body2" sx={{ color: '#c62828' }}>
                          {error}
                        </Typography>
                      </Box>
                    ))}
                  </Box>
                </Box>
              )}

              {/* Warnings */}
              {validationResult.warnings && validationResult.warnings.length > 0 && (
                <Box sx={{ mb: 3 }}>
                  <Typography variant="subtitle1" sx={{ fontWeight: 700, mb: 1, color: '#ff9800' }}>
                    Warnings ({validationResult.warnings.length})
                  </Typography>
                  <Box sx={{ bgcolor: '#fff3e0', borderRadius: 2, p: 2 }}>
                    {validationResult.warnings.map((warning: string, index: number) => (
                      <Box key={index} sx={{ display: 'flex', alignItems: 'flex-start', mb: 1 }}>
                        <WarningIcon sx={{ color: '#ff9800', fontSize: 20, mr: 1, mt: 0.25 }} />
                        <Typography variant="body2" sx={{ color: '#e65100' }}>
                          {warning}
                        </Typography>
                      </Box>
                    ))}
                  </Box>
                </Box>
              )}

              {/* Node-specific errors */}
              {validationResult.nodeErrors && Object.keys(validationResult.nodeErrors).length > 0 && (
                <Box sx={{ mb: 3 }}>
                  <Typography variant="subtitle1" sx={{ fontWeight: 700, mb: 1, color: '#f44336' }}>
                    Node Errors
                  </Typography>
                  {Object.entries(validationResult.nodeErrors).map(([nodeId, errors]: [string, any]) => (
                    <Box key={nodeId} sx={{ bgcolor: '#ffebee', borderRadius: 2, p: 2, mb: 1 }}>
                      <Typography variant="body2" sx={{ fontWeight: 600, mb: 0.5, color: '#c62828' }}>
                        Node: {nodeId}
                      </Typography>
                      {errors.map((error: string, index: number) => (
                        <Typography key={index} variant="body2" sx={{ color: '#c62828', ml: 2 }}>
                          • {error}
                        </Typography>
                      ))}
                    </Box>
                  ))}
                </Box>
              )}

              {/* Success message */}
              {validationResult.valid && validationResult.errors.length === 0 && (
                <Box sx={{ bgcolor: '#e8f5e9', borderRadius: 2, p: 3, textAlign: 'center' }}>
                  <CheckCircleIcon sx={{ color: '#4caf50', fontSize: 48, mb: 1 }} />
                  <Typography variant="h6" sx={{ fontWeight: 600, color: '#2e7d32', mb: 1 }}>
                    All checks passed!
                  </Typography>
                  <Typography variant="body2" color="text.secondary">
                    Your pipeline is ready to be saved and executed.
                  </Typography>
                </Box>
              )}

              {/* Auto-fix suggestion for mapping warnings */}
              {validationResult.warnings && validationResult.warnings.length > 0 && 
               validationResult.warnings.some((w: string) => w.includes('mapping')) && 
               onAutoConfigureMappings && (
                <Box sx={{ mt: 3, p: 2, bgcolor: '#e3f2fd', borderRadius: 2, border: '1px solid #2196f3' }}>
                  <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, mb: 1 }}>
                    <AutoFixHighIcon sx={{ color: '#2196f3' }} />
                    <Typography variant="subtitle2" sx={{ fontWeight: 600, color: '#1976d2' }}>
                      Auto-Fix Available
                    </Typography>
                  </Box>
                  <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
                    Many of these mapping warnings can be automatically resolved. Click the button below to configure default input/output mappings for all agents.
                  </Typography>
                  <Button
                    variant="contained"
                    startIcon={<AutoFixHighIcon />}
                    onClick={() => {
                      onAutoConfigureMappings();
                      setValidationDialogOpen(false);
                    }}
                    sx={{
                      bgcolor: '#2196f3',
                      '&:hover': { bgcolor: '#1976d2' },
                    }}
                  >
                    Auto-Configure Mappings
                  </Button>
                </Box>
              )}
            </Box>
          )}
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setValidationDialogOpen(false)} variant="contained">
            Close
          </Button>
        </DialogActions>
      </Dialog>
    </>
  );
};

export default PipelineToolbar;

