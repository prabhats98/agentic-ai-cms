# App2 Setup Checklist - Authentication Integration

This checklist verifies that App2 (UI) is ready to handle authentication redirects from App1.

## ✅ Completed Components

### 1. **AuthCallback Component** ✅
- **Location**: `src/features/auth/AuthCallback.tsx`
- **Status**: ✅ Created and configured
- **Features**:
  - Handles custom token from URL query parameter
  - Signs in user with Firebase Custom Token
  - Updates Redux store with authentication state
  - Redirects to `/contracts` on success
  - Redirects to `/login` on failure
  - Shows loading state with Material-UI components

### 2. **Routing Configuration** ✅
- **Location**: `src/App.tsx`
- **Status**: ✅ Route added
- **Route**: `/auth-callback` → `AuthCallback` component

### 3. **Firebase Configuration** ✅
- **Location**: `src/services/firebase.ts`
- **Status**: ✅ Configured
- **Note**: Uses environment variables for config

### 4. **Dependencies** ✅
- **Firebase SDK**: ✅ Installed (`firebase@^10.12.2`)
- **React Router**: ✅ Installed
- **Redux**: ✅ Installed (for auth state management)

## 📋 Required Configuration

### 1. **Environment Variables**

Create or update `.env` file in `UI/ui-contract-management-system/`:

```env
# Firebase Configuration (MUST match App1's Firebase project)
REACT_APP_FIREBASE_API_KEY=your_firebase_api_key
REACT_APP_FIREBASE_AUTH_DOMAIN=gen-ai-poc-onboarding.firebaseapp.com
REACT_APP_FIREBASE_PROJECT_ID=gen-ai-poc-onboarding

# API Configuration
REACT_APP_API_BASE_URL=https://your-backend-api-url.run.app

# App1 URL (for logout redirect)
REACT_APP_APP1_URL=https://gen-ai-poc-onboarding--app1.web.app
```

**Important**: The Firebase configuration **MUST** be the same as App1's Firebase project for the custom token flow to work.

### 2. **Backend CORS Configuration**

Ensure your backend (FastAPI) allows requests from App1's domain:

```python
# In your FastAPI backend CORS configuration
origins = [
    "https://gen-ai-poc-onboarding--app1.web.app",  # App1 preview channel
    "https://gen-ai-poc-onboarding.web.app",         # App1 live (if needed)
    "https://your-app2-cloud-run-url.run.app",       # App2
    "http://localhost:3000",                          # Local development
]
```

### 3. **Firebase Authentication Settings**

In Firebase Console:
1. Go to **Authentication** → **Settings** → **Authorized domains**
2. Add your App2 domain (Cloud Run URL) to authorized domains
3. This allows Firebase to authenticate users from App2's domain

## 🧪 Testing the Integration

### Test Flow:

1. **Start App2 locally**:
   ```bash
   cd UI/ui-contract-management-system
   npm install
   npm start
   ```

2. **Deploy App1 to channel** (if not already):
   ```bash
   cd App1
   npm run build
   firebase hosting:channel:deploy app1 --project gen-ai-poc-onboarding
   ```

3. **Test the flow**:
   - Navigate to App1: `https://gen-ai-poc-onboarding--app1.web.app`
   - Sign in with Google or Email/Password
   - Should redirect to: `http://localhost:3000/auth-callback?token=...`
   - Should automatically sign in and redirect to `/contracts`

## 🚀 Deployment Checklist

Before deploying App2 to Cloud Run:

- [ ] Environment variables are set in Cloud Run service configuration
- [ ] Firebase authorized domains include your Cloud Run domain
- [ ] Backend CORS includes App1's domain
- [ ] App1's `.env` has the correct App2 URL:
  ```env
  REACT_APP_APP2_URL=https://your-app2-cloud-run-url.run.app
  ```

## 📝 File Structure

```
UI/ui-contract-management-system/
├── src/
│   ├── features/
│   │   └── auth/
│   │       ├── AuthCallback.tsx      ✅ New - Handles redirect
│   │       ├── authSlice.ts         ✅ Existing
│   │       └── LoginPage.tsx        ✅ Existing
│   ├── services/
│   │   └── firebase.ts              ✅ Existing (updated)
│   └── App.tsx                      ✅ Updated (route added)
├── package.json                     ✅ Firebase dependency added
└── .env                             ⚠️  Needs to be created/updated
```

## 🔍 Verification Steps

1. **Check AuthCallback route**:
   - Visit: `http://localhost:3000/auth-callback?token=test`
   - Should show "Error: No authentication token found" or handle invalid token

2. **Check Firebase config**:
   - Verify `src/services/firebase.ts` has correct environment variable access
   - Test that Firebase initializes without errors

3. **Check Redux integration**:
   - Verify `authSlice` exists and exports `setAuthenticated`
   - Verify Redux store includes auth reducer

## ⚠️ Common Issues

### Issue: "Invalid custom token"
- **Cause**: Firebase config mismatch between App1 and App2
- **Solution**: Ensure both apps use the same Firebase project ID

### Issue: "CORS error"
- **Cause**: Backend doesn't allow App1's domain
- **Solution**: Add App1 domain to backend CORS origins

### Issue: "Token not found"
- **Cause**: URL parameter not passed correctly
- **Solution**: Check App1 redirect URL includes `?token=...`

### Issue: "Firebase not initialized"
- **Cause**: Missing environment variables
- **Solution**: Create `.env` file with required Firebase config

## 📚 Additional Resources

- [Firebase Custom Token Documentation](https://firebase.google.com/docs/auth/admin/create-custom-tokens)
- [Firebase Auth with React](https://firebase.google.com/docs/auth/web/start)
- [React Router Documentation](https://reactrouter.com/en/main)

