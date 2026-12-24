export interface ProjectMeta {
  project_id: string;
  name: string;
  tags: string[];
  description: string;
  subject: string;
  creator: string;
  source_files: string[];
  row_count: number;
  columns: string[];
  undo_count: number;
  redo_count: number;
  autosave_interval_seconds: number;
  created_at: string;
  updated_at: string;
}

export interface GridRowItem {
  row_index: number;
  data: Record<string, string>;
  starred: boolean;
  flagged: boolean;
}

export interface GridResponse {
  project_id: string;
  columns: string[];
  total_rows: number;
  unfiltered_rows: number;
  page: number;
  page_size: number;
  rows: GridRowItem[];
  facets: Record<string, Array<{ value: string; count: number }>>;
  undo_count: number;
  redo_count: number;
}

export interface PreviewResponse {
  files?: Array<{
    name: string;
    url?: string;
    format: string;
    encoding: string;
    row_count: number;
    archive_origin?: string | null;
  }>;
  worksheets?: Array<{ file: string; name: string; row_count: number }>;
  detected_format?: string;
  columns: string[];
  total_rows: number;
  preview_rows: Array<Record<string, string>>;
}

export interface SavedSqlConnection {
  id: string;
  name: string;
  engine: string;
  database: string;
  host?: string;
  port?: string;
  username?: string;
  saved_at: string;
}

export const API_BASE = 'http://127.0.0.1:8000';

async function apiJson<T>(url: string, init?: RequestInit): Promise<T> {
  let resp: Response;
  try {
    resp = await fetch(`${API_BASE}${url}`, init);
  } catch {
    throw new Error(
      'Backend API is not running. Start it with: python -m uvicorn datakit.api:app --port 8000'
    );
  }
  const data = await resp.json().catch(() => ({}));
  if (!resp.ok) {
    throw new Error(
      typeof data.detail === 'string' ? data.detail : `Request failed (HTTP ${resp.status})`
    );
  }
  return data as T;
}

