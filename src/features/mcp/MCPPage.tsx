import React from 'react';
import {
  Box,
  Typography,
  Paper,
  Grid,
  Card,
  CardContent,
  Chip,
  Avatar,
  Button,
} from '@mui/material';
import HubIcon from '@mui/icons-material/Hub';
import CloudIcon from '@mui/icons-material/Cloud';
import ExtensionIcon from '@mui/icons-material/Extension';
import SettingsInputComponentIcon from '@mui/icons-material/SettingsInputComponent';
import AddCircleOutlineIcon from '@mui/icons-material/AddCircleOutline';

const MCPPage: React.FC = () => {
  return (
    <Box sx={{ p: 3 }}>
      {/* Header */}
      <Box sx={{ mb: 4 }}>
        <Box sx={{ display: 'flex', alignItems: 'center', gap: 2, mb: 1 }}>
          <Avatar
            sx={{
              width: 48,
              height: 48,
              background: 'linear-gradient(135deg, #6366f1 0%, #a855f7 100%)',
            }}
          >
            <HubIcon />
          </Avatar>
          <Box>
            <Typography variant="h4" sx={{ fontWeight: 700 }}>
              Model Context Protocol (MCP)
            </Typography>
            <Typography variant="body2" color="text.secondary">
              Connect and manage MCP servers for enhanced AI agent capabilities
            </Typography>
          </Box>
        </Box>
      </Box>

      {/* Stats */}
      <Grid container spacing={3} sx={{ mb: 4 }}>
        {[
          { label: 'Connected Servers', value: '0', icon: <CloudIcon />, color: '#10b981' },
          { label: 'Available Tools', value: '0', icon: <ExtensionIcon />, color: '#6366f1' },
          { label: 'Active Protocols', value: '0', icon: <SettingsInputComponentIcon />, color: '#f59e0b' },
        ].map((stat, idx) => (
          <Grid item xs={12} sm={4} key={idx}>
            <Card sx={{ 
              borderRadius: 2, 
              border: `1px solid ${stat.color}30`,
              background: `${stat.color}08`,
            }}>
              <CardContent sx={{ display: 'flex', alignItems: 'center', gap: 2 }}>
                <Avatar sx={{ bgcolor: `${stat.color}20`, color: stat.color }}>
                  {stat.icon}
                </Avatar>
                <Box>
                  <Typography variant="h5" fontWeight={700}>{stat.value}</Typography>
                  <Typography variant="body2" color="text.secondary">{stat.label}</Typography>
                </Box>
              </CardContent>
            </Card>
          </Grid>
        ))}
      </Grid>

      {/* MCP Servers Section */}
      <Paper sx={{ p: 3, borderRadius: 2 }}>
        <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', mb: 3 }}>
          <Typography variant="h6" fontWeight={600}>MCP Servers</Typography>
          <Button
            variant="contained"
            startIcon={<AddCircleOutlineIcon />}
            sx={{
              background: 'linear-gradient(135deg, #6366f1 0%, #8b5cf6 100%)',
              '&:hover': { background: 'linear-gradient(135deg, #4f46e5 0%, #7c3aed 100%)' },
            }}
          >
            Add MCP Server
          </Button>
        </Box>

        <Box sx={{ 
          textAlign: 'center', 
          py: 8, 
          border: '2px dashed',
          borderColor: 'divider',
          borderRadius: 2,
        }}>
          <HubIcon sx={{ fontSize: 64, color: 'text.disabled', mb: 2 }} />
          <Typography variant="h6" color="text.secondary" gutterBottom>
            No MCP Servers Connected
          </Typography>
          <Typography variant="body2" color="text.disabled" sx={{ mb: 3, maxWidth: 400, mx: 'auto' }}>
            Connect MCP servers to extend your AI agents with external tools, data sources, and capabilities.
          </Typography>
          <Box sx={{ display: 'flex', gap: 1, justifyContent: 'center', flexWrap: 'wrap' }}>
            <Chip label="Filesystem" size="small" variant="outlined" />
            <Chip label="Database" size="small" variant="outlined" />
            <Chip label="Web Search" size="small" variant="outlined" />
            <Chip label="API Gateway" size="small" variant="outlined" />
            <Chip label="Custom Tools" size="small" variant="outlined" />
          </Box>
        </Box>
      </Paper>
    </Box>
  );
};

export default MCPPage;
