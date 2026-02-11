import React, { useState, useEffect } from 'react';
import {
  Box,
  Select,
  MenuItem,
  Chip,
  Typography,
  FormControl,
  InputLabel,
  Button,
  Dialog,
  DialogTitle,
  DialogContent,
  DialogActions,
  List,
  ListItem,
  ListItemText,
  ListItemSecondaryAction,
  IconButton,
  Tooltip,
  Alert
} from '@mui/material';
import {
  Visibility as ViewIcon,
  GetApp as DownloadIcon,
  Star as CurrentIcon,
  History as VersionIcon,
  Update as RenewalIcon
} from '@mui/icons-material';
import { ContractVersion, ContractVersionsResponse } from '../../types/contract';
import { api } from '../../api';
import styles from './ContractVersionSelector.module.css';

interface ContractVersionSelectorProps {
  contractId: string;
  currentVersion?: string;
  onVersionChange?: (version: string, contractId: string) => void;
  compact?: boolean;
  displayOnly?: boolean; // New prop to make the component display-only
  onLoadingChange?: (loading: boolean) => void; // Callback to notify parent of loading state
}

export const ContractVersionSelector: React.FC<ContractVersionSelectorProps> = ({
  contractId,
  currentVersion,
  onVersionChange,
  compact = false,
  displayOnly = false,
  onLoadingChange
}) => {
  const [versions, setVersions] = useState<ContractVersion[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [selectedVersion, setSelectedVersion] = useState<string>(currentVersion || '1.0');
  const [versionsDialogOpen, setVersionsDialogOpen] = useState(false);
  const [settingCurrent, setSettingCurrent] = useState(false);
  const [downloading, setDownloading] = useState<string | null>(null);

  useEffect(() => {
    loadVersions();
  }, [contractId]);

  // Notify parent component of loading state changes
  useEffect(() => {
    console.log(`[ContractVersionSelector] Loading state changed: ${loading}`);
    if (onLoadingChange) {
      console.log(`[ContractVersionSelector] Calling onLoadingChange with: ${loading}`);
      onLoadingChange(loading);
    }
  }, [loading, onLoadingChange]);

  const loadVersions = async () => {
    try {
      console.log(`[ContractVersionSelector] Loading versions for contract: ${contractId}`);
      setLoading(true);
      setError(null);
      
      const response = await api.get<ContractVersionsResponse>(`/contracts/${contractId}/versions`);
      console.log(`[ContractVersionSelector] API response:`, response.data);
      
      if (response.data && response.data.success) {
        setVersions(response.data.versions || []);
        console.log(`[ContractVersionSelector] Loaded ${response.data.versions?.length || 0} versions`);
        
        // Set current version from the versions data
        const currentVersionData = response.data.versions?.find(v => v.is_current);
        if (currentVersionData) {
          setSelectedVersion(currentVersionData.version);
          console.log(`[ContractVersionSelector] Set current version: ${currentVersionData.version}`);
        }
      } else {
        console.error(`[ContractVersionSelector] API returned unsuccessful response:`, response.data);
        setError('Failed to load contract versions');
      }
    } catch (err: any) {
      console.error('[ContractVersionSelector] Error loading contract versions:', err);
      console.error('[ContractVersionSelector] Error details:', {
        status: err.response?.status,
        statusText: err.response?.statusText,
        data: err.response?.data,
        message: err.message
      });
      setError(err.response?.data?.detail || err.message || 'Failed to load versions');
    } finally {
      console.log(`[ContractVersionSelector] Loading finished, setting loading to false`);
      setLoading(false);
    }
  };

  const handleVersionChange = (version: string) => {
    setSelectedVersion(version);
    const versionData = versions.find(v => v.version === version);
    if (versionData && onVersionChange) {
      onVersionChange(version, versionData.contract_id);
    }
  };

  const handleSetCurrentVersion = async (version: string) => {
    try {
      setSettingCurrent(true);
      
      const response = await api.post(`/contracts/${contractId}/set-current-version`, {
        version: version
      });
      
      if (response.data.success) {
        await loadVersions(); // Reload to get updated current status
        setVersionsDialogOpen(false);
      }
    } catch (err: any) {
      console.error('Error setting current version:', err);
      setError(err.response?.data?.detail || 'Failed to set current version');
    } finally {
      setSettingCurrent(false);
    }
  };

  const handleViewVersion = (versionData: ContractVersion) => {
    // Open contract in new tab or navigate to details
    window.open(`/contracts/${versionData.contract_id}`, '_blank');
  };

  const handleDownloadVersion = async (versionData: ContractVersion) => {
    try {
      setDownloading(versionData.version);
      setError(null);
      
      // Download the contract version
      const response = await api.get(`/contracts/${versionData.contract_id}/download`, {
        responseType: 'blob'
      });
      
      const blob = new Blob([response.data], { type: 'application/pdf' });
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.style.display = 'none';
      a.href = url;
      a.download = `${versionData.name}_v${versionData.version}.pdf`;
      document.body.appendChild(a);
      a.click();
      window.URL.revokeObjectURL(url);
      document.body.removeChild(a);
    } catch (err: any) {
      console.error('Error downloading contract:', err);
      setError(err.response?.data?.detail || 'Failed to download contract');
    } finally {
      setDownloading(null);
    }
  };

  const getVersionIcon = (versionType: string) => {
    return versionType === 'renewal' ? <RenewalIcon /> : <VersionIcon />;
  };

  const getVersionColor = (versionData: ContractVersion) => {
    if (versionData.is_current) return 'primary';
    if (versionData.version_type === 'renewal') return 'secondary';
    return 'default';
  };

  if (compact) {
    return (
      <Box className={styles.compactContainer}>
        {displayOnly ? (
          // Display-only compact mode
          <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
            {loading ? (
              <Typography variant="body2" color="text.secondary">
                Loading...
              </Typography>
            ) : versions.length === 0 ? (
              <Typography variant="body2" color="text.secondary">
                No versions
              </Typography>
            ) : (
              versions.map((version) => (
                <Chip
                  key={version.version}
                  size="small"
                  icon={getVersionIcon(version.version_type)}
                  label={`v${version.version}`}
                  color={getVersionColor(version)}
                  variant={version.is_current ? 'filled' : 'outlined'}
                />
              ))
            )}
          </Box>
        ) : (
          // Interactive compact mode
          <>
            <FormControl size="small" className={styles.versionSelect}>
              <InputLabel>Version</InputLabel>
              <Select
                value={selectedVersion}
                onChange={(e) => handleVersionChange(e.target.value)}
                label="Version"
                disabled={loading}
              >
                {versions.map((version) => (
                  <MenuItem key={version.version} value={version.version}>
                    <Box className={styles.versionMenuItem}>
                      {getVersionIcon(version.version_type)}
                      <Typography variant="body2">
                        v{version.version} ({version.version_type})
                      </Typography>
                      {version.is_current && (
                        <Chip size="small" label="Current" color="primary" />
                      )}
                    </Box>
                  </MenuItem>
                ))}
              </Select>
            </FormControl>
            
            {versions.length > 1 && (
              <Button
                size="small"
                onClick={() => setVersionsDialogOpen(true)}
                startIcon={<VersionIcon />}
              >
                Manage
              </Button>
            )}
          </>
        )}
      </Box>
    );
  }

  // Display-only mode with download functionality
  if (displayOnly) {
    return (
      <Box className={styles.container}>
        <Box className={styles.versionInfo}>
          {error && (
            <Alert severity="error" className={styles.error}>
              {error}
            </Alert>
          )}
          
          {loading ? (
            <Typography variant="body2" color="text.secondary">
              Loading versions...
            </Typography>
          ) : error ? (
            <Typography variant="body2" color="error">
              Error loading versions. Please try refreshing.
            </Typography>
          ) : versions.length === 0 ? (
            <Typography variant="body2" color="text.secondary">
              No versions available for this contract
            </Typography>
          ) : (
            <Box className={styles.versionList}>
              {versions.map((version) => (
                <Box key={version.version} className={styles.versionItem}>
                  <Box className={styles.versionDetails}>
                    <Chip
                      icon={getVersionIcon(version.version_type)}
                      label={`v${version.version} (${version.version_type})`}
                      color={getVersionColor(version)}
                      variant={version.is_current ? 'filled' : 'outlined'}
                      size="medium"
                    />
                    {version.is_current && (
                      <Chip
                        size="small"
                        label="Current"
                        color="primary"
                        icon={<CurrentIcon />}
                        sx={{ ml: 1 }}
                      />
                    )}
                  </Box>
                  <Box className={styles.versionActions}>
                    <Tooltip title={`Download ${version.name}`}>
                      <IconButton
                        onClick={() => handleDownloadVersion(version)}
                        size="small"
                        color="primary"
                        disabled={downloading === version.version}
                      >
                        <DownloadIcon />
                      </IconButton>
                    </Tooltip>
                  </Box>
                </Box>
              ))}
            </Box>
          )}
          
          {versions.length > 0 && (
            <Typography variant="caption" color="text.secondary" sx={{ mt: 2, display: 'block' }}>
              Click the download icon to get a copy of any version
            </Typography>
          )}
        </Box>
      </Box>
    );
  }

  return (
    <Box className={styles.container}>
      <Box className={styles.versionInfo}>
        <Typography variant="h6" className={styles.title}>
          Available Versions
        </Typography>
        
        {error && (
          <Alert severity="error" className={styles.error}>
            {error}
          </Alert>
        )}
        
        {loading ? (
          <Box sx={{ display: 'flex', justifyContent: 'center', py: 2 }}>
            <Typography variant="body2" color="text.secondary">
              Loading contract versions...
            </Typography>
          </Box>
        ) : error ? (
          <Typography variant="body2" color="error" sx={{ textAlign: 'center', py: 2 }}>
            Error loading versions. Please try refreshing the page.
          </Typography>
        ) : versions.length === 0 ? (
          <Typography variant="body2" color="text.secondary" sx={{ textAlign: 'center', py: 2 }}>
            No versions available for this contract
          </Typography>
        ) : (
          <Box className={styles.versionList}>
            {versions.map((version) => (
              <Box key={version.version} className={styles.versionItem}>
                <Box className={styles.versionDetails}>
                  <Chip
                    icon={getVersionIcon(version.version_type)}
                    label={`v${version.version} (${version.version_type})`}
                    color={getVersionColor(version)}
                    variant={version.is_current ? 'filled' : 'outlined'}
                    size="medium"
                  />
                  {version.is_current && (
                    <Chip
                      size="small"
                      label="Current"
                      color="primary"
                      icon={<CurrentIcon />}
                      sx={{ ml: 1 }}
                    />
                  )}
                </Box>
                <Box className={styles.versionActions}>
                  <Tooltip title={`Download ${version.name}`}>
                    <IconButton
                      onClick={() => handleDownloadVersion(version)}
                      size="small"
                      color="primary"
                      disabled={downloading === version.version}
                    >
                      <DownloadIcon />
                    </IconButton>
                  </Tooltip>
                </Box>
              </Box>
            ))}
          </Box>
        )}
      </Box>

      {/* Versions Management Dialog - Only show in interactive mode */}
      {!displayOnly && (
        <Dialog
          open={versionsDialogOpen}
          onClose={() => setVersionsDialogOpen(false)}
          maxWidth="md"
          fullWidth
        >
        <DialogTitle>
          <Box className={styles.dialogTitle}>
            <VersionIcon />
            Contract Versions
          </Box>
        </DialogTitle>
        <DialogContent>
          {error && (
            <Alert severity="error" className={styles.dialogError}>
              {error}
            </Alert>
          )}
          
          <List className={styles.versionsList}>
            {versions.map((version) => (
              <ListItem
                key={version.version}
                className={`${styles.versionListItem} ${
                  version.is_current ? styles.currentVersion : ''
                }`}
              >
                <Box className={styles.versionIcon}>
                  {getVersionIcon(version.version_type)}
                </Box>
                
                <ListItemText
                  primary={
                    <Box className={styles.versionPrimary}>
                      <Typography variant="subtitle1">
                        {version.name}
                      </Typography>
                      <Box className={styles.versionBadges}>
                        <Chip
                          size="small"
                          label={`v${version.version}`}
                          color={getVersionColor(version)}
                        />
                        {version.is_current && (
                          <Chip
                            size="small"
                            label="Current"
                            color="primary"
                            icon={<CurrentIcon />}
                          />
                        )}
                      </Box>
                    </Box>
                  }
                  secondary={
                    <Box className={styles.versionSecondary}>
                      <Typography variant="body2" color="textSecondary">
                        {version.version_type === 'original' ? 'Original Contract' : 'Renewal Contract'}
                      </Typography>
                      <Typography variant="caption" color="textSecondary">
                        Created: {new Date(version.created_at).toLocaleDateString()}
                      </Typography>
                      <Typography variant="caption" color="textSecondary">
                        Status: {version.status}
                      </Typography>
                    </Box>
                  }
                />
                
                <ListItemSecondaryAction>
                  <Box className={styles.versionActions}>
                    <Tooltip title="View Contract">
                      <IconButton
                        onClick={() => handleViewVersion(version)}
                        size="small"
                      >
                        <ViewIcon />
                      </IconButton>
                    </Tooltip>
                    
                    <Tooltip title="Download PDF">
                      <IconButton
                        onClick={() => handleDownloadVersion(version)}
                        size="small"
                      >
                        <DownloadIcon />
                      </IconButton>
                    </Tooltip>
                    
                    {!version.is_current && (
                      <Tooltip title="Set as Current Version">
                        <IconButton
                          onClick={() => handleSetCurrentVersion(version.version)}
                          size="small"
                          disabled={settingCurrent}
                        >
                          <CurrentIcon />
                        </IconButton>
                      </Tooltip>
                    )}
                  </Box>
                </ListItemSecondaryAction>
              </ListItem>
            ))}
          </List>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setVersionsDialogOpen(false)}>
            Close
          </Button>
        </DialogActions>
        </Dialog>
      )}
    </Box>
  );
};

export default ContractVersionSelector;
