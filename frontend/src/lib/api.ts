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

export interface UploadResponse {
  object_key: string;
  filename: string;
  content_type: string;
  size_bytes: number;
}

export interface DashboardSummary {
  total_assigned_households: number;
  total_completed_households: number;
  overall_completion_pct: number;
  active_areas: number;
  delayed_areas: string[];
  storage: string;
}

export interface HealthStatus {
  status: string;
  service: string;
  environment: string;
  storage: string;
  llm_provider?: string;
}

export interface CheckInSearchResponse {
  query: string;
  engine: "sqlite_fts5" | "sqlite_all";
  total: number;
  results: CheckIn[];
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
  provider_used: "gemini" | "mock_fallback";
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

export function searchCheckIns(query: string): Promise<CheckInSearchResponse> {
  const qs = encodeURIComponent(query);
  return apiRequest<CheckInSearchResponse>(`/api/search?q=${qs}`);
}

export function generateOperationsBrief(
  query: string
): Promise<OperationsBriefResponse> {
  return apiRequest<OperationsBriefResponse>("/api/agents/brief", {
    method: "POST",
    body: JSON.stringify({ query }),
  });
}

export async function uploadAttachment(
  assignmentId: string,
  file: File
): Promise<UploadResponse> {
  const formData = new FormData();
  formData.append("assignment_id", assignmentId);
  formData.append("file", file);

  const response = await fetch(`${API_BASE_URL}/api/uploads`, {
    method: "POST",
    body: formData,
  });

  if (!response.ok) {
    let detail = `File upload failed (${response.status})`;
    try {
      const errBody = (await response.json()) as { detail?: string };
      if (errBody?.detail) detail = errBody.detail;
    } catch {
      // keep status fallback
    }
    throw new Error(detail);
  }

  return response.json() as Promise<UploadResponse>;
}

export function getAttachmentUrl(objectKey: string): string {
  return `${API_BASE_URL}/api/uploads/file/${objectKey}`;
}

export function createCheckIn(payload: CheckInCreateInput): Promise<CheckIn> {
  return apiRequest<CheckIn>("/api/checkins", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}
