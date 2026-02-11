import { Node, Edge } from 'reactflow';

/**
 * Default input/output mappings for built-in agents
 * These mappings define how data flows between agents in the pipeline
 */
const BUILT_IN_AGENT_MAPPINGS: Record<string, {
  inputMapping: Record<string, string>;
  outputMapping: Record<string, string>;
}> = {
  extraction_decision: {
    inputMapping: {
      gcs_uri: 'gcs_uri',
      taxonomy: 'taxonomy',
    },
    outputMapping: {
      route: 'shared_data.extraction_route',
    },
  },
  document_ai: {
    inputMapping: {
      gcs_uri: 'gcs_uri',
    },
    outputMapping: {
      converted_json_gcs_uri: 'shared_data.converted_json_gcs_uri',
      contract_text: 'shared_data.contract_text',
    },
  },
  clause_extraction: {
    inputMapping: {
      contract_text: 'shared_data.contract_text',
      taxonomy: 'taxonomy',
      gcs_uri: 'gcs_uri',
    },
    outputMapping: {
      matched_clauses: 'shared_data.matched_clauses',
      clause_extraction_gcs_uri: 'shared_data.clause_extraction_gcs_uri',
    },
  },
  contract_renewal: {
    inputMapping: {
      matched_clauses: 'shared_data.matched_clauses',
      contract_id: 'contract_id',
    },
    outputMapping: {
      renewal_analysis: 'shared_data.renewal_analysis',
      renewal_automation_enabled: 'shared_data.renewal_automation_enabled',
    },
  },
  validator: {
    inputMapping: {
      matched_clauses: 'shared_data.matched_clauses',
      contract_id: 'contract_id',
    },
    outputMapping: {
      validation_results: 'shared_data.validation_results',
      is_valid: 'shared_data.is_valid',
    },
  },
  training: {
    inputMapping: {
      matched_clauses: 'shared_data.matched_clauses',
      contract_id: 'contract_id',
    },
    outputMapping: {
      training_data: 'shared_data.training_data',
      model_updates: 'shared_data.model_updates',
    },
  },
  orchestrator: {
    inputMapping: {
      matched_clauses: 'shared_data.matched_clauses',
      contract_id: 'contract_id',
    },
    outputMapping: {
      connector_mappings: 'shared_data.connector_mappings',
      orchestration_results: 'shared_data.orchestration_results',
    },
  },
  connector_mapper: {
    inputMapping: {
      matched_clauses: 'shared_data.matched_clauses',
    },
    outputMapping: {
      connector_recommendations: 'shared_data.connector_recommendations',
    },
  },
};

/**
 * Get default mappings for a custom agent based on common patterns
 */
function getCustomAgentDefaultMappings(
  agentType: string,
  inputs: Array<{ name: string; type: string }>,
  outputs: Array<{ name: string; type: string }>,
  previousNodes: Node[]
): {
  inputMapping: Record<string, string>;
  outputMapping: Record<string, string>;
} {
  const inputMapping: Record<string, string> = {};
  const outputMapping: Record<string, string> = {};

  // Common input mappings
  inputs.forEach((input) => {
    const inputName = input.name.toLowerCase();
    
    // Map common inputs to standard state paths
    if (inputName === 'contract_id' || inputName === 'contractid') {
      inputMapping[input.name] = 'contract_id';
    } else if (inputName === 'gcs_uri' || inputName === 'gcsuri') {
      inputMapping[input.name] = 'gcs_uri';
    } else if (inputName === 'taxonomy') {
      inputMapping[input.name] = 'taxonomy';
    } else if (inputName.includes('clause') || inputName === 'matched_clauses') {
      inputMapping[input.name] = 'shared_data.matched_clauses';
    } else if (inputName.includes('contract_text') || inputName === 'text') {
      inputMapping[input.name] = 'shared_data.contract_text';
    } else if (inputName.includes('shared_data') || inputName.includes('shareddata')) {
      // Try to find in shared_data
      inputMapping[input.name] = `shared_data.${input.name}`;
    } else {
      // Default: try shared_data first, then look in previous agent outputs
      const foundInPrevious = previousNodes.find((node) => {
        const nodeOutputs = node.data?.outputs || [];
        return nodeOutputs.some((out: any) => 
          out.name.toLowerCase() === inputName || 
          out.name.toLowerCase().includes(inputName)
        );
      });
      
      if (foundInPrevious) {
        const prevAgentType = foundInPrevious.data?.agentType || foundInPrevious.id;
        inputMapping[input.name] = `agent_outputs.${foundInPrevious.id}.${input.name}`;
      } else {
        // Default to shared_data
        inputMapping[input.name] = `shared_data.${input.name}`;
      }
    }
  });

  // Common output mappings - always map to shared_data
  outputs.forEach((output) => {
    outputMapping[output.name] = `shared_data.${output.name}`;
  });

  return { inputMapping, outputMapping };
}

