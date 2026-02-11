# AI-Powered Contract Renewal Automation

This document describes the AI-powered contract renewal automation system that automatically manages contract renewals using Google Cloud Platform services.

## Overview

The renewal automation system provides:

- **AI-powered contract analysis** to detect renewal clauses and extract key information
- **Automated reminder scheduling** using Cloud Scheduler
- **DocuSign integration** for electronic signature collection
- **Intelligent renewal document generation** using Vertex AI
- **Real-time status tracking** and dashboard
- **Automatic contract renewal execution** when all parties have signed

## Architecture

```
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│   Contract      │    │   Vertex AI     │    │  Cloud          │
│   Upload        │───▶│   Analysis      │───▶│  Scheduler      │
│                 │    │                 │    │                 │
└─────────────────┘    └─────────────────┘    └─────────────────┘
                                                       │
┌─────────────────┐    ┌─────────────────┐           │
│   Firestore     │    │   DocuSign      │           │
│   Tracking      │◀───│   Integration   │◀──────────┘
│                 │    │                 │
└─────────────────┘    └─────────────────┘
```

## Components

### 1. RenewalAutomationService

The main service that orchestrates the renewal process:

- `analyze_contract_for_renewal()` - AI analysis of contracts
- `execute_renewal_reminder()` - Handles scheduled reminders
- `get_renewal_status()` - Status checking and updates

### 2. AI Contract Analysis

Uses Vertex AI (Gemini 1.5 Pro) to analyze contracts and extract:

- Contract expiration dates
- Renewal clauses and conditions
- Notice period requirements
- Contract parties and contact information
- Required signatures and approvals

### 3. Automated Scheduling

Uses Google Cloud Scheduler to create jobs for:

- Primary renewal notices
- Follow-up reminders
- Final status checks
- Batch processing

### 4. DocuSign Integration

Automatically generates and sends renewal documents via DocuSign:

- AI-generated renewal documents
- Multi-party signature collection
- Status tracking and updates
- Automatic completion processing

## Setup Instructions

### Prerequisites

1. Google Cloud Project with the following APIs enabled:
   - Cloud Scheduler API
   - Cloud Tasks API
   - Firestore API
   - Vertex AI API
   - Secret Manager API

2. Service Account with required permissions:
   - Cloud Scheduler Admin
   - Cloud Tasks Admin
   - Firestore User
   - Vertex AI User
   - Storage Object Viewer

3. DocuSign API credentials configured

### Installation

1. **Run the setup script:**
   ```bash
   cd Backend/ai-contract-management-system
   python scripts/setup_renewal_automation.py --action setup \
     --project-id your-project-id \
     --location us-central1 \
     --backend-url https://your-backend-url.com
   ```

2. **Verify the setup:**
   ```bash
   python scripts/setup_renewal_automation.py --action test
   ```

3. **Create Firestore indexes** (via Firebase Console or gcloud):
   ```bash
   # Contract renewal tracking compound index
   gcloud firestore indexes composite create \
     --collection-group=contract_renewal_tracking \
     --field-config=field-path=status,order=ascending \
     --field-config=field-path=expiration_date,order=ascending
   
   # Contract renewal analysis compound index
   gcloud firestore indexes composite create \
     --collection-group=contract_renewal_analysis \
     --field-config=field-path=contract_id,order=ascending \
     --field-config=field-path=created_at,order=descending
   ```

## Usage

### Automatic Integration

The renewal automation is automatically integrated into the contract processing workflow. When a contract is uploaded:

1. **AI Analysis**: The system analyzes the contract for renewal information
2. **Automation Setup**: If renewal clauses are detected, automation is configured
3. **Scheduling**: Reminder jobs are created in Cloud Scheduler
4. **Tracking**: A tracking document is created in Firestore

### Manual Triggers

You can also manually trigger renewal processes:

```python
# Manually analyze a contract for renewal
POST /contracts/{contract_id}/renewal/manual-trigger

# Get renewal analysis results
GET /contracts/{contract_id}/renewal/analysis

# Check automation status
GET /contracts/{contract_id}/renewal/automation-status
```

### Dashboard and Monitoring

Access the renewal dashboard:

```python
# Get dashboard data
GET /contracts/renewals/dashboard

# Batch check all renewals
POST /contracts/renewal/batch-check
```

## API Endpoints

### Analysis and Status

