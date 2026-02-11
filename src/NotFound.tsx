import React from 'react';
import { Box, Typography } from '@mui/material';

export default function NotFound() {
  return (
    <Box sx={{ p: 4 }}>
      <Typography variant="h5" gutterBottom>Page not found</Typography>
      <Typography color="text.secondary">The page you requested does not exist.</Typography>
    </Box>
  );
}

