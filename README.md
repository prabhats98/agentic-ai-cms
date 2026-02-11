# Agentic Contract Management System

This is a streamlined, contract management system using FastAPI and Firestore, with a modular agentic workflow and full contract state history. The system now supports enhanced Firestore schemas with detailed connector configurations, clause mappings, and comprehensive taxonomy management.

## Features

- **Enhanced Firestore Schemas**: Detailed connector configurations with operation schemas, field mappings, and transformation rules
- **Modular Agent Workflow**: Ingestion, optional Document AI, extraction, validation, connector mapping, orchestration
- **Comprehensive API**: Full CRUD operations for connectors, clauses, and taxonomies with enhanced endpoints
- **Contract State History**: Retrieve full contract state history via API
- **Schema Validation**: Built-in validation for connector and clause schemas
- **Bulk Operations**: Support for bulk creation of entities
- **Health Monitoring**: System health and status endpoints
- **Enhanced Connectors**: Support for Salesforce, DocuSign, Stripe with detailed operation schemas
- **Advanced Clause Mapping**: Detailed mapping rules with field transformations
- **Taxonomy Management**: Comprehensive clause collections and categorization

## Enhanced Firestore Schemas

### Connector Schema
Enhanced connectors now support:
- **Operation Schemas**: Detailed schemas for each operation with LLM prompts, field definitions, and transformation rules
- **Field Mappings**: Comprehensive field mapping configurations
- **Content Types**: Support for clause information and full file content
- **Status Management**: Active/inactive status tracking
- **Authentication**: Header-based authentication configuration

### Clause Schema
Enhanced clauses now support:
- **Mapping Rules**: Detailed operation and field mapping configurations
- **Content Types**: Clause information vs full file content
- **Signature Clauses**: Special handling for signature-related clauses
- **System Redirects**: Control over external system integration
- **Connector Integration**: Direct connector associations

### Taxonomy Schema
Enhanced taxonomies support:
- **Comprehensive Descriptions**: Detailed taxonomy descriptions
- **Clause Collections**: Extensive clause ID lists
- **Categorization**: Better organization of clause types

## Directory Structure
```
app/
  agents/
    ... (all agent classes)
  workflow/
    graph.py
  crud.py
  schemas.py
  config.py
  models.py
  logger.py
api/
  main.py
bulk_loader.py
test_api.py
API_DOCUMENTATION.md
```

## Quickstart

### 1. Install dependencies
```sh
pip install -r requirements.txt
```

### 2. Set up environment variables
Create a `.env` file with your GCP configuration:
```env
PROJECT_ID=your-gcp-project
RAW_BUCKET=your-raw-bucket
PREPROCESSED_BUCKET=your-preprocessed-bucket
DOCUMENT_AI_NEEDED=false
REGION=us-central1
```

### 3. Run locally
```sh
uvicorn api.main:app --reload --host 0.0.0.0 --port 8080
```

### 4. Load sample data
```sh
python bulk_loader.py
```

### 5. Test the API
```sh
python test_api.py
```

### 6. Build Docker image
```sh
docker build -t agentic-contract-system .
```

### 7. Run Docker container
```sh
docker run -p 8080:8080 agentic-contract-system
```

## API Overview

### Core Endpoints
- `POST /upload/` — Upload a contract and trigger the workflow
- `GET /contract/{contract_id}/history` — Retrieve the full state history for a contract
- `GET /contracts/{contract_id}/extracted-clauses` — Get extracted clauses for a contract

### Enhanced Connector Management
- `GET /connectors/` — List all connectors
- `POST /connectors/` — Create a new connector with enhanced schema
- `GET /connectors/{connector_id}/operations` — Get available operations
- `GET /connectors/{connector_id}/schemas` — Get operation schemas
- `POST /connectors/{connector_id}/execute/{operation}` — Execute connector operation
- `GET /connectors/active` — Get active connectors
- `GET /connectors/by-type/{type}` — Get connectors by type

### Enhanced Clause Management
- `GET /clauses/` — List all clauses
- `POST /clauses/` — Create a new clause with enhanced schema
- `GET /clauses/{clause_id}/mapping-rules` — Get clause mapping rules
- `PUT /clauses/{clause_id}/mapping-rules` — Update mapping rules
- `GET /clauses/by-connector/{connector_id}` — Get clauses by connector
- `GET /clauses/signature-clauses` — Get signature clauses

