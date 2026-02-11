# Complete Guide: Setting Up Vertex AI Agent Engines

## Current Status

✅ **Package Installed**: `google-cloud-aiplatform` version 1.125.0 (>= 1.112.0 required)

## Step-by-Step Setup

### Step 1: Verify Installation with Agent Engines Extra

Even though you have version 1.125.0, you need to ensure the `[agent_engines]` extra is installed:

```bash
# Uninstall and reinstall with agent_engines extra
pip uninstall google-cloud-aiplatform -y
pip install 'google-cloud-aiplatform[agent_engines]>=1.112.0'
```

### Step 2: Verify Agent Engines is Available

Create a test file `test_agent_engines.py`:

```python
#!/usr/bin/env python3
"""Test if agent_engines is available"""

print("Testing agent_engines availability...")

# Try new API (v1.112.0+)
try:
    from vertexai import agent_engines
    print("✓ agent_engines is available from vertexai")
    print(f"  Module: {agent_engines}")
    print(f"  Location: {agent_engines.__file__ if hasattr(agent_engines, '__file__') else 'built-in'}")
except ImportError as e:
    print(f"✗ vertexai.agent_engines not available: {e}")
    
    # Try preview API
    try:
        from vertexai.preview import agent_engines
        print("✓ agent_engines is available from vertexai.preview")
    except ImportError as e2:
        print(f"✗ vertexai.preview.agent_engines not available: {e2}")
        
        # Try old API
        try:
            from google.cloud.aiplatform import agent_engines
            print("✓ agent_engines is available from google.cloud.aiplatform")
        except ImportError as e3:
            print(f"✗ google.cloud.aiplatform.agent_engines not available: {e3}")
            print("\n❌ agent_engines is NOT available. Please reinstall with [agent_engines] extra.")
```

Run it:
```bash
python test_agent_engines.py
```

### Step 3: Enable Required Google Cloud APIs

Agent Engines requires specific APIs to be enabled in your Google Cloud project:

```bash
# Set your project ID
export PROJECT_ID="your-project-id"  # Replace with your actual project ID

# Enable required APIs
gcloud services enable aiplatform.googleapis.com --project=$PROJECT_ID
gcloud services enable storage-component.googleapis.com --project=$PROJECT_ID
gcloud services enable cloudbuild.googleapis.com --project=$PROJECT_ID
gcloud services enable run.googleapis.com --project=$PROJECT_ID
```

