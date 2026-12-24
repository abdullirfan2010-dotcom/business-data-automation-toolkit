export type NavView = 'overview' | 'projects' | 'import' | 'workspace' | 'studio' | 'exceptions' | 'clean' | 'schemas' | 'runs';

export type DatasetKey = string;
export type DatasetScope = string;

export interface SlaCalibration {
  min_pass_rate_pct: number;
  actual_pass_rate_pct: number;
  sla_status: 'PASS' | 'BREACH';
}

export interface ProductivityEstimate {
  is_estimate: boolean;
  methodology_note: string;
  assumed_manual_seconds_per_row: number;
  estimated_manual_minutes: number;
  automated_seconds: number;
  estimated_time_saved_pct: number;
  estimated_speedup_factor: number;
}

export interface SummaryData {
  run_id: string;
  toolkit_version: string;
  timestamp_utc: string;
  input_file: string;
  input_sha256: string;
  config_sha256: string;
  file_format: string;
  encoding: string;
  schema: string;
  schema_version: string;
  processing_mode: string;
  chunk_size: number;
  chunks_processed: number;
  duration_ms: number;
  total_rows: number;
  passed_rows: number;
  failed_rows: number;
  total_errors: number;
  pass_rate_pct: number;
  quality_score_before_pct: number;
  quality_score_after_pct: number;
  sla_calibration: SlaCalibration;
  error_breakdown_by_code: Record<string, number>;
  error_breakdown_by_column: Record<string, number>;
  productivity_estimate: ProductivityEstimate;
  invariants_verified: {
    total_eq_passed_plus_failed: boolean;
  };
  output_files: {
    clean: string[];
    exceptions: string[];
    log: string | null;
  };
}

export interface ManifestData {
  manifest_version: string;
  run_id: string;
  toolkit_version: string;
  timestamp_utc: string;
  input_file: string;
  input_sha256: string;
  config_sha256: string;
  schema_name: string;
  schema_version: string;
  processing_mode: string;
  chunk_size: number;
  chunks_processed: number;
  total_rows: number;
  passed_rows: number;
  failed_rows: number;
  total_errors: number;
  sla_status: 'PASS' | 'BREACH';
  invariants_ok: boolean;
  artifacts: {
    clean: string[];
    exceptions: string[];
    summary_json: string;
    summary_md: string | null;
    html_report: string | null;
    log: string | null;
  };
}

export interface ExceptionRow {
  row_number: number;
  row_index: number;
  record_id: string;
  column: string;
  error_code: string;
  reason: string;
  original_value: string;
  raw_payload: Record<string, string>;
}

export interface DecoratedException extends ExceptionRow {
  datasetKey: DatasetKey;
  datasetLabel: string;
  uid: string;
}

export interface SchemaFieldConfig {
  name: string;
  type: string;
  required: boolean;
  min_value?: number;
  max_value?: number;
  allowed_values?: string[];
  uppercase_on_transform?: boolean;
  lowercase_on_transform?: boolean;
  default_if_missing?: string;
  reject_negative_as?: string;
}

export interface SchemaCrossCheck {
  kind: string;
  left: string;
  right: string;
  target: string;
  tolerance: number;
  error_code: string;
}

export interface SchemaDerivedField {
  name: string;
  kind: string;
  left?: string;
  right?: string;
  source?: string;
  length?: number;
}

export interface SchemaConfig {
  name: string;
  version: string;
  description: string;
  primary_key: string;
  fields: SchemaFieldConfig[];
  cross_field_checks: SchemaCrossCheck[];
  derived_fields: SchemaDerivedField[];
}

export type CleanRecord = Record<string, string | number | boolean | null>;

export interface DatasetBundle {
  key: DatasetKey;
  label: string;
  summary: SummaryData;
  manifest: ManifestData;
  schema: SchemaConfig;
  clean_rows: CleanRecord[];
  exceptions: ExceptionRow[];
}

export interface DashboardPayload {
  generated_at_utc: string;
  toolkit_version: string;
  datasets: DatasetBundle[];
}

export type DrawerSelection =
  | { kind: 'exception'; item: DecoratedException }
  | { kind: 'clean'; datasetKey: DatasetKey; datasetLabel: string; record: CleanRecord }
  | null;

export interface ToastItem {
  id: string;
  message: string;
  tone: 'success' | 'info' | 'warning';
}
