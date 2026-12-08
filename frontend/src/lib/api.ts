export type AssignmentStatus = "on_track" | "delayed" | "completed" | "not_started";

export interface Assignment {
  assignment_id: string;
  area_id: string;
  area_name: string;
  enumerator_name: string;
  assigned_households: number;
  completed_households: number;
  target_completion_pct: number;
  status: AssignmentStatus;
  last_updated: string;
}

export interface CheckIn {
  checkin_id: string;
  assignment_id: string;
  area_name: string;
  enumerator_name: string;
  completed_households: number;
  total_assigned_households: number;
  notes: string | null;
  attachment_key: string | null;
  submitted_at: string;
}

export interface CheckInCreateInput {
  assignment_id: string;
  completed_households: number;
  total_assigned_households: number;
  notes?: string;
  attachment_key?: string | null;
}

export interface PresignUploadResponse {
  upload_url: string | null;
  object_key: string;
  expires_in: number;
  mode: "s3" | "local_mock";
}

export interface DashboardSummary {
  total_assigned_households: number;
  total_completed_households: number;
  overall_completion_pct: number;
  active_areas: number;
  delayed_areas: string[];
  data_backend: string;
}

export interface HealthStatus {
  status: string;
  service: string;
  environment: string;
  data_backend: string;
  llm_provider?: string;
}

export interface DataQualityWarning {
  record_id: string;
  assignment_id: string;
  area_name: string;
  severity: "high" | "medium" | "low";
  issue_type: string;
  reason: string;
}

export interface ProgressFinding {
  assignment_id: string;
  area_name: string;
  enumerator_name: string;
  completed_households: number;
  assigned_households: number;
  completion_pct: number;
  target_completion_pct: number;
  is_delayed: boolean;
  summary_line: string;
}

export interface AgentTraceStep {
  agent_name: string;
  role: string;
  status: "completed" | "fallback" | "error";
  duration_ms: number;
  detail: string;
}

export interface OperationsBriefResponse {
  query: string;
  provider_used: "gemini" | "bedrock" | "mock_fallback";
  model_id: string;
  fallback_reason: string | null;
  executive_summary: string;
  progress_findings: ProgressFinding[];
  data_quality_warnings: DataQualityWarning[];
  verified_facts: string[];
  possible_explanations: string[];
  recommended_actions: string[];
  supporting_record_ids: string[];
  execution_trace: AgentTraceStep[];
}

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL?.replace(/\/$/, "") || "http://localhost:8000";

async function apiRequest<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    cache: "no-store",
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
  });

  if (!response.ok) {
    let detail = `API request failed (${response.status})`;
    try {
      const errBody = (await response.json()) as { detail?: string };
      if (errBody?.detail) detail = errBody.detail;
    } catch {
      // keep status fallback
    }
    throw new Error(detail);
  }

  return response.json() as Promise<T>;
}

export function fetchHealth(): Promise<HealthStatus> {
  return apiRequest<HealthStatus>("/health");
}

export function fetchAssignments(): Promise<Assignment[]> {
  return apiRequest<Assignment[]>("/api/assignments");
}

export function fetchCheckIns(): Promise<CheckIn[]> {
  return apiRequest<CheckIn[]>("/api/checkins");
}

export function fetchSummary(): Promise<DashboardSummary> {
  return apiRequest<DashboardSummary>("/api/summary");
}

export function fetchQualityWarnings(): Promise<DataQualityWarning[]> {
  return apiRequest<DataQualityWarning[]>("/api/quality-warnings");
}

export function generateOperationsBrief(
  query: string
): Promise<OperationsBriefResponse> {
  return apiRequest<OperationsBriefResponse>("/api/agents/brief", {
    method: "POST",
    body: JSON.stringify({ query }),
  });
}

export function requestPresignedUpload(params: {
  assignment_id: string;
  filename: string;
  content_type: string;
}): Promise<PresignUploadResponse> {
  return apiRequest<PresignUploadResponse>("/api/uploads/presign", {
    method: "POST",
    body: JSON.stringify(params),
  });
}

export async function uploadFileDirectToS3(
  uploadUrl: string,
  file: File
): Promise<void> {
  const response = await fetch(uploadUrl, {
    method: "PUT",
    headers: {
      "Content-Type": file.type || "application/octet-stream",
    },
    body: file,
  });

  if (!response.ok) {
    throw new Error(
      `Direct S3 upload failed (${response.status}). Check S3 CORS policy and presigned URL expiration.`
    );
  }
}

export function createCheckIn(payload: CheckInCreateInput): Promise<CheckIn> {
  return apiRequest<CheckIn>("/api/checkins", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}
