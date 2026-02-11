# DocuSign Integration Troubleshooting Guide

## 🔍 Quick Diagnostics

### 1. Check DocuSign Connector Status
```bash
curl -X GET "https://your-backend-service.run.app/renewals/docusign-status"
```

**Expected Response (Working):**
```json
{
  "success": true,
  "connector_exists": true,
  "status": "active",
  "endpoint": "https://integrations.googleapis.com/v2/projects/your-project/locations/us-central1/integrations/docusign:execute?triggerId=api_trigger/docusign_API_1",
  "operations": ["CreateAndSendEnvelope", "GetEnvelope", "ListEnvelopes"],
  "connectivity_test": "GCP authentication successful",
  "configuration": {
    "has_endpoint": true,
    "has_operations": true,
    "is_active": true,
    "create_envelope_available": true
  }
}
```

### 2. Test DocuSign Integration
```bash
curl -X POST "https://your-backend-service.run.app/renewals/test-docusign?test_email=your-email@domain.com"
```

## 🚨 Common Issues and Solutions

### Issue 1: "DocuSign connector not found"

**Symptoms:**
```json
{
  "success": false,
  "message": "DocuSign connector not found",
  "connector_exists": false
}
```

**Solutions:**
1. **Check if connector exists in Firestore:**
   ```bash
   # Check Firestore collection 'connectors' for document 'docusign_connector'
   ```

2. **Load the connector:**
   ```bash
   cd Backend/ai-contract-management-system
   python bulk_loader.py
   ```

3. **Verify connector ID:**
   - Ensure the connector document ID is exactly `docusign_connector`

### Issue 2: "DocuSign connector is not active"

**Symptoms:**
```json
{
  "status": "inactive",
  "is_active": false
}
```

**Solutions:**
1. **Activate the connector in Firestore:**
   ```javascript
   // In Firestore Console
   db.collection('connectors').doc('docusign_connector').update({
     status: 'active'
   })
   ```

2. **Check bulk_loader.py configuration:**
   ```python
   # Ensure status is set to "active" in the connector definition
   "status": "active"
   ```

### Issue 3: "GCP authentication failed"

**Symptoms:**
```json
{
  "connectivity_test": "GCP authentication failed"
}
```

**Solutions:**
1. **Check service account permissions:**
   ```bash
   # Ensure your service account has these roles:
   # - Integration Connectors Invoker
   # - Service Account Token Creator
   gcloud projects add-iam-policy-binding YOUR_PROJECT_ID \
     --member="serviceAccount:your-service-account@your-project.iam.gserviceaccount.com" \
     --role="roles/integrations.integrationInvoker"
   ```

2. **Verify GOOGLE_APPLICATION_CREDENTIALS:**
   ```bash
   echo $GOOGLE_APPLICATION_CREDENTIALS
   # Should point to your service account key file
   ```

3. **Test GCP authentication:**
   ```bash
   gcloud auth application-default print-access-token
   ```

### Issue 4: "Integration endpoint not found"

**Symptoms:**
```json
{
  "endpoint": "not configured",
  "has_endpoint": false
}
```

**Solutions:**
1. **Update environment variables:**
   ```yaml
   # In env.yaml
   GOOGLE_CLOUD_PROJECT_ID: "your-actual-project-id"
   GOOGLE_CLOUD_LOCATION: "us-central1"
   ```

2. **Check integration exists:**
   ```bash
   gcloud integrations list --location=us-central1
   ```

3. **Verify endpoint URL format:**
   ```
   https://integrations.googleapis.com/v2/projects/PROJECT_ID/locations/REGION/integrations/docusign:execute?triggerId=api_trigger/docusign_API_1
   ```

### Issue 5: "CreateAndSendEnvelope operation not available"

**Symptoms:**
```json
{
  "create_envelope_available": false,
  "operations": []
}
```

**Solutions:**
1. **Update connector operations:**
   ```python
   # In bulk_loader.py, ensure DocuSign connector has:
   "operations": ["CreateAndSendEnvelope", "GetEnvelope", "ListEnvelopes", "UpdateEnvelope", "DeleteEnvelope"]
   ```

2. **Reload connector configuration:**
   ```bash
   python bulk_loader.py
   ```

## 🔧 Integration Setup Requirements

### 1. GCP Integration Connectors Setup

