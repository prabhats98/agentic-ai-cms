export interface Contract {
  id: string;
  name: string;
  filename: string;
  gcs_uri: string;
  taxonomy_id: string;
  taxonomy_name?: string;
  status: string;
  uploaded_at: string;
  file_size?: number;
  content_type?: string;
  metadata?: Record<string, any>;
  // Renewal fields
  renewal_enabled?: boolean;
  renewal_date?: string;
  renewal_frequency?: string; // monthly, quarterly, yearly, custom
  renewal_terms?: Record<string, any>;
  parent_contract_id?: string; // For tracking renewal lineage
  renewal_count?: number; // Number of times renewed
  // Version fields
  version_info?: {
    version: string;
    version_type: 'original' | 'renewal';
    parent_contract_id?: string;
    parent_version?: string;
    is_current: boolean;
    has_renewals?: boolean;
    latest_renewal_id?: string;
    created_from?: string;
  };
}

export interface ContractVersion {
  contract_id: string;
  version: string;
  version_type: 'original' | 'renewal';
  name: string;
  status: string;
  created_at: string;
  is_current: boolean;
  gcs_uri: string;
  file_size?: number;
  content_type?: string;
  parent_contract_id?: string;
}

export interface ContractVersionsResponse {
  success: boolean;
  contract_id: string;
  versions: ContractVersion[];
  total_versions: number;
}

export interface ContractRenewalRequest {
  contract_id: string;
  renewal_type: string; // "renewal", "amendment", "extension"
  renewal_date: string;
  renewal_frequency?: string;
  renewal_terms?: Record<string, any>;
  user_id: string;
  reason?: string;
  changes?: Record<string, any>; // Any modifications to terms
}

export interface ContractRenewalResponse {
  renewal_id: string;
  contract_id: string;
  new_contract_id?: string;
  status: string; // "pending", "approved", "rejected", "completed"
  message: string;
  renewal_date: string;
  renewal_terms?: Record<string, any>;
}

export interface ContractRenewalHistory {
  id: string;
  contract_id: string;
  renewal_type: string;
  renewal_date: string;
  renewal_frequency?: string;
  renewal_terms?: Record<string, any>;
  status: string;
  user_id: string;
  reason?: string;
  changes?: Record<string, any>;
  created_at: string;
  updated_at: string;
  new_contract_id?: string;
  parent_contract_id?: string;
}

export interface ContractRenewalSettings {
  contract_id: string;
  renewal_enabled: boolean;
  renewal_frequency?: string;
  renewal_terms?: Record<string, any>;
  auto_renewal: boolean;
  notification_days: number; // Days before renewal to send notification
  renewal_template?: string; // Custom renewal terms template
}
