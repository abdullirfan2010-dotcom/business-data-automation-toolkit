import { Copy } from 'lucide-react';
import type { DatasetBundle } from '../types';
import { formatDurationMs, formatTimestamp, shortHash } from '../utils/format';
import { StatusIndicator } from '../components/StatusIndicator';

interface RunsAuditViewProps {
  datasets: DatasetBundle[];
  generatedAtUtc: string;
  maskPii: boolean;
  onToggleMaskPii: () => void;
  onCopy: (text: string, label: string) => void;
}

export function RunsAuditView({
  datasets,
  generatedAtUtc,
  maskPii,
  onToggleMaskPii,
  onCopy,
}: RunsAuditViewProps) {
  return (
    <div className="animate-view-in space-y-6">
      <div>
        <h2 className="text-[20px] font-semibold tracking-[-0.02em] text-[#F4F3F8]">
          Run Manifests &amp; Audit Trail
        </h2>
        <p className="mt-1 text-[13.5px] text-[#A5A3B2]">
          Cryptographic SHA-256 checksums, SLA calibration, row invariants, and artifact paths. Dashboard synced{' '}
          <span className="font-num text-[#F4F3F8]">{formatTimestamp(generatedAtUtc)}</span>.
        </p>
      </div>

      {/* Privacy display control */}
      <section className="surface-card flex flex-wrap items-center justify-between gap-4 rounded-xl p-5">
        <div>
          <h3 className="text-[14.5px] font-semibold text-[#F4F3F8]">
            Mask Email Addresses in Dashboard Preview
          </h3>
          <p className="mt-0.5 text-[12.5px] text-[#A5A3B2]">
            Mirrors <span className="font-num">DATAKIT_MASK_PII=true</span> by redacting email local-parts in tables and drawer payloads.
          </p>
        </div>
        <button
          type="button"
          role="switch"
          aria-checked={maskPii}
          onClick={onToggleMaskPii}
          aria-label="Toggle email PII masking"
          className={`relative inline-flex h-6 w-11 shrink-0 cursor-pointer items-center rounded-full border transition-colors ${
            maskPii ? 'border-[#9B8AFB] bg-[#9B8AFB]' : 'border-[#363741] bg-[#1D1E25]'
          }`}
        >
          <span
            className={`inline-block h-4 w-4 rounded-full transition-transform duration-150 ${
              maskPii ? 'translate-x-6 bg-[#17181D]' : 'translate-x-1 bg-[#A5A3B2]'
            }`}
          />
        </button>
      </section>

      {/* Run manifest cards */}
      <div className="space-y-4">
        {datasets.map((bundle) => {
          const m = bundle.manifest;
          const s = bundle.summary;
          const prod = s.productivity_estimate;
          return (
            <section key={bundle.key} className="surface-card rounded-xl p-5">
              <div className="flex flex-wrap items-start justify-between gap-3 border-b border-[#363741] pb-4">
                <div>
                  <h3 className="text-[16px] font-semibold text-[#F4F3F8]">
                    {bundle.label}{' '}
                    <span className="font-num text-[12.5px] font-normal text-[#A5A3B2]">
                      ({m.schema_name} v{m.schema_version})
                    </span>
                  </h3>
                  <p className="font-num mt-1 text-[12px] text-[#A5A3B2]">
                    run_id={m.run_id} · {formatTimestamp(m.timestamp_utc)}
                  </p>
                </div>
                <div className="flex flex-wrap items-center gap-4">
                  <StatusIndicator status={m.sla_status} />
                  <StatusIndicator
                    status={m.invariants_ok ? 'VERIFIED' : 'FAILED'}
                    customLabel="Row Invariant"
                  />
                </div>
              </div>

              <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
                <div>
                  <p className="text-[11.5px] text-[#A5A3B2] uppercase">Input SHA-256</p>
                  <button
                    type="button"
                    onClick={() => onCopy(m.input_sha256, `${bundle.label} input SHA-256`)}
                    className="font-num mt-1 inline-flex items-center gap-1.5 text-[12.5px] text-[#F4F3F8] hover:text-[#9B8AFB]"
                  >
                    {shortHash(m.input_sha256, 16)}…
                    <Copy className="h-3 w-3 text-[#A5A3B2]" aria-hidden="true" />
                  </button>
                </div>
                <div>
                  <p className="text-[11.5px] text-[#A5A3B2] uppercase">Config SHA-256</p>
                  <button
                    type="button"
                    onClick={() => onCopy(m.config_sha256, `${bundle.label} config SHA-256`)}
                    className="font-num mt-1 inline-flex items-center gap-1.5 text-[12.5px] text-[#F4F3F8] hover:text-[#9B8AFB]"
                  >
                    {shortHash(m.config_sha256, 16)}…
                    <Copy className="h-3 w-3 text-[#A5A3B2]" aria-hidden="true" />
                  </button>
                </div>
                <div>
                  <p className="text-[11.5px] text-[#A5A3B2] uppercase">Execution Mode</p>
                  <p className="font-num mt-1 text-[12.5px] text-[#F4F3F8]">
                    {m.processing_mode} · {m.chunks_processed} chunk(s) · {formatDurationMs(s.duration_ms)}
                  </p>
                </div>
                <div>
                  <p className="text-[11.5px] text-[#A5A3B2] uppercase">Counts (Pass / Fail / Err)</p>
                  <p className="font-num mt-1 text-[12.5px] text-[#F4F3F8]">
                    {m.passed_rows} / {m.failed_rows} / {m.total_errors}
                  </p>
                </div>
              </div>

              <div className="mt-4 rounded-lg border border-[#FCD34D]/25 bg-[#FCD34D]/5 px-4 py-2.5 text-[12.5px] text-[#FCD34D]">
                <strong>EST. ROI Transparency:</strong> {prod.methodology_note} (Est. ~{prod.estimated_manual_minutes.toFixed(1)} min manual vs {prod.automated_seconds.toFixed(4)} s automated)
              </div>

              <div className="mt-4 grid grid-cols-1 gap-2 border-t border-[#363741] pt-4 text-[12px] md:grid-cols-2">
                <p className="font-num text-[#A5A3B2]">
                  Clean: <span className="text-[#F4F3F8]">{m.artifacts.clean.join(', ')}</span>
                </p>
                <p className="font-num text-[#A5A3B2]">
                  Exceptions:{' '}
                  <span className="text-[#F4F3F8]">{m.artifacts.exceptions.join(', ')}</span>
                </p>
              </div>
            </section>
          );
        })}
      </div>
    </div>
  );
}
