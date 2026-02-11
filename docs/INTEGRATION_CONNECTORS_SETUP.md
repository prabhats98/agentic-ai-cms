# GCP Integration Connectors Setup for DocuSign

## 🚨 Current Status

**TEMPORARY WORKAROUND**: The system is currently using email notifications instead of DocuSign integration due to authentication issues with GCP Integration Connectors.

**Error**: `401 Unauthorized - ACCESS_TOKEN_TYPE_UNSUPPORTED` when calling Integration Connectors API.

## 🔧 Required Setup Steps

### 1. Enable Required APIs

```bash
# Enable Integration Connectors API
gcloud services enable integrations.googleapis.com

# Enable Connectors API  
gcloud services enable connectors.googleapis.com

# Enable Application Integration API
gcloud services enable integrations.googleapis.com

# Verify APIs are enabled
gcloud services list --enabled --filter="name:integrations"
```

### 2. Create DocuSign Integration

1. **Go to GCP Console > Application Integration**
   - Navigate: https://console.cloud.google.com/integrations
   - Select your project: `113875395623`
   - Choose region: `us-central1`

2. **Create New Integration**
   - Click "Create Integration"
   - Name: `docusign`
   - Description: "DocuSign integration for contract renewal reminders"

3. **Configure Integration Flow**
   - Add trigger: `api_trigger/docusign_API_1`
   - Add DocuSign connector task
   - Configure input/output mappings

### 3. Set Up DocuSign Connection

1. **Create DocuSign Connection**
   - Go to Integration Connectors > Connections
   - Click "Create Connection"
   - Choose "DocuSign" connector
   - Configure authentication:
     - **Integration Key** (Client ID): From DocuSign Developer account
     - **Secret Key**: From DocuSign Developer account
     - **Redirect URI**: Your application callback URL
     - **Environment**: Sandbox or Production

2. **Test Connection**
   - Use "Test Connection" feature
   - Verify authentication works
   - Check permissions for envelope creation

### 4. Configure Service Account Permissions

```bash
# Add Integration Connectors permissions
gcloud projects add-iam-policy-binding 113875395623 \
  --member="serviceAccount:your-service-account@113875395623.iam.gserviceaccount.com" \
  --role="roles/integrations.integrationInvoker"

# Add Application Integration permissions  
gcloud projects add-iam-policy-binding 113875395623 \
  --member="serviceAccount:your-service-account@113875395623.iam.gserviceaccount.com" \
  --role="roles/integrations.integrationAdmin"

# Add Connectors permissions
gcloud projects add-iam-policy-binding 113875395623 \
  --member="serviceAccount:your-service-account@113875395623.iam.gserviceaccount.com" \
  --role="roles/connectors.admin"
```

### 5. Update Integration Endpoint

Once the integration is created, update the endpoint in your code:

```python
# In bulk_loader.py, update the docusign endpoint:
"docusign": {
    "endpoint": f"https://integrations.googleapis.com/v1/projects/113875395623/locations/us-central1/integrations/docusign:execute",
    "connection_id": "your-docusign-connection-id"
}
```

### 6. Verify Integration

```bash
# Test the integration endpoint
curl -X POST \
  "https://integrations.googleapis.com/v1/projects/113875395623/locations/us-central1/integrations/docusign:execute" \
  -H "Authorization: Bearer $(gcloud auth application-default print-access-token)" \
  -H "Content-Type: application/json" \
  -d '{
    "triggerId": "api_trigger/docusign_API_1",
    "inputParameters": {
      "EmailSubject": "Test Integration",
      "SignersEmail": "test@example.com"
    }
  }'
```

## 🐛 Current Authentication Issue

### Problem
```
401 Client Error: Unauthorized
"reason": "ACCESS_TOKEN_TYPE_UNSUPPORTED"
```

### Possible Solutions

