export type WorkspaceRole = "owner" | "admin" | "developer" | "viewer";

export interface User {
  id: string;
  email: string;
  full_name: string;
  is_active: boolean;
  is_verified: boolean;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
  user: User;
}

export interface Workspace {
  id: string;
  name: string;
  slug: string;
  owner_id: string;
  retention_days: number;
  role: WorkspaceRole | null;
  created_at: string;
  updated_at: string;
}

export interface WorkspaceMember {
  id: string;
  user_id: string;
  email: string;
  full_name: string;
  role: WorkspaceRole;
  created_at: string;
}

export interface ApiKey {
  id: string;
  workspace_id: string;
  name: string;
  key_prefix: string;
  role: WorkspaceRole;
  scopes: string[];
  last_used_at: string | null;
  expires_at: string | null;
  revoked_at: string | null;
  created_at: string;
}

export interface ApiKeyCreateResponse extends ApiKey {
  plaintext_key: string;
}

export interface Endpoint {
  id: string;
  public_id: string;
  workspace_id: string;
  name: string;
  description: string | null;
  destination_url: string | null;
  custom_headers: Record<string, string>;
  is_active: boolean;
  require_timestamp: boolean;
  timestamp_tolerance_seconds: number;
  max_retries: number;
  retry_backoff_seconds: number[];
  retryable_status_codes: number[];
  delivery_timeout_seconds: number;
  ingest_url: string;
  secret_hint: string | null;
  secret_version: number | null;
  created_at: string;
  updated_at: string;
}

export interface EndpointCreateResponse extends Endpoint {
  signing_secret: string;
}

export interface SecretRotateResponse {
  endpoint_id: string;
  public_id: string;
  secret_hint: string;
  secret_version: number;
  signing_secret: string;
  rotated_at: string;
}

export interface SignedTestCurlResponse {
  ingest_url: string;
  signature: string;
  timestamp: number | null;
  payload_json: string;
  curl_command: string;
}

export interface DeliveryAttempt {
  id: string;
  delivery_id: string;
  attempt_number: number;
  request_headers: Record<string, string>;
  response_status: number | null;
  response_headers: Record<string, string> | null;
  response_body: string | null;
  duration_ms: number;
  success: boolean;
  error_message: string | null;
  attempted_at: string;
}

export interface RetryJob {
  id: string;
  delivery_id: string;
  attempt_number: number;
  status: string;
  scheduled_for: string;
  started_at: string | null;
  completed_at: string | null;
  error_message: string | null;
}

export interface Delivery {
  id: string;
  workspace_id: string;
  event_id: string;
  endpoint_id: string;
  destination_url: string;
  is_replay: boolean;
  replay_source_event_id: string | null;
  status: string;
  attempt_count: number;
  max_attempts: number;
  last_http_status: number | null;
  last_error: string | null;
  next_retry_at: string | null;
  completed_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface DeliveryDetail extends Delivery {
  attempts: DeliveryAttempt[];
  retry_jobs: RetryJob[];
}

export interface WebhookEvent {
  id: string;
  public_id: string;
  workspace_id: string;
  endpoint_id: string;
  event_type: string;
  payload_size_bytes: number;
  signature_valid: boolean;
  signature_error: string | null;
  processing_status: string;
  delivery_status: string;
  retry_count: number;
  replay_of_event_id: string | null;
  source_ip: string | null;
  received_at: string;
}

export interface WebhookEventDetail extends WebhookEvent {
  raw_body: string;
  payload_json: unknown;
  headers: Record<string, string>;
  deliveries: DeliveryDetail[];
}

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
  pages: number;
}

export interface AnalyticsOverview {
  total_events: number;
  successful_deliveries: number;
  failed_deliveries: number;
  pending_retries: number;
  delivery_success_rate: number;
  failure_rate: number;
  avg_response_time_ms: number;
  retry_frequency: number;
  events_over_time: Array<{
    bucket: string;
    events: number;
    succeeded: number;
    failed: number;
  }>;
  response_distribution: Array<{
    status_group: string;
    count: number;
  }>;
  active_endpoints: Array<{
    endpoint_id: string;
    endpoint_name: string;
    public_id: string;
    event_count: number;
    success_rate: number;
  }>;
  recent_errors: Array<{
    delivery_id: string;
    event_id: string;
    endpoint_id: string;
    http_status: number | null;
    error: string;
    occurred_at: string;
  }>;
}

export interface AuditLog {
  id: string;
  workspace_id: string | null;
  actor_user_id: string | null;
  actor_type: string;
  action: string;
  resource_type: string;
  resource_id: string | null;
  details: Record<string, unknown>;
  ip_address: string | null;
  created_at: string;
}
