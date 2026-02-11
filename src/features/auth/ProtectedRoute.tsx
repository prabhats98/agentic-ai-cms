import React, { useEffect, useState } from 'react';
import { useSelector } from 'react-redux';
import { Navigate } from 'react-router-dom';
import { onAuthStateChanged } from 'firebase/auth';
import { RootState } from '../../store/store';
import { auth, waitForAuthInit } from '../../services/firebase';

interface ProtectedRouteProps {
  children: React.ReactNode;
  adminOnly?: boolean;
}

export default function ProtectedRoute({ children, adminOnly = false }: ProtectedRouteProps) {
  const { isAuthenticated, role } = useSelector((state: RootState) => state.auth);
  const [user, setUser] = useState(auth.currentUser);
  const [isChecking, setIsChecking] = useState(true);
  const [authChecked, setAuthChecked] = useState(false);

  console.log('[ProtectedRoute] Render - isAuthenticated:', isAuthenticated, 'role:', role);
  console.log('[ProtectedRoute] Render - user state:', user ? user.uid : 'null');
  console.log('[ProtectedRoute] Render - auth.currentUser:', auth.currentUser ? auth.currentUser.uid : 'null');
  console.log('[ProtectedRoute] Render - isChecking:', isChecking, 'authChecked:', authChecked);
  console.log('[ProtectedRoute] Render - adminOnly:', adminOnly);

  useEffect(() => {
    console.log('[ProtectedRoute] useEffect - Waiting for auth initialization');

    let unsub: (() => void) | null = null;

    (async () => {
      const ready = await waitForAuthInit(5000);
      console.log('[ProtectedRoute] waitForAuthInit result:', ready);

      // Start listening after init to capture post-login state
      unsub = onAuthStateChanged(auth, (currentUser) => {
        console.log('[ProtectedRoute] onAuthStateChanged fired - user:', currentUser ? currentUser.uid : 'null');
        setUser(currentUser);
        setAuthChecked(true);
        setIsChecking(false);
      });

      // If auth already has user, set immediately
      if (auth.currentUser) {
        console.log('[ProtectedRoute] auth.currentUser available after init:', auth.currentUser.uid);
        setUser(auth.currentUser);
        setAuthChecked(true);
        setIsChecking(false);
      }
    })();

    return () => {
      console.log('[ProtectedRoute] Cleanup - unsubscribing auth listener');
      if (unsub) unsub();
    };
  }, []);

  // Show loading state while checking auth
  if (isChecking) {
    console.log('[ProtectedRoute] Still checking auth, returning null');
    return null; // Or a loading spinner
  }

  console.log('[ProtectedRoute] Auth check complete - isAuthenticated:', isAuthenticated, 'user:', user ? user.uid : 'null');
  console.log('[ProtectedRoute] auth.currentUser at check time:', auth.currentUser ? auth.currentUser.uid : 'null');

  // Check authentication - use auth.currentUser as source of truth if Redux state hasn't updated yet
  const hasUser = user || auth.currentUser;
  const isAuthValid = isAuthenticated || hasUser;
  
  if (!isAuthValid) {
    console.warn('[ProtectedRoute] AUTH CHECK FAILED - Redirecting to /login');
    console.warn('[ProtectedRoute] Details - isAuthenticated:', isAuthenticated, 'user:', user ? 'exists' : 'null', 'auth.currentUser:', auth.currentUser ? 'exists' : 'null');
    return <Navigate to="/login" replace />;
  }

  console.log('[ProtectedRoute] Auth check PASSED - User authenticated');

  // Check admin role if required
  if (adminOnly && role !== 'admin') {
    console.log('[ProtectedRoute] Admin check failed - redirecting to /contracts');
    return <Navigate to="/contracts" replace />;
  }

  console.log('[ProtectedRoute] All checks passed - rendering children');
  return <>{children}</>;
}