Or enable via Console:
1. Go to [Google Cloud Console - APIs & Services](https://console.cloud.google.com/apis/library)
2. Enable these APIs:
   - **Vertex AI API** (`aiplatform.googleapis.com`)
   - **Cloud Storage** (`storage-component.googleapis.com`)
   - **Cloud Build API** (`cloudbuild.googleapis.com`)
   - **Cloud Run API** (`run.googleapis.com`)

### Step 4: Configure IAM Roles

Your service account or user account needs the following roles:

```bash
# For your user account (if running locally)
gcloud projects add-iam-policy-binding $PROJECT_ID \
  --member="user:YOUR_EMAIL@example.com" \
  --role="roles/aiplatform.user"

gcloud projects add-iam-policy-binding $PROJECT_ID \
  --member="user:YOUR_EMAIL@example.com" \
  --role="roles/storage.admin"

# For service account (if using service account)
gcloud projects add-iam-policy-binding $PROJECT_ID \
  --member="serviceAccount:SERVICE_ACCOUNT@PROJECT_ID.iam.gserviceaccount.com" \
  --role="roles/aiplatform.user"

gcloud projects add-iam-policy-binding $PROJECT_ID \
  --member="serviceAccount:SERVICE_ACCOUNT@PROJECT_ID.iam.gserviceaccount.com" \
  --role="roles/storage.admin"
```

**Required Roles:**
- `roles/aiplatform.user` - Deploy and manage agents
- `roles/storage.admin` - Access Cloud Storage for staging

### Step 5: Set Up Service Account (Optional but Recommended)

If using a service account, create and configure it:

```bash
# Create service account
gcloud iam service-accounts create agent-engine-sa \
  --display-name="Agent Engine Service Account" \
  --project=$PROJECT_ID

# Grant roles
gcloud projects add-iam-policy-binding $PROJECT_ID \
  --member="serviceAccount:agent-engine-sa@$PROJECT_ID.iam.gserviceaccount.com" \
  --role="roles/aiplatform.user"

gcloud projects add-iam-policy-binding $PROJECT_ID \
  --member="serviceAccount:agent-engine-sa@$PROJECT_ID.iam.gserviceaccount.com" \
  --role="roles/storage.admin"

# Create and download key
gcloud iam service-accounts keys create agent-engine-key.json \
  --iam-account=agent-engine-sa@$PROJECT_ID.iam.gserviceaccount.com

# Set environment variable
export GOOGLE_APPLICATION_CREDENTIALS="path/to/agent-engine-key.json"
```

### Step 6: Create Staging Bucket

Agent Engines needs a Cloud Storage bucket for staging:

```bash
# Create bucket (if it doesn't exist)
gsutil mb -p $PROJECT_ID -l us-central1 gs://$PROJECT_ID-agent-engine-staging

# Or use an existing bucket
export STAGING_BUCKET="gs://your-existing-bucket"
```

### Step 7: Configure Environment Variables

Update your `env.yaml` or `.env` file:

```yaml
PROJECT_ID: "your-project-id"
VERTEX_LOCATION: "us-central1"
AGENT_ENGINE_STAGING_BUCKET: "gs://your-project-id-agent-engine-staging"
GOOGLE_APPLICATION_CREDENTIALS: "path/to/service-account-key.json"  # Optional
```

### Step 8: Update Your Code Configuration

Make sure your `agent_builder_service.py` is properly configured:

```python
# In agent_builder_service.py __init__ method
self.project_id = project_id or os.getenv("PROJECT_ID")
self.location = location or os.getenv("VERTEX_LOCATION", "us-central1")
self.staging_bucket = os.getenv("AGENT_ENGINE_STAGING_BUCKET")

# Initialize Vertex AI
if self.project_id:
    vertexai.init(
        project=self.project_id,
        location=self.location,
        staging_bucket=self.staging_bucket  # Important for agent_engines
    )
```

### Step 9: Test Agent Engines Setup

Create a test script `test_deploy_agent.py`:

```python
#!/usr/bin/env python3
"""Test deploying a simple agent"""

import os
import vertexai
from vertexai import agent_engines

# Configuration
PROJECT_ID = os.getenv("PROJECT_ID", "your-project-id")
LOCATION = os.getenv("VERTEX_LOCATION", "us-central1")
STAGING_BUCKET = os.getenv("AGENT_ENGINE_STAGING_BUCKET", f"gs://{PROJECT_ID}-agent-engine-staging")

# Initialize Vertex AI
vertexai.init(
    project=PROJECT_ID,
    location=LOCATION,
    staging_bucket=STAGING_BUCKET
)

# Create a simple test agent
class TestAgent:
    def __call__(self, request=None, **kwargs):
        return {"status": "success", "message": "Test agent is working!"}

# Try to deploy
try:
    print("Creating agent engine...")
    remote_agent = agent_engines.create(
        agent=TestAgent(),
        display_name="test-agent",
        description="Test agent for verification"
    )
    print(f"✓ Agent deployed successfully!")
    print(f"  Resource: {remote_agent}")
except Exception as e:
    print(f"✗ Failed to deploy agent: {e}")
    import traceback
    traceback.print_exc()
```

### Step 10: Verify in Google Cloud Console

1. Go to [Vertex AI Agent Builder Console](https://console.cloud.google.com/vertex-ai/agent-builder)
2. Navigate to "Agent Engine" section
3. You should see your deployed agents

## Troubleshooting

### Issue: "agent_engines module not found"

**Solution:**
```bash
# Reinstall with explicit extra
pip uninstall google-cloud-aiplatform -y
pip install 'google-cloud-aiplatform[agent_engines]>=1.112.0'

# Verify
python -c "from vertexai import agent_engines; print('OK')"
```

### Issue: "Permission denied" or IAM errors

**Solution:**
1. Verify your account has `roles/aiplatform.user` role
2. Check service account permissions if using one
3. Ensure APIs are enabled

### Issue: "Bucket not found" or Storage errors

**Solution:**
1. Create the staging bucket:
   ```bash
   gsutil mb -p $PROJECT_ID -l us-central1 gs://$PROJECT_ID-agent-engine-staging
   ```
2. Ensure you have `roles/storage.admin` role
3. Verify bucket name in environment variables

### Issue: "API not enabled"

**Solution:**
```bash
gcloud services enable aiplatform.googleapis.com --project=$PROJECT_ID
```

### Issue: Import works but deployment fails

**Check:**
1. Staging bucket exists and is accessible
2. Service account has proper permissions
3. Project has billing enabled
4. Location (region) supports Agent Engines

## Quick Setup Checklist

- [ ] Install `google-cloud-aiplatform[agent_engines]>=1.112.0`
- [ ] Verify `agent_engines` import works
- [ ] Enable Vertex AI API
- [ ] Enable Cloud Storage API
- [ ] Enable Cloud Build API
- [ ] Enable Cloud Run API
- [ ] Grant `roles/aiplatform.user` role
- [ ] Grant `roles/storage.admin` role
- [ ] Create staging bucket
- [ ] Set environment variables (PROJECT_ID, VERTEX_LOCATION, STAGING_BUCKET)
- [ ] Test deployment with simple agent
- [ ] Verify in Google Cloud Console

## Next Steps

Once setup is complete:

1. **Restart your FastAPI server** to load the new configuration
2. **Test agent deployment** using the `/api/agents/generate-and-deploy` endpoint
3. **Monitor deployment** in Google Cloud Console
4. **Check logs** for any deployment issues

## Additional Resources

- [Vertex AI Agent Engine Documentation](https://cloud.google.com/vertex-ai/generative-ai/docs/agent-engine/deploy)
- [Agent Engine Setup Guide](https://docs.cloud.google.com/agent-builder/agent-engine/set-up)
- [Python SDK Reference](https://cloud.google.com/python/docs/reference/aiplatform/latest)
- [IAM Roles for Vertex AI](https://cloud.google.com/vertex-ai/docs/general/access-control)

## Support

If you continue to have issues:
1. Check the logs in your application
2. Verify all APIs are enabled
3. Check IAM permissions
4. Ensure billing is enabled for your project
5. Verify the staging bucket exists and is accessible