export const api = {
  health: () => apiJson<{ status: string; version: string; autosave_interval_seconds: number }>('/api/health'),
  listProjects: (sortBy = 'updated_at', descending = true) =>
    apiJson<{ projects: ProjectMeta[] }>(`/api/projects?sort_by=${sortBy}&descending=${descending}`),
  previewFiles: (form: FormData) =>
    apiJson<PreviewResponse>('/api/projects/preview-files', { method: 'POST', body: form }),
  importFiles: (form: FormData) =>
    apiJson<{ project: ProjectMeta }>('/api/projects/import-files', { method: 'POST', body: form }),
  previewClipboard: (body: Record<string, unknown>) =>
    apiJson<PreviewResponse>('/api/projects/preview-clipboard', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }),
  importClipboard: (body: Record<string, unknown>) =>
    apiJson<{ project: ProjectMeta }>('/api/projects/import-clipboard', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }),
  previewUrls: (body: Record<string, unknown>) =>
    apiJson<PreviewResponse>('/api/projects/preview-urls', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }),
  importUrls: (body: Record<string, unknown>) =>
    apiJson<{ project: ProjectMeta }>('/api/projects/import-urls', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }),
  listSqlConnections: () => apiJson<{ connections: SavedSqlConnection[] }>('/api/sql/connections'),
  testSql: (body: Record<string, unknown>) =>
    apiJson<{ ok: boolean; tables: string[]; saved_connections?: SavedSqlConnection[] }>(
      '/api/sql/test',
      { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }
    ),
  querySql: (body: Record<string, unknown>) =>
    apiJson<PreviewResponse & { tables: string[] }>('/api/sql/query', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }),
  importSql: (body: Record<string, unknown>) =>
    apiJson<{ project: ProjectMeta }>('/api/sql/import', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }),
  getProjectGrid: (projectId: string, params: URLSearchParams) =>
    apiJson<GridResponse>(`/api/projects/${projectId}/grid?${params.toString()}`),
  renameProject: (projectId: string, name: string, tags?: string[]) =>
    apiJson<{ meta: ProjectMeta }>(`/api/projects/${projectId}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name, tags }),
    }),
  deleteProject: (projectId: string) =>
    apiJson<{ deleted: boolean }>(`/api/projects/${projectId}`, { method: 'DELETE' }),
  editCell: (projectId: string, row_index: number, column: string, value: string) =>
    apiJson<{ changed: boolean; undo_count: number; redo_count: number }>(
      `/api/projects/${projectId}/cell`,
      { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ row_index, column, value }) }
    ),
  toggleFlag: (projectId: string, row_index: number, field: 'starred' | 'flagged', value: boolean) =>
    apiJson<{ changed: boolean; undo_count: number; redo_count: number }>(
      `/api/projects/${projectId}/flag`,
      { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ row_index, field, value }) }
    ),
  transformColumn: (projectId: string, column: string, mode: string) =>
    apiJson<{ changed: boolean; affected_rows: number; undo_count: number; redo_count: number }>(
      `/api/projects/${projectId}/transform`,
      { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ column, mode }) }
    ),
  undo: (projectId: string) =>
    apiJson<{ ok: boolean; undo_count: number; redo_count: number }>(
      `/api/projects/${projectId}/undo`,
      { method: 'POST' }
    ),
  redo: (projectId: string) =>
    apiJson<{ ok: boolean; undo_count: number; redo_count: number }>(
      `/api/projects/${projectId}/redo`,
      { method: 'POST' }
    ),
  importArchive: (file: File) => {
    const form = new FormData();
    form.append('file', file);
    return apiJson<{ project: ProjectMeta }>('/api/projects/import-archive', {
      method: 'POST',
      body: form,
    });
  },
  exportUrl: (projectId: string, fmt: 'csv' | 'json') => `${API_BASE}/api/projects/${projectId}/export?fmt=${fmt}`,
  archiveUrl: (projectId: string) => `${API_BASE}/api/projects/${projectId}/archive`,

  // Data Studio endpoints
  studioOverview: (projectId: string) =>
    apiJson<StudioOverviewResponse>(`/api/studio/projects/${projectId}/overview`),
  studioAddFiles: (projectId: string, files: File[]) => {
    const form = new FormData();
    files.forEach((f) => form.append('files', f));
    return apiJson<{ added: Array<{ file_id: string; file_name: string }> }>(
      `/api/studio/projects/${projectId}/files`,
      { method: 'POST', body: form }
    );
  },
  studioFileDetail: (projectId: string, fileId: string) =>
    apiJson<StudioFileDetailResponse>(`/api/studio/projects/${projectId}/files/${fileId}`),
  studioPreviewClean: (projectId: string, fileId: string, body: StudioCleanRequest) =>
    apiJson<StudioCleanPlanResponse>(
      `/api/studio/projects/${projectId}/files/${fileId}/preview-clean`,
      { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }
    ),
  studioApplyClean: (projectId: string, fileId: string, body: StudioCleanRequest) =>
    apiJson<{ meta: Record<string, unknown>; diff: StudioDiffSummary }>(
      `/api/studio/projects/${projectId}/files/${fileId}/apply-clean`,
      { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }
    ),
  studioResetFile: (projectId: string, fileId: string) =>
    apiJson<{ meta: Record<string, unknown> }>(
      `/api/studio/projects/${projectId}/files/${fileId}/reset`,
      { method: 'POST' }
    ),
  studioApplyRuleSet: (projectId: string, fileId: string, rule_set_id: string | null) =>
    apiJson<{ meta: Record<string, unknown> }>(
      `/api/studio/projects/${projectId}/files/${fileId}/apply-ruleset`,
      { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ rule_set_id }) }
    ),
  studioExportUrl: (projectId: string, fileId: string, artifact: string, fmt: 'csv' | 'json') =>
    `${API_BASE}/api/studio/projects/${projectId}/files/${fileId}/export?artifact=${artifact}&fmt=${fmt}`,
  studioListRules: () => apiJson<{ rule_sets: StudioRuleSet[] }>('/api/studio/rules'),
  studioSaveRule: (body: { id?: string; name: string; description: string; rules: StudioRuleItem[] }) =>
    apiJson<{ rule_set: StudioRuleSet }>('/api/studio/rules', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }),
  studioDeleteRule: (ruleSetId: string) =>
    apiJson<{ deleted: boolean }>(`/api/studio/rules/${ruleSetId}`, { method: 'DELETE' }),
};

export interface StudioFileSummary {
  file_id: string;
  file_name: string;
  file_format: string;
  encoding: string;
  total_rows: number;
  original_rows: number;
  total_columns: number;
  passed_rows: number;
  failed_rows: number;
  warning_rows: number;
  needs_review_rows: number;
  fixed_rows: number;
  removed_duplicates: number;
  unresolved_issues: number;
  validation_success_pct: number;
  processing_status: string;
  applied_rule_set_id: string | null;
  last_cleaned_at: string | null;
}

export interface StudioOverviewResponse {
  project: ProjectMeta;
  overview: {
    total_files: number;
    total_rows: number;
    total_columns: number;
    total_passed_rows: number;
    total_failed_rows: number;
    total_warning_rows: number;
    total_needs_review_rows: number;
    total_fixed_rows: number;
    total_unresolved_issues: number;
    overall_status: string;
    validation_success_pct: number;
  };
  files: StudioFileSummary[];
}

export interface StudioRuleItem {
  column: string;
  rule: string;
  value?: string | null;
}

export interface StudioRuleSet {
  id: string;
  name: string;
  description: string;
  rules: StudioRuleItem[];
  updated_at: string;
}

export interface StudioValidationIssue {
  file: string;
  row: number;
  row_index: number;
  column: string;
  actual_value: string;
  error_type: string;
  severity: 'error' | 'warning' | 'needs_review';
  explanation: string;
  suggested_fix: string;
  raw_payload: Record<string, string>;
}

export interface StudioCleanRequest {
  trim_whitespace: boolean;
  standardize_text: boolean;
  standardize_dates: boolean;
  convert_numeric: boolean;
  duplicate_strategy: 'keep_first' | 'keep_last' | 'manual_review';
  default_values: Record<string, string>;
  rule_set_id?: string | null;
}

export interface StudioDiffSummary {
  rows_before: number;
  rows_after: number;
  affected_rows: number;
  changed_values_count: number;
  removed_duplicates_count: number;
  issues_before: number;
  issues_after: number;
  issues_resolved: number;
  remaining_errors_count: number;
  operations_applied: string[];
  changed_cells_preview: Array<{ row: number; row_index: number; column: string; before: string; after: string }>;
  removed_duplicates_preview: Array<{ row: number; row_index: number; data: Record<string, string> }>;
  timestamp_utc: string;
}

export interface StudioCleanPlanResponse extends StudioDiffSummary {
  file: string;
  remaining_errors: StudioValidationIssue[];
  before_summary: Record<string, number | string | boolean>;
  after_summary: Record<string, number | string | boolean>;
}

export interface StudioFileDetailResponse {
  meta: {
    file_id: string;
    file_name: string;
    file_format: string;
    encoding: string;
    columns: string[];
    original_row_count: number;
    working_row_count: number;
    fixed_rows: number;
    removed_duplicates: number;
    applied_rule_set_id: string | null;
    last_cleaned_at: string | null;
  };
  applied_rule_set: StudioRuleSet | null;
  profile: {
    file: string;
    total_rows: number;
    total_columns: number;
    primary_key_guess: string | null;
    missing_values: number;
    empty_cells: number;
    duplicate_records: number;
    incorrect_formats: number;
    suspicious_values: number;
    inconsistent_text_formatting: number;
    overall_health: string;
    columns: Array<{
      column: string;
      inferred_type: string;
      missing_values: number;
      empty_cells: number;
      unique_values: number;
      incorrect_formats: number;
      suspicious_values: number;
      inconsistent_text: number;
      status: string;
      sample_values: string[];
    }>;
  };
  validation: {
    summary: {
      total_records: number;
      valid_records: number;
      invalid_records: number;
      warning_records: number;
      needs_review_records: number;
      total_errors: number;
      total_issues: number;
      validation_success_pct: number;
      overall_status: string;
      invariants_ok: boolean;
    };
    errors: StudioValidationIssue[];
    unresolved_errors: StudioValidationIssue[];
    invalid_rows: Array<{ file: string; row: number; status: string; error_count: number; reasons: string; raw_payload: Record<string, string> }>;
    missing_data: Array<{ file: string; row: number; column: string; actual_value: string; reason: string; raw_payload: Record<string, string> }>;
    duplicate_rows: Array<{ file: string; row: number; matches_row: number; reason: string; raw_payload: Record<string, string> }>;
  };
  comparison: {
    original_rows_sample: Array<Record<string, string>>;
    working_rows_sample: Array<Record<string, string>>;
    original_columns: string[];
    working_columns: string[];
    total_rows_before: number;
    total_rows_after: number;
    last_diff: StudioDiffSummary | null;
  };
  changelog: Array<{
    run_id: string;
    timestamp_utc: string;
    file: string;
    action: string;
    rows_before: number;
    rows_after: number;
    changed_values: number;
    removed_duplicates: number;
    remaining_errors: number;
    operations: string[];
  }>;
}
