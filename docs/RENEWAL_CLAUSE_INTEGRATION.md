# Contract Renewal Clause Integration

This document describes the enhanced contract processing workflow that includes intelligent renewal clause detection and automated renewal scheduling.

## Overview

The system now includes a **Contract Renewal Agent** that works seamlessly with the **Clause Extraction Agent** to:

1. **Detect renewal clauses** during contract processing
2. **Extract renewal information** using AI
3. **Set up automated scheduling** for contract renewals
4. **Integrate with DocuSign** for signature collection

## Enhanced Workflow

```
Contract Upload → Extraction Decision → Document AI (optional) → 
Clause Extraction → **Contract Renewal Agent** → Training → Validator → Orchestrator
```

### New Workflow Step: Contract Renewal Agent

The Contract Renewal Agent is inserted between Clause Extraction and Training agents:

- **Input**: Extracted clauses from previous agent
- **Process**: Analyzes renewal clauses and sets up automation
- **Output**: Renewal analysis results and automation status

## New Clause Type: `clause_renewal`

### Clause Definition

```json
{
  "id": "clause_renewal",
  "name": "Contract Renewal and Extension Terms",
  "description": "Universal renewal clause that defines renewal terms, conditions, and procedures across all contract types with automated scheduling capabilities.",
  "connector_id": "renewal_automation",
  "redirect_to_system": true,
  "content_type": "renewal_information",
  "is_signature_clause": false,
  "mapping_rules": {
    "operation": "schedule_renewal",
    "field_mapping": {
      "expiration_date": "contract_end_date",
      "renewal_frequency": "renewal_period",
      "notice_period": "renewal_notice_days",
      "auto_renewal": "automatic_renewal_flag",
      "renewal_terms": "renewal_conditions"
    }
  }
}
```

### Content Templates by Contract Type

- **Sales Agreement**: "Renewal: This agreement may be renewed for [Renewal Period] upon [Notice Period] written notice..."
- **NDA**: "Renewal: This confidentiality agreement automatically renews for [Renewal Period] unless terminated..."
- **House Rental**: "Renewal: Lease may be renewed for [Renewal Period] with [Notice Period] notice..."
- **Service Agreement**: "Renewal: Service agreement renews for [Renewal Period] with [Notice Period] notice..."

## Renewal Automation Connector

### Connector Configuration

```json
{
  "id": "renewal_automation",
  "name": "Contract Renewal Automation",
  "type": "renewal_automation",
  "endpoint": "internal://renewal-automation-service",
  "operations": [
    "ScheduleRenewal",
    "UpdateRenewalStatus", 
    "ExecuteRenewal",
    "GetRenewalStatus"
  ]
}
```

### Field Mappings

- `contract_id` → `contract_id`
- `expiration_date` → `expiration_date`
- `renewal_frequency` → `renewal_frequency`
- `notice_period` → `notice_period_days`
- `auto_renewal` → `auto_renewal`
- `parties` → `contract_parties`
- `renewal_terms` → `renewal_terms`
- `required_signatures` → `required_signatures`

## Contract Renewal Agent

### Core Functionality

1. **Renewal Clause Detection**
   ```python
   def _find_renewal_clauses(self, extracted_clauses):
       # Finds clauses with renewal keywords or explicit renewal clause types
       # Returns list of renewal-related clauses
   ```

2. **AI-Powered Information Extraction**
   ```python
   async def _extract_renewal_information(self, renewal_clause):
       # Uses Vertex AI to extract structured renewal data
       # Returns JSON with expiration dates, notice periods, etc.
   ```

3. **Automation Setup**
   ```python
   async def _process_renewal_clause(self, contract_id, renewal_clause, gcs_uri):
       # Sets up renewal automation using the renewal service
       # Creates scheduling jobs and tracking documents
   ```

### Detection Logic

The agent identifies renewal clauses through:

1. **Explicit Detection**: Clauses with `clause_name` containing "renewal"
2. **Content Analysis**: Clauses containing renewal keywords:
   - renewal, renew, extend, extension
   - automatic renewal, auto-renew
   - term extension, contract extension
   - expiration, expire

### AI Extraction Schema

```json
{
  "has_renewal_terms": boolean,
  "expiration_date": "YYYY-MM-DD or null",
  "renewal_frequency": "string (annual, monthly, etc.) or null",
  "notice_period_days": number or null,
  "auto_renewal": boolean,
  "renewal_conditions": "string describing conditions",
  "price_adjustments": "string describing price changes or null",
  "parties_involved": ["list of party names or roles"],
  "renewal_duration": "string describing new term length",
  "termination_rights": "string describing termination options",
  "confidence_score": number between 0-1
}
```

## Integration Points

### 1. Taxonomy Updates

All existing taxonomies now include the renewal clause:

```json
{
  "clause_ids": [
    "clause_purpose",
    "clause_confidential_information",
    "clause_duration", 
    "clause_contact_management",
    "clause_payment_terms",
    "clause_governing_law",
    "clause_termination_conditions",
    "clause_renewal"  // <- NEW
  ]
}
```

### 2. Workflow State Enhancement

