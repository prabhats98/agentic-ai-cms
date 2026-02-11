# Daily Renewal Automation Setup Guide

## 🎯 Overview

This guide explains how to set up automated daily renewal checks using Google Cloud Platform services. The system will automatically:

1. **Check contracts daily** for upcoming renewals
2. **Send reminders** to parties via DocuSign at scheduled intervals
3. **Initiate renewal process** when contracts expire
4. **Track all activities** in Firestore

## 🏗️ Architecture

```mermaid
graph TD
    A[Cloud Scheduler] --> B[Daily Check API]
    B --> C[Firestore Query]
    C --> D{Reminders Due?}
    D -->|Yes| E[Send DocuSign Reminders]
    D -->|No| F[Check Expiration]
    F --> G{Contract Expired?}
    G -->|Yes| H[Initiate Renewal Process]
    G -->|No| I[Update Last Checked]
    E --> J[Update Reminder Status]
    H --> K[Send Renewal Contract]
    J --> L[Log Results]
    K --> L
    I --> L
```

## 🚀 Setup Instructions

### 1. Environment Variables

Set these environment variables in your `env.yaml`:

```yaml
GOOGLE_CLOUD_PROJECT_ID: "your-project-id"
GOOGLE_CLOUD_LOCATION: "us-central1"
BACKEND_SERVICE_URL: "https://your-backend-service.run.app"
```

### 2. Enable Required GCP APIs

```bash
# Enable Cloud Scheduler API
gcloud services enable cloudscheduler.googleapis.com

# Enable Cloud Tasks API (for future enhancements)
gcloud services enable cloudtasks.googleapis.com

# Verify APIs are enabled
gcloud services list --enabled --filter="name:scheduler OR name:tasks"
```

### 3. Set Up Cloud Scheduler

```bash
# Navigate to the backend directory
cd Backend/ai-contract-management-system

# Install required dependencies
pip install google-cloud-scheduler

# Run the setup script
python scripts/setup_cloud_scheduler.py
```

### 4. Manual Setup (Alternative)

If the script fails, you can set up manually:

```bash
# Create daily renewal check job
gcloud scheduler jobs create http daily-renewal-check \
    --schedule="0 9 * * *" \
    --uri="https://your-backend-service.run.app/renewals/daily-check" \
    --http-method=POST \
    --headers="Content-Type=application/json" \
    --message-body='{"source":"cloud_scheduler","job_name":"daily-renewal-check"}' \
    --time-zone="UTC" \
    --location="us-central1"

# Create hourly reminder check job
gcloud scheduler jobs create http hourly-reminder-check \
    --schedule="0 * * * *" \
    --uri="https://your-backend-service.run.app/renewals/daily-check" \
    --http-method=POST \
    --headers="Content-Type=application/json" \
    --message-body='{"source":"cloud_scheduler","job_name":"hourly-reminder-check","check_type":"reminders_only"}' \
    --time-zone="UTC" \
    --location="us-central1"
```

## 📋 API Endpoints

### Daily Renewal Check

**Endpoint:** `POST /renewals/daily-check`

**Description:** Processes all scheduled renewals and sends reminders

**Response:**
```json
{
  "success": true,
  "message": "Daily renewal check completed",
  "timestamp": "2025-01-15T09:00:00Z",
  "results": {
    "processed_contracts": 5,
    "reminders_sent": 3,
    "renewals_initiated": 1,
    "errors": 0,
    "details": [
      {
        "contract_id": "contract-123",
        "action": "reminder_sent",
        "reminder_type": "primary_notice",
        "success": true,
        "message": "Sent reminders to 2/2 recipients"
      }
    ]
  }
}
```

## 🔔 Reminder Schedule

The system creates a 3-tier reminder schedule:

1. **Primary Notice**: 60 days before expiration (or custom notice period)
2. **Follow-up Reminder**: 7 days before expiration
3. **Final Check**: 1 day before expiration

### Example Reminder Schedule:
```json
{
  "reminder_schedule": [
    {
      "type": "primary_notice",
      "date": "2025-11-15T00:00:00",
      "description": "Initial renewal notice (60 days before expiration)",
      "executed": false
    },
    {
      "type": "follow_up",
      "date": "2026-01-07T00:00:00", 
      "description": "Follow-up reminder (7 days before expiration)",
      "executed": false
    },
    {
      "type": "final_check",
      "date": "2026-01-13T00:00:00",
      "description": "Final renewal check (1 day before expiration)",
      "executed": false
    }
  ]
}
```

## 📊 Firestore Collections

### `contract_renewal_tracking`

Stores renewal automation data:

