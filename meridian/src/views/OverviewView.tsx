import { useMemo, useState } from 'react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { ArrowRight, Search } from 'lucide-react';
import type { DatasetBundle, DatasetScope, DecoratedException } from '../types';
import { formatDurationMs, formatNumber, formatPercent, maskEmailValue } from '../utils/format';
import { StatusIndicator } from '../components/StatusIndicator';

interface OverviewViewProps {
  datasets: DatasetBundle[];
  allExceptions: DecoratedException[];
  scope: DatasetScope;
  onChangeScope: (scope: DatasetScope) => void;
  maskPii: boolean;
  onSelectException: (exc: DecoratedException) => void;
  onViewAllExceptions: () => void;
}

interface ErrorTooltipProps {
  active?: boolean;
  payload?: Array<{ value?: number }>;
  label?: string;
}

function ErrorCodeTooltip({ active, payload, label }: ErrorTooltipProps) {
  if (!active || !payload || payload.length === 0) return null;
  const count = payload[0].value ?? 0;
  return (
    <div className="rounded-lg border border-[#363741] bg-[#1D1E25] px-3.5 py-2.5 text-[12.5px]">
      <p className="font-num font-medium text-[#F4F3F8]">{label}</p>
      <p className="font-num mt-1 text-[#FCA5A5]">
        {count} {count === 1 ? 'violation' : 'violations'}
      </p>
    </div>
  );
}

const SCOPE_OPTIONS: Array<{ id: DatasetScope; label: string }> = [
  { id: 'all', label: 'All Datasets' },
  { id: 'orders', label: 'Orders' },
  { id: 'customers', label: 'Customers' },
  { id: 'invoices', label: 'Invoices' },
];