```python
class WorkflowState(BaseModel):
    # ... existing fields ...
    renewal_analysis_completed: Optional[bool] = None
    renewal_automation_enabled: Optional[bool] = None
```

### 3. Agent Event Tracking

```json
{
  "agent": "ContractRenewalAgent",
  "status": "completed",
  "result": {
    "renewal_analysis_completed": true,
    "renewal_clause_found": true,
    "renewal_clauses_processed": 1,
    "successful_analyses": 1,
    "renewal_automation_enabled": true
  }
}
```

## Setup Instructions

### 1. Update Existing Data

```bash
# Add renewal clause to existing taxonomies
python scripts/add_renewal_clause_to_taxonomies.py --action add

# Verify the update
python scripts/add_renewal_clause_to_taxonomies.py --action verify
```

### 2. Load New Clause and Connector

```bash
# Run bulk loader to create renewal clause and connector
python bulk_loader.py
```

### 3. Test Integration

```bash
# Test the renewal clause integration
python test_renewal_clause_integration.py --action all
```

## Usage Examples

### Contract with Renewal Clause

When a contract contains renewal language like:

> "This Service Agreement shall automatically renew for successive one-year periods unless either party provides sixty (60) days written notice prior to the expiration date. The initial term expires on December 31, 2024."

The system will:

1. **Extract** the clause during clause extraction
2. **Detect** it as a renewal clause in the renewal agent
3. **Analyze** using AI to extract:
   - Expiration date: 2024-12-31
   - Renewal frequency: annual
   - Notice period: 60 days
   - Auto renewal: true
4. **Schedule** automated reminders and renewal process

### Workflow Results

```json
{
  "renewal_analysis_completed": true,
  "renewal_clause_found": true,
  "renewal_clauses_processed": 1,
  "successful_analyses": 1,
  "renewal_automation_enabled": true,
  "renewal_analysis_results": [
    {
      "clause_name": "Contract Renewal and Extension Terms",
      "status": "success",
      "renewal_info": {
        "has_renewal_terms": true,
        "expiration_date": "2024-12-31",
        "renewal_frequency": "annual",
        "notice_period_days": 60,
        "auto_renewal": true,
        "confidence_score": 0.95
      }
    }
  ]
}
```

## Data Flow

### 1. Clause Extraction → Renewal Agent

```
Extracted Clauses → Renewal Detection → AI Analysis → Automation Setup
```

### 2. Renewal Agent → Automation Service

```
Renewal Info → Schedule Creation → Cloud Scheduler → DocuSign Integration
```

### 3. Firestore Collections

- `contract_extracted_clauses` - Contains all extracted clauses including renewal
- `contract_renewal_analysis` - Enhanced with clause-specific data
- `contract_renewal_tracking` - Scheduling and status information

## Monitoring and Troubleshooting

### Logs

Monitor renewal clause processing:

```bash
# Look for renewal agent logs
grep "ContractRenewalAgent" /path/to/logs

# Check for renewal clause detection
grep "renewal-related content" /path/to/logs
```

### Common Issues

1. **No Renewal Clauses Detected**
   - Check if contract contains renewal language
   - Verify clause extraction completed successfully
   - Review AI confidence scores

2. **Automation Setup Failed**
   - Verify renewal automation service is running
   - Check GCP permissions for Cloud Scheduler
   - Review Firestore write permissions

3. **Low Confidence Scores**
   - Review clause content quality
   - Check for ambiguous renewal language
   - Consider manual review for complex cases

## API Endpoints

### Get Renewal Analysis
```http
GET /contracts/{contract_id}/renewal/analysis
```

### Manual Trigger
```http
POST /contracts/{contract_id}/renewal/manual-trigger
```

### Check Automation Status
```http
GET /contracts/{contract_id}/renewal/automation-status
```

## Future Enhancements

1. **Multi-language Support**: Detect renewal clauses in different languages
2. **Complex Renewal Logic**: Handle conditional renewals and escalation clauses
3. **Integration Expansion**: Support additional e-signature providers
4. **Analytics Dashboard**: Track renewal clause detection rates and accuracy
5. **Machine Learning**: Improve detection accuracy over time

## Testing

### Integration Tests

```bash
# Run full integration test
python test_renewal_clause_integration.py

# Test only detection logic
python test_renewal_clause_integration.py --action detect

# Cleanup test data
python test_renewal_clause_integration.py --action cleanup
```

### Manual Testing

1. Upload a contract with renewal clauses
2. Monitor workflow execution logs
3. Check Firestore for renewal analysis data
4. Verify Cloud Scheduler jobs are created
5. Test manual renewal triggering

## Performance Considerations

- **AI Analysis**: Each renewal clause requires a Vertex AI call (~1-2 seconds)
- **Firestore Writes**: Multiple documents updated per contract with renewal clauses
- **Scheduler Jobs**: One job per reminder in the renewal schedule
- **Memory Usage**: Minimal impact on workflow processing

## Security

- **Data Encryption**: All renewal data encrypted at rest in Firestore
- **Access Control**: IAM permissions required for renewal automation
- **API Security**: Renewal endpoints protected by authentication
- **Audit Trail**: All renewal actions logged for compliance
