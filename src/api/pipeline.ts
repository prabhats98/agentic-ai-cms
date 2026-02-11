import api from './index';
import { AgentDefinition, Pipeline, PipelineExecution } from '../types/pipeline';

export const pipelineApi = {
  // Get all available agents for the pool
  getAgentPool: async (): Promise<{ built_in: AgentDefinition[]; custom: AgentDefinition[]; all: AgentDefinition[] }> => {
    const response = await api.get('/api/agents/pool');
    // Handle both old format (array) and new format (object with built_in/custom/all)
    if (Array.isArray(response.data)) {
      return {
        built_in: response.data.filter((a: AgentDefinition) => !a.type?.startsWith('custom_')),
        custom: response.data.filter((a: AgentDefinition) => a.type?.startsWith('custom_')),
        all: response.data
      };
    }
    return response.data;
  },

  // Create a new pipeline
  createPipeline: async (pipeline: Partial<Pipeline>): Promise<Pipeline> => {
    const response = await api.post('/api/pipelines', pipeline);
    return response.data;
  },

  // List all pipelines
  listPipelines: async (): Promise<Pipeline[]> => {
    const response = await api.get('/api/pipelines');
    return response.data;
  },

  // Get a specific pipeline
  getPipeline: async (pipelineId: string): Promise<Pipeline> => {
    const response = await api.get(`/api/pipelines/${pipelineId}`);
    return response.data;
  },

  // Update a pipeline
  updatePipeline: async (pipelineId: string, pipeline: Partial<Pipeline>): Promise<Pipeline> => {
    const response = await api.put(`/api/pipelines/${pipelineId}`, pipeline);
    return response.data;
  },

  // Delete a pipeline
  deletePipeline: async (pipelineId: string): Promise<void> => {
    await api.delete(`/api/pipelines/${pipelineId}`);
  },

  // Execute a pipeline
  executePipeline: async (pipelineId: string, contractId?: string): Promise<PipelineExecution> => {
    const response = await api.post(`/api/pipelines/${pipelineId}/execute`, null, {
      params: { contract_id: contractId }
    });
    return response.data;
  },

  // Get executions for a pipeline
  listPipelineExecutions: async (pipelineId: string): Promise<PipelineExecution[]> => {
    const response = await api.get(`/api/pipelines/${pipelineId}/executions`);
    return response.data;
  },

  // Get a specific execution
  getExecution: async (executionId: string): Promise<PipelineExecution> => {
    const response = await api.get(`/api/pipelines/executions/${executionId}`);
    return response.data;
  },
};

export default pipelineApi;

