import { Node, Edge } from 'reactflow';

export interface ValidationResult {
  valid: boolean;
  errors: string[];
  warnings: string[];
  nodeErrors: Record<string, string[]>; // nodeId -> errors
  edgeErrors: Record<string, string[]>; // edgeId -> errors
}

export function validatePipeline(nodes: Node[], edges: Edge[]): ValidationResult {
  const result: ValidationResult = {
    valid: true,
    errors: [],
    warnings: [],
    nodeErrors: {},
    edgeErrors: {},
  };

  // 1. Check for empty pipeline
  if (nodes.length === 0) {
    result.errors.push('Pipeline must contain at least one node');
    result.valid = false;
    return result;
  }

  // 2. Validate nodes
  const nodeIds = new Set<string>();
  const entryNodes = new Set<string>();
  const exitNodes = new Set<string>();

  nodes.forEach((node) => {
    const nodeId = node.id;
    nodeIds.add(nodeId);

    // Check for node ID
    if (!nodeId) {
      result.errors.push('Node missing ID');
      result.valid = false;
      return;
    }

    // Check for agent type
    const agentType = node.data?.agentType;
    if (!agentType) {
      result.errors.push(`Node "${nodeId}" is missing agent type`);
      if (!result.nodeErrors[nodeId]) {
        result.nodeErrors[nodeId] = [];
      }
      result.nodeErrors[nodeId].push('Missing agent type');
      result.valid = false;
    }

    // Check for node label/name
    if (!node.data?.label) {
      result.warnings.push(`Node "${nodeId}" has no label`);
    }
  });

  // 3. Validate edges
  const edgeMap = new Map<string, Edge>();
  const incomingEdges = new Map<string, Edge[]>();
  const outgoingEdges = new Map<string, Edge[]>();

  edges.forEach((edge) => {
    const edgeId = edge.id || `${edge.source}-${edge.target}`;
    edgeMap.set(edgeId, edge);

    const source = edge.source;
    const target = edge.target;

    // Check for source
    if (!source) {
      result.errors.push(`Edge "${edgeId}" is missing source node`);
      if (!result.edgeErrors[edgeId]) {
        result.edgeErrors[edgeId] = [];
      }
      result.edgeErrors[edgeId].push('Missing source node');
      result.valid = false;
    } else if (!nodeIds.has(source)) {
      result.errors.push(`Edge "${edgeId}" references unknown source node: "${source}"`);
      if (!result.edgeErrors[edgeId]) {
        result.edgeErrors[edgeId] = [];
      }
      result.edgeErrors[edgeId].push(`Unknown source node: "${source}"`);
      result.valid = false;
    }

    // Check for target
    if (!target) {
      result.errors.push(`Edge "${edgeId}" is missing target node`);
      if (!result.edgeErrors[edgeId]) {
        result.edgeErrors[edgeId] = [];
      }
      result.edgeErrors[edgeId].push('Missing target node');
      result.valid = false;
    } else if (!nodeIds.has(target)) {
      result.errors.push(`Edge "${edgeId}" references unknown target node: "${target}"`);
      if (!result.edgeErrors[edgeId]) {
        result.edgeErrors[edgeId] = [];
      }
      result.edgeErrors[edgeId].push(`Unknown target node: "${target}"`);
      result.valid = false;
    }

    // Build adjacency maps
    if (source && target && nodeIds.has(source) && nodeIds.has(target)) {
      if (!incomingEdges.has(target)) {
        incomingEdges.set(target, []);
      }
      incomingEdges.get(target)!.push(edge);

      if (!outgoingEdges.has(source)) {
        outgoingEdges.set(source, []);
      }
      outgoingEdges.get(source)!.push(edge);
    }
  });

  // 4. Find entry nodes (nodes with no incoming edges)
  nodes.forEach((node) => {
    if (!incomingEdges.has(node.id) || incomingEdges.get(node.id)!.length === 0) {
      entryNodes.add(node.id);
    }
  });

  // 5. Find exit nodes (nodes with no outgoing edges)
  nodes.forEach((node) => {
    if (!outgoingEdges.has(node.id) || outgoingEdges.get(node.id)!.length === 0) {
      exitNodes.add(node.id);
    }
  });

  // 6. Check for entry and exit points
  if (entryNodes.size === 0 && nodes.length > 0) {
    result.warnings.push('No entry point found. Pipeline should have at least one node with no incoming edges.');
  }

  if (exitNodes.size === 0 && nodes.length > 0) {
    result.warnings.push('No exit point found. Pipeline should have at least one node with no outgoing edges.');
  }

  // 7. Check for disconnected nodes
  const connectedNodes = new Set<string>();
  edges.forEach((edge) => {
    if (edge.source && nodeIds.has(edge.source)) {
      connectedNodes.add(edge.source);
    }
    if (edge.target && nodeIds.has(edge.target)) {
      connectedNodes.add(edge.target);
    }
  });

  const disconnectedNodes = nodes.filter((node) => !connectedNodes.has(node.id));
  if (disconnectedNodes.length > 0 && nodes.length > 1) {
    result.warnings.push(
      `Disconnected nodes found: ${disconnectedNodes.map((n) => n.data?.label || n.id).join(', ')}`
    );
  }

  // 8. Check for cycles (basic check - nodes that reference themselves)
  edges.forEach((edge) => {
    if (edge.source === edge.target) {
      result.errors.push(`Edge from "${edge.source}" to itself creates a cycle`);
      result.valid = false;
    }
  });

  // 9. Check for required input/output mappings on nodes with inputs/outputs
  // Note: Built-in agents can work without explicit mappings (they use defaults),
  // so we only warn, not error
  nodes.forEach((node) => {
    const agentType = node.data?.agentType || '';
    const isBuiltIn = !agentType.startsWith('custom_') && 
                      ['extraction_decision', 'document_ai', 'clause_extraction', 
                       'contract_renewal', 'validator', 'training', 'orchestrator', 
                       'connector_mapper'].includes(agentType);
    
    const inputs = node.data?.inputs || [];
    const outputs = node.data?.outputs || [];
    const inputMapping = node.data?.inputMapping || {};
    const outputMapping = node.data?.outputMapping || {};

    // Check required inputs have mappings
    inputs.forEach((input: any) => {
      if (input.required && !inputMapping[input.name]) {
        if (isBuiltIn) {
          // For built-in agents, this is just a warning - they have defaults
          result.warnings.push(
            `Node "${node.data?.label || node.id}" has required input "${input.name}" without mapping (will use default)`
          );
        } else {
          // For custom agents, this is more important
          result.warnings.push(
            `Node "${node.data?.label || node.id}" has required input "${input.name}" without mapping`
          );
        }
      }
    });

    // Warn if outputs exist but no mapping is defined
    if (outputs.length > 0 && Object.keys(outputMapping).length === 0) {
      if (isBuiltIn) {
        result.warnings.push(
          `Node "${node.data?.label || node.id}" has outputs but no output mapping defined (will use defaults)`
        );
      } else {
        result.warnings.push(
          `Node "${node.data?.label || node.id}" has outputs but no output mapping defined`
        );
      }
    }
  });

  // 10. Check for nodes that need configuration
  nodes.forEach((node) => {
    const parameters = node.data?.parameters || [];
    const config = node.data?.config || {};

    parameters.forEach((param: any) => {
      if (param.required && config[param.name] === undefined && param.default_value === undefined) {
        result.warnings.push(
          `Node "${node.data?.label || node.id}" requires parameter "${param.name || param.label}" to be configured`
        );
      }
    });
  });

  return result;
}

