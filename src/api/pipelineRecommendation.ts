import { api } from './index';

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
  priority?: number;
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

export interface AgentParameter {
  name: string;
  type: 'string' | 'number' | 'boolean' | 'select' | 'multiselect';
  label: string;
  default_value?: any;
  options?: { label: string; value: any }[];
  required?: boolean;
  description?: string;
}

export interface RecommendedAgent {
  agent_id: string;
  agent_name: string;
  sequence_order: number;
  configuration: Record<string, any>;
  reasoning: string;
}

export interface PipelineRecommendation {
  recommended_agents: RecommendedAgent[];
  pipeline_name: string;
  pipeline_description: string;
  estimated_duration: string;
  confidence_score: number;
  alternative_agents: Array<{
    agent_id: string;
    agent_name: string;
    reason: string;
  }>;
}

export interface AgentTemplate {
  name: string;
  type: string;
  description: string;
  category: string;
  inputs: AgentInput[];
  outputs: AgentOutput[];
  parameters?: AgentParameter[];
}

export interface SequenceValidationResult {
  valid: boolean;
  validation_results: Array<{
    agent_id: string;
    warning: string;
  }>;
  suggestions: string[];
}

class PipelineRecommendationAPI {
  async getAvailableAgents(): Promise<AgentDefinition[]> {
    const response = await api.get('/pipeline-recommendations/agents');
    return response.data.agents;
  }

  async recommendPipeline(
    contractType: string,
    taxonomyId?: string,
    contractMetadata?: Record<string, any>
  ): Promise<PipelineRecommendation> {
    const response = await api.post('/pipeline-recommendations/recommend', {
      contract_type: contractType,
      taxonomy_id: taxonomyId,
      contract_metadata: contractMetadata
    });
    return response.data;
  }

  async createCustomAgent(agentDefinition: Partial<AgentDefinition>): Promise<AgentDefinition> {
    const response = await api.post('/pipeline-recommendations/agents/create', agentDefinition);
    return response.data.agent;
  }

  async getAgentTemplates(): Promise<AgentTemplate[]> {
    const response = await api.get('/pipeline-recommendations/agents/templates');
    return response.data.templates;
  }

  async validateAgentSequence(agents: RecommendedAgent[]): Promise<SequenceValidationResult> {
    const response = await api.post('/pipeline-recommendations/validate-sequence', agents);
    return response.data;
  }
}

export const pipelineRecommendationAPI = new PipelineRecommendationAPI();