export function OverviewView({
  datasets,
  allExceptions,
  scope,
  onChangeScope,
  maskPii,
  onSelectException,
  onViewAllExceptions,
}: OverviewViewProps) {
  const [query, setQuery] = useState('');

  const activeBundles = useMemo(
    () => (scope === 'all' ? datasets : datasets.filter((d) => d.key === scope)),
    [datasets, scope]
  );

  const stats = useMemo(() => {
    const totalRows = activeBundles.reduce((s, d) => s + d.summary.total_rows, 0);
    const passedRows = activeBundles.reduce((s, d) => s + d.summary.passed_rows, 0);
    const failedRows = activeBundles.reduce((s, d) => s + d.summary.failed_rows, 0);
    const totalErrors = activeBundles.reduce((s, d) => s + d.summary.total_errors, 0);
    const totalDurationMs = activeBundles.reduce((s, d) => s + d.summary.duration_ms, 0);
    const passRate = totalRows > 0 ? (passedRows / totalRows) * 100 : 0;
    const estManualMin = activeBundles.reduce(
      (s, d) => s + d.summary.productivity_estimate.estimated_manual_minutes,
      0
    );
    const invariantsOk = activeBundles.every(
      (d) => d.summary.invariants_verified.total_eq_passed_plus_failed
    );
    const allSlaPass = activeBundles.every(
      (d) => d.summary.sla_calibration.sla_status === 'PASS'
    );

    const codeTotals: Record<string, number> = {};
    for (const bundle of activeBundles) {
      for (const [code, count] of Object.entries(bundle.summary.error_breakdown_by_code)) {
        codeTotals[code] = (codeTotals[code] ?? 0) + count;
      }
    }
    const errorChartData = Object.entries(codeTotals)
      .sort((a, b) => b[1] - a[1])
      .map(([code, count]) => ({ code, count }));

    return {
      totalRows,
      passedRows,
      failedRows,
      totalErrors,
      totalDurationMs,
      passRate,
      estManualMin,
      invariantsOk,
      allSlaPass,
      errorChartData,
    };
  }, [activeBundles]);

  const recentExceptions = useMemo(() => {
    const q = query.trim().toLowerCase();
    return allExceptions
      .filter((exc) => {
        if (scope !== 'all' && exc.datasetKey !== scope) return false;
        if (!q) return true;
        return (
          exc.record_id.toLowerCase().includes(q) ||
          exc.error_code.toLowerCase().includes(q) ||
          exc.column.toLowerCase().includes(q) ||
          exc.reason.toLowerCase().includes(q) ||
          exc.datasetLabel.toLowerCase().includes(q)
        );
      })
      .slice(0, 7);
  }, [allExceptions, scope, query]);

  return (
    <div className="animate-view-in space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h2 className="text-[20px] font-semibold tracking-[-0.02em] text-[#F4F3F8]">
            Pipeline Quality Overview
          </h2>
          <p className="mt-1 text-[13.5px] text-[#A5A3B2]">
            Live metrics loaded directly from <span className="font-num text-[#F4F3F8]">datakit</span> run summaries and exception reports.
          </p>
        </div>

        <div
          className="inline-flex flex-wrap rounded-lg border border-[#363741] bg-[#1D1E25] p-1"
          role="group"
          aria-label="Filter by dataset"
        >
          {SCOPE_OPTIONS.map((opt) => {
            const active = scope === opt.id;
            return (
              <button
                key={opt.id}
                type="button"
                onClick={() => onChangeScope(opt.id)}
                aria-pressed={active}
                className={`rounded-md px-3 py-1 text-[12.5px] font-medium transition-colors ${
                  active
                    ? 'bg-[#2C2D36] text-[#F4F3F8]'
                    : 'text-[#A5A3B2] hover:text-[#F4F3F8]'
                }`}
              >
                {opt.label}
              </button>
            );
          })}
        </div>
      </div>

      {/* 4 Real KPI Cards */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <div className="surface-card-interactive rounded-xl p-5">
          <p className="text-[12.5px] font-medium text-[#A5A3B2]">Total Rows Processed</p>
          <p className="font-num mt-2 text-[26px] font-semibold tracking-[-0.02em] text-[#F4F3F8]">
            {formatNumber(stats.totalRows)}
          </p>
          <p className="font-num mt-2 text-[12px] text-[#A5A3B2]">
            {formatDurationMs(stats.totalDurationMs)} total runtime
          </p>
        </div>

        <div className="surface-card-interactive rounded-xl p-5">
          <p className="text-[12.5px] font-medium text-[#A5A3B2]">Passed (Clean Rows)</p>
          <p className="font-num mt-2 text-[26px] font-semibold tracking-[-0.02em] text-[#6EE7B7]">
            {formatNumber(stats.passedRows)}
          </p>
          <p className="mt-2 text-[12px] text-[#A5A3B2]">
            Clean output quality: <span className="font-num text-[#F4F3F8]">100.0%</span>
          </p>
        </div>

        <div className="surface-card-interactive rounded-xl p-5">
          <p className="text-[12.5px] font-medium text-[#A5A3B2]">Failed (Rejected Rows)</p>
          <p className="font-num mt-2 text-[26px] font-semibold tracking-[-0.02em] text-[#FCA5A5]">
            {formatNumber(stats.failedRows)}
          </p>
          <p className="font-num mt-2 text-[12px] text-[#A5A3B2]">
            {formatNumber(stats.totalErrors)} rule violations logged
          </p>
        </div>

        <div className="surface-card-interactive rounded-xl p-5">
          <div className="flex items-center justify-between gap-2">
            <p className="text-[12.5px] font-medium text-[#A5A3B2]">Raw Input Pass Rate</p>
            <StatusIndicator status={stats.allSlaPass ? 'PASS' : 'BREACH'} />
          </div>
          <p className="font-num mt-2 text-[26px] font-semibold tracking-[-0.02em] text-[#F4F3F8]">
            {formatPercent(stats.passRate)}
          </p>
          <p className="mt-2 text-[12px] text-[#A5A3B2]">
            Est. ROI: <span className="font-num text-[#FCD34D]">~{stats.estManualMin.toFixed(0)} min</span>{' '}
            <span className="text-[11px]">(20s/row baseline)</span>
          </p>
        </div>
      </div>

      {/* 12-col grid: Error Code BarChart + Dataset Health Card */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        <div className="surface-card rounded-xl p-5 lg:col-span-8">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h3 className="text-[15px] font-semibold text-[#F4F3F8]">
                Rule Violations by Error Code
              </h3>
              <p className="mt-0.5 text-[12.5px] text-[#A5A3B2]">
                Actual violations captured by <span className="font-num">validator.py</span> ({formatNumber(stats.totalErrors)} total)
              </p>
            </div>
            <StatusIndicator
              status={stats.invariantsOk ? 'VERIFIED' : 'FAILED'}
              customLabel="Row Invariant"
            />
          </div>

          <div className="mt-5 h-[290px] w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={stats.errorChartData}
                layout="vertical"
                margin={{ top: 4, right: 20, left: 10, bottom: 0 }}
              >
                <CartesianGrid stroke="#363741" strokeDasharray="3 3" horizontal={false} />
                <XAxis
                  type="number"
                  axisLine={false}
                  tickLine={false}
                  allowDecimals={false}
                  tick={{ fill: '#A5A3B2', fontSize: 12, fontFamily: 'JetBrains Mono' }}
                />
                <YAxis
                  type="category"
                  dataKey="code"
                  width={136}
                  axisLine={false}
                  tickLine={false}
                  tick={{ fill: '#F4F3F8', fontSize: 11.5, fontFamily: 'JetBrains Mono' }}
                />
                <Tooltip
                  content={<ErrorCodeTooltip />}
                  cursor={{ fill: '#2C2D36', opacity: 0.45 }}
                />
                <Bar
                  dataKey="count"
                  fill="#9B8AFB"
                  radius={[0, 4, 4, 0]}
                  barSize={16}
                  isAnimationActive={false}
                />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="surface-card flex flex-col rounded-xl p-5 lg:col-span-4">
          <div>
            <h3 className="text-[15px] font-semibold text-[#F4F3F8]">Dataset Health &amp; SLA</h3>
            <p className="mt-0.5 text-[12.5px] text-[#A5A3B2]">
              Before-cleaning pass rate vs SLA threshold
            </p>
          </div>

          <div className="mt-6 flex-1 space-y-5">
            {datasets.map((bundle) => {
              const s = bundle.summary;
              const isSelected = scope === 'all' || scope === bundle.key;
              return (
                <button
                  key={bundle.key}
                  type="button"
                  onClick={() => onChangeScope(scope === bundle.key ? 'all' : bundle.key)}
                  className={`block w-full rounded-lg border p-3.5 text-left transition-colors ${
                    isSelected
                      ? 'border-[#363741] bg-[#1D1E25] hover:border-[#4A4B59]'
                      : 'border-[#363741]/60 bg-[#1D1E25]/50 opacity-55 hover:opacity-100'
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[13.5px] font-semibold text-[#F4F3F8]">
                      {bundle.label}{' '}
                      <span className="font-num text-[11.5px] font-normal text-[#A5A3B2]">
                        ({s.file_format.toUpperCase()})
                      </span>
                    </span>
                    <StatusIndicator status={s.sla_calibration.sla_status} />
                  </div>
                  <div className="mt-2.5 h-1.5 w-full overflow-hidden rounded-full bg-[#2C2D36]">
                    <div
                      className="h-full rounded-full bg-[#9B8AFB]"
                      style={{ width: `${s.pass_rate_pct}%` }}
                    />
                  </div>
                  <div className="font-num mt-2 flex items-center justify-between text-[11.5px] text-[#A5A3B2]">
                    <span>
                      {s.passed_rows}/{s.total_rows} clean ({s.pass_rate_pct.toFixed(1)}%)
                    </span>
                    <span>{formatDurationMs(s.duration_ms)}</span>
                  </div>
                </button>
              );
            })}
          </div>
        </div>
      </div>

      {/* Recent Real Exceptions Table */}
      <div className="surface-card rounded-xl">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#363741] px-5 py-4">
          <div>
            <h3 className="text-[15px] font-semibold text-[#F4F3F8]">Recent Exception Records</h3>
            <p className="mt-0.5 text-[12.5px] text-[#A5A3B2]">
              Click any rejected record to inspect full <span className="font-num">raw_payload</span> and exact row coordinates.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-3">
            <div className="relative">
              <Search
                className="pointer-events-none absolute top-1/2 left-3 h-3.5 w-3.5 -translate-y-1/2 text-[#A5A3B2]"
                aria-hidden="true"
              />
              <input
                type="search"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Search exceptions..."
                aria-label="Search recent exceptions"
                className="w-52 rounded-lg border border-[#363741] bg-[#1D1E25] py-1.5 pr-3 pl-8 text-[13px] text-[#F4F3F8] placeholder:text-[#A5A3B2]"
              />
            </div>
            <button
              type="button"
              onClick={onViewAllExceptions}
              className="inline-flex items-center gap-1 text-[13px] font-medium text-[#9B8AFB] transition-colors hover:text-[#ABA0FC]"
            >
              View all ({formatNumber(allExceptions.length)})
              <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
            </button>
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full min-w-[740px] border-collapse text-left">
            <thead>
              <tr className="border-b border-[#363741] text-[11.5px] font-semibold tracking-[0.04em] text-[#A5A3B2] uppercase">
                <th className="px-5 py-3">Dataset</th>
                <th className="px-4 py-3">Row / Index</th>
                <th className="px-4 py-3">Record ID</th>
                <th className="px-4 py-3">Column</th>
                <th className="px-4 py-3">Error Code</th>
                <th className="px-5 py-3">Original Value</th>
              </tr>
            </thead>
            <tbody>
              {recentExceptions.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-5 py-10 text-center text-[13.5px] text-[#A5A3B2]">
                    No exceptions match &ldquo;{query}&rdquo;.
                  </td>
                </tr>
              ) : (
                recentExceptions.map((exc) => (
                  <tr
                    key={exc.uid}
                    onClick={() => onSelectException(exc)}
                    className="cursor-pointer border-b border-[#363741] transition-colors last:border-b-0 hover:bg-[#2C2D36]/60"
                  >
                    <td className="px-5 py-3.5 text-[13px] font-medium text-[#F4F3F8]">
                      {exc.datasetLabel}
                    </td>
                    <td className="font-num px-4 py-3.5 text-[12.5px] text-[#A5A3B2]">
                      {exc.row_number} <span className="text-[#363741]">/</span> {exc.row_index}
                    </td>
                    <td className="font-num px-4 py-3.5 text-[12.5px] text-[#F4F3F8]">
                      {exc.record_id}
                    </td>
                    <td className="font-num px-4 py-3.5 text-[12.5px] text-[#A5A3B2]">
                      {exc.column}
                    </td>
                    <td className="font-num px-4 py-3.5 text-[12px] font-medium text-[#FCA5A5]">
                      {exc.error_code}
                    </td>
                    <td className="font-num max-w-[200px] truncate px-5 py-3.5 text-[12.5px] text-[#A5A3B2]">
                      {exc.original_value === ''
                        ? '<blank>'
                        : maskEmailValue(exc.original_value, maskPii)}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