### Taxonomy Management
- `GET /taxonomies/` — List all taxonomies
- `POST /taxonomies/` — Create a new taxonomy
- `POST /taxonomies/{taxonomy_id}/add_clause/{clause_id}` — Add clause to taxonomy
- `POST /taxonomies/{taxonomy_id}/remove_clause/{clause_id}` — Remove clause from taxonomy

### Schema Validation
- `POST /validate/connector-schema` — Validate connector schema
- `POST /validate/clause-schema` — Validate clause schema

### Bulk Operations
- `POST /bulk/connectors` — Bulk create connectors
- `POST /bulk/clauses` — Bulk create clauses
- `POST /bulk/taxonomies` — Bulk create taxonomies

### System Health
- `GET /health` — Health check endpoint
- `GET /status` — System status and statistics

## Enhanced Features

### Connector Operations
The system now supports detailed connector operations with:
- **LLM Prompts**: AI prompts for data extraction and transformation
- **Field Definitions**: Complete field schemas with types, descriptions, and constraints
- **Example Payloads**: Example data for testing and validation
- **Transformation Rules**: Rules for data transformation and mapping
- **Content Types**: Support for different content types (clause information vs full file content)

### Clause Mapping
Enhanced clause mapping includes:
- **Operation Mapping**: Direct mapping to connector operations
- **Field Mapping**: Detailed field-to-field mappings
- **Content Type Support**: Different content types for different use cases
- **Signature Clause Support**: Special handling for signature-related clauses

### Schema Validation
Built-in validation for:
- **Connector Schemas**: Validate operation schemas and field definitions
- **Clause Schemas**: Validate mapping rules and connector associations
- **Required Fields**: Ensure required fields are properly defined
- **Field Types**: Validate field type definitions

## State History

Every phase of the workflow (ingestion, docai, extraction, validation, connector mapping, orchestration) is persisted as a new entry in Firestore. You can retrieve the full ordered history for any contract.

## Customization

- Add or modify agent logic in `app/agents/`
- Adjust workflow in `app/workflow/graph.py`
- Add your own validation, extraction, or connector logic as needed
- Extend schemas in `app/schemas.py`
- Add new CRUD operations in `app/crud.py`

## Testing

### Run API Tests
```bash
python test_api.py
```

### Manual Testing
```bash
# Health check
curl http://localhost:8080/health

# System status
curl http://localhost:8080/status

# List connectors
curl http://localhost:8080/connectors/

# Create a connector
curl -X POST "http://localhost:8080/connectors/" \
  -H "Content-Type: application/json" \
  -d '{
    "name": "Test Connector",
    "type": "salesforce",
    "endpoint": "https://example.com/api"
  }'
```

## Documentation

- **API Documentation**: See `API_DOCUMENTATION.md` for complete API reference
- **Schema Examples**: See `bulk_loader.py` for comprehensive schema examples
- **Test Examples**: See `test_api.py` for usage examples

## Migration Notes

The new schemas are backward compatible with existing data. Existing entities will continue to work, but new features require the enhanced schema structure.

To migrate existing data to the new schemas:

1. Use the bulk loader script to populate enhanced schemas
2. Update existing entities through the API endpoints
3. Validate schemas using the validation endpoints

## Development

### Adding New Connectors
1. Define the connector schema in `bulk_loader.py`
2. Add operation schemas with field definitions
3. Create mapping rules for clauses
4. Test with the validation endpoints

### Adding New Clauses
1. Define the clause schema with mapping rules
2. Associate with appropriate connectors
3. Set content type and signature requirements
4. Test with schema validation

### Extending Schemas
1. Update `app/schemas.py` with new models
2. Add corresponding CRUD operations in `app/crud.py`
3. Create API endpoints in `api/main.py`
4. Update documentation and tests

## Troubleshooting

### Common Issues

1. **Firestore Connection**: Ensure GCP credentials are properly configured
2. **Schema Validation**: Use the validation endpoints to check schema integrity
3. **Bulk Operations**: Check individual results for specific errors
4. **Health Checks**: Use the health and status endpoints to monitor system state

### Debug Mode
Set `TEST_MODE=true` in your environment to run without Firestore connection:
```bash
export TEST_MODE=true
python bulk_loader.py
```

## Contributing

1. Follow the existing code structure
2. Add tests for new functionality
3. Update documentation for new features
4. Validate schemas before deployment
5. Test with the provided test suite 