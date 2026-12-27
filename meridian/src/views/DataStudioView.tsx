import { useCallback, useEffect, useRef, useState } from 'react';
import {
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  Clock,
  Download,
  Eye,
  FilePlus2,
  FileSpreadsheet,
  GitCompare,
  History,
  Plus,
  RotateCcw,
  ShieldCheck,
  Sparkles,
  Trash2,
} from 'lucide-react';
import {
  api,
  type StudioCleanPlanResponse,
  type StudioFileDetailResponse,
  type StudioOverviewResponse,
  type StudioRuleItem,
  type StudioRuleSet,
} from '../utils/api';
import { formatNumber, formatTimestamp } from '../utils/format';

interface DataStudioViewProps {
  projectId: string;
  onBack: () => void;
  onOpenGrid: (projectId: string) => void;
  onNotify: (msg: string, tone?: 'success' | 'info' | 'warning') => void;
  onDataChanged: () => void;
}

type FileTab = 'profile' | 'validation' | 'clean' | 'compare' | 'problems' | 'exports' | 'history';
type ProblemBucket = 'invalid' | 'missing' | 'duplicates' | 'unresolved';

function StatusChip({ status }: { status: string }) {
  const s = status.toLowerCase();
  let color = '#A5A3B2';
  let Icon = Clock;
  if (s === 'passed' || s === 'healthy') {
    color = '#6EE7B7';
    Icon = CheckCircle2;
  } else if (s === 'failed' || s === 'needs cleaning') {
    color = '#FCA5A5';
    Icon = AlertTriangle;
  } else if (s === 'warning') {
    color = '#FCD34D';
    Icon = AlertTriangle;
  } else if (s === 'needs review') {
    color = '#9B8AFB';
    Icon = Eye;
  }
  return (
    <span className="inline-flex items-center gap-1.5 text-[12.5px] font-medium whitespace-nowrap" style={{ color }}>
      <Icon className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
      {status}
    </span>
  );
}

const EXPORT_OPTIONS = [
  { key: 'cleaned', title: 'Cleaned Dataset', desc: 'Corrected working copy records' },
  { key: 'invalid', title: 'Invalid Records', desc: 'Rows failing validation or needing review' },
  { key: 'errors', title: 'Error Report', desc: 'Detailed 7-field issue breakdown' },
  { key: 'duplicates', title: 'Duplicate Records', desc: 'Identified duplicate rows & matches' },
  { key: 'missing', title: 'Missing Data Report', desc: 'Required/blank cells needing input' },
  { key: 'summary', title: 'Processing Summary', desc: 'Complete stats & status counts' },
  { key: 'changelog', title: 'Change Log', desc: 'Cleaning operations & export history' },
];

