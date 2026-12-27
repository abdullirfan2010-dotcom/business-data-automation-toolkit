import {
  AlertTriangle,
  ChevronLeft,
  ChevronRight,
  Database,
  FileCode2,
  FolderKanban,
  History,
  LayoutDashboard,
  UploadCloud,
  X,
} from 'lucide-react';
import type { NavView } from '../types';
import { BrandMark } from './BrandMark';

interface SidebarProps {
  activeView: NavView;
  onSelectView: (view: NavView) => void;
  collapsed: boolean;
  onToggleCollapse: () => void;
  mobileOpen: boolean;
  onCloseMobile: () => void;
  toolkitVersion: string;
}

const WORKSPACE_ITEMS: Array<{ id: NavView; label: string; Icon: typeof LayoutDashboard }> = [
  { id: 'overview', label: 'Overview', Icon: LayoutDashboard },
  { id: 'projects', label: 'Projects', Icon: FolderKanban },
  { id: 'import', label: 'Import Studio', Icon: UploadCloud },
  { id: 'exceptions', label: 'Exceptions', Icon: AlertTriangle },
  { id: 'clean', label: 'Clean Data', Icon: Database },
  { id: 'schemas', label: 'Schemas & Rules', Icon: FileCode2 },
];

const ADMIN_ITEMS: Array<{ id: NavView; label: string; Icon: typeof History }> = [
  { id: 'runs', label: 'Runs & Audit', Icon: History },
];

export function Sidebar({
  activeView,
  onSelectView,
  collapsed,
  onToggleCollapse,
  mobileOpen,
  onCloseMobile,
  toolkitVersion,
}: SidebarProps) {
  const renderNavButton = (
    item: { id: NavView; label: string; Icon: typeof LayoutDashboard },
    isCompact: boolean
  ) => {
    const isActive = activeView === item.id;
    const { Icon } = item;
    return (
      <button
        key={item.id}
        type="button"
        onClick={() => {
          onSelectView(item.id);
          onCloseMobile();
        }}
        title={isCompact ? item.label : undefined}
        aria-current={isActive ? 'page' : undefined}
        className={`flex w-full items-center gap-3 rounded-lg px-3 py-2 text-[13.5px] font-medium transition-colors duration-150 ${
          isActive
            ? 'bg-[#2C2D36] text-[#F4F3F8]'
            : 'text-[#A5A3B2] hover:bg-[#24252D] hover:text-[#F4F3F8]'
        } ${isCompact ? 'justify-center px-0' : ''}`}
      >
        <Icon
          className="h-[18px] w-[18px] shrink-0"
          style={{ color: isActive ? '#9B8AFB' : undefined }}
          aria-hidden="true"
        />
        {!isCompact && <span className="truncate">{item.label}</span>}
      </button>
    );
  };

  const renderSidebarBody = (isCompact: boolean, isMobile: boolean) => (
    <div className="flex h-full flex-col bg-[#1D1E25]">
      <div
        className={`flex h-16 shrink-0 items-center border-b border-[#363741] ${
          isCompact ? 'justify-center px-2' : 'justify-between px-4'
        }`}
      >
        <button
          type="button"
          onClick={() => {
            onSelectView('overview');
            onCloseMobile();
          }}
          className="flex cursor-pointer items-center gap-2.5 text-left"
          aria-label="BadDrop Dashboard"
          title="Go to Overview Dashboard"
        >
          <BrandMark className="h-8 w-8 shrink-0" />
          {!isCompact && (
            <div className="min-w-0">
              <p className="truncate text-[15px] font-semibold tracking-[-0.02em] text-[#F4F3F8]">
                BadDrop
              </p>
              <p className="font-num text-[10.5px] text-[#A5A3B2]">v{toolkitVersion}</p>
            </div>
          )}
        </button>

        {isMobile ? (
          <button
            type="button"
            onClick={onCloseMobile}
            className="rounded-md p-1.5 text-[#A5A3B2] hover:bg-[#2C2D36] hover:text-[#F4F3F8]"
            aria-label="Close navigation menu"
          >
            <X className="h-4 w-4" />
          </button>
        ) : (
          !isCompact && (
            <button
              type="button"
              onClick={onToggleCollapse}
              className="rounded-md p-1.5 text-[#A5A3B2] transition-colors hover:bg-[#2C2D36] hover:text-[#F4F3F8]"
              aria-label="Collapse sidebar"
              title="Collapse sidebar"
            >
              <ChevronLeft className="h-4 w-4" />
            </button>
          )
        )}
      </div>

      {!isMobile && isCompact && (
        <div className="flex justify-center pt-3">
          <button
            type="button"
            onClick={onToggleCollapse}
            className="rounded-md p-1.5 text-[#A5A3B2] transition-colors hover:bg-[#2C2D36] hover:text-[#F4F3F8]"
            aria-label="Expand sidebar"
            title="Expand sidebar"
          >
            <ChevronRight className="h-4 w-4" />
          </button>
        </div>
      )}

      <nav className="flex-1 overflow-y-auto px-3 py-4" aria-label="Primary">
        <div className="space-y-1">
          {!isCompact && (
            <p className="px-3 pb-1.5 text-[11px] font-semibold tracking-[0.06em] text-[#A5A3B2]/80 uppercase">
              Pipeline
            </p>
          )}
          {WORKSPACE_ITEMS.map((item) => renderNavButton(item, isCompact))}
        </div>

        <div className="mt-6 space-y-1 border-t border-[#363741] pt-4">
          {!isCompact && (
            <p className="px-3 pb-1.5 text-[11px] font-semibold tracking-[0.06em] text-[#A5A3B2]/80 uppercase">
              Audit &amp; Config
            </p>
          )}
          {ADMIN_ITEMS.map((item) => renderNavButton(item, isCompact))}
        </div>
      </nav>

      <div className="shrink-0 border-t border-[#363741] p-3">
        <button
          type="button"
          onClick={() => {
            onSelectView('overview');
            onCloseMobile();
          }}
          title={isCompact ? 'BadDrop — Open Dashboard' : 'Open Overview Dashboard'}
          className={`flex w-full cursor-pointer items-center gap-3 rounded-lg p-2 text-left transition-colors hover:bg-[#24252D] ${
            isCompact ? 'justify-center' : ''
          }`}
        >
          <BrandMark className="h-8 w-8 shrink-0" />
          {!isCompact && (
            <div className="min-w-0 flex-1">
              <p className="truncate text-[13px] font-medium text-[#F4F3F8]">
                BadDrop · Project 1
              </p>
              <p className="truncate text-[11.5px] text-[#A5A3B2]">
                Arrowstack Internship
              </p>
            </div>
          )}
        </button>
      </div>
    </div>
  );

  return (
    <>
      <aside
        className={`sidebar-transition hidden shrink-0 border-r border-[#363741] md:block ${
          collapsed ? 'w-[72px]' : 'w-[248px]'
        }`}
      >
        <div className="sticky top-0 h-screen">
          {renderSidebarBody(collapsed, false)}
        </div>
      </aside>

      {mobileOpen && (
        <div
          className="fixed inset-0 z-50 flex md:hidden"
          role="dialog"
          aria-modal="true"
          aria-label="Navigation menu"
        >
          <div
            className="animate-backdrop-in fixed inset-0 bg-black/60"
            onClick={onCloseMobile}
          />
          <aside className="relative z-10 h-full w-[264px] border-r border-[#363741] bg-[#1D1E25]">
            {renderSidebarBody(false, true)}
          </aside>
        </div>
      )}
    </>
  );
}
