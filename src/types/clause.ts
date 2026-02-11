export interface Clause {
  id: string;
  name: string;
  description: string;
  connector_id?: string;
  redirect_to_system?: boolean;
  content_type?: string;
  is_signature_clause?: boolean;
  mapping_rules?: Record<string, any>;
}
