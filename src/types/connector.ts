export interface Connector {
  id: string;
  name: string;
  endpoint: string;
  status?: string;
  type?: string;
  description?: string;
  headers?: Record<string, string>;
  field_mappings?: Record<string, string>;
  schemas?: Record<string, any>;
  operations?: string[];
}
