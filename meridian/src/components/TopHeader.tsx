import { Download, Menu, RefreshCw } from 'lucide-react';
import type { NavView } from '../types';

interface TopHeaderProps {
  activeView: NavView;
  onOpenMobileMenu: () => void;
  onRefresh: () => void;
  isRefreshing: boolean;
  onExportCsv: () => void;
  showExport: boolean;
}

const VIEW_BREADCRUMBS: Record<NavView, { section: string; label: string }> = {
  overview: { section: 'Pipeline', label: 'Overview' },
  projects: { section: 'Workspace', label: 'Projects' },
  import: { section: 'Workspace', label: 'Import Studio' },
  workspace: { section: 'Workspace', label: 'Refinement Grid' },
  studio: { section: 'Workspace', label: 'File Analysis & Cleaning Studio' },
  exceptions: { section: 'Pipeline', label: 'Exceptions' },
  clean: { section: 'Pipeline', label: 'Clean Data' },
  schemas: { section: 'Pipeline', label: 'Schemas & Rules' },
  runs: { section: 'Audit & Config', label: 'Runs & Audit' },
};

export function TopHeader({
  activeView,
  onOpenMobileMenu,
  onRefresh,
  isRefreshing,
  onExportCsv,
  showExport,
}: TopHeaderProps) {
  const crumb = VIEW_BREADCRUMBS[activeView];

  return (
    <header className="sticky top-0 z-30 flex h-16 items-center justify-between gap-4 border-b border-[#363741] bg-[#17181D] px-4 sm:px-6 lg:px-8">
      <div className="flex min-w-0 items-center gap-3">
        <button
          type="button"
          onClick={onOpenMobileMenu}
          className="inline-flex h-9 w-9 items-center justify-center rounded-lg border border-[#363741] bg-[#24252D] text-[#F4F3F8] hover:border-[#4A4B59] md:hidden"
          aria-label="Open navigation menu"
        >
          <Menu className="h-4 w-4" />
        </button>

        <nav aria-label="Breadcrumb" className="flex min-w-0 items-center gap-2 text-[13.5px]">
          <span className="hidden text-[#A5A3B2] sm:inline">{crumb.section}</span>
          <span className="hidden text-[#363741] sm:inline">/</span>
          <h1 className="truncate font-semibold text-[#F4F3F8]">{crumb.label}</h1>
        </nav>
      </div>

      <div className="flex shrink-0 items-center gap-2.5">
        <button
          type="button"
          onClick={onRefresh}
          disabled={isRefreshing}
          className="inline-flex items-center gap-2 rounded-lg border border-[#363741] bg-[#24252D] px-3 py-1.5 text-[13px] font-medium text-[#F4F3F8] transition-colors hover:border-[#4A4B59] hover:bg-[#2C2D36] disabled:opacity-60"
        >
          <RefreshCw
            className={`h-3.5 w-3.5 text-[#A5A3B2] ${isRefreshing ? 'animate-spin' : ''}`}
            aria-hidden="true"
          />
          <span className="hidden sm:inline">{isRefreshing ? 'Reloading...' : 'Reload Data'}</span>
        </button>

        {showExport && (
          <button
            type="button"
            onClick={onExportCsv}
            className="inline-flex items-center gap-2 rounded-lg border border-[#363741] bg-[#24252D] px-3 py-1.5 text-[13px] font-medium text-[#F4F3F8] transition-colors hover:border-[#4A4B59] hover:bg-[#2C2D36]"
          >
            <Download className="h-3.5 w-3.5 text-[#9B8AFB]" aria-hidden="true" />
            <span className="hidden sm:inline">Export CSV</span>
          </button>
        )}
      </div>
    </header>
  );
}