1. **Enable APIs:**
   ```bash
   gcloud services enable integrations.googleapis.com
   gcloud services enable connectors.googleapis.com
   ```

2. **Create DocuSign Integration:**
   - Go to GCP Console > Integration Connectors
   - Create a new DocuSign integration
   - Configure authentication with DocuSign
   - Set up trigger: `api_trigger/docusign_API_1`

3. **Configure Connection:**
   - Set up DocuSign authentication (OAuth or JWT)
   - Test the connection
   - Note the integration endpoint URL

### 2. DocuSign Account Setup

1. **Developer Account:**
   - Create DocuSign Developer account
   - Get Integration Key (Client ID)
   - Set up authentication method

2. **API Permissions:**
   - Ensure account has permission to send envelopes
   - Verify sender email is configured
   - Test with DocuSign Postman collection

### 3. Service Account Permissions

Required IAM roles:
```bash
# Integration Connectors Invoker
gcloud projects add-iam-policy-binding PROJECT_ID \
  --member="serviceAccount:SERVICE_ACCOUNT@PROJECT_ID.iam.gserviceaccount.com" \
  --role="roles/integrations.integrationInvoker"

# Service Account Token Creator
gcloud projects add-iam-policy-binding PROJECT_ID \
  --member="serviceAccount:SERVICE_ACCOUNT@PROJECT_ID.iam.gserviceaccount.com" \
  --role="roles/iam.serviceAccountTokenCreator"
```

## 🧪 Testing Steps

### 1. Manual API Test
```bash
# Test the status endpoint
curl -X GET "https://your-backend-service.run.app/renewals/docusign-status"

# Test with your email
curl -X POST "https://your-backend-service.run.app/renewals/test-docusign?test_email=your-email@domain.com"
```

### 2. Check Daily Renewal Logs
```bash
# Trigger daily check and watch logs
curl -X POST "https://your-backend-service.run.app/renewals/daily-check"

# Check Cloud Run logs
gcloud logs read "resource.type=cloud_run_revision" --limit=50 --format="table(timestamp,jsonPayload.message)"
```

### 3. Verify Firestore Data
```javascript
// Check if renewal tracking has proper party emails
db.collection('contract_renewal_tracking')
  .where('status', '==', 'scheduled')
  .get()
  .then(snapshot => {
    snapshot.forEach(doc => {
      const data = doc.data();
      console.log('Contract:', doc.id);
      console.log('Parties:', data.parties);
      console.log('Party emails:', data.parties?.map(p => p.email));
    });
  });
```

## 📧 Expected Email Flow

When working correctly, you should see:

1. **API Logs:**
   ```
   [DOCUSIGN_REMINDER] Sending primary_notice reminder to your-email@domain.com
   [PDF_GENERATION] Generated PDF with 1234 bytes, base64 length: 1648
   [DOCUSIGN_REMINDER] Successfully sent reminder to your-email@domain.com, envelope: ENV-12345
   ```

2. **DocuSign Email:**
   - Subject: "Contract Renewal Primary Notice - Contract b52c462b"
   - From: DocuSign (on behalf of your organization)
   - Contains: PDF attachment with renewal reminder
   - Action: Review document (no signature required for reminders)

3. **Firestore Updates:**
   ```json
   {
     "reminder_schedule": [
       {
         "type": "primary_notice",
         "executed": true,
         "executed_at": "2025-01-15T09:00:00Z"
       }
     ]
   }
   ```

## 🔍 Debug Checklist

- [ ] DocuSign connector exists in Firestore
- [ ] Connector status is "active"
- [ ] Integration endpoint is configured
- [ ] GCP authentication works
- [ ] Service account has proper IAM roles
- [ ] DocuSign integration is deployed and working
- [ ] Party emails are properly extracted
- [ ] PDF generation works
- [ ] Integration connector can be invoked

## 📞 Getting Help

If you're still having issues:

1. **Check the full error logs:**
   ```bash
   gcloud logs read "resource.type=cloud_run_revision AND jsonPayload.message:DOCUSIGN" --limit=20
   ```

2. **Test DocuSign integration directly:**
   - Use DocuSign Postman collection
   - Verify API credentials
   - Test envelope creation manually

3. **Verify GCP Integration Connectors:**
   - Check integration status in GCP Console
   - Test integration execution logs
   - Verify connection authentication

The most common issue is that the GCP Integration Connectors for DocuSign needs to be properly set up and authenticated with your DocuSign account.
