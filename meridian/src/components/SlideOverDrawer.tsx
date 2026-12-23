import { useEffect, type ReactNode } from 'react';
import { X } from 'lucide-react';

interface SlideOverDrawerProps {
  open: boolean;
  onClose: () => void;
  title: string;
  subtitle?: string;
  children: ReactNode;
  footer?: ReactNode;
}

export function SlideOverDrawer({
  open,
  onClose,
  title,
  subtitle,
  children,
  footer,
}: SlideOverDrawerProps) {
  useEffect(() => {
    if (!open) return;
    const handleKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        onClose();
      }
    };
    window.addEventListener('keydown', handleKey);
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    return () => {
      window.removeEventListener('keydown', handleKey);
      document.body.style.overflow = prevOverflow;
    };
  }, [open, onClose]);

  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end"
      role="dialog"
      aria-modal="true"
      aria-label={title}
    >
      <div
        className="animate-backdrop-in fixed inset-0 bg-black/60"
        onClick={onClose}
      />
      <div className="animate-drawer-in relative z-10 flex h-full w-full max-w-[440px] flex-col border-l border-[#363741] bg-[#1D1E25]">
        <div className="flex shrink-0 items-start justify-between gap-4 border-b border-[#363741] px-6 py-5">
          <div className="min-w-0">
            <h2 className="truncate text-[16px] font-semibold text-[#F4F3F8]">{title}</h2>
            {subtitle && (
              <p className="font-num mt-0.5 truncate text-[12.5px] text-[#A5A3B2]">
                {subtitle}
              </p>
            )}
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg border border-[#363741] bg-[#24252D] p-1.5 text-[#A5A3B2] transition-colors hover:border-[#4A4B59] hover:text-[#F4F3F8]"
            aria-label="Close panel"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto px-6 py-5">{children}</div>

        {footer && (
          <div className="shrink-0 border-t border-[#363741] bg-[#17181D] px-6 py-4">
            {footer}
          </div>
        )}
      </div>
    </div>
  );
}
