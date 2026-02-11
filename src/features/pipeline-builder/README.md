# Pipeline Builder Feature

A visual drag-and-drop interface for building and managing custom agent pipelines to automate business process flows.

## Overview

The Pipeline Builder allows users to:
- **Drag and drop agents** from a pool onto a canvas
- **Connect agents** to define workflow execution order
- **Configure agent parameters** for customization
- **Save and load pipelines** for reuse
- **Execute pipelines** on contracts

## Architecture

### Frontend Components

#### 1. **PipelineBuilderPage.tsx**
Main container component that manages the overall state and orchestrates all sub-components.

**Features:**
- ReactFlow canvas for visual pipeline building
- Node and edge state management
- Pipeline save/load functionality
- Pipeline execution
- Snackbar notifications

#### 2. **AgentPool.tsx**
Left sidebar displaying all available agents grouped by category.

**Features:**
- Loads agents from backend API
- Groups agents by category (extraction, analysis, validation, etc.)
- Drag-and-drop enabled agent cards
- Category-specific color coding

#### 3. **PipelineToolbar.tsx**
Top toolbar with pipeline management actions.

**Features:**
- New, Save, Load, Execute, Clear buttons
- Pipeline name display
- Node/edge count display
- Save dialog for naming pipelines

#### 4. **AgentConfigPanel.tsx**
Right sidebar for configuring selected agent nodes.

**Features:**
- Dynamic parameter inputs based on agent type
- Support for string, number, boolean, and select parameters
- Real-time configuration updates
- Apply button to save changes

### Backend Components

#### 1. **Pipeline API Endpoints** (`api/main.py`)

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/agents/pool` | GET | Get all available agents |
| `/api/pipelines` | POST | Create a new pipeline |
| `/api/pipelines` | GET | List all pipelines |
| `/api/pipelines/{id}` | GET | Get specific pipeline |
| `/api/pipelines/{id}` | PUT | Update pipeline |
| `/api/pipelines/{id}` | DELETE | Delete pipeline |
| `/api/pipelines/{id}/execute` | POST | Execute pipeline |
| `/api/pipelines/{id}/executions` | GET | List pipeline executions |

#### 2. **Dynamic Workflow Builder** (`app/workflow/dynamic_graph.py`)

**Key Functions:**
- `create_dynamic_workflow(nodes, edges)`: Creates a LangGraph workflow from pipeline definition
- `validate_pipeline_structure(nodes, edges)`: Validates pipeline structure before execution

**Features:**
- Dynamic agent initialization
- Edge validation
- Entry/exit node detection
- Cycle detection

#### 3. **Pipeline Schemas** (`app/schemas.py`)

**Models:**
- `AgentDefinition`: Defines available agents with inputs/outputs/parameters
- `PipelineNode`: Node definition with position and data
- `PipelineEdge`: Connection between nodes
- `Pipeline`: Complete pipeline with metadata
- `PipelineExecution`: Execution record with status and results

### Type Definitions

**File:** `types/pipeline.ts`

Key interfaces:
- `AgentDefinition`: Agent metadata and configuration
- `PipelineNode`: Canvas node representation
- `PipelineEdge`: Canvas edge representation
- `Pipeline`: Complete pipeline definition
- `PipelineExecution`: Execution tracking

### API Service

**File:** `api/pipeline.ts`

Provides typed API methods:
- `getAgentPool()`: Fetch available agents
- `createPipeline()`: Create new pipeline
- `listPipelines()`: Get all pipelines
- `updatePipeline()`: Update existing pipeline
- `executePipeline()`: Run pipeline on contract

## Available Agents

### Extraction Category
1. **Extraction Decision Agent** - Routes to optimal extraction method
2. **Document AI Agent** - Converts PDFs to structured JSON

### Analysis Category
3. **Clause Extraction Agent** - Extracts and matches clauses
   - *Configurable*: confidence_threshold

### Automation Category
4. **Contract Renewal Agent** - Analyzes renewal opportunities
   - *Configurable*: auto_setup_automation

### Validation Category
5. **Validator Agent** - Validates against business rules
   - *Configurable*: strict_mode

### Integration Category
6. **Orchestrator Agent** - Routes clauses to connectors

### ML Category
7. **Training Agent** - Trains clause extraction models

## Usage Guide

### Creating a Pipeline

1. **Navigate** to Pipeline Builder from the sidebar
2. **Drag agents** from the left pool onto the canvas
3. **Connect nodes** by dragging from one node's edge to another
4. **Configure agents** by clicking on nodes (if configurable)
5. **Save pipeline** using the toolbar Save button
6. **Execute** the pipeline on contracts

### Loading a Pipeline

1. Click **Load** button in toolbar
2. Select from saved pipelines
3. Pipeline loads onto canvas with all nodes and connections

### Executing a Pipeline

1. Ensure pipeline is saved
2. Click **Execute** button
3. Pipeline runs in background
4. View execution history in pipeline details

## Data Flow

```
User Action (Drag/Drop) 
  → ReactFlow State Update 
  → Node/Edge Management 
  → Save to Backend 
  → Store in Firestore
```

```
Execute Pipeline 
  → Create Execution Record 
  → Background Task 
  → Build Dynamic Workflow 
  → Run on Contract 
  → Update Results
```

## Database Collections

### `pipelines`
Stores pipeline definitions:
```json
{
  "id": "uuid",
  "name": "Pipeline Name",
  "description": "Optional description",
  "nodes": [...],
  "edges": [...],
  "status": "draft",
  "created_at": "ISO timestamp",
  "updated_at": "ISO timestamp",
  "created_by": "user_uid"
}
```

### `pipeline_executions`
Stores execution records:
```json
{
  "id": "uuid",
  "pipeline_id": "uuid",
  "contract_id": "uuid",
  "status": "running|completed|failed",
  "start_time": "ISO timestamp",
  "end_time": "ISO timestamp",
  "results": {...},
  "error": "error message if failed"
}
```

## Installation

### 1. Install Dependencies

```bash
cd UI/ui-contract-management-system
npm install
```

This will install `reactflow@^11.10.4` along with other dependencies.

### 2. Start Development Server

```bash
npm start
```

### 3. Access Pipeline Builder

Navigate to: `http://localhost:3000/pipeline-builder`

## Configuration

### Environment Variables

Ensure your `.env` file includes:
```
REACT_APP_API_BASE_URL=http://localhost:8080
```

### Backend Setup

The backend should be running with Firebase/Firestore configured.

## Future Enhancements

- [ ] Pipeline templates library
- [ ] Conditional branching (if/else logic)
- [ ] Loop nodes for iteration
- [ ] Parallel execution paths
- [ ] Pipeline versioning
- [ ] Visual execution monitoring
- [ ] Agent marketplace
- [ ] Custom agent creation interface
- [ ] Pipeline scheduling (cron-like)
- [ ] Real-time collaboration
- [ ] Pipeline analytics dashboard

## Troubleshooting

### Agents Not Loading
- Check backend API is running
- Verify authentication token is valid
- Check browser console for errors

### Pipeline Not Saving
- Ensure pipeline has at least one node
- Check network requests for errors
- Verify Firestore permissions

### Execution Fails
- Validate pipeline structure
- Check contract data exists
- Review backend logs for errors

## Support

For issues or questions, check:
- Backend logs in `app/logger.py` output
- Browser console for frontend errors
- Firestore console for data issues

