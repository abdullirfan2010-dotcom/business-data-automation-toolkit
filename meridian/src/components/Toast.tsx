import { AlertTriangle, CheckCircle2, Info, X } from 'lucide-react';
import type { ToastItem } from '../types';

interface ToastContainerProps {
  toasts: ToastItem[];
  onDismiss: (id: string) => void;
}

export function ToastContainer({ toasts, onDismiss }: ToastContainerProps) {
  if (toasts.length === 0) return null;

  return (
    <div
      className="pointer-events-none fixed right-4 bottom-4 z-[60] flex w-full max-w-sm flex-col gap-2"
      aria-live="polite"
      aria-atomic="false"
    >
      {toasts.map((toast) => {
        const Icon =
          toast.tone === 'success'
            ? CheckCircle2
            : toast.tone === 'warning'
              ? AlertTriangle
              : Info;
        const iconColor =
          toast.tone === 'success'
            ? '#6EE7B7'
            : toast.tone === 'warning'
              ? '#FCD34D'
              : '#9B8AFB';

        return (
          <div
            key={toast.id}
            className="animate-toast-in pointer-events-auto flex items-center gap-3 rounded-lg border border-[#363741] bg-[#24252D] px-4 py-3 text-[13px] text-[#F4F3F8]"
            role="status"
          >
            <Icon className="h-4 w-4 shrink-0" style={{ color: iconColor }} aria-hidden="true" />
            <p className="flex-1 leading-snug">{toast.message}</p>
            <button
              type="button"
              onClick={() => onDismiss(toast.id)}
              className="rounded p-0.5 text-[#A5A3B2] hover:bg-[#2C2D36] hover:text-[#F4F3F8]"
              aria-label="Dismiss notification"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
        );
      })}
    </div>
  );
}