/**
 * Auto-configure input/output mappings for all nodes in a pipeline
 */
export function autoConfigureMappings(nodes: Node[], edges: Edge[]): Node[] {
  // Build a map of node positions for finding previous nodes
  const nodeMap = new Map<string, Node>();
  nodes.forEach((node) => nodeMap.set(node.id, node));

  // Build adjacency to find previous nodes
  const incomingEdges = new Map<string, Edge[]>();
  edges.forEach((edge) => {
    if (!incomingEdges.has(edge.target)) {
      incomingEdges.set(edge.target, []);
    }
    incomingEdges.get(edge.target)!.push(edge);
  });

  return nodes.map((node) => {
    const agentType = node.data?.agentType || '';
    const isCustom = agentType.startsWith('custom_') || !BUILT_IN_AGENT_MAPPINGS[agentType];
    
    let inputMapping = node.data?.inputMapping || {};
    let outputMapping = node.data?.outputMapping || {};

    // Get previous nodes
    const previousEdges = incomingEdges.get(node.id) || [];
    const previousNodes = previousEdges
      .map((edge) => nodeMap.get(edge.source))
      .filter((n): n is Node => n !== undefined);

    if (isCustom) {
      // Custom agent - use intelligent defaults
      const inputs = node.data?.inputs || [];
      const outputs = node.data?.outputs || [];
      const defaults = getCustomAgentDefaultMappings(agentType, inputs, outputs, previousNodes);
      
      // Only set mappings that aren't already configured
      inputMapping = { ...defaults.inputMapping, ...inputMapping };
      outputMapping = { ...defaults.outputMapping, ...outputMapping };
    } else {
      // Built-in agent - use predefined mappings
      const defaults = BUILT_IN_AGENT_MAPPINGS[agentType];
      if (defaults) {
        // Only set mappings that aren't already configured
        inputMapping = { ...defaults.inputMapping, ...inputMapping };
        outputMapping = { ...defaults.outputMapping, ...outputMapping };
      }
    }

    return {
      ...node,
      data: {
        ...node.data,
        inputMapping,
        outputMapping,
      },
    };
  });
}

/**
 * Check if a node needs mapping configuration
 */
export function nodeNeedsMapping(node: Node): boolean {
  const agentType = node.data?.agentType || '';
  const inputs = node.data?.inputs || [];
  const outputs = node.data?.outputs || [];
  const inputMapping = node.data?.inputMapping || {};
  const outputMapping = node.data?.outputMapping || {};

  // Check if required inputs have mappings
  const requiredInputsWithoutMapping = inputs.filter(
    (input: any) => input.required && !inputMapping[input.name]
  );

  // Check if outputs exist but no mapping
  const hasOutputsWithoutMapping = outputs.length > 0 && Object.keys(outputMapping).length === 0;

  return requiredInputsWithoutMapping.length > 0 || hasOutputsWithoutMapping;
}

