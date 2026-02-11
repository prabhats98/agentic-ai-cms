import { initializeApp } from 'firebase/app';
import { getAuth, onAuthStateChanged } from 'firebase/auth';

const firebaseConfig = {
  apiKey: (process as any).env.REACT_APP_FIREBASE_API_KEY,
  authDomain: (process as any).env.REACT_APP_FIREBASE_AUTH_DOMAIN,
  projectId: (process as any).env.REACT_APP_FIREBASE_PROJECT_ID,
};

const app = initializeApp(firebaseConfig);
export const auth = getAuth(app);

// Expose a one-time auth initialization promise so routes can wait until
// Firebase loads persisted auth state before making redirect decisions.
let authInitialized = false;
let resolveInit: (() => void) | null = null;

export const authReady: Promise<void> = new Promise<void>((resolve) => {
  resolveInit = resolve;
});

// Subscribe once to mark initialization complete on first auth event
onAuthStateChanged(auth, () => {
  if (!authInitialized) {
    authInitialized = true;
    if (resolveInit) resolveInit();
    resolveInit = null;
  }
});

// Helper to wait for auth init with optional timeout
export async function waitForAuthInit(timeoutMs = 5000): Promise<boolean> {
  if (authInitialized) return true;
  return await Promise.race<Promise<boolean>>([
    authReady.then(() => true),
    new Promise<boolean>((resolve) => setTimeout(() => resolve(false), timeoutMs)),
  ]);
}

