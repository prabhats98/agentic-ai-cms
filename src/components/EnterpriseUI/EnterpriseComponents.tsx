import React from 'react';
import {
  Box,
  Card,
  CardContent,
  Typography,
  Button,
  TextField,
  InputAdornment,
  Chip,
  IconButton,
  Tooltip,
  Paper,
  LinearProgress,
  Avatar,
  Badge,
} from '@mui/material';
import SearchIcon from '@mui/icons-material/Search';
import TrendingUpIcon from '@mui/icons-material/TrendingUp';
import TrendingDownIcon from '@mui/icons-material/TrendingDown';
import { brandColors } from '../../theme/enterpriseTheme';

// Stats Card Component
interface StatsCardProps {
  title: string;
  value: string | number;
  subtitle?: string;
  icon?: React.ReactNode;
  trend?: number;
  trendLabel?: string;
  color?: 'primary' | 'secondary' | 'success' | 'warning' | 'error' | 'info';
  onClick?: () => void;
}

export const StatsCard: React.FC<StatsCardProps> = ({
  title,
  value,
  subtitle,
  icon,
  trend,
  trendLabel,
  color = 'primary',
  onClick,
}) => {
  const colorMap = {
    primary: { bg: 'rgba(61, 90, 128, 0.1)', text: '#3d5a80', gradient: 'linear-gradient(135deg, #3d5a80 0%, #5c7caa 100%)' },
    secondary: { bg: 'rgba(102, 126, 234, 0.1)', text: '#667eea', gradient: 'linear-gradient(135deg, #667eea 0%, #764ba2 100%)' },
    success: { bg: 'rgba(16, 185, 129, 0.1)', text: '#10b981', gradient: 'linear-gradient(135deg, #10b981 0%, #34d399 100%)' },
    warning: { bg: 'rgba(245, 158, 11, 0.1)', text: '#f59e0b', gradient: 'linear-gradient(135deg, #f59e0b 0%, #fbbf24 100%)' },
    error: { bg: 'rgba(239, 68, 68, 0.1)', text: '#ef4444', gradient: 'linear-gradient(135deg, #ef4444 0%, #f87171 100%)' },
    info: { bg: 'rgba(59, 130, 246, 0.1)', text: '#3b82f6', gradient: 'linear-gradient(135deg, #3b82f6 0%, #60a5fa 100%)' },
  };

  const colors = colorMap[color];

  return (
    <Card
      onClick={onClick}
      sx={{
        cursor: onClick ? 'pointer' : 'default',
        borderRadius: 3,
        border: '1px solid',
        borderColor: 'divider',
        transition: 'all 0.3s ease',
        overflow: 'visible',
        '&:hover': {
          transform: 'translateY(-4px)',
          boxShadow: '0 12px 24px rgba(0, 0, 0, 0.1)',
          borderColor: colors.text,
        },
      }}
    >
      <CardContent sx={{ p: 3 }}>
        <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', mb: 2 }}>
          <Typography variant="body2" color="text.secondary" fontWeight={500}>
            {title}
          </Typography>
          {icon && (
            <Box
              sx={{
                width: 44,
                height: 44,
                borderRadius: 2,
                background: colors.gradient,
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                color: '#fff',
                boxShadow: `0 4px 12px ${colors.text}40`,
              }}
            >
              {icon}
            </Box>
          )}
        </Box>
        <Typography
          variant="h3"
          sx={{
            fontWeight: 700,
            color: colors.text,
            fontSize: { xs: '1.75rem', sm: '2rem', md: '2.25rem' },
            lineHeight: 1,
            mb: 1,
          }}
        >
          {value}
        </Typography>
        {subtitle && (
          <Typography variant="body2" color="text.secondary">
            {subtitle}
          </Typography>
        )}
        {trend !== undefined && (
          <Box sx={{ display: 'flex', alignItems: 'center', mt: 1.5, gap: 0.5 }}>
            {trend >= 0 ? (
              <TrendingUpIcon sx={{ fontSize: 18, color: '#10b981' }} />
            ) : (
              <TrendingDownIcon sx={{ fontSize: 18, color: '#ef4444' }} />
            )}
            <Typography
              variant="caption"
              sx={{
                fontWeight: 600,
                color: trend >= 0 ? '#10b981' : '#ef4444',
              }}
            >
              {trend >= 0 ? '+' : ''}{trend}%
            </Typography>
            {trendLabel && (
              <Typography variant="caption" color="text.secondary" sx={{ ml: 0.5 }}>
                {trendLabel}
              </Typography>
            )}
          </Box>
        )}
      </CardContent>
    </Card>
  );
};

