import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  ShieldCheck,
  XCircle,
} from 'lucide-react';

export type DataKitBadgeStatus =
  | 'PASS'
  | 'BREACH'
  | 'VERIFIED'
  | 'FAILED'
  | 'CLEAN'
  | 'REJECTED'
  | 'REQUIRED'
  | 'OPTIONAL';

const STATUS_META: Record<
  DataKitBadgeStatus,
  { color: string; label: string; Icon: typeof CheckCircle2 }
> = {
  PASS: { color: '#6EE7B7', label: 'SLA Pass', Icon: CheckCircle2 },
  BREACH: { color: '#FCA5A5', label: 'SLA Breach', Icon: AlertTriangle },
  VERIFIED: { color: '#6EE7B7', label: 'Verified', Icon: ShieldCheck },
  FAILED: { color: '#FCA5A5', label: 'Failed', Icon: XCircle },
  CLEAN: { color: '#6EE7B7', label: 'Clean', Icon: CheckCircle2 },
  REJECTED: { color: '#FCA5A5', label: 'Rejected', Icon: AlertTriangle },
  REQUIRED: { color: '#9B8AFB', label: 'Required', Icon: CheckCircle2 },
  OPTIONAL: { color: '#A5A3B2', label: 'Optional', Icon: Clock },
};

export function StatusIndicator({
  status,
  customLabel,
}: {
  status: DataKitBadgeStatus;
  customLabel?: string;
}) {
  const { color, label, Icon } = STATUS_META[status];
  return (
    <span className="inline-flex items-center gap-1.5 text-[12.5px] font-medium whitespace-nowrap">
      <Icon className="h-3.5 w-3.5 shrink-0" style={{ color }} aria-hidden="true" />
      <span style={{ color }}>{customLabel ?? label}</span>
    </span>
  );
}