```json
{
  "contract_id": "contract-123",
  "status": "scheduled",
  "expiration_date": "2026-01-14",
  "notice_period_days": 60,
  "auto_renewal": true,
  "parties": [
    {
      "role": "Client",
      "name": "John Smith",
      "company": "TechCorp",
      "email": "john@techcorp.com",
      "phone": "(555) 123-4567",
      "address": "123 Tech St, SF, CA"
    }
  ],
  "reminder_schedule": [...],
  "created_at": "2025-01-15T10:00:00Z",
  "last_checked": "2025-01-15T09:00:00Z",
  "party_contact_extracted": true
}
```

## 🧪 Testing

### Test the API Manually

```bash
# Test the daily check endpoint
curl -X POST https://your-backend-service.run.app/renewals/daily-check \
  -H "Content-Type: application/json" \
  -d '{"source":"manual_test"}'
```

### Test Cloud Scheduler Jobs

```bash
# Trigger the daily job manually
gcloud scheduler jobs run daily-renewal-check --location=us-central1

# Check job execution logs
gcloud logging read "resource.type=cloud_scheduler_job" --limit=10
```

## 📈 Monitoring

### Cloud Console Dashboards

1. **Cloud Scheduler**: Monitor job execution status
   - https://console.cloud.google.com/cloudscheduler

2. **Cloud Logging**: View execution logs
   - https://console.cloud.google.com/logs

3. **Cloud Run**: Monitor API performance
   - https://console.cloud.google.com/run

### Key Metrics to Monitor

- **Job Success Rate**: Percentage of successful scheduler executions
- **Reminder Delivery Rate**: Percentage of successful DocuSign sends
- **Processing Time**: Duration of daily check operations
- **Error Rate**: Failed contract processing attempts

## 🔧 Configuration Options

### Scheduler Frequency

You can modify the schedule in Cloud Scheduler:

- **Daily at 9 AM**: `0 9 * * *`
- **Every 6 hours**: `0 */6 * * *`
- **Business days only**: `0 9 * * 1-5`
- **Multiple times daily**: `0 9,15 * * *`

### Reminder Timing

Customize reminder schedules in the `ContractRenewalAgent`:

```python
def _create_simple_reminder_schedule(self, expiration_date: datetime, notice_period_days: int) -> list:
    # Customize reminder timing here
    primary_reminder_date = expiration_date - timedelta(days=notice_period_days)
    follow_up_date = expiration_date - timedelta(days=14)  # 2 weeks before
    final_date = expiration_date - timedelta(days=3)       # 3 days before
```

## 🚨 Error Handling

### Common Issues and Solutions

1. **Authentication Errors**
   - Ensure service account has proper permissions
   - Verify `GOOGLE_APPLICATION_CREDENTIALS` is set

2. **API Timeout**
   - Increase Cloud Scheduler timeout settings
   - Optimize database queries for large datasets

3. **DocuSign Integration**
   - Verify DocuSign connector configuration
   - Check party email addresses are valid

4. **Firestore Permissions**
   - Ensure service account has Firestore read/write access
   - Verify collection security rules

## 📝 Logs and Debugging

### Enable Detailed Logging

The system logs all activities with structured logging:

```python
logger.info(f"[DAILY_RENEWAL_CHECK] Processing contract {contract_id}, expires {expiration_date}")
logger.info(f"[RENEWAL_REMINDER] Sending primary_notice reminder for contract {contract_id}")
logger.error(f"[CONTRACT_RENEWAL] Failed to initiate renewal: {str(e)}")
```

### Log Queries

```bash
# View all renewal automation logs
gcloud logging read 'jsonPayload.message:"DAILY_RENEWAL_CHECK" OR jsonPayload.message:"RENEWAL_REMINDER"' --limit=50

# View errors only
gcloud logging read 'severity="ERROR" AND (jsonPayload.message:"DAILY_RENEWAL_CHECK" OR jsonPayload.message:"RENEWAL_REMINDER")' --limit=20
```

## 🔄 Maintenance

### Regular Tasks

1. **Monitor job success rates** weekly
2. **Review failed reminders** and update party contacts
3. **Audit renewal schedules** monthly for accuracy
4. **Update DocuSign templates** as needed
5. **Clean up completed tracking documents** quarterly

### Scaling Considerations

- **High Volume**: Consider using Cloud Tasks for parallel processing
- **Global Deployments**: Set up regional schedulers for timezone handling
- **Performance**: Implement pagination for large contract datasets
- **Reliability**: Add dead letter queues for failed operations

---

## 🎉 You're All Set!

Your daily renewal automation is now configured to:

✅ **Run automatically** every day at 9 AM UTC  
✅ **Send timely reminders** to all contract parties  
✅ **Track all activities** in Firestore  
✅ **Handle errors gracefully** with retry logic  
✅ **Scale with your business** using GCP services  

The system will now proactively manage contract renewals, ensuring no important deadlines are missed! 🚀