// Page Header Component
interface PageHeaderProps {
  title: string;
  subtitle?: string;
  actions?: React.ReactNode;
  breadcrumbs?: Array<{ label: string; href?: string }>;
}

export const PageHeader: React.FC<PageHeaderProps> = ({
  title,
  subtitle,
  actions,
  breadcrumbs,
}) => {
  return (
    <Box sx={{ mb: 4 }}>
      {breadcrumbs && breadcrumbs.length > 0 && (
        <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, mb: 1 }}>
          {breadcrumbs.map((crumb, index) => (
            <React.Fragment key={index}>
              <Typography
                variant="caption"
                sx={{
                  color: index === breadcrumbs.length - 1 ? 'text.primary' : 'text.secondary',
                  fontWeight: index === breadcrumbs.length - 1 ? 600 : 400,
                  cursor: crumb.href ? 'pointer' : 'default',
                  '&:hover': crumb.href ? { color: 'primary.main' } : {},
                }}
              >
                {crumb.label}
              </Typography>
              {index < breadcrumbs.length - 1 && (
                <Typography variant="caption" color="text.secondary">/</Typography>
              )}
            </React.Fragment>
          ))}
        </Box>
      )}
      <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 2 }}>
        <Box>
          <Typography
            variant="h4"
            sx={{
              fontWeight: 700,
              color: 'text.primary',
              fontSize: { xs: '1.5rem', sm: '1.75rem', md: '2rem' },
            }}
          >
            {title}
          </Typography>
          {subtitle && (
            <Typography variant="body2" color="text.secondary" sx={{ mt: 0.5 }}>
              {subtitle}
            </Typography>
          )}
        </Box>
        {actions && (
          <Box sx={{ display: 'flex', gap: 1.5, flexWrap: 'wrap' }}>
            {actions}
          </Box>
        )}
      </Box>
    </Box>
  );
};

// Search Bar Component
interface SearchBarProps {
  placeholder?: string;
  value: string;
  onChange: (value: string) => void;
  onSearch?: () => void;
  fullWidth?: boolean;
}

export const SearchBar: React.FC<SearchBarProps> = ({
  placeholder = 'Search...',
  value,
  onChange,
  onSearch,
  fullWidth = false,
}) => {
  return (
    <TextField
      placeholder={placeholder}
      value={value}
      onChange={(e) => onChange(e.target.value)}
      onKeyPress={(e) => e.key === 'Enter' && onSearch?.()}
      size="small"
      fullWidth={fullWidth}
      InputProps={{
        startAdornment: (
          <InputAdornment position="start">
            <SearchIcon sx={{ color: 'text.secondary' }} />
          </InputAdornment>
        ),
      }}
      sx={{
        minWidth: fullWidth ? 'auto' : 300,
        '& .MuiOutlinedInput-root': {
          borderRadius: 3,
          backgroundColor: 'background.paper',
          '&:hover .MuiOutlinedInput-notchedOutline': {
            borderColor: 'primary.main',
          },
        },
      }}
    />
  );
};

// Status Badge Component
interface StatusBadgeProps {
  status: 'active' | 'pending' | 'completed' | 'error' | 'draft' | 'expired' | string;
  label?: string;
  size?: 'small' | 'medium';
}

export const StatusBadge: React.FC<StatusBadgeProps> = ({
  status,
  label,
  size = 'small',
}) => {
  const statusConfig: Record<string, { color: string; bg: string; label: string }> = {
    active: { color: '#10b981', bg: 'rgba(16, 185, 129, 0.1)', label: 'Active' },
    pending: { color: '#f59e0b', bg: 'rgba(245, 158, 11, 0.1)', label: 'Pending' },
    completed: { color: '#3b82f6', bg: 'rgba(59, 130, 246, 0.1)', label: 'Completed' },
    error: { color: '#ef4444', bg: 'rgba(239, 68, 68, 0.1)', label: 'Error' },
    draft: { color: '#64748b', bg: 'rgba(100, 116, 139, 0.1)', label: 'Draft' },
    expired: { color: '#ef4444', bg: 'rgba(239, 68, 68, 0.1)', label: 'Expired' },
    processing: { color: '#667eea', bg: 'rgba(102, 126, 234, 0.1)', label: 'Processing' },
  };

  const config = statusConfig[status.toLowerCase()] || statusConfig.draft;

  return (
    <Chip
      label={label || config.label}
      size={size}
      sx={{
        backgroundColor: config.bg,
        color: config.color,
        fontWeight: 600,
        fontSize: size === 'small' ? '0.7rem' : '0.8rem',
        height: size === 'small' ? 24 : 28,
        borderRadius: 2,
        '& .MuiChip-label': {
          px: 1.5,
        },
      }}
    />
  );
};

