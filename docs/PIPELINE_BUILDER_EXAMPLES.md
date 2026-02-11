# Pipeline Builder Examples

This document provides examples and patterns for building agent pipelines that demonstrate multi-agent collaboration.

## Overview

The Pipeline Builder allows you to create visual workflows where multiple agents collaborate to complete complex tasks. Agents can:
- **Pass data sequentially** from one agent to the next
- **Execute in parallel** when multiple agents can run simultaneously
- **Route conditionally** based on agent results (success/failure/custom conditions)

## Example: Contract Payment Processing Pipeline

### Pipeline Flow

```
1. Clause Extraction Agent (built-in)
   ↓ extracts payment clauses → shared_data.extracted_clauses
2. Payment Validator Agent (custom)
   ↓ validates payment terms
   ├─→ [success] → 3. Stripe Payment Agent (custom)
   └─→ [failure] → 4. Notification Agent (custom)
   ↓
5. Receipt Generator Agent (custom)
```

### Agent Descriptions

#### 1. Clause Extraction Agent (Built-in)
- **Purpose**: Extracts payment-related clauses from contract
- **Inputs**: `contract_text`, `taxonomy`
- **Outputs**: `matched_clauses`, `clause_extraction_gcs_uri`
- **Output Mapping**: 
  - `matched_clauses` → `shared_data.extracted_clauses`
  - `clause_extraction_gcs_uri` → `shared_data.clause_extraction_gcs_uri`

#### 2. Payment Validator Agent (Custom)
- **Purpose**: Validates payment terms, amounts, and due dates
- **Inputs**: `payment_clauses` (mapped from `shared_data.extracted_clauses`)
- **Outputs**: `validation_result`, `is_valid`
- **Output Mapping**:
  - `validation_result` → `shared_data.payment_validation`
  - `is_valid` → `shared_data.payment_is_valid`
- **Conditional Routing**: Routes to Stripe Payment on success, Notification Agent on failure

#### 3. Stripe Payment Agent (Custom)
- **Purpose**: Processes payment via Stripe API
- **Inputs**: `payment_data` (mapped from `shared_data.extracted_clauses`)
- **Outputs**: `payment_intent_id`, `payment_status`
- **Output Mapping**:
  - `payment_intent_id` → `shared_data.payment_intent_id`
  - `payment_status` → `shared_data.payment_status`

#### 4. Notification Agent (Custom)
- **Purpose**: Sends email/Slack notifications for validation failures
- **Inputs**: `message`, `alert_type`
- **Outputs**: `notification_sent`
- **Output Mapping**:
  - `notification_sent` → `shared_data.notification_sent`

#### 5. Receipt Generator Agent (Custom)
- **Purpose**: Generates payment receipts
- **Inputs**: `payment_info` (mapped from `shared_data.payment_intent_id`)
- **Outputs**: `receipt_url`, `receipt_data`
- **Output Mapping**:
  - `receipt_url` → `shared_data.receipt_url`
  - `receipt_data` → `shared_data.receipt_data`

### Data Flow

1. **Clause Extraction** extracts payment clauses and stores them in `shared_data.extracted_clauses`
2. **Payment Validator** reads from `shared_data.extracted_clauses`, validates, and stores results in `shared_data.payment_validation` and `shared_data.payment_is_valid`
3. **Conditional Routing**: 
   - If `is_valid = true`: Routes to **Stripe Payment Agent**
   - If `is_valid = false`: Routes to **Notification Agent**
4. **Stripe Payment** (if valid) processes payment and stores `payment_intent_id` in `shared_data`
5. **Notification** (if invalid) sends alert and stores `notification_sent` in `shared_data`
6. **Receipt Generator** reads `payment_intent_id` from `shared_data` and generates receipt

### Edge Conditions

- **Edge e2** (Payment Validator → Stripe Payment): `condition: "success"`
  - Routes when Payment Validator completes successfully (`status: "completed"`)
- **Edge e3** (Payment Validator → Notification): `condition: "failure"`
  - Routes when Payment Validator fails (`status: "failed"`)
- **Edges e4, e5**: No condition (always routes)
  - Both Stripe Payment and Notification feed into Receipt Generator

## Agent Collaboration Patterns