- `GET /contracts/{contract_id}/renewal/analysis` - Get AI analysis results
- `GET /contracts/{contract_id}/renewal/automation-status` - Get automation status
- `GET /contracts/renewals/dashboard` - Get dashboard data

### Manual Operations

- `POST /contracts/{contract_id}/renewal/manual-trigger` - Manually trigger renewal
- `POST /contracts/renewal/batch-check` - Batch status check

### Scheduler Webhooks

- `POST /api/renewal/execute-reminder` - Execute scheduled reminder (called by Cloud Scheduler)

## Data Models

### Contract Renewal Analysis

```json
{
  "contract_id": "string",
  "analysis": {
    "has_renewal_clause": boolean,
    "expiration_date": "YYYY-MM-DD",
    "notice_period_days": number,
    "renewal_frequency": "string",
    "auto_renewal": boolean,
    "parties": [
      {
        "name": "string",
        "role": "string", 
        "email": "string"
      }
    ],
    "renewal_terms": {},
    "required_signatures": ["string"],
    "confidence_score": number
  },
  "created_at": "ISO timestamp",
  "ai_model": "gemini-1.5-pro"
}
```

### Contract Renewal Tracking

```json
{
  "contract_id": "string",
  "status": "scheduled|awaiting_signatures|in_progress|completed|failed",
  "expiration_date": "YYYY-MM-DD",
  "notice_period_days": number,
  "reminder_schedule": [
    {
      "type": "primary_notice|follow_up|final_check",
      "date": "ISO timestamp",
      "description": "string",
      "executed": boolean,
      "executed_at": "ISO timestamp"
    }
  ],
  "docusign_envelope_id": "string",
  "parties": [],
  "renewal_terms": {},
  "created_at": "ISO timestamp",
  "ai_confidence": number
}
```

## Configuration

### Environment Variables

```bash
# Required
GOOGLE_CLOUD_PROJECT_ID=your-project-id
GOOGLE_CLOUD_LOCATION=us-central1
BACKEND_URL=https://your-backend-url.com

# Optional
RENEWAL_AUTOMATION_ENABLED=true
DEFAULT_NOTICE_PERIOD_DAYS=30
MAX_REMINDER_ATTEMPTS=3
```

### Scheduler Configuration

The system creates the following scheduled jobs:

- **Daily Batch Check**: `0 9 * * *` (9 AM UTC daily)
- **Weekly Cleanup**: `0 2 * * 0` (2 AM UTC on Sundays)

### DocuSign Configuration

Ensure DocuSign service is properly configured with:

- API credentials
- Webhook endpoints
- Template configurations

## Monitoring and Troubleshooting

### Logs

Monitor logs in Google Cloud Console:

- Cloud Scheduler execution logs
- Cloud Run application logs
- Firestore operation logs

### Common Issues

1. **AI Analysis Fails**
   - Check Vertex AI API quotas
   - Verify contract content accessibility
   - Review AI model availability

2. **Scheduler Jobs Not Executing**
   - Verify Cloud Scheduler API is enabled
   - Check service account permissions
   - Validate webhook URLs are accessible

3. **DocuSign Integration Issues**
   - Verify DocuSign API credentials
   - Check webhook configurations
   - Review recipient email addresses

### Health Checks

The system provides health check endpoints:

```bash
# Test overall system health
GET /health

# Test renewal automation specifically
python scripts/setup_renewal_automation.py --action test
```

## Security Considerations

1. **API Keys**: Store DocuSign and other API keys in Secret Manager
2. **IAM**: Use least privilege principles for service accounts
3. **Network**: Restrict webhook endpoints to authorized sources
4. **Data**: Encrypt sensitive contract data at rest and in transit

## Performance and Scaling

- **Batch Processing**: Use Cloud Tasks for high-volume operations
- **Rate Limiting**: Configure appropriate limits for external API calls
- **Caching**: Cache frequently accessed contract data
- **Monitoring**: Set up alerts for system performance metrics

## Future Enhancements

1. **Machine Learning**: Improve AI analysis accuracy over time
2. **Multi-language**: Support for contracts in multiple languages
3. **Advanced Workflows**: Complex approval workflows
4. **Integration**: Additional e-signature providers
5. **Analytics**: Advanced reporting and analytics dashboard

## Support

For issues or questions:

1. Check the troubleshooting section above
2. Review application logs in Cloud Console
3. Test the setup using the provided scripts
4. Contact the development team with specific error details
