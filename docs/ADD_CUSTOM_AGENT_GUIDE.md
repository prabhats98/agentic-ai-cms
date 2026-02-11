# How to Add a New Agent Without Code Changes

## Method 1: Using the UI Custom Agent Creator

### Step 1: Access the Agent Creator
1. Upload a contract
2. Select a taxonomy
3. Click "Get Recommended Pipeline"
4. Click the **"Create Agent"** button in the recommendation dialog

### Step 2: Fill in Agent Details
Fill out the form with:

**Basic Information:**
- **Agent Name**: e.g., "Data Quality Checker"
- **Agent Type**: e.g., "quality_checker"
- **Description**: Brief description of what the agent does
- **Category**: Select from dropdown (extraction, validation, ml, etc.)

**Inputs** (What data your agent needs):
- Click "Add Input"
- Name: e.g., "extracted_data"
- Type: e.g., "object"
- Description: What this input is for

**Outputs** (What your agent produces):
- Click "Add Output"
- Name: e.g., "quality_report"
- Type: e.g., "object"
- Description: What this output contains

**Parameters** (Configurable settings):
- Click "Add Parameter"
- Name: e.g., "quality_threshold"
- Type: Select from dropdown (string, number, boolean, select, multiselect)
- Label: Display name
- Default Value: Optional default
- Required: Check if mandatory

### Step 3: Save Your Agent
Click "Create Agent" button. The agent will be added to the available agents list.

## Method 2: Using API (cURL or Postman)

### Endpoint
```
POST /pipeline-recommendations/agents/create
Content-Type: application/json
```

### Request Body Example
```json
{
  "name": "Custom Risk Analyzer",
  "type": "risk_analyzer",
  "description": "Analyzes contract risk factors and compliance",
  "category": "analysis",
  "inputs": [
    {
      "name": "contract_data",
      "type": "object",
      "required": true,
      "description": "Contract data to analyze"
    }
  ],
  "outputs": [
    {
      "name": "risk_assessment",
      "type": "object",
      "description": "Risk assessment results"
    }
  ],
  "configurable": true,
  "parameters": [
    {
      "name": "risk_factors",
      "type": "multiselect",
      "label": "Risk Factors to Check",
      "required": true,
      "description": "Select risk factors to analyze"
    },
    {
      "name": "risk_threshold",
      "type": "number",
      "label": "Risk Threshold",
      "default_value": 0.7,
      "description": "Minimum risk score to flag"
    }
  ]
}
```

### Example cURL Command
```bash
curl -X POST "http://localhost:8080/pipeline-recommendations/agents/create" \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer YOUR_TOKEN" \
  -d '{
    "name": "Custom Compliance Checker",
    "type": "compliance_checker",
    "description": "Checks contract compliance against regulations",
    "category": "validation",
    "inputs": [{"name": "contract_data", "type": "object", "required": true}],
    "outputs": [{"name": "compliance_report", "type": "object"}],
    "configurable": true,
    "parameters": [
      {"name": "regulations", "type": "multiselect", "label": "Regulations to Check"},
      {"name": "strict_mode", "type": "boolean", "label": "Strict Mode", "default_value": true}
    ]
  }'
```

## Method 3: Start from a Template

1. When creating an agent, you'll see a **"Start from Template"** dropdown
2. Select a template (e.g., "Data Extraction Agent", "Compliance Checker", "Risk Assessment Agent")
3. This pre-fills inputs, outputs, and parameters
4. Modify as needed
5. Click "Create Agent"

## Using Your Custom Agent

Once created, the agent will:

1. **Appear in Agent Pool**: Available in the Pipeline Builder under the appropriate category
2. **Be Available for Recommendations**: May be suggested based on contract type
3. **Can be Added to Pipelines**: Drag and drop in the Pipeline Builder or select in custom pipeline recommendations

## Important Notes

⚠️ **Backend Implementation Still Required**

Creating an agent via UI/API only adds it to the **metadata**. To actually process contracts, you still need to:

1. Create the Python agent class in `Backend/ai-contract-management-system/app/agents/`
2. Implement the logic in the `execute()` method
3. Register it in the workflow system

However, the agent will appear in the UI and can be included in pipelines even before the backend implementation exists (it will show an error if executed without implementation).

## Agent Configuration Fields

### Name Format
- Use PascalCase: "RiskAnalyzer", "ComplianceChecker"
- Be descriptive and unique

### Categories
- `extraction`: Extract data from documents
- `validation`: Validate data quality
- `analysis`: Analyze data for insights
- `ml`: Machine learning operations
- `automation`: Automate workflows
- `integration`: Integrate with external systems
- `orchestration`: Coordinate other agents
- `renewal`: Handle contract renewals

### Input/Output Types
- `string`: Text data
- `number`: Numeric data
- `boolean`: True/false values
- `object`: Complex data structures
- `array`: Lists of items

### Parameter Types
- `string`: Text input
- `number`: Numeric input
- `boolean`: Checkbox
- `select`: Single selection dropdown
- `multiselect`: Multiple selections

## Best Practices

1. **Clear Names**: Use descriptive names that indicate purpose
2. **Complete Descriptions**: Help users understand what the agent does
3. **Logical Configuration**: Parameters should make sense for the agent's purpose
4. **Category Consistency**: Choose appropriate category for grouping
5. **Test First**: Use templates to start, then customize

## Example: Complete Custom Agent

Here's an example of creating a complete custom agent:

**Via UI:**
1. Go to Upload Contract → Select Taxonomy → Get Recommended Pipeline
2. Click "Create Agent"
3. Fill in:
   - Name: "Revenue Recognition Validator"
   - Type: "revenue_validator"
   - Description: "Validates revenue recognition clauses against accounting standards"
   - Category: "validation"
4. Add Input:
   - Name: "revenue_clauses", Type: "array", Required: true
5. Add Output:
   - Name: "validation_report", Type: "object"
6. Add Parameter:
   - Name: "accounting_standard", Type: "select", Options: ["IFRS", "GAAP", "Other"]
7. Click "Create Agent"

The agent will now appear in the Agent Pool under "Validation" category and can be used in pipelines!

