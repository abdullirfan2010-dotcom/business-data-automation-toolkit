import { useCallback, useEffect, useMemo, useState } from 'react';
import type {
  DashboardPayload,
  DatasetKey,
  DatasetScope,
  DecoratedException,
  DrawerSelection,
  NavView,
  ToastItem,
} from './types';
import { Sidebar } from './components/Sidebar';
import { TopHeader } from './components/TopHeader';
import { DetailDrawer } from './components/DetailDrawer';
import { ToastContainer } from './components/Toast';
import { OverviewView } from './views/OverviewView';
import { ExceptionsView } from './views/ExceptionsView';
import { CleanDataView } from './views/CleanDataView';
import { SchemasView } from './views/SchemasView';
import { RunsAuditView } from './views/RunsAuditView';
import { ProjectsView } from './views/ProjectsView';
import { ImportStudioView } from './views/ImportStudioView';
import { WorkspaceView } from './views/WorkspaceView';
import { DataStudioView } from './views/DataStudioView';
import { downloadCsv } from './utils/csv';

const SIDEBAR_KEY = 'datakit_sidebar_collapsed';
const MASK_PII_KEY = 'datakit_mask_pii';

export function App() {
  const [payload, setPayload] = useState<DashboardPayload | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(true);

  const initialProject = new URLSearchParams(window.location.search).get('project');
  const [activeView, setActiveView] = useState<NavView>(initialProject ? 'workspace' : 'overview');
  const [activeProjectId, setActiveProjectId] = useState<string | null>(initialProject);
  const [overviewScope, setOverviewScope] = useState<DatasetScope>('all');
  const [cleanDatasetKey, setCleanDatasetKey] = useState<DatasetKey>('orders');

  const [sidebarCollapsed, setSidebarCollapsed] = useState<boolean>(() => {
    try {
      return localStorage.getItem(SIDEBAR_KEY) === 'true';
    } catch {
      return false;
    }
  });
  const [maskPii, setMaskPii] = useState<boolean>(() => {
    try {
      const saved = localStorage.getItem(MASK_PII_KEY);
      return saved === null ? true : saved === 'true';
    } catch {
      return true;
    }
  });
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [drawerSelection, setDrawerSelection] = useState<DrawerSelection>(null);
  const [toasts, setToasts] = useState<ToastItem[]>([]);

  const pushToast = useCallback(
    (message: string, tone: ToastItem['tone'] = 'success') => {
      const id = `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
      setToasts((prev) => [...prev.slice(-2), { id, message, tone }]);
      window.setTimeout(() => {
        setToasts((prev) => prev.filter((item) => item.id !== id));
      }, 3200);
    },
    []
  );

  const dismissToast = useCallback((id: string) => {
    setToasts((prev) => prev.filter((item) => item.id !== id));
  }, []);

const API_DASHBOARD_URL = 'http://127.0.0.1:8000/api/dashboard-data';

  const fetchData = useCallback(
    async (announce = false) => {
      setIsLoading(true);
      setLoadError(null);
      try {
        let json: DashboardPayload;
        try {
          const liveRes = await fetch(`${API_DASHBOARD_URL}?t=${Date.now()}`);
          if (!liveRes.ok) throw new Error(`HTTP ${liveRes.status}`);
          json = (await liveRes.json()) as DashboardPayload;
        } catch {
          const res = await fetch(`/data/dashboard_data.json?t=${Date.now()}`);
          if (!res.ok) {
            throw new Error(`HTTP ${res.status} loading /data/dashboard_data.json`);
          }
          json = (await res.json()) as DashboardPayload;
        }
        setPayload(json);
        if (announce) {
          pushToast('Synced live pipeline & workspace data.', 'info');
        }
      } catch (err) {
        setLoadError(
          err instanceof Error
            ? err.message
            : 'Failed to load datakit outputs. Run python scripts/sync_dashboard_data.py.'
        );
      } finally {
        setIsLoading(false);
      }
    },
    [pushToast]
  );

  useEffect(() => {
    void fetchData(false);
  }, [fetchData]);

  useEffect(() => {
    try {
      localStorage.setItem(SIDEBAR_KEY, String(sidebarCollapsed));
    } catch {
      // ignore storage errors
    }
  }, [sidebarCollapsed]);

  useEffect(() => {
    try {
      localStorage.setItem(MASK_PII_KEY, String(maskPii));
    } catch {
      // ignore storage errors
    }
  }, [maskPii]);

  const allExceptions = useMemo<DecoratedException[]>(() => {
    if (!payload) return [];
    const items: DecoratedException[] = [];
    for (const bundle of payload.datasets) {
      bundle.exceptions.forEach((exc, idx) => {
        items.push({
          ...exc,
          datasetKey: bundle.key,
          datasetLabel: bundle.label,
          uid: `${bundle.key}-${exc.row_number}-${exc.column}-${exc.error_code}-${idx}`,
        });
      });
    }
    return items;
  }, [payload]);

  const handleExportCsv = useCallback(() => {
    if (!payload) return;
    if (activeView === 'exceptions' || activeView === 'overview') {
      const target =
        activeView === 'overview' && overviewScope !== 'all'
          ? allExceptions.filter((e) => e.datasetKey === overviewScope)
          : allExceptions;
      downloadCsv(
        `datakit_exceptions_${activeView === 'overview' ? overviewScope : 'all'}.csv`,
        ['dataset', 'row_number', 'row_index', 'record_id', 'column', 'error_code', 'reason', 'original_value', 'raw_payload'],
        target.map((e) => [
          e.datasetKey,
          e.row_number,
          e.row_index,
          e.record_id,
          e.column,
          e.error_code,
          e.reason,
          e.original_value,
          JSON.stringify(e.raw_payload),
        ])
      );
      pushToast(`Exported ${target.length} exception records to CSV.`, 'success');
    } else if (activeView === 'clean') {
      const bundle = payload.datasets.find((d) => d.key === cleanDatasetKey) ?? payload.datasets[0];
      const cols = bundle.clean_rows[0] ? Object.keys(bundle.clean_rows[0]) : [];
      downloadCsv(
        `datakit_clean_${bundle.key}.csv`,
        cols,
        bundle.clean_rows.map((r) => cols.map((c) => r[c] ?? ''))
      );
      pushToast(`Exported ${bundle.clean_rows.length} clean ${bundle.label} rows to CSV.`, 'success');
    }
  }, [payload, activeView, overviewScope, cleanDatasetKey, allExceptions, pushToast]);

  const handleCopy = useCallback(
    async (text: string, label: string) => {
      try {
        await navigator.clipboard.writeText(text);
        pushToast(`${label} copied to clipboard.`, 'info');
      } catch {
        pushToast(`Copy unavailable — please copy manually.`, 'warning');
      }
    },
    [pushToast]
  );

  const showExport = activeView === 'overview' || activeView === 'exceptions' || activeView === 'clean';

  return (
    <div className="flex min-h-screen bg-[#17181D] text-[#F4F3F8]">
      <Sidebar
        activeView={activeView}
        onSelectView={(view) => {
          if (view === 'overview') {
            window.history.replaceState({}, '', window.location.pathname);
            setOverviewScope('all');
          }
          setActiveView(view);
        }}
        collapsed={sidebarCollapsed}
        onToggleCollapse={() => setSidebarCollapsed((c) => !c)}
        mobileOpen={mobileMenuOpen}
        onCloseMobile={() => setMobileMenuOpen(false)}
        toolkitVersion={payload?.toolkit_version ?? '1.1.0'}
      />

      <div className="flex min-w-0 flex-1 flex-col">
        <TopHeader
          activeView={activeView}
          onOpenMobileMenu={() => setMobileMenuOpen(true)}
          onRefresh={() => void fetchData(true)}
          isRefreshing={isLoading}
          onExportCsv={handleExportCsv}
          showExport={showExport}
        />

        <main className="mx-auto w-full max-w-[1440px] flex-1 px-4 py-6 sm:px-6 lg:px-8">
          {loadError ? (
            <div className="surface-card rounded-xl p-6">
              <h2 className="text-[16px] font-semibold text-[#FCA5A5]">
                Could not load real datakit artifacts
              </h2>
              <p className="mt-1.5 text-[13.5px] text-[#A5A3B2]">{loadError}</p>
              <p className="font-num mt-3 rounded-lg border border-[#363741] bg-[#17181D] px-3.5 py-2 text-[12.5px] text-[#F4F3F8]">
                python scripts/sync_dashboard_data.py
              </p>
              <button
                type="button"
                onClick={() => void fetchData(true)}
                className="mt-4 rounded-lg bg-[#9B8AFB] px-4 py-2 text-[13px] font-medium text-[#17181D] hover:bg-[#ABA0FC]"
              >
                Retry
              </button>
            </div>
          ) : !payload ? (
            <div className="space-y-4">
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
                {[1, 2, 3, 4].map((i) => (
                  <div key={i} className="surface-card rounded-xl p-5">
                    <div className="skeleton h-3.5 w-28" />
                    <div className="skeleton mt-3 h-8 w-24" />
                    <div className="skeleton mt-3 h-3 w-36" />
                  </div>
                ))}
              </div>
              <div className="surface-card rounded-xl p-5">
                <div className="skeleton h-72 w-full" />
              </div>
            </div>
          ) : (
            <>
              {activeView === 'overview' && (
                <OverviewView
                  datasets={payload.datasets}
                  allExceptions={allExceptions}
                  scope={overviewScope}
                  onChangeScope={setOverviewScope}
                  maskPii={maskPii}
                  onSelectException={(item) => setDrawerSelection({ kind: 'exception', item })}
                  onViewAllExceptions={() => setActiveView('exceptions')}
                />
              )}

              {activeView === 'exceptions' && (
                <ExceptionsView
                  datasets={payload.datasets}
                  exceptions={allExceptions}
                  maskPii={maskPii}
                  onSelectException={(item) => setDrawerSelection({ kind: 'exception', item })}
                />
              )}

              {activeView === 'clean' && (
                <CleanDataView
                  datasets={payload.datasets}
                  selectedKey={cleanDatasetKey}
                  onSelectKey={setCleanDatasetKey}
                  maskPii={maskPii}
                  onSelectRecord={(datasetKey, datasetLabel, record) =>
                    setDrawerSelection({ kind: 'clean', datasetKey, datasetLabel, record })
                  }
                />
              )}

              {activeView === 'schemas' && <SchemasView datasets={payload.datasets} />}

              {activeView === 'runs' && (
                <RunsAuditView
                  datasets={payload.datasets}
                  generatedAtUtc={payload.generated_at_utc}
                  maskPii={maskPii}
                  onToggleMaskPii={() => setMaskPii((prev) => !prev)}
                  onCopy={handleCopy}
                />
              )}

              {activeView === 'projects' && (
                <ProjectsView
                  onOpenProject={(pid) => {
                    setActiveProjectId(pid);
                    setActiveView('studio');
                  }}
                  onGoToImport={() => setActiveView('import')}
                  onNotify={pushToast}
                  onDataChanged={() => void fetchData(false)}
                />
              )}

              {activeView === 'import' && (
                <ImportStudioView
                  onProjectCreated={(pid) => {
                    void fetchData(false);
                    setActiveProjectId(pid);
                    setActiveView('studio');
                  }}
                  onNotify={pushToast}
                />
              )}

              {activeView === 'studio' && activeProjectId && (
                <DataStudioView
                  projectId={activeProjectId}
                  onBack={() => {
                    void fetchData(false);
                    setActiveView('projects');
                  }}
                  onOpenGrid={(pid) => {
                    setActiveProjectId(pid);
                    setActiveView('workspace');
                  }}
                  onNotify={pushToast}
                  onDataChanged={() => void fetchData(false)}
                />
              )}

              {activeView === 'workspace' && activeProjectId && (
                <WorkspaceView
                  projectId={activeProjectId}
                  onBack={() => {
                    window.history.replaceState({}, '', window.location.pathname);
                    void fetchData(false);
                    setActiveView('studio');
                  }}
                  onNotify={pushToast}
                  onDataChanged={() => void fetchData(false)}
                />
              )}
            </>
          )}
        </main>
      </div>

      <DetailDrawer
        selection={drawerSelection}
        onClose={() => setDrawerSelection(null)}
        maskPii={maskPii}
        onCopy={handleCopy}
      />

      <ToastContainer toasts={toasts} onDismiss={dismissToast} />
    </div>
  );
}

export default App;
