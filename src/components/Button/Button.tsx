import React from 'react';
import { Button as MUIButton, ButtonProps as MUIButtonProps } from '@mui/material';
import styles from './Button.module.css';

// Extend MUI ButtonProps for full compatibility
export type ButtonProps = Omit<MUIButtonProps, 'variant'> & {
  children: React.ReactNode;
  startIcon?: React.ReactNode;
  endIcon?: React.ReactNode;
  variant?: 'text' | 'outlined' | 'contained' | 'secondary';
  size?: 'small' | 'medium' | 'large';
};

const Button: React.FC<ButtonProps> = ({ 
  children, 
  className, 
  startIcon, 
  endIcon, 
  variant = 'contained',
  size = 'medium',
  ...props 
}) => {
  // Map secondary variant to outlined
  const muiVariant = variant === 'secondary' ? 'outlined' : variant;
  
  return (
    <MUIButton
      className={`${styles.button} ${className || ''}`}
      startIcon={startIcon}
      endIcon={endIcon}
      variant={muiVariant}
      size={size}
      {...props}
    >
      {children}
    </MUIButton>
  );
};

export { Button };
export default Button; 