### Pattern 1: Sequential Data Passing

**Use Case**: Each agent needs output from the previous agent

**Example**:
```
Agent A → Agent B → Agent C
```

**Implementation**:
- Agent A outputs to `shared_data.field_a`
- Agent B maps input from `shared_data.field_a`
- Agent B outputs to `shared_data.field_b`
- Agent C maps input from `shared_data.field_b`

### Pattern 2: Parallel Execution

**Use Case**: Multiple agents can run simultaneously on the same data

**Example**:
```
        Agent A
        /     \
    Agent B  Agent C
        \     /
        Agent D
```

**Implementation**:
- Create multiple edges from Agent A (no conditions)
- Backend automatically creates parallel execution with merge node
- Results stored in `parallel_results`

### Pattern 3: Conditional Routing

**Use Case**: Route to different agents based on results

**Example**:
```
        Agent A
       /       \
  [success]  [failure]
     /           \
Agent B      Agent C
```

**Implementation**:
- Set edge `condition: "success"` for success path
- Set edge `condition: "failure"` for failure path
- Backend router checks `agent_events[-1].status` to determine route

### Pattern 4: Custom Conditions

**Use Case**: Route based on specific result fields

**Example**:
```
Agent A → [custom_is_approved] → Agent B
```

**Implementation**:
- Set edge `condition: "custom_is_approved"`
- Backend router checks `result.is_approved` field
- Routes to Agent B if `is_approved = true`

## Input/Output Mapping

### Input Mapping

Maps agent inputs to data sources:

```json
{
  "inputMapping": {
    "contract_text": "shared_data.contract_text",
    "clauses": "shared_data.extracted_clauses"
  }
}
```

**Available Data Sources**:
- `shared_data.{field_name}` - Shared data between agents
- `agent_outputs.{agent_id}.{field_name}` - Output from specific agent
- `contract_id` - Contract ID (always available)
- `gcs_uri` - GCS URI (always available)

### Output Mapping

Maps agent outputs to shared state:

```json
{
  "outputMapping": {
    "matched_clauses": "shared_data.extracted_clauses",
    "confidence": "shared_data.confidence_score"
  }
}
```

**Target Paths**:
- `shared_data.{field_name}` - Store in shared data (recommended)
- `agent_outputs.{agent_id}.{field_name}` - Store in agent-specific outputs

## Creating Custom Agents for Pipeline

### Step 1: Create Agent via Agent Builder

1. Navigate to Agent Creation page
2. Provide agent name, description, and prompt
3. Generate and deploy agent
4. Agent will appear in Pipeline Builder's "Custom Agents" section

### Step 2: Add to Pipeline

1. Drag custom agent from "Custom Agents" section
2. Configure input/output mappings
3. Connect to other agents

### Step 3: Configure Data Flow

1. Click on agent node to open configuration panel
2. Set input mappings to pull from previous agents
3. Set output mappings to store results for subsequent agents

## Best Practices

1. **Use Shared Data**: Store commonly accessed data in `shared_data` for easy access
2. **Name Outputs Clearly**: Use descriptive names for outputs (e.g., `extracted_clauses` not `result`)
3. **Handle Errors**: Always have a failure path for critical operations
4. **Document Mappings**: Document input/output mappings in pipeline description
5. **Test Incrementally**: Test each agent individually before building complex pipelines
6. **Use Conditions Wisely**: Only use conditional routing when necessary; parallel execution is faster

## Troubleshooting

### Agent Not Executing
- Check that agent is deployed and active
- Verify input mappings point to valid data sources
- Check agent logs for errors

### Data Not Passing Between Agents
- Verify output mapping is configured correctly
- Check that output field names match mapping keys
- Ensure previous agent completed successfully

### Conditional Routing Not Working
- Verify edge condition matches agent status ("success" or "failure")
- Check that agent sets status correctly in result
- For custom conditions, ensure result field exists

### Parallel Execution Issues
- Ensure multiple edges from same source have no conditions
- Check merge node is created correctly
- Verify parallel results are stored in `parallel_results`

## Example Pipeline JSON

See `examples/payment_processing_pipeline.json` for a complete pipeline definition that can be imported into the Pipeline Builder.