1. **Check Token Scopes**
   - Ensure service account has correct scopes:
     - `https://www.googleapis.com/auth/integrations`
     - `https://www.googleapis.com/auth/integrations.execute`
     - `https://www.googleapis.com/auth/cloud-platform`

2. **Use Different Authentication Method**
   ```python
   # Try using service account impersonation
   from google.auth import impersonated_credentials
   
   target_credentials = impersonated_credentials.Credentials(
       source_credentials=source_credentials,
       target_principal="your-service-account@113875395623.iam.gserviceaccount.com",
       target_scopes=[
           "https://www.googleapis.com/auth/integrations",
           "https://www.googleapis.com/auth/integrations.execute"
       ]
   )
   ```

3. **Verify Integration Connectors vs Application Integration**
   - Integration Connectors: `connectors.googleapis.com`
   - Application Integration: `integrations.googleapis.com`
   - Make sure you're using the correct API

## 🔄 Temporary Email Notification

### Current Implementation
The system now uses email notifications instead of DocuSign:

```python
# In api/main.py
async def _send_email_notification(recipient_email, recipient_name, subject, content, attachment_base64):
    # Mock email implementation
    # TODO: Integrate with SendGrid, AWS SES, etc.
```

### To Enable Real Email Sending

1. **Install Email Service**
   ```bash
   pip install sendgrid
   # or
   pip install boto3  # for AWS SES
   ```

2. **Configure Email Service**
   ```python
   # Example with SendGrid
   import sendgrid
   from sendgrid.helpers.mail import Mail
   
   sg = sendgrid.SendGridAPIClient(api_key=os.environ.get('SENDGRID_API_KEY'))
   
   message = Mail(
       from_email='noreply@yourcompany.com',
       to_emails=recipient_email,
       subject=subject,
       html_content=content
   )
   
   # Add PDF attachment
   with open(pdf_file, 'rb') as f:
       data = f.read()
       encoded = base64.b64encode(data).decode()
   
   attachment = Attachment()
   attachment.file_content = FileContent(encoded)
   attachment.file_type = FileType('application/pdf')
   attachment.file_name = FileName('renewal_reminder.pdf')
   message.attachment = attachment
   
   response = sg.send(message)
   ```

## 🎯 Next Steps

1. **Complete Integration Connectors Setup**
   - Follow steps 1-6 above
   - Test the integration endpoint
   - Verify DocuSign connection works

2. **Switch Back to DocuSign Integration**
   ```python
   # In api/main.py, replace email notification with:
   result = orchestrator._invoke_connector(
       decision={
           "connector_id": "docusign_connector", 
           "operation": "CreateAndSendEnvelope",
           "payload": docusign_payload
       },
       connectors=[docusign_connector]
   )
   ```

3. **Or Implement Real Email Service**
   - Add SendGrid/AWS SES integration
   - Replace mock email with actual email sending
   - Keep as backup method if DocuSign fails

## 📊 Testing

### Test Email Notifications (Current)
```bash
curl -X POST "https://your-backend-service.run.app/renewals/test-docusign?test_email=your-email@domain.com"
```

### Expected Log Output
```
[EMAIL_NOTIFICATION] Sending email to your-email@domain.com
[EMAIL_NOTIFICATION] Email details:
  To: your-email@domain.com
  Subject: Contract Renewal Integration Test - Contract test-con
  Content length: 234 characters
  Has attachment: True
[EMAIL_NOTIFICATION] Email content preview: CONTRACT RENEWAL REMINDER - TEST...
```

## 📞 Support

If you continue having issues:

1. **Check GCP Console Logs**
   ```bash
   gcloud logging read "resource.type=integration" --limit=20
   ```

2. **Verify Service Account**
   ```bash
   gcloud auth list
   gcloud projects get-iam-policy 113875395623
   ```

3. **Test Integration Connectors Directly**
   - Use GCP Console Integration testing tools
   - Verify DocuSign connection status
   - Test with minimal payload

The temporary email notification system will work until Integration Connectors is properly configured! 🚀
