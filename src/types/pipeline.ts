export interface AgentParameter {
  name: string;
  type: 'string' | 'number' | 'boolean' | 'select' | 'multiselect';
  label: string;
  default_value?: any;
  options?: { label: string; value: any }[];
  required?: boolean;
  description?: string;
}

export interface AgentInput {
  name: string;
  type: string;
  required: boolean;
  description?: string;
}

export interface AgentOutput {
  name: string;
  type: string;
  description?: string;
}

export interface AgentDefinition {
  id: string;
  name: string;
  type: string;
  description: string;
  category: string;
  icon?: string;
  inputs: AgentInput[];
  outputs: AgentOutput[];
  configurable: boolean;
  parameters?: AgentParameter[];
}

export interface PipelineNodeData {
  label: string;
  agentType: string;
  config?: Record<string, any>;
}

export interface PipelineNode {
  id: string;
  type?: string;
  position: { x: number; y: number };
  data: PipelineNodeData;
}

export interface PipelineEdge {
  id: string;
  source: string;
  target: string;
  type?: string;
  animated?: boolean;
  condition?: string;  // e.g., "success", "failure", "custom_condition"
  label?: string;  // Display label for the edge
}

export interface Pipeline {
  id: string;
  name: string;
  description?: string;
  nodes: PipelineNode[];
  edges: PipelineEdge[];
  created_at: string;
  updated_at: string;
  created_by: string;
  status: 'draft' | 'active' | 'archived';
}

export interface PipelineExecution {
  id: string;
  pipeline_id: string;
  status: 'running' | 'completed' | 'failed' | 'cancelled';
  start_time: string;
  end_time?: string;
  contract_id?: string;
  results?: Record<string, any>;
  error?: string;
  current_state?: {
    contract_status?: string;
    workflow_status?: string;
    state_history?: Array<{
      status?: string;
      state?: string;
      timestamp?: string;
      message?: string;
    }>;
    latest_state?: Record<string, any>;
    agent_events?: Array<Record<string, any>>;
    final_state?: Record<string, any>;
  };
}

