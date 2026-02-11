import React, { useEffect, useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { signInWithCustomToken, onAuthStateChanged } from 'firebase/auth';
import { useDispatch } from 'react-redux';
import { setAuthenticated } from './authSlice';
import { auth } from '../../services/firebase';
import { Box, Typography, CircularProgress } from '@mui/material';

function AuthCallback() {
  const [message, setMessage] = useState('Authenticating...');
  const location = useLocation();
  const navigate = useNavigate();
  const dispatch = useDispatch();

  console.log('[AuthCallback] Component rendering');
  console.log('[AuthCallback] Location:', location.pathname + location.search);

  useEffect(() => {
    console.log('[AuthCallback] useEffect triggered');
    console.log('[AuthCallback] Component mounted/updated');
    console.log('[AuthCallback] Current auth state - currentUser:', auth.currentUser);
    console.log('[AuthCallback] Current Redux state - isAuthenticated:', false); // Will log from selector if needed
    
    // 1. Get the token from the URL
    const params = new URLSearchParams(location.search);
    const token = params.get('token');
    console.log('[AuthCallback] Token from URL:', token ? `${token.substring(0, 20)}...` : 'NOT FOUND');

    if (!token) {
      console.error('[AuthCallback] No token found in URL');
      setMessage('Error: No authentication token found.');
      setTimeout(() => {
        console.log('[AuthCallback] Redirecting to /login (no token)');
        navigate('/login');
      }, 2000);
      return;
    }

    let authStateUnsubscribe: (() => void) | null = null;
    let hasNavigated = false;

    console.log('[AuthCallback] Starting signInWithCustomToken...');
    
    // 2. Sign in with the custom token
    signInWithCustomToken(auth, token)
      .then(async (userCredential) => {
        console.log('[AuthCallback] signInWithCustomToken SUCCESS');
        console.log('[AuthCallback] User UID:', userCredential.user.uid);
        console.log('[AuthCallback] User Email:', userCredential.user.email);
        console.log('[AuthCallback] auth.currentUser after signIn:', auth.currentUser?.uid);
        
        // User is signed in!
        setMessage('Success! Verifying authentication...');

        // Get user roles/claims if needed
        try {
          console.log('[AuthCallback] Getting ID token result...');
          const tokenResult = await userCredential.user.getIdTokenResult();
          const roles = (tokenResult.claims as any)?.roles || [];
          const role = roles.includes('admin') ? 'admin' : 'user';
          console.log('[AuthCallback] User role:', role, 'Roles:', roles);
          
          // Update Redux store
          console.log('[AuthCallback] Dispatching setAuthenticated to Redux');
          dispatch(setAuthenticated({ isAuthenticated: true, role }));
          console.log('[AuthCallback] Redux state updated');
        } catch (err) {
          console.error('[AuthCallback] Error getting token result:', err);
          // Still authenticate, just use default role
          console.log('[AuthCallback] Using default role: user');
          dispatch(setAuthenticated({ isAuthenticated: true, role: 'user' }));
        }

        // 3. Wait for auth state to be fully ready before redirecting
        // This ensures auth.currentUser is set when ProtectedRoute checks it
        console.log('[AuthCallback] Setting up onAuthStateChanged listener...');
        authStateUnsubscribe = onAuthStateChanged(auth, (user) => {
          console.log('[AuthCallback] onAuthStateChanged fired, user:', user ? user.uid : 'null');
          if (user && !hasNavigated) {
            console.log('[AuthCallback] User confirmed, preparing to navigate...');
            console.log('[AuthCallback] auth.currentUser at navigation time:', auth.currentUser?.uid);
            setMessage('Success! Redirecting...');
            hasNavigated = true;
            
            // Small delay to ensure Redux state is fully updated
            setTimeout(() => {
              console.log('[AuthCallback] Navigating to /contracts');
              console.log('[AuthCallback] Final check - auth.currentUser:', auth.currentUser?.uid);
              navigate('/contracts', { replace: true });
            }, 500);
          } else if (!user) {
            console.warn('[AuthCallback] onAuthStateChanged fired with null user');
          }
        });
      })
      .catch((error) => {
        console.error('[AuthCallback] signInWithCustomToken FAILED:', error);
        console.error('[AuthCallback] Error code:', error.code);
        console.error('[AuthCallback] Error message:', error.message);
        setMessage('Authentication failed. Redirecting to login...');
        
        // Redirect to App2's login page after delay
        setTimeout(() => {
          console.log('[AuthCallback] Redirecting to /login (auth failed)');
          navigate('/login', { replace: true });
        }, 2000);
      });

    // Cleanup
    return () => {
      console.log('[AuthCallback] Cleanup - unsubscribing from auth state');
      if (authStateUnsubscribe) {
        authStateUnsubscribe();
      }
    };
  }, [location, navigate, dispatch]);

  return (
    <Box
      sx={{
        minHeight: '100vh',
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        justifyContent: 'center',
        background: 'linear-gradient(135deg, #f8f9fb 60%, #e3e8f7 100%)',
      }}
    >
      <Box sx={{ textAlign: 'center' }}>
        <CircularProgress sx={{ mb: 2 }} />
        <Typography variant="h6" color="text.primary">
          {message}
        </Typography>
      </Box>
    </Box>
  );
}

export default AuthCallback;

