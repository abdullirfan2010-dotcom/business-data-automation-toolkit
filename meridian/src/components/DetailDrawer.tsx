import { Copy } from 'lucide-react';
import type { DrawerSelection } from '../types';
import { maskEmailValue, maskPayload } from '../utils/format';
import { SlideOverDrawer } from './SlideOverDrawer';
import { StatusIndicator } from './StatusIndicator';

interface DetailDrawerProps {
  selection: DrawerSelection;
  onClose: () => void;
  maskPii: boolean;
  onCopy: (text: string, label: string) => void;
}

function DetailRow({ label, value, mono = false }: { label: string; value: string; mono?: boolean }) {
  return (
    <div className="flex items-start justify-between gap-4 border-b border-[#363741] py-3 last:border-b-0">
      <span className="shrink-0 text-[12.5px] text-[#A5A3B2]">{label}</span>
      <span
        className={`min-w-0 break-all text-right text-[13px] font-medium text-[#F4F3F8] ${
          mono ? 'font-num' : ''
        }`}
      >
        {value}
      </span>
    </div>
  );
}

export function DetailDrawer({ selection, onClose, maskPii, onCopy }: DetailDrawerProps) {
  if (!selection) {
    return (
      <SlideOverDrawer open={false} onClose={onClose} title="">
        <div />
      </SlideOverDrawer>
    );
  }

  if (selection.kind === 'exception') {
    const exc = selection.item;
    const displayPayload = maskPayload(exc.raw_payload, maskPii);
    const payloadJson = JSON.stringify(displayPayload, null, 2);
    const displayOrig =
      exc.original_value === '' ? '<blank>' : maskEmailValue(exc.original_value, maskPii);

    return (
      <SlideOverDrawer
        open
        onClose={onClose}
        title={exc.error_code}
        subtitle={`${exc.datasetLabel} · Row ${exc.row_number} (index ${exc.row_index})`}
        footer={
          <div className="flex items-center justify-between gap-3">
            <button
              type="button"
              onClick={() => onCopy(payloadJson, 'raw_payload JSON')}
              className="inline-flex flex-1 items-center justify-center gap-2 rounded-lg border border-[#363741] bg-[#24252D] px-3 py-2 text-[13px] font-medium text-[#F4F3F8] transition-colors hover:border-[#4A4B59] hover:bg-[#2C2D36]"
            >
              <Copy className="h-3.5 w-3.5 text-[#9B8AFB]" aria-hidden="true" />
              Copy raw_payload
            </button>
            <button
              type="button"
              onClick={onClose}
              className="rounded-lg bg-[#9B8AFB] px-4 py-2 text-[13px] font-medium text-[#17181D] transition-colors hover:bg-[#ABA0FC]"
            >
              Close
            </button>
          </div>
        }
      >
        <div className="space-y-5">
          <div className="surface-card rounded-lg p-4">
            <div className="flex items-center justify-between gap-3">
              <span className="font-num text-[14px] font-semibold text-[#FCA5A5]">
                {exc.error_code}
              </span>
              <StatusIndicator status="REJECTED" />
            </div>
            <p className="mt-2.5 text-[13.5px] leading-relaxed text-[#F4F3F8]">
              {exc.reason}
            </p>
          </div>

          <div>
            <h3 className="text-[12px] font-semibold tracking-[0.04em] text-[#A5A3B2] uppercase">
              Trace Metadata
            </h3>
            <div className="mt-2 rounded-lg border border-[#363741] bg-[#24252D] px-4">
              <DetailRow label="Dataset" value={exc.datasetLabel} />
              <DetailRow label="Record ID" value={exc.record_id} mono />
              <DetailRow label="Spreadsheet Row" value={String(exc.row_number)} mono />
              <DetailRow label="0-Based Row Index" value={String(exc.row_index)} mono />
              <DetailRow label="Failing Column" value={exc.column} mono />
              <DetailRow label="Original Value" value={displayOrig} mono />
            </div>
          </div>

          <div>
            <div className="flex items-center justify-between">
              <h3 className="text-[12px] font-semibold tracking-[0.04em] text-[#A5A3B2] uppercase">
                Full raw_payload
              </h3>
              {maskPii && (
                <span className="text-[11px] text-[#A5A3B2]">Emails redacted</span>
              )}
            </div>
            <pre className="font-num mt-2 overflow-x-auto rounded-lg border border-[#363741] bg-[#17181D] p-4 text-[12px] leading-relaxed text-[#F4F3F8]">
              {payloadJson}
            </pre>
          </div>
        </div>
      </SlideOverDrawer>
    );
  }

  const { datasetLabel, record } = selection;
  const displayRecord = maskPayload(record, maskPii);
  const recordJson = JSON.stringify(displayRecord, null, 2);
  const entries = Object.entries(displayRecord);
  const firstId = String(
    record.order_id ?? record.customer_id ?? record.invoice_id ?? 'Clean Record'
  );

  return (
    <SlideOverDrawer
      open
      onClose={onClose}
      title={firstId}
      subtitle={`${datasetLabel} · Standardized Clean Record`}
      footer={
        <div className="flex items-center justify-between gap-3">
          <button
            type="button"
            onClick={() => onCopy(recordJson, 'Clean record JSON')}
            className="inline-flex flex-1 items-center justify-center gap-2 rounded-lg border border-[#363741] bg-[#24252D] px-3 py-2 text-[13px] font-medium text-[#F4F3F8] transition-colors hover:border-[#4A4B59] hover:bg-[#2C2D36]"
          >
            <Copy className="h-3.5 w-3.5 text-[#9B8AFB]" aria-hidden="true" />
            Copy JSON
          </button>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg bg-[#9B8AFB] px-4 py-2 text-[13px] font-medium text-[#17181D] transition-colors hover:bg-[#ABA0FC]"
          >
            Close
          </button>
        </div>
      }
    >
      <div className="space-y-5">
        <div className="surface-card flex items-center justify-between rounded-lg p-4">
          <span className="text-[13px] text-[#A5A3B2]">Validation Status</span>
          <StatusIndicator status="CLEAN" customLabel="Passed All Rules" />
        </div>

        <div>
          <h3 className="text-[12px] font-semibold tracking-[0.04em] text-[#A5A3B2] uppercase">
            Standardized &amp; Derived Fields
          </h3>
          <div className="mt-2 rounded-lg border border-[#363741] bg-[#24252D] px-4">
            {entries.map(([key, val]) => (
              <DetailRow
                key={key}
                label={key}
                value={val === '' || val === null ? '—' : String(val)}
                mono={typeof val === 'number' || typeof val === 'boolean' || key.endsWith('_id') || key.includes('date') || key.includes('month') || key.includes('year')}
              />
            ))}
          </div>
        </div>
      </div>
    </SlideOverDrawer>
  );
}