export function DataStudioView({
  projectId,
  onBack,
  onOpenGrid,
  onNotify,
  onDataChanged,
}: DataStudioViewProps) {
  const [overview, setOverview] = useState<StudioOverviewResponse | null>(null);
  const [selectedFileId, setSelectedFileId] = useState<string | null>(null);
  const [detail, setDetail] = useState<StudioFileDetailResponse | null>(null);
  const [tab, setTab] = useState<FileTab>('profile');
  const [bucket, setBucket] = useState<ProblemBucket>('invalid');
  const [ruleSets, setRuleSets] = useState<StudioRuleSet[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Cleaning controls & preview state
  const [trimWs, setTrimWs] = useState(true);
  const [stdText, setStdText] = useState(true);
  const [stdDates, setStdDates] = useState(true);
  const [convNum, setConvNum] = useState(true);
  const [dupStrategy, setDupStrategy] = useState<'keep_first' | 'keep_last' | 'manual_review'>('keep_first');
  const [defaults, setDefaults] = useState<Record<string, string>>({});
  const [previewPlan, setPreviewPlan] = useState<StudioCleanPlanResponse | null>(null);

  // Custom rule set creator
  const [newRuleName, setNewRuleName] = useState('');
  const [newRuleDesc, setNewRuleDesc] = useState('');
  const [newRules, setNewRules] = useState<StudioRuleItem[]>([
    { column: '', rule: 'required', value: '' },
  ]);

  const addFileInputRef = useRef<HTMLInputElement>(null);

  const loadOverview = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [ov, rs] = await Promise.all([
        api.studioOverview(projectId),
        api.studioListRules(),
      ]);
      setOverview(ov);
      setRuleSets(rs.rule_sets);
      setSelectedFileId((prev) =>
        prev && ov.files.some((f) => f.file_id === prev) ? prev : (ov.files[0]?.file_id ?? null)
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load Studio overview');
    } finally {
      setLoading(false);
    }
  }, [projectId]);

  const loadDetail = useCallback(
    async (fileId: string) => {
      setError(null);
      try {
        const res = await api.studioFileDetail(projectId, fileId);
        setDetail(res);
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Failed to load file details');
      }
    },
    [projectId]
  );

  useEffect(() => {
    void loadOverview();
  }, [loadOverview]);

  useEffect(() => {
    if (selectedFileId) {
      setPreviewPlan(null);
      void loadDetail(selectedFileId);
    }
  }, [selectedFileId, loadDetail]);

  const handleAddFiles = async (fileList: FileList) => {
    const arr = Array.from(fileList);
    if (arr.length === 0) return;
    setBusy(true);
    try {
      const res = await api.studioAddFiles(projectId, arr);
      onNotify(`Added ${res.added.length} file(s) safely (originals preserved).`, 'success');
      await loadOverview();
      if (res.added[0]) setSelectedFileId(res.added[0].file_id);
      onDataChanged();
    } catch (err) {
      onNotify(err instanceof Error ? err.message : 'Add files failed', 'warning');
    } finally {
      setBusy(false);
    }
  };

  const buildCleanBody = () => ({
    trim_whitespace: trimWs,
    standardize_text: stdText,
    standardize_dates: stdDates,
    convert_numeric: convNum,
    duplicate_strategy: dupStrategy,
    default_values: Object.fromEntries(
      Object.entries(defaults).filter(([, v]) => v.trim() !== '')
    ),
  });

  const handlePreviewClean = async () => {
    if (!selectedFileId) return;
    setBusy(true);
    try {
      const plan = await api.studioPreviewClean(projectId, selectedFileId, buildCleanBody());
      setPreviewPlan(plan);
      onNotify(
        `Preview ready: ${plan.changed_values_count} value change(s), ${plan.removed_duplicates_count} duplicate(s) to remove.`,
        'info'
      );
    } catch (err) {
      onNotify(err instanceof Error ? err.message : 'Preview failed', 'warning');
    } finally {
      setBusy(false);
    }
  };

  const handleApplyClean = async () => {
    if (!selectedFileId) return;
    setBusy(true);
    try {
      const res = await api.studioApplyClean(projectId, selectedFileId, buildCleanBody());
      setPreviewPlan(null);
      onNotify(
        `Applied to working copy: ${res.diff.changed_values_count} fix(es), ${res.diff.removed_duplicates_count} dupe(s) removed.`,
        'success'
      );
      await Promise.all([loadOverview(), loadDetail(selectedFileId)]);
      setTab('compare');
      onDataChanged();
    } catch (err) {
      onNotify(err instanceof Error ? err.message : 'Apply failed', 'warning');
    } finally {
      setBusy(false);
    }
  };

  const handleReset = async () => {
    if (!selectedFileId || !detail) return;
    const ok = window.confirm(
      `Restore working copy of "${detail.meta.file_name}" back to the untouched original file?`
    );
    if (!ok) return;
    setBusy(true);
    try {
      await api.studioResetFile(projectId, selectedFileId);
      setPreviewPlan(null);
      onNotify('Working copy reset from untouched original file.', 'info');
      await Promise.all([loadOverview(), loadDetail(selectedFileId)]);
      onDataChanged();
    } catch (err) {
      onNotify(err instanceof Error ? err.message : 'Reset failed', 'warning');
    } finally {
      setBusy(false);
    }
  };

  const handleSelectRuleSet = async (ruleSetId: string) => {
    if (!selectedFileId) return;
    try {
      await api.studioApplyRuleSet(projectId, selectedFileId, ruleSetId || null);
      onNotify(ruleSetId ? 'Applied custom rule set & re-validated.' : 'Cleared custom rule set.', 'success');
      await Promise.all([loadOverview(), loadDetail(selectedFileId)]);
    } catch (err) {
      onNotify(err instanceof Error ? err.message : 'Failed to apply rules', 'warning');
    }
  };

  const handleSaveRuleSet = async () => {
    const cleanRules = newRules.filter((r) => r.column.trim() !== '');
    if (!newRuleName.trim() || cleanRules.length === 0) {
      onNotify('Provide a rule set name and at least one column rule.', 'warning');
      return;
    }
    try {
      const res = await api.studioSaveRule({
        name: newRuleName.trim(),
        description: newRuleDesc.trim(),
        rules: cleanRules,
      });
      setNewRuleName('');
      setNewRuleDesc('');
      setNewRules([{ column: detail?.meta.columns[0] ?? '', rule: 'required', value: '' }]);
      const rs = await api.studioListRules();
      setRuleSets(rs.rule_sets);
      if (selectedFileId) {
        await api.studioApplyRuleSet(projectId, selectedFileId, res.rule_set.id);
        await Promise.all([loadOverview(), loadDetail(selectedFileId)]);
      }
      onNotify(`Saved & applied reusable rule set "${res.rule_set.name}".`, 'success');
    } catch (err) {
      onNotify(err instanceof Error ? err.message : 'Failed to save rule set', 'warning');
    }
  };

  const handleDeleteRuleSet = async (id: string) => {
    try {
      await api.studioDeleteRule(id);
      const rs = await api.studioListRules();
      setRuleSets(rs.rule_sets);
      onNotify('Deleted custom rule set.', 'info');
      if (selectedFileId) await loadDetail(selectedFileId);
    } catch (err) {
      onNotify(err instanceof Error ? err.message : 'Delete failed', 'warning');
    }
  };

  if (loading && !overview) {
    return (
      <div className="space-y-4">
        <div className="skeleton h-10 w-64" />
        <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
          {[1, 2, 3, 4].map((i) => <div key={i} className="skeleton h-24 w-full" />)}
        </div>
        <div className="skeleton h-72 w-full" />
      </div>
    );
  }

  return (
    <div className="animate-view-in space-y-6">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={onBack}
            className="inline-flex items-center gap-1.5 rounded-lg border border-[#363741] bg-[#24252D] px-3 py-1.5 text-[12.5px] font-medium text-[#F4F3F8] hover:border-[#4A4B59]"
          >
            <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
            Projects
          </button>
          <div>
            <h2 className="text-[20px] font-semibold tracking-[-0.02em] text-[#F4F3F8]">
              {overview?.project.name ?? 'Project Studio'}
            </h2>
            <p className="font-num text-[12px] text-[#A5A3B2]">
              {projectId} · Original files untouched · Working copy isolation enabled
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <input
            ref={addFileInputRef}
            type="file"
            multiple
            className="hidden"
            onChange={(e) => {
              if (e.target.files) void handleAddFiles(e.target.files);
              e.target.value = '';
            }}
          />
          <button
            type="button"
            disabled={busy}
            onClick={() => addFileInputRef.current?.click()}
            className="inline-flex items-center gap-1.5 rounded-lg border border-[#363741] bg-[#24252D] px-3.5 py-2 text-[12.5px] font-medium text-[#F4F3F8] hover:border-[#4A4B59]"
          >
            <FilePlus2 className="h-3.5 w-3.5 text-[#9B8AFB]" aria-hidden="true" />
            Add Files
          </button>
          <button
            type="button"
            onClick={() => onOpenGrid(projectId)}
            className="inline-flex items-center gap-1.5 rounded-lg border border-[#363741] bg-[#24252D] px-3.5 py-2 text-[12.5px] font-medium text-[#F4F3F8] hover:border-[#4A4B59]"
          >
            <FileSpreadsheet className="h-3.5 w-3.5 text-[#6EE7B7]" aria-hidden="true" />
            Open Refinement Grid
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-lg border border-[#FCA5A5]/40 bg-[#FCA5A5]/10 px-4 py-3 text-[13px] text-[#FCA5A5]">
          {error}
        </div>
      )}

      {/* Combined Project Overview */}
      {overview && (
        <section className="space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="text-[13px] font-semibold tracking-[0.04em] text-[#A5A3B2] uppercase">
              Combined Project Overview (All Imported Files)
            </h3>
            <StatusChip status={overview.overview.overall_status} />
          </div>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-7">
            {[
              { label: 'Files', value: overview.overview.total_files, color: '#F4F3F8' },
              { label: 'Total Rows', value: overview.overview.total_rows, color: '#F4F3F8' },
              { label: 'Columns', value: overview.overview.total_columns, color: '#9B8AFB' },
              { label: 'Passed', value: overview.overview.total_passed_rows, color: '#6EE7B7' },
              { label: 'Failed', value: overview.overview.total_failed_rows, color: '#FCA5A5' },
              { label: 'Warnings', value: overview.overview.total_warning_rows, color: '#FCD34D' },
              { label: 'Needs Review', value: overview.overview.total_needs_review_rows, color: '#9B8AFB' },
            ].map((k) => (
              <div key={k.label} className="surface-card rounded-lg px-4 py-3">
                <p className="text-[11px] font-medium text-[#A5A3B2] uppercase">{k.label}</p>
                <p className="font-num mt-1 text-[20px] font-semibold" style={{ color: k.color }}>
                  {formatNumber(k.value)}
                </p>
              </div>
            ))}
          </div>
        </section>
      )}

      {/* Separate Imported Files List (File-wise Results) */}
      {overview && (
        <section className="surface-card rounded-xl">
          <div className="border-b border-[#363741] px-5 py-3.5">
            <h3 className="text-[14.5px] font-semibold text-[#F4F3F8]">
              Imported Files — Select a File for Individual Results
            </h3>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[780px] border-collapse text-left">
              <thead>
                <tr className="border-b border-[#363741] text-[11px] font-semibold tracking-[0.04em] text-[#A5A3B2] uppercase">
                  <th className="px-5 py-2.5">File Name</th>
                  <th className="px-3 py-2.5 text-right">Rows</th>
                  <th className="px-3 py-2.5 text-right">Passed</th>
                  <th className="px-3 py-2.5 text-right">Failed</th>
                  <th className="px-3 py-2.5 text-right">Warnings</th>
                  <th className="px-3 py-2.5 text-right">Fixed</th>
                  <th className="px-3 py-2.5 text-right">Unresolved</th>
                  <th className="px-5 py-2.5">Status</th>
                </tr>
              </thead>
              <tbody>
                {overview.files.map((f) => {
                  const active = f.file_id === selectedFileId;
                  return (
                    <tr
                      key={f.file_id}
                      onClick={() => setSelectedFileId(f.file_id)}
                      className={`cursor-pointer border-b border-[#363741] transition-colors last:border-b-0 ${
                        active ? 'bg-[#2C2D36]' : 'hover:bg-[#2C2D36]/50'
                      }`}
                    >
                      <td className="px-5 py-3">
                        <span className="font-num text-[13px] font-medium text-[#F4F3F8]">
                          {f.file_name}
                        </span>
                        <span className="font-num ml-2 text-[11px] text-[#A5A3B2]">
                          {f.file_format.toUpperCase()}
                        </span>
                      </td>
                      <td className="font-num px-3 py-3 text-right text-[12.5px] text-[#F4F3F8]">{f.total_rows}</td>
                      <td className="font-num px-3 py-3 text-right text-[12.5px] text-[#6EE7B7]">{f.passed_rows}</td>
                      <td className="font-num px-3 py-3 text-right text-[12.5px] text-[#FCA5A5]">{f.failed_rows}</td>
                      <td className="font-num px-3 py-3 text-right text-[12.5px] text-[#FCD34D]">{f.warning_rows}</td>
                      <td className="font-num px-3 py-3 text-right text-[12.5px] text-[#9B8AFB]">{f.fixed_rows}</td>
                      <td className="font-num px-3 py-3 text-right text-[12.5px] text-[#F4F3F8]">{f.unresolved_issues}</td>
                      <td className="px-5 py-3"><StatusChip status={f.processing_status} /></td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {/* Selected File Workspace */}
      {detail && (
        <section className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div
              className="inline-flex flex-wrap gap-1 rounded-lg border border-[#363741] bg-[#1D1E25] p-1"
              role="tablist"
              aria-label="File analysis tabs"
            >
              {(
                [
                  { id: 'profile', label: 'Data Profiling' },
                  { id: 'validation', label: 'Validation & Rules' },
                  { id: 'clean', label: 'Clean & Preview' },
                  { id: 'compare', label: 'Before vs After' },
                  { id: 'problems', label: 'Problem Data' },
                  { id: 'exports', label: 'Downloads (7)' },
                  { id: 'history', label: 'Change Log' },
                ] as Array<{ id: FileTab; label: string }>
              ).map((item) => (
                <button
                  key={item.id}
                  type="button"
                  role="tab"
                  aria-selected={tab === item.id}
                  onClick={() => setTab(item.id)}
                  className={`rounded-md px-3 py-1.5 text-[12.5px] font-medium transition-colors ${
                    tab === item.id
                      ? 'bg-[#2C2D36] text-[#F4F3F8]'
                      : 'text-[#A5A3B2] hover:text-[#F4F3F8]'
                  }`}
                >
                  {item.label}
                </button>
              ))}
            </div>

            <button
              type="button"
              onClick={() => void handleReset()}
              className="inline-flex items-center gap-1.5 rounded-lg border border-[#363741] bg-[#24252D] px-3 py-1.5 text-[12px] font-medium text-[#A5A3B2] hover:border-[#4A4B59] hover:text-[#F4F3F8]"
              title="Original file is never modified; restore working copy anytime"
            >
              <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
              Reset to Original
            </button>
          </div>

          {/* TAB: DATA PROFILING */}
          {tab === 'profile' && (
            <div className="space-y-4">
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
                {[
                  { label: 'Missing Values', v: detail.profile.missing_values, c: detail.profile.missing_values > 0 ? '#FCD34D' : '#6EE7B7' },
                  { label: 'Empty Cells', v: detail.profile.empty_cells, c: detail.profile.empty_cells > 0 ? '#FCD34D' : '#6EE7B7' },
                  { label: 'Duplicate Records', v: detail.profile.duplicate_records, c: detail.profile.duplicate_records > 0 ? '#FCA5A5' : '#6EE7B7' },
                  { label: 'Incorrect Formats', v: detail.profile.incorrect_formats, c: detail.profile.incorrect_formats > 0 ? '#FCA5A5' : '#6EE7B7' },
                  { label: 'Suspicious Values', v: detail.profile.suspicious_values, c: detail.profile.suspicious_values > 0 ? '#FCD34D' : '#6EE7B7' },
                  { label: 'Inconsistent Text', v: detail.profile.inconsistent_text_formatting, c: detail.profile.inconsistent_text_formatting > 0 ? '#9B8AFB' : '#6EE7B7' },
                ].map((m) => (
                  <div key={m.label} className="surface-card rounded-lg p-3.5">
                    <p className="text-[11px] text-[#A5A3B2] uppercase">{m.label}</p>
                    <p className="font-num mt-1 text-[20px] font-semibold" style={{ color: m.c }}>
                      {m.v}
                    </p>
                  </div>
                ))}
              </div>

              <div className="surface-card rounded-xl">
                <div className="border-b border-[#363741] px-5 py-3.5">
                  <h4 className="text-[14px] font-semibold text-[#F4F3F8]">
                    Column Profile — <span className="font-num text-[#9B8AFB]">{detail.profile.file}</span>
                  </h4>
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[780px] border-collapse text-left">
                    <thead>
                      <tr className="border-b border-[#363741] text-[11px] font-semibold text-[#A5A3B2] uppercase">
                        <th className="px-5 py-2.5">Column</th>
                        <th className="px-3 py-2.5">Type</th>
                        <th className="px-3 py-2.5 text-right">Unique</th>
                        <th className="px-3 py-2.5 text-right">Missing</th>
                        <th className="px-3 py-2.5 text-right">Bad Fmt</th>
                        <th className="px-3 py-2.5 text-right">Suspicious</th>
                        <th className="px-3 py-2.5 text-right">Text Issues</th>
                        <th className="px-5 py-2.5">Health</th>
                      </tr>
                    </thead>
                    <tbody>
                      {detail.profile.columns.map((c) => (
                        <tr key={c.column} className="border-b border-[#363741] last:border-b-0">
                          <td className="font-num px-5 py-3 text-[12.5px] font-medium text-[#F4F3F8]">{c.column}</td>
                          <td className="font-num px-3 py-3 text-[12px] text-[#9B8AFB]">{c.inferred_type}</td>
                          <td className="font-num px-3 py-3 text-right text-[12.5px] text-[#F4F3F8]">{c.unique_values}</td>
                          <td className="font-num px-3 py-3 text-right text-[12.5px] text-[#A5A3B2]">{c.missing_values}</td>
                          <td className="font-num px-3 py-3 text-right text-[12.5px] text-[#FCA5A5]">{c.incorrect_formats}</td>
                          <td className="font-num px-3 py-3 text-right text-[12.5px] text-[#FCD34D]">{c.suspicious_values}</td>
                          <td className="font-num px-3 py-3 text-right text-[12.5px] text-[#9B8AFB]">{c.inconsistent_text}</td>
                          <td className="px-5 py-3"><StatusChip status={c.status} /></td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>
          )}

          {/* TAB: VALIDATION & CUSTOM RULES */}
          {tab === 'validation' && (
            <div className="space-y-4">
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
                {[
                  { label: 'Total Records', v: detail.validation.summary.total_records, c: '#F4F3F8' },
                  { label: 'Passed', v: detail.validation.summary.valid_records, c: '#6EE7B7' },
                  { label: 'Failed Rows', v: detail.validation.summary.invalid_records, c: '#FCA5A5' },
                  { label: 'Warnings', v: detail.validation.summary.warning_records, c: '#FCD34D' },
                  { label: 'Total Errors', v: detail.validation.summary.total_errors, c: '#FCA5A5' },
                  { label: 'Success %', v: `${detail.validation.summary.validation_success_pct}%`, c: '#9B8AFB' },
                ].map((k) => (
                  <div key={k.label} className="surface-card rounded-lg p-3.5">
                    <p className="text-[11px] text-[#A5A3B2] uppercase">{k.label}</p>
                    <p className="font-num mt-1 text-[20px] font-semibold" style={{ color: k.c }}>{k.v}</p>
                  </div>
                ))}
              </div>

              {/* Reusable Custom Rules Selector + Builder */}
              <div className="surface-card rounded-xl p-5">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <h4 className="flex items-center gap-2 text-[14.5px] font-semibold text-[#F4F3F8]">
                      <ShieldCheck className="h-4 w-4 text-[#9B8AFB]" aria-hidden="true" />
                      Custom Validation Rules (Reusable)
                    </h4>
                    <p className="mt-0.5 text-[12px] text-[#A5A3B2]">
                      Attach saved rule sets across any project file.
                    </p>
                  </div>
                  <select
                    value={detail.meta.applied_rule_set_id ?? ''}
                    onChange={(e) => void handleSelectRuleSet(e.target.value)}
                    className="rounded-lg border border-[#363741] bg-[#1D1E25] px-3 py-1.5 text-[12.5px] text-[#F4F3F8]"
                  >
                    <option value="">Built-in Heuristic Rules Only</option>
                    {ruleSets.map((rs) => (
                      <option key={rs.id} value={rs.id}>
                        {rs.name} ({rs.rules.length} {rs.rules.length === 1 ? 'rule' : 'rules'})
                      </option>
                    ))}
                  </select>
                </div>

                {ruleSets.length > 0 && (
                  <div className="mt-3 flex flex-wrap gap-2">
                    {ruleSets.map((rs) => (
                      <span
                        key={rs.id}
                        className="inline-flex items-center gap-2 rounded-md border border-[#363741] bg-[#1D1E25] px-2.5 py-1 text-[12px] text-[#F4F3F8]"
                      >
                        {rs.name}
                        <button
                          type="button"
                          onClick={() => void handleDeleteRuleSet(rs.id)}
                          aria-label={`Delete ${rs.name}`}
                          className="text-[#A5A3B2] hover:text-[#FCA5A5]"
                        >
                          <Trash2 className="h-3 w-3" />
                        </button>
                      </span>
                    ))}
                  </div>
                )}

                <div className="mt-4 space-y-2.5 border-t border-[#363741] pt-4">
                  <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                    <input
                      type="text"
                      value={newRuleName}
                      onChange={(e) => setNewRuleName(e.target.value)}
                      placeholder="New rule set name (e.g., Strict Pricing)"
                      className="rounded-lg border border-[#363741] bg-[#1D1E25] px-3 py-1.5 text-[12.5px] text-[#F4F3F8]"
                    />
                    <input
                      type="text"
                      value={newRuleDesc}
                      onChange={(e) => setNewRuleDesc(e.target.value)}
                      placeholder="Short description"
                      className="rounded-lg border border-[#363741] bg-[#1D1E25] px-3 py-1.5 text-[12.5px] text-[#F4F3F8]"
                    />
                  </div>
                  {newRules.map((r, idx) => (
                    <div key={idx} className="grid grid-cols-1 gap-2 sm:grid-cols-12">
                      <select
                        value={r.column}
                        onChange={(e) =>
                          setNewRules((prev) => prev.map((it, i) => (i === idx ? { ...it, column: e.target.value } : it)))
                        }
                        className="font-num rounded-lg border border-[#363741] bg-[#1D1E25] px-2.5 py-1.5 text-[12px] text-[#F4F3F8] sm:col-span-4"
                      >
                        <option value="">Select column...</option>
                        {detail.meta.columns.map((c) => <option key={c} value={c}>{c}</option>)}
                      </select>
                      <select
                        value={r.rule}
                        onChange={(e) =>
                          setNewRules((prev) => prev.map((it, i) => (i === idx ? { ...it, rule: e.target.value } : it)))
                        }
                        className="rounded-lg border border-[#363741] bg-[#1D1E25] px-2.5 py-1.5 text-[12px] text-[#F4F3F8] sm:col-span-4"
                      >
                        <option value="required">Required (non-empty)</option>
                        <option value="email">Valid Email</option>
                        <option value="phone">Valid Phone</option>
                        <option value="numeric">Must be Numeric</option>
                        <option value="gt_zero">Greater than 0</option>
                        <option value="min_value">Min Value (&gt;=)</option>
                        <option value="max_value">Max Value (&lt;=)</option>
                        <option value="enum">Allowed Values (comma-sep)</option>
                        <option value="regex">Regex Pattern</option>
                      </select>
                      <input
                        type="text"
                        value={r.value ?? ''}
                        onChange={(e) =>
                          setNewRules((prev) => prev.map((it, i) => (i === idx ? { ...it, value: e.target.value } : it)))
                        }
                        placeholder="Value (if needed)"
                        className="font-num rounded-lg border border-[#363741] bg-[#1D1E25] px-2.5 py-1.5 text-[12px] text-[#F4F3F8] sm:col-span-4"
                      />
                    </div>
                  ))}
                  <div className="flex items-center gap-2 pt-1">
                    <button
                      type="button"
                      onClick={() => setNewRules((prev) => [...prev, { column: '', rule: 'required', value: '' }])}
                      className="inline-flex items-center gap-1 rounded-lg border border-[#363741] bg-[#1D1E25] px-3 py-1.5 text-[12px] text-[#F4F3F8]"
                    >
                      <Plus className="h-3.5 w-3.5" /> Add Rule
                    </button>
                    <button
                      type="button"
                      onClick={() => void handleSaveRuleSet()}
                      className="rounded-lg bg-[#9B8AFB] px-3.5 py-1.5 text-[12px] font-medium text-[#17181D] hover:bg-[#ABA0FC]"
                    >
                      Save &amp; Apply Rule Set
                    </button>
                  </div>
                </div>
              </div>

              {/* 7-Field Detailed Error Table */}
              <div className="surface-card rounded-xl">
                <div className="border-b border-[#363741] px-5 py-3.5">
                  <h4 className="text-[14px] font-semibold text-[#F4F3F8]">
                    Detailed Validation Issues ({detail.validation.errors.length})
                  </h4>
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[960px] border-collapse text-left">
                    <thead>
                      <tr className="border-b border-[#363741] text-[11px] font-semibold text-[#A5A3B2] uppercase">
                        <th className="px-4 py-2.5">File</th>
                        <th className="px-3 py-2.5">Row</th>
                        <th className="px-3 py-2.5">Column</th>
                        <th className="px-3 py-2.5">Actual Value</th>
                        <th className="px-3 py-2.5">Error Type</th>
                        <th className="px-3 py-2.5">Explanation</th>
                        <th className="px-4 py-2.5">Suggested Fix</th>
                      </tr>
                    </thead>
                    <tbody>
                      {detail.validation.errors.length === 0 ? (
                        <tr>
                          <td colSpan={7} className="px-5 py-10 text-center text-[13px] text-[#6EE7B7]">
                            Zero validation issues found — file passed all checks!
                          </td>
                        </tr>
                      ) : (
                        detail.validation.errors.map((err, i) => (
                          <tr key={i} className="border-b border-[#363741] last:border-b-0">
                            <td className="font-num px-4 py-2.5 text-[11.5px] text-[#A5A3B2]">{err.file}</td>
                            <td className="font-num px-3 py-2.5 text-[12px] text-[#F4F3F8]">{err.row}</td>
                            <td className="font-num px-3 py-2.5 text-[12px] text-[#9B8AFB]">{err.column}</td>
                            <td className="font-num max-w-[140px] truncate px-3 py-2.5 text-[12px] text-[#F4F3F8]">
                              {err.actual_value || '<blank>'}
                            </td>
                            <td className="font-num px-3 py-2.5 text-[11.5px] font-medium whitespace-nowrap" style={{ color: err.severity === 'warning' ? '#FCD34D' : err.severity === 'needs_review' ? '#9B8AFB' : '#FCA5A5' }}>
                              {err.error_type}
                            </td>
                            <td className="max-w-[220px] px-3 py-2.5 text-[12px] text-[#F4F3F8]/90">{err.explanation}</td>
                            <td className="max-w-[220px] px-4 py-2.5 text-[12px] text-[#A5A3B2]">{err.suggested_fix}</td>
                          </tr>
                        ))
                      )}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>
          )}

          {/* TAB: AUTOMATIC CLEANING & PROCESSING PREVIEW */}
          {tab === 'clean' && (
            <div className="space-y-4">
              <div className="surface-card space-y-5 rounded-xl p-5">
                <div>
                  <h4 className="flex items-center gap-2 text-[15px] font-semibold text-[#F4F3F8]">
                    <Sparkles className="h-4 w-4 text-[#9B8AFB]" aria-hidden="true" />
                    Automatic Cleaning Options (Working Copy Only)
                  </h4>
                  <p className="mt-1 text-[12.5px] text-[#A5A3B2]">
                    Original file is <strong className="text-[#F4F3F8]">never modified</strong>. Missing values are <strong className="text-[#F4F3F8]">never invented</strong> — only explicit defaults you enter below are filled.
                  </p>
                </div>

                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
                  {[
                    { label: 'Trim & Collapse Spaces', val: trimWs, set: setTrimWs },
                    { label: 'Standardize Capitalization', val: stdText, set: setStdText },
                    { label: 'Standardize Dates (ISO)', val: stdDates, set: setStdDates },
                    { label: 'Clean Numeric Strings', val: convNum, set: setConvNum },
                  ].map((opt) => (
                    <label
                      key={opt.label}
                      className="flex cursor-pointer items-center gap-2.5 rounded-lg border border-[#363741] bg-[#1D1E25] px-3.5 py-2.5 text-[12.5px] text-[#F4F3F8]"
                    >
                      <input
                        type="checkbox"
                        checked={opt.val}
                        onChange={(e) => opt.set(e.target.checked)}
                        className="accent-[#9B8AFB]"
                      />
                      {opt.label}
                    </label>
                  ))}
                </div>

                <div>
                  <p className="text-[12px] font-medium text-[#A5A3B2]">Duplicate Handling Policy</p>
                  <div className="mt-2 inline-flex flex-wrap gap-1 rounded-lg border border-[#363741] bg-[#1D1E25] p-1">
                    {(
                      [
                        { id: 'keep_first', label: 'Keep First' },
                        { id: 'keep_last', label: 'Keep Last' },
                        { id: 'manual_review', label: 'Manual Review (Keep All)' },
                      ] as const
                    ).map((opt) => (
                      <button
                        key={opt.id}
                        type="button"
                        onClick={() => setDupStrategy(opt.id)}
                        className={`rounded-md px-3 py-1.5 text-[12.5px] font-medium ${
                          dupStrategy === opt.id ? 'bg-[#2C2D36] text-[#F4F3F8]' : 'text-[#A5A3B2]'
                        }`}
                      >
                        {opt.label}
                      </button>
                    ))}
                  </div>
                </div>

                <div>
                  <p className="text-[12px] font-medium text-[#A5A3B2]">
                    Optional User-Defined Defaults for Missing Values
                  </p>
                  <div className="mt-2 grid grid-cols-1 gap-2 sm:grid-cols-3 lg:grid-cols-4">
                    {detail.meta.columns.slice(0, 8).map((col) => (
                      <input
                        key={col}
                        type="text"
                        value={defaults[col] ?? ''}
                        onChange={(e) => setDefaults((p) => ({ ...p, [col]: e.target.value }))}
                        placeholder={`${col} default`}
                        className="font-num rounded-lg border border-[#363741] bg-[#1D1E25] px-2.5 py-1.5 text-[12px] text-[#F4F3F8]"
                      />
                    ))}
                  </div>
                </div>

                <div className="flex flex-wrap items-center gap-3 border-t border-[#363741] pt-4">
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => void handlePreviewClean()}
                    className="inline-flex items-center gap-2 rounded-lg border border-[#9B8AFB] bg-[#2C2D36] px-4 py-2 text-[13px] font-medium text-[#F4F3F8] hover:bg-[#363741]"
                  >
                    <Eye className="h-4 w-4 text-[#9B8AFB]" aria-hidden="true" />
                    Preview Changes
                  </button>
                  {previewPlan && (
                    <>
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() => void handleApplyClean()}
                        className="inline-flex items-center gap-2 rounded-lg bg-[#9B8AFB] px-4 py-2 text-[13px] font-medium text-[#17181D] hover:bg-[#ABA0FC]"
                      >
                        <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                        Apply to Working Copy
                      </button>
                      <button
                        type="button"
                        onClick={() => setPreviewPlan(null)}
                        className="rounded-lg border border-[#363741] bg-[#1D1E25] px-4 py-2 text-[13px] text-[#A5A3B2] hover:text-[#F4F3F8]"
                      >
                        Cancel
                      </button>
                    </>
                  )}
                </div>
              </div>

              {/* Processing Preview Output */}
              {previewPlan && (
                <div className="surface-card space-y-4 rounded-xl border-[#9B8AFB]/50 p-5">
                  <h4 className="text-[15px] font-semibold text-[#F4F3F8]">
                    Processing Preview (Dry-Run — Not Applied Yet)
                  </h4>
                  <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
                    {[
                      { label: 'Records Affected', v: previewPlan.affected_rows, c: '#9B8AFB' },
                      { label: 'Values Changed', v: previewPlan.changed_values_count, c: '#6EE7B7' },
                      { label: 'Dupes Removed', v: previewPlan.removed_duplicates_count, c: '#FCD34D' },
                      { label: 'Issues Resolved', v: previewPlan.issues_resolved, c: '#6EE7B7' },
                      { label: 'Remaining Errors', v: previewPlan.remaining_errors_count, c: '#FCA5A5' },
                    ].map((s) => (
                      <div key={s.label} className="rounded-lg border border-[#363741] bg-[#1D1E25] p-3">
                        <p className="text-[11px] text-[#A5A3B2] uppercase">{s.label}</p>
                        <p className="font-num mt-1 text-[20px] font-semibold" style={{ color: s.c }}>{s.v}</p>
                      </div>
                    ))}
                  </div>

                  {previewPlan.changed_cells_preview.length > 0 && (
                    <div className="overflow-x-auto rounded-lg border border-[#363741]">
                      <table className="w-full min-w-[540px] border-collapse text-left">
                        <thead>
                          <tr className="border-b border-[#363741] bg-[#1D1E25] text-[11px] text-[#A5A3B2] uppercase">
                            <th className="px-3 py-2">Row</th>
                            <th className="px-3 py-2">Column</th>
                            <th className="px-3 py-2">Before</th>
                            <th className="px-3 py-2">After</th>
                          </tr>
                        </thead>
                        <tbody>
                          {previewPlan.changed_cells_preview.slice(0, 25).map((ch, i) => (
                            <tr key={i} className="border-b border-[#363741] last:border-b-0">
                              <td className="font-num px-3 py-2 text-[12px] text-[#A5A3B2]">{ch.row}</td>
                              <td className="font-num px-3 py-2 text-[12px] text-[#9B8AFB]">{ch.column}</td>
                              <td className="font-num px-3 py-2 text-[12px] text-[#FCA5A5]">{ch.before || '<blank>'}</td>
                              <td className="font-num px-3 py-2 text-[12px] text-[#6EE7B7]">{ch.after}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                </div>
              )}
            </div>
          )}

          {/* TAB: BEFORE VS AFTER COMPARISON */}
          {tab === 'compare' && (
            <div className="space-y-4">
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                <div className="surface-card rounded-lg p-3.5">
                  <p className="text-[11px] text-[#A5A3B2] uppercase">Rows Before</p>
                  <p className="font-num mt-1 text-[20px] font-semibold text-[#F4F3F8]">{detail.comparison.total_rows_before}</p>
                </div>
                <div className="surface-card rounded-lg p-3.5">
                  <p className="text-[11px] text-[#A5A3B2] uppercase">Rows After</p>
                  <p className="font-num mt-1 text-[20px] font-semibold text-[#6EE7B7]">{detail.comparison.total_rows_after}</p>
                </div>
                <div className="surface-card rounded-lg p-3.5">
                  <p className="text-[11px] text-[#A5A3B2] uppercase">Values Changed</p>
                  <p className="font-num mt-1 text-[20px] font-semibold text-[#9B8AFB]">{detail.comparison.last_diff?.changed_values_count ?? 0}</p>
                </div>
                <div className="surface-card rounded-lg p-3.5">
                  <p className="text-[11px] text-[#A5A3B2] uppercase">Dupes Removed</p>
                  <p className="font-num mt-1 text-[20px] font-semibold text-[#FCD34D]">{detail.comparison.last_diff?.removed_duplicates_count ?? 0}</p>
                </div>
              </div>

              {detail.comparison.last_diff && (
                <div className="surface-card rounded-xl p-5">
                  <h4 className="flex items-center gap-2 text-[14.5px] font-semibold text-[#F4F3F8]">
                    <GitCompare className="h-4 w-4 text-[#9B8AFB]" aria-hidden="true" />
                    Applied Cleaning Operations
                  </h4>
                  <ul className="mt-2.5 list-disc space-y-1 pl-5 text-[13px] text-[#A5A3B2]">
                    {detail.comparison.last_diff.operations_applied.map((op, i) => (
                      <li key={i} className="text-[#F4F3F8]/90">{op}</li>
                    ))}
                  </ul>
                </div>
              )}

              <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
                {[
                  { title: 'Before Cleaning (Untouched Original)', rows: detail.comparison.original_rows_sample, cols: detail.comparison.original_columns, color: '#FCA5A5' },
                  { title: 'After Cleaning (Working Copy)', rows: detail.comparison.working_rows_sample, cols: detail.comparison.working_columns, color: '#6EE7B7' },
                ].map((side) => (
                  <div key={side.title} className="surface-card rounded-xl">
                    <div className="border-b border-[#363741] px-4 py-3">
                      <h4 className="text-[13.5px] font-semibold" style={{ color: side.color }}>{side.title}</h4>
                    </div>
                    <div className="overflow-x-auto">
                      <table className="w-full min-w-[420px] border-collapse text-left">
                        <thead>
                          <tr className="border-b border-[#363741] text-[10.5px] text-[#A5A3B2] uppercase">
                            {side.cols.slice(0, 6).map((c) => <th key={c} className="font-num px-3 py-2">{c}</th>)}
                          </tr>
                        </thead>
                        <tbody>
                          {side.rows.slice(0, 10).map((r, ri) => (
                            <tr key={ri} className="border-b border-[#363741] last:border-b-0">
                              {side.cols.slice(0, 6).map((c) => (
                                <td key={c} className="font-num max-w-[140px] truncate px-3 py-2 text-[11.5px] text-[#F4F3F8]">
                                  {r[c] || '—'}
                                </td>
                              ))}
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* TAB: SEPARATE PROBLEM DATA */}
          {tab === 'problems' && (
            <div className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="inline-flex flex-wrap gap-1 rounded-lg border border-[#363741] bg-[#1D1E25] p-1">
                  {(
                    [
                      { id: 'invalid', label: `Invalid (${detail.validation.invalid_rows.length})` },
                      { id: 'missing', label: `Missing (${detail.validation.missing_data.length})` },
                      { id: 'duplicates', label: `Duplicates (${detail.validation.duplicate_rows.length})` },
                      { id: 'unresolved', label: `Unresolved (${detail.validation.unresolved_errors.length})` },
                    ] as Array<{ id: ProblemBucket; label: string }>
                  ).map((b) => (
                    <button
                      key={b.id}
                      type="button"
                      onClick={() => setBucket(b.id)}
                      className={`font-num rounded-md px-3 py-1.5 text-[12px] font-medium ${
                        bucket === b.id ? 'bg-[#2C2D36] text-[#F4F3F8]' : 'text-[#A5A3B2]'
                      }`}
                    >
                      {b.label}
                    </button>
                  ))}
                </div>

                <a
                  href={api.studioExportUrl(projectId, detail.meta.file_id, bucket === 'unresolved' ? 'errors' : bucket, 'csv')}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-[#363741] bg-[#24252D] px-3 py-1.5 text-[12.5px] font-medium text-[#9B8AFB] hover:border-[#4A4B59]"
                >
                  <Download className="h-3.5 w-3.5" aria-hidden="true" />
                  Download Problematic CSV
                </a>
              </div>

              <div className="surface-card overflow-x-auto rounded-xl">
                <table className="w-full min-w-[720px] border-collapse text-left">
                  <thead>
                    <tr className="border-b border-[#363741] text-[11px] text-[#A5A3B2] uppercase">
                      <th className="px-4 py-2.5">Row</th>
                      <th className="px-3 py-2.5">Details</th>
                      <th className="px-4 py-2.5">Raw Reference</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(bucket === 'invalid'
                      ? detail.validation.invalid_rows
                      : bucket === 'missing'
                        ? detail.validation.missing_data
                        : bucket === 'duplicates'
                          ? detail.validation.duplicate_rows
                          : detail.validation.unresolved_errors
                    ).map((rec, i) => (
                      <tr key={i} className="border-b border-[#363741] last:border-b-0">
                        <td className="font-num px-4 py-2.5 text-[12px] text-[#F4F3F8]">{rec.row}</td>
                        <td className="px-3 py-2.5 text-[12px] text-[#FCA5A5]">
                          {'explanation' in rec
                            ? rec.explanation
                            : 'reasons' in rec
                              ? rec.reasons
                              : rec.reason}
                        </td>
                        <td className="font-num max-w-[360px] truncate px-4 py-2.5 text-[11.5px] text-[#A5A3B2]">
                          {JSON.stringify(rec.raw_payload)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* TAB: DOWNLOAD & EXPORT MANAGEMENT (7 × CSV/JSON) */}
          {tab === 'exports' && (
            <div className="grid grid-cols-1 gap-3 md:grid-cols-2 lg:grid-cols-3">
              {EXPORT_OPTIONS.map((opt) => (
                <div key={opt.key} className="surface-card flex flex-col justify-between rounded-xl p-4">
                  <div>
                    <h4 className="text-[14px] font-semibold text-[#F4F3F8]">{opt.title}</h4>
                    <p className="mt-1 text-[12.5px] text-[#A5A3B2]">{opt.desc}</p>
                  </div>
                  <div className="mt-4 flex items-center gap-2">
                    <a
                      href={api.studioExportUrl(projectId, detail.meta.file_id, opt.key, 'csv')}
                      className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-lg border border-[#363741] bg-[#1D1E25] px-3 py-1.5 text-[12.5px] font-medium text-[#F4F3F8] hover:border-[#9B8AFB]"
                    >
                      <Download className="h-3.5 w-3.5 text-[#9B8AFB]" /> CSV
                    </a>
                    <a
                      href={api.studioExportUrl(projectId, detail.meta.file_id, opt.key, 'json')}
                      className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-lg border border-[#363741] bg-[#1D1E25] px-3 py-1.5 text-[12.5px] font-medium text-[#F4F3F8] hover:border-[#6EE7B7]"
                    >
                      <Download className="h-3.5 w-3.5 text-[#6EE7B7]" /> JSON
                    </a>
                  </div>
                </div>
              ))}
            </div>
          )}

          {/* TAB: PROCESSING HISTORY & CHANGE LOG */}
          {tab === 'history' && (
            <div className="surface-card rounded-xl">
              <div className="flex items-center gap-2 border-b border-[#363741] px-5 py-3.5">
                <History className="h-4 w-4 text-[#9B8AFB]" aria-hidden="true" />
                <h4 className="text-[14px] font-semibold text-[#F4F3F8]">
                  Processing History &amp; Export Log
                </h4>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full min-w-[780px] border-collapse text-left">
                  <thead>
                    <tr className="border-b border-[#363741] text-[11px] text-[#A5A3B2] uppercase">
                      <th className="px-4 py-2.5">Date</th>
                      <th className="px-3 py-2.5">Action</th>
                      <th className="px-3 py-2.5 text-right">Before → After</th>
                      <th className="px-3 py-2.5 text-right">Changed</th>
                      <th className="px-3 py-2.5 text-right">Dupes</th>
                      <th className="px-4 py-2.5">Operations</th>
                    </tr>
                  </thead>
                  <tbody>
                    {detail.changelog.map((entry) => (
                      <tr key={entry.run_id} className="border-b border-[#363741] last:border-b-0">
                        <td className="font-num px-4 py-2.5 text-[12px] text-[#A5A3B2] whitespace-nowrap">
                          {formatTimestamp(entry.timestamp_utc)}
                        </td>
                        <td className="font-num px-3 py-2.5 text-[12px] font-medium text-[#9B8AFB]">{entry.action}</td>
                        <td className="font-num px-3 py-2.5 text-right text-[12px] text-[#F4F3F8]">
                          {entry.rows_before} → {entry.rows_after}
                        </td>
                        <td className="font-num px-3 py-2.5 text-right text-[12px] text-[#6EE7B7]">{entry.changed_values}</td>
                        <td className="font-num px-3 py-2.5 text-right text-[12px] text-[#FCD34D]">{entry.removed_duplicates}</td>
                        <td className="px-4 py-2.5 text-[12px] text-[#F4F3F8]/90">
                          {entry.operations.join('; ')}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </section>
      )}
    </div>
  );
}
