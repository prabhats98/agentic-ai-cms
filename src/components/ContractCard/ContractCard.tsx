import React from 'react';
import {
  Card,
  CardContent,
  CardActions,
  Typography,
  Chip,
  Box,
  Button,
  IconButton,
  Tooltip
} from '@mui/material';
import {
  Description as ContractIcon,
  GetApp as DownloadIcon,
  Visibility as ViewIcon,
  Update as RenewalIcon,
  History as VersionIcon,
  Star as CurrentIcon
} from '@mui/icons-material';
import { Contract } from '../../types/contract';
import ContractVersionSelector from '../ContractVersionSelector/ContractVersionSelector';
import styles from './ContractCard.module.css';

interface ContractCardProps {
  contract: Contract;
  onView?: (contractId: string) => void;
  onDownload?: (contractId: string) => void;
  onVersionChange?: (version: string, contractId: string) => void;
  showVersions?: boolean;
}

export const ContractCard: React.FC<ContractCardProps> = ({
  contract,
  onView,
  onDownload,
  onVersionChange,
  showVersions = true
}) => {
  const getStatusColor = (status: string) => {
    switch (status.toLowerCase()) {
      case 'active':
      case 'completed':
        return 'success';
      case 'pending':
      case 'processing':
        return 'warning';
      case 'failed':
      case 'expired':
        return 'error';
      case 'renewed':
        return 'info';
      default:
        return 'default';
    }
  };

  const getVersionTypeIcon = (versionType?: string) => {
    return versionType === 'renewal' ? <RenewalIcon /> : <VersionIcon />;
  };

  const formatFileSize = (bytes?: number) => {
    if (!bytes) return 'Unknown size';
    const mb = bytes / (1024 * 1024);
    return `${mb.toFixed(1)} MB`;
  };

  return (
    <Card className={styles.contractCard}>
      <CardContent className={styles.cardContent}>
        {/* Header with contract name and status */}
        <Box className={styles.cardHeader}>
          <Box className={styles.titleSection}>
            <ContractIcon className={styles.contractIcon} />
            <Typography variant="h6" className={styles.contractName}>
              {contract.name}
            </Typography>
          </Box>
          
          <Box className={styles.statusSection}>
            <Chip
              label={contract.status}
              color={getStatusColor(contract.status)}
              size="small"
            />
            {contract.version_info?.is_current && (
              <Chip
                icon={<CurrentIcon />}
                label="Current"
                color="primary"
                size="small"
              />
            )}
          </Box>
        </Box>

        {/* Contract details */}
        <Box className={styles.contractDetails}>
          <Typography variant="body2" color="textSecondary">
            <strong>File:</strong> {contract.filename}
          </Typography>
          <Typography variant="body2" color="textSecondary">
            <strong>Type:</strong> {contract.taxonomy_name || 'Unknown'}
          </Typography>
          <Typography variant="body2" color="textSecondary">
            <strong>Size:</strong> {formatFileSize(contract.file_size)}
          </Typography>
          <Typography variant="body2" color="textSecondary">
            <strong>Uploaded:</strong> {new Date(contract.uploaded_at).toLocaleDateString()}
          </Typography>
          
          {contract.version_info && (
            <Box className={styles.versionInfo}>
              <Chip
                icon={getVersionTypeIcon(contract.version_info.version_type)}
                label={`v${contract.version_info.version} (${contract.version_info.version_type})`}
                variant="outlined"
                size="small"
                className={styles.versionChip}
              />
            </Box>
          )}
        </Box>

        {/* Version selector */}
        {showVersions && (
          <Box className={styles.versionSection}>
            <ContractVersionSelector
              contractId={contract.id}
              currentVersion={contract.version_info?.version}
              compact={true}
              onVersionChange={onVersionChange}
            />
          </Box>
        )}

        {/* Renewal information */}
        {contract.renewal_enabled && (
          <Box className={styles.renewalInfo}>
            <Chip
              icon={<RenewalIcon />}
              label={`Auto-renewal: ${contract.renewal_frequency || 'Unknown'}`}
              color="secondary"
              variant="outlined"
              size="small"
            />
          </Box>
        )}
      </CardContent>

      <CardActions className={styles.cardActions}>
        <Button
          size="small"
          startIcon={<ViewIcon />}
          onClick={() => onView?.(contract.id)}
        >
          View
        </Button>
        
        <Tooltip title="Download PDF">
          <IconButton
            size="small"
            onClick={() => onDownload?.(contract.id)}
          >
            <DownloadIcon />
          </IconButton>
        </Tooltip>

        {contract.version_info?.has_renewals && (
          <Chip
            label={`${contract.version_info.has_renewals ? 'Has renewals' : 'Original only'}`}
            size="small"
            variant="outlined"
            color="info"
          />
        )}
      </CardActions>
    </Card>
  );
};

export default ContractCard;