// Empty State Component
interface EmptyStateProps {
  icon?: React.ReactNode;
  title: string;
  description?: string;
  action?: React.ReactNode;
}

export const EmptyState: React.FC<EmptyStateProps> = ({
  icon,
  title,
  description,
  action,
}) => {
  return (
    <Box
      sx={{
        textAlign: 'center',
        py: 8,
        px: 4,
      }}
    >
      {icon && (
        <Box
          sx={{
            width: 80,
            height: 80,
            borderRadius: '50%',
            background: 'linear-gradient(135deg, rgba(61, 90, 128, 0.1) 0%, rgba(92, 124, 170, 0.1) 100%)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            margin: '0 auto',
            mb: 3,
            color: 'primary.main',
          }}
        >
          {icon}
        </Box>
      )}
      <Typography variant="h6" fontWeight={600} color="text.primary" gutterBottom>
        {title}
      </Typography>
      {description && (
        <Typography variant="body2" color="text.secondary" sx={{ mb: 3, maxWidth: 400, mx: 'auto' }}>
          {description}
        </Typography>
      )}
      {action}
    </Box>
  );
};

// Gradient Button Component
interface GradientButtonProps {
  children: React.ReactNode;
  onClick?: () => void;
  startIcon?: React.ReactNode;
  endIcon?: React.ReactNode;
  variant?: 'primary' | 'secondary' | 'success' | 'warning';
  size?: 'small' | 'medium' | 'large';
  fullWidth?: boolean;
  disabled?: boolean;
}

export const GradientButton: React.FC<GradientButtonProps> = ({
  children,
  onClick,
  startIcon,
  endIcon,
  variant = 'primary',
  size = 'medium',
  fullWidth = false,
  disabled = false,
}) => {
  const gradients = {
    primary: 'linear-gradient(135deg, #3d5a80 0%, #5c7caa 100%)',
    secondary: 'linear-gradient(135deg, #667eea 0%, #764ba2 100%)',
    success: 'linear-gradient(135deg, #10b981 0%, #34d399 100%)',
    warning: 'linear-gradient(135deg, #f59e0b 0%, #fbbf24 100%)',
  };

  return (
    <Button
      onClick={onClick}
      startIcon={startIcon}
      endIcon={endIcon}
      fullWidth={fullWidth}
      disabled={disabled}
      size={size}
      sx={{
        background: disabled ? 'grey.300' : gradients[variant],
        color: '#fff',
        fontWeight: 600,
        borderRadius: 2.5,
        px: size === 'small' ? 2 : size === 'large' ? 4 : 3,
        py: size === 'small' ? 0.75 : size === 'large' ? 1.5 : 1,
        boxShadow: disabled ? 'none' : '0 4px 14px rgba(0, 0, 0, 0.2)',
        textTransform: 'none',
        '&:hover': {
          background: disabled ? 'grey.300' : gradients[variant],
          boxShadow: disabled ? 'none' : '0 6px 20px rgba(0, 0, 0, 0.25)',
          transform: disabled ? 'none' : 'translateY(-1px)',
        },
        transition: 'all 0.2s ease',
      }}
    >
      {children}
    </Button>
  );
};

// Progress Card Component
interface ProgressCardProps {
  title: string;
  value: number;
  total: number;
  color?: 'primary' | 'secondary' | 'success' | 'warning' | 'error';
  showPercentage?: boolean;
}

export const ProgressCard: React.FC<ProgressCardProps> = ({
  title,
  value,
  total,
  color = 'primary',
  showPercentage = true,
}) => {
  const percentage = total > 0 ? Math.round((value / total) * 100) : 0;
  
  const colorMap = {
    primary: '#3d5a80',
    secondary: '#667eea',
    success: '#10b981',
    warning: '#f59e0b',
    error: '#ef4444',
  };

  return (
    <Box sx={{ mb: 2 }}>
      <Box sx={{ display: 'flex', justifyContent: 'space-between', mb: 1 }}>
        <Typography variant="body2" fontWeight={500}>
          {title}
        </Typography>
        <Typography variant="body2" color="text.secondary">
          {value}/{total} {showPercentage && `(${percentage}%)`}
        </Typography>
      </Box>
      <LinearProgress
        variant="determinate"
        value={percentage}
        sx={{
          height: 8,
          borderRadius: 4,
          backgroundColor: `${colorMap[color]}20`,
          '& .MuiLinearProgress-bar': {
            borderRadius: 4,
            background: `linear-gradient(90deg, ${colorMap[color]} 0%, ${colorMap[color]}cc 100%)`,
          },
        }}
      />
    </Box>
  );
};

export default {
  StatsCard,
  PageHeader,
  SearchBar,
  StatusBadge,
  EmptyState,
  GradientButton,
  ProgressCard,
};
