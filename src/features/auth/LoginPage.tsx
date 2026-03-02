import React, { useState } from 'react';
import { Box, Card, CardContent, Typography, TextField, Button, InputAdornment, IconButton } from '@mui/material';
import LockIcon from '@mui/icons-material/Lock';
import Visibility from '@mui/icons-material/Visibility';
import VisibilityOff from '@mui/icons-material/VisibilityOff';
import SmartToyIcon from '@mui/icons-material/SmartToy';
import { useDispatch } from 'react-redux';
import { useNavigate } from 'react-router-dom';
import { setAuthenticated } from './authSlice';
import { signInWithEmailAndPassword } from 'firebase/auth';
import { auth } from '../../services/firebase';
import styles from './LoginPage.module.css';

// Agent symbol component
const AgentSymbol = ({ size = 56, color = '#2B3A8B' }: { size?: number; color?: string }) => (
  <SmartToyIcon sx={{ fontSize: size, color, filter: 'drop-shadow(0 2px 6px rgba(43,58,139,0.10))' }} />
);

export default function LoginPage() {
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const dispatch = useDispatch();
  const navigate = useNavigate();

  // Local credentials for development/testing
  const LOCAL_CREDENTIALS = [
    { email: 'adminuser@gmail.com', password: 'adminuser', role: 'admin' as const },
  ];

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (!username || !password) {
      setError('Please enter both email and password.');
      return;
    }
    setLoading(true);
    try {
      // Treat username as email for Firebase Email/Password auth
      const cred = await signInWithEmailAndPassword(auth, username, password);
      const tokenResult = await cred.user.getIdTokenResult();
      const roles = (tokenResult.claims as any)?.roles || [];
      const role = roles.includes('admin') ? 'admin' : 'user';
      dispatch(setAuthenticated({ isAuthenticated: true, role }));
      navigate('/contracts');
    } catch (err) {
      console.error('Login failed', err);
      // Fallback: check local credentials for local development
      const localMatch = LOCAL_CREDENTIALS.find(
        (c) => c.email === username.trim().toLowerCase() && c.password === password
      );
      if (localMatch) {
        dispatch(setAuthenticated({ isAuthenticated: true, role: localMatch.role }));
        navigate('/contracts');
        return;
      }
      const code = (err as any)?.code as string | undefined;
      switch (code) {
        case 'auth/invalid-email':
          setError('Invalid email format.');
          break;
        case 'auth/user-disabled':
          setError('This account has been disabled.');
          break;
        case 'auth/user-not-found':
        case 'auth/wrong-password':
          setError('Incorrect email or password.');
          break;
        case 'auth/too-many-requests':
          setError('Too many attempts. Please try again later.');
          break;
        case 'auth/network-request-failed':
          setError('Network error. Check your connection and retry.');
          break;
        default:
          setError('Unable to sign in. Please try again.');
      }
    }
    finally {
      setLoading(false);
    }
  };

  return (
    <Box
      className={styles.root}
      sx={{
        minHeight: '100vh',
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        justifyContent: 'center',
        background: 'linear-gradient(135deg, #f8f9fb 60%, #e3e8f7 100%)',
      }}
    >
      <Box sx={{ display: 'flex', flexDirection: 'column', alignItems: 'center', mb: 3 }}>
        <AgentSymbol size={56} />
      </Box>
      <Card sx={{ minWidth: 340, maxWidth: 380, p: 2, borderRadius: 3, boxShadow: '0 4px 32px 0 rgba(43,58,139,0.08)' }}>
        <CardContent>
          <Typography variant="h5" align="center" fontWeight={700} gutterBottom>
            Sign In
          </Typography>
          <Typography variant="subtitle1" align="center" color="text.secondary" sx={{ mb: 3 }}>
            Welcome to AI Agent Contract Management
          </Typography>
          <form onSubmit={handleLogin}>
            {error && (
              <Typography color="error" variant="body2" sx={{ mb: 1 }}>
                {error}
              </Typography>
            )}
            <TextField
              label="Email"
              variant="outlined"
              fullWidth
              margin="normal"
              value={username}
              onChange={e => setUsername(e.target.value)}
              autoFocus
              autoComplete="email"
            />
            <TextField
              label="Password"
              variant="outlined"
              fullWidth
              margin="normal"
              type={showPassword ? 'text' : 'password'}
              value={password}
              onChange={e => setPassword(e.target.value)}
              autoComplete="current-password"
              InputProps={{
                endAdornment: (
                  <InputAdornment position="end">
                    <IconButton
                      aria-label={showPassword ? 'Hide password' : 'Show password'}
                      onClick={() => setShowPassword(s => !s)}
                      edge="end"
                      size="small"
                    >
                      {showPassword ? <VisibilityOff /> : <Visibility />}
                    </IconButton>
                  </InputAdornment>
                ),
              }}
            />
            <Button
              type="submit"
              variant="contained"
              color="primary"
              fullWidth
              size="large"
              startIcon={<LockIcon />}
              disabled={loading}
              sx={{ mt: 3, fontWeight: 600, textTransform: 'none', background: '#2B3A8B', '&:hover': { background: '#23306a' } }}
            >
              {loading ? 'Signing in...' : 'Login'}
            </Button>
          </form>
        </CardContent>
      </Card>
    </Box>
  );
} 