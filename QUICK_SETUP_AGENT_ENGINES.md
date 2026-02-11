# Quick Setup Guide: Agent Engines

## Current Status
✅ Package version: 1.125.0 (installed)  
❓ Agent Engines module: Needs verification

## Quick Setup (5 minutes)

### 1. Reinstall with Agent Engines Extra
```powershell
pip uninstall google-cloud-aiplatform -y
pip install 'google-cloud-aiplatform[agent_engines]>=1.112.0'
```

### 2. Verify Installation
```powershell
python test_agent_engines_setup.py
```

### 3. Enable Required APIs
```powershell
$PROJECT_ID = "113875395623"  # Your project ID from env.yaml

gcloud services enable aiplatform.googleapis.com --project=$PROJECT_ID
gcloud services enable storage-component.googleapis.com --project=$PROJECT_ID
gcloud services enable cloudbuild.googleapis.com --project=$PROJECT_ID
gcloud services enable run.googleapis.com --project=$PROJECT_ID
```

### 4. Create Staging Bucket
```powershell
gsutil mb -p $PROJECT_ID -l us-central1 gs://$PROJECT_ID-agent-engine-staging
```

### 5. Update env.yaml (Optional)
Add this line to your `env.yaml`:
```yaml
AGENT_ENGINE_STAGING_BUCKET: "gs://113875395623-agent-engine-staging"
```

### 6. Restart Server
Restart your FastAPI server to load the new configuration.

## Automated Setup

Run the setup script:
```powershell
.\setup_agent_engines.ps1
```

## Verify Setup

Run the test script:
```powershell
python test_agent_engines_setup.py
```

## What You'll See

### ✅ Success
```
✓ agent_engines is available from vertexai
✓ Vertex AI initialized: project=..., location=..., staging_bucket=...
```

### ❌ If Still Not Available
1. Check if you installed with `[agent_engines]` extra
2. Restart Python environment/server
3. Verify version: `pip show google-cloud-aiplatform`
4. Check the detailed guide: `SETUP_AGENT_ENGINES.md`

## Common Issues

### "agent_engines not available"
→ Reinstall: `pip install 'google-cloud-aiplatform[agent_engines]>=1.112.0'`

### "Permission denied"
→ Grant roles: `roles/aiplatform.user` and `roles/storage.admin`

### "API not enabled"
→ Enable: `gcloud services enable aiplatform.googleapis.com`

### "Bucket not found"
→ Create: `gsutil mb gs://PROJECT_ID-agent-engine-staging`

## Next Steps

Once setup is complete:
1. ✅ Restart FastAPI server
2. ✅ Test deployment via `/api/agents/generate-and-deploy`
3. ✅ Check Google Cloud Console for deployed agents

## Full Documentation

See `SETUP_AGENT_ENGINES.md` for complete setup instructions.

