import React from 'react';
import { Box, CircularProgress, Typography } from '@mui/material';

interface LoaderProps {
  message?: string;
  size?: 'small' | 'medium' | 'large' | number;
  fullPage?: boolean;
}

const Loader: React.FC<LoaderProps> = ({ message, size = 'medium', fullPage = false }) => {
  // Map size strings to numbers
  const getSize = () => {
    if (typeof size === 'number') return size;
    switch (size) {
      case 'small': return 24;
      case 'large': return 64;
      default: return 48;
    }
  };

  return (
    <Box
      sx={{
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        justifyContent: 'center',
        minHeight: fullPage ? '60vh' : undefined,
        width: '100%',
        py: fullPage ? 8 : 2,
      }}
    >
      <CircularProgress size={getSize()} color="primary" thickness={4} />
      {message && (
        <Typography variant="body2" color="text.secondary" sx={{ mt: 2 }}>
          {message}
        </Typography>
      )}
    </Box>
  );
};

export { Loader };
export default Loader; 