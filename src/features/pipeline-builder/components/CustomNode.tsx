import React from 'react';
import { Handle, Position, NodeProps } from 'reactflow';
import { Box, Typography, Chip, Tooltip } from '@mui/material';
import AutoAwesomeIcon from '@mui/icons-material/AutoAwesome';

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
    custom: '#9e9e9e',
  };
  return colors[category] || '#757575';
};

const CustomNode: React.FC<NodeProps> = ({ data, selected }) => {
  const agentType = data.agentType || '';
  const isCustom = agentType.startsWith('custom_');
  const category = data.category || 'custom';
  const categoryColor = getCategoryColor(category);
  const isInvalid = data.isInvalid || false;

  return (
    <Tooltip title={data.description || data.label} placement="top" arrow>
      <Box
        sx={{
          minWidth: 200,
          maxWidth: 280,
          bgcolor: isInvalid ? '#ffebee' : 'white',
          border: `2.5px solid ${
            isInvalid
              ? '#f44336'
              : selected
              ? categoryColor
              : '#e0e0e0'
          }`,
          borderRadius: 3,
          boxShadow: isInvalid
            ? '0 4px 12px rgba(244, 67, 54, 0.3)'
            : selected
            ? `0 8px 24px ${categoryColor}40`
            : '0 4px 12px rgba(0,0,0,0.1)',
          transition: 'all 0.2s ease',
          position: 'relative',
          overflow: 'hidden',
          animation: isInvalid ? 'pulse 2s infinite' : undefined,
          '@keyframes pulse': {
            '0%, 100%': { opacity: 1 },
            '50%': { opacity: 0.8 },
          },
          '&:hover': {
            borderColor: isInvalid ? '#f44336' : categoryColor,
            boxShadow: isInvalid
              ? '0 6px 20px rgba(244, 67, 54, 0.4)'
              : `0 6px 20px ${categoryColor}30`,
            transform: 'translateY(-2px)',
          },
        }}
      >
        {/* Category indicator bar */}
        <Box
          sx={{
            position: 'absolute',
            top: 0,
            left: 0,
            right: 0,
            height: 4,
            bgcolor: categoryColor,
          }}
        />

        {/* INPUT HANDLE */}
        <Handle
          type="target"
          position={Position.Left}
          isConnectable={true}
          style={{
            width: 12,
            height: 12,
            background: categoryColor,
            border: '2px solid white',
            borderRadius: '50%',
          }}
        />

        {/* Content */}
        <Box sx={{ p: 2, pt: 2.5 }}>
          <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, mb: 1 }}>
            {isCustom && (
              <AutoAwesomeIcon
                sx={{
                  fontSize: 18,
                  color: '#9e9e9e',
                }}
              />
            )}
            <Typography
              variant="body2"
              sx={{
                fontWeight: 700,
                fontSize: '0.9rem',
                color: '#333',
                lineHeight: 1.2,
              }}
            >
              {data.label}
            </Typography>
          </Box>

          {data.description && (
            <Typography
              variant="caption"
              sx={{
                color: '#666',
                display: '-webkit-box',
                WebkitLineClamp: 2,
                WebkitBoxOrient: 'vertical',
                overflow: 'hidden',
                lineHeight: 1.3,
                fontSize: '0.75rem',
              }}
            >
              {data.description}
            </Typography>
          )}

          {/* Category badge */}
          <Box sx={{ display: 'flex', gap: 0.5, mt: 1, flexWrap: 'wrap' }}>
            <Chip
              label={category.toUpperCase().replace('_', ' ')}
              size="small"
              sx={{
                height: 20,
                fontSize: '0.65rem',
                fontWeight: 600,
                bgcolor: categoryColor,
                color: 'white',
              }}
            />
            {isCustom && (
              <Chip
                label="Custom"
                size="small"
                sx={{
                  height: 20,
                  fontSize: '0.65rem',
                  bgcolor: '#9e9e9e',
                  color: 'white',
                }}
              />
            )}
          </Box>
        </Box>

        {/* OUTPUT HANDLE */}
        <Handle
          type="source"
          position={Position.Right}
          isConnectable={true}
          style={{
            width: 12,
            height: 12,
            background: categoryColor,
            border: '2px solid white',
            borderRadius: '50%',
          }}
        />
      </Box>
    </Tooltip>
  );
};

export default CustomNode;
