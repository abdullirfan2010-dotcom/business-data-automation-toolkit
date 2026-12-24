import { useCallback, useEffect, useState } from 'react';
import {
  Archive,
  ArrowLeft,
  ChevronLeft,
  ChevronRight,
  Download,
  Flag,
  Link2,
  Redo2,
  Search,
  Star,
  Undo2,
  Wand2,
} from 'lucide-react';
import { api, type GridResponse } from '../utils/api';
import { formatNumber } from '../utils/format';

interface WorkspaceViewProps {
  projectId: string;
  onBack: () => void;
  onNotify: (msg: string, tone?: 'success' | 'info' | 'warning') => void;
  onDataChanged: () => void;
}

export function WorkspaceView({ projectId, onBack, onNotify, onDataChanged }: WorkspaceViewProps) {
  const [grid, setGrid] = useState<GridResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Hydrate initial view state from Permalink query params (not persisted on close per spec!)
  const initialParams = new URLSearchParams(window.location.search);
  const [search, setSearch] = useState(initialParams.get('q') ?? '');
  const [filterCol, setFilterCol] = useState(initialParams.get('fc') ?? '');
  const [filterVal, setFilterVal] = useState(initialParams.get('fv') ?? '');
  const [sortCol, setSortCol] = useState(initialParams.get('sc') ?? '');
  const [sortDir, setSortDir] = useState<'asc' | 'desc'>(
    initialParams.get('sd') === 'desc' ? 'desc' : 'asc'
  );
  const [onlyStarred, setOnlyStarred] = useState(initialParams.get('star') === '1');
  const [onlyFlagged, setOnlyFlagged] = useState(initialParams.get('flag') === '1');
  const [page, setPage] = useState(1);

  const [editing, setEditing] = useState<{ row: number; col: string; val: string } | null>(null);
  const [transformCol, setTransformCol] = useState('');
  const [transformMode, setTransformMode] = useState('trim');

  const fetchGrid = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const params = new URLSearchParams({
        page: String(page),
        page_size: '25',
        search,
        sort_col: sortCol,
        sort_dir: sortDir,
        filter_col: filterCol,
        filter_val: filterVal,
        only_starred: String(onlyStarred),
        only_flagged: String(onlyFlagged),
      });
      const res = await api.getProjectGrid(projectId, params);
      setGrid(res);
      if (!transformCol && res.columns[0]) setTransformCol(res.columns[0]);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load workspace grid');
    } finally {
      setLoading(false);
    }
  }, [projectId, page, search, sortCol, sortDir, filterCol, filterVal, onlyStarred, onlyFlagged, transformCol]);

  useEffect(() => {
    void fetchGrid();
  }, [fetchGrid]);

  const handleCopyPermalink = async () => {
    const params = new URLSearchParams({ project: projectId });
    if (search) params.set('q', search);
    if (filterCol && filterVal) {
      params.set('fc', filterCol);
      params.set('fv', filterVal);
    }
    if (sortCol) {
      params.set('sc', sortCol);
      params.set('sd', sortDir);
    }
    if (onlyStarred) params.set('star', '1');
    if (onlyFlagged) params.set('flag', '1');
    const url = `${window.location.origin}${window.location.pathname}?${params.toString()}`;
    window.history.replaceState({}, '', `?${params.toString()}`);
    try {
      await navigator.clipboard.writeText(url);
      onNotify('Permalink copied to clipboard.', 'success');
    } catch {
      onNotify('Permalink updated in address bar.', 'info');
    }
  };

  const handleSaveEdit = async () => {
    if (!editing) return;
    try {
      await api.editCell(projectId, editing.row, editing.col, editing.val);
      setEditing(null);
      onNotify('Cell updated (saved to Undo history).', 'success');
      onDataChanged();
      void fetchGrid();
    } catch (err) {
      onNotify(err instanceof Error ? err.message : 'Edit failed', 'warning');
    }
  };

  const handleToggle = async (rowIndex: number, field: 'starred' | 'flagged', next: boolean) => {
    try {
      await api.toggleFlag(projectId, rowIndex, field, next);
      void fetchGrid();
    } catch (err) {
      onNotify(err instanceof Error ? err.message : 'Flag update failed', 'warning');
    }
  };

  const handleUndo = async () => {
    try {
      const res = await api.undo(projectId);
      if (res.ok) {
        onNotify('Undid last operation.', 'info');
        void fetchGrid();
      }
    } catch (err) {
      onNotify(err instanceof Error ? err.message : 'Undo failed', 'warning');
    }
  };

  const handleRedo = async () => {
    try {
      const res = await api.redo(projectId);
      if (res.ok) {
        onNotify('Redid operation.', 'info');
        void fetchGrid();
      }
    } catch (err) {
      onNotify(err instanceof Error ? err.message : 'Redo failed', 'warning');
    }
  };

  const handleTransform = async () => {
    if (!transformCol) return;
    try {
      const res = await api.transformColumn(projectId, transformCol, transformMode);
      if (res.changed) {
        onNotify(`Transformed ${res.affected_rows} cell(s) in ${transformCol}.`, 'success');
        onDataChanged();
        void fetchGrid();
      } else {
        onNotify('No cells needed transformation.', 'info');
      }
    } catch (err) {
      onNotify(err instanceof Error ? err.message : 'Transform failed', 'warning');
    }
  };

  const totalPages = grid ? Math.max(1, Math.ceil(grid.total_rows / grid.page_size)) : 1;

  return (
    <div className="animate-view-in space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={onBack}
            className="inline-flex items-center gap-1.5 rounded-lg border border-[#363741] bg-[#24252D] px-3 py-1.5 text-[12.5px] font-medium text-[#F4F3F8] hover:border-[#4A4B59]"
          >
            <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
            Studio
          </button>
          <div>
            <h2 className="text-[18px] font-semibold tracking-[-0.02em] text-[#F4F3F8]">
              Refinement Grid
            </h2>
            <p className="font-num text-[12px] text-[#A5A3B2]">
              {projectId} · Autosave every 5 min · Double-click any cell to edit
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            disabled={!grid || grid.undo_count === 0}
            onClick={() => void handleUndo()}
            className="inline-flex items-center gap-1.5 rounded-lg border border-[#363741] bg-[#24252D] px-3 py-1.5 text-[12.5px] text-[#F4F3F8] hover:border-[#4A4B59] disabled:opacity-40"
          >
            <Undo2 className="h-3.5 w-3.5 text-[#9B8AFB]" aria-hidden="true" />
            Undo ({grid?.undo_count ?? 0})
          </button>
          <button
            type="button"
            disabled={!grid || grid.redo_count === 0}
            onClick={() => void handleRedo()}
            className="inline-flex items-center gap-1.5 rounded-lg border border-[#363741] bg-[#24252D] px-3 py-1.5 text-[12.5px] text-[#F4F3F8] hover:border-[#4A4B59] disabled:opacity-40"
          >
            <Redo2 className="h-3.5 w-3.5 text-[#9B8AFB]" aria-hidden="true" />
            Redo ({grid?.redo_count ?? 0})
          </button>
          <button
            type="button"
            onClick={() => void handleCopyPermalink()}
            className="inline-flex items-center gap-1.5 rounded-lg border border-[#363741] bg-[#24252D] px-3 py-1.5 text-[12.5px] text-[#F4F3F8] hover:border-[#4A4B59]"
          >
            <Link2 className="h-3.5 w-3.5 text-[#9B8AFB]" aria-hidden="true" />
            Permalink
          </button>
          <a
            href={api.exportUrl(projectId, 'csv')}
            className="inline-flex items-center gap-1.5 rounded-lg border border-[#363741] bg-[#24252D] px-3 py-1.5 text-[12.5px] text-[#F4F3F8] hover:border-[#4A4B59]"
          >
            <Download className="h-3.5 w-3.5 text-[#6EE7B7]" aria-hidden="true" />
            CSV
          </a>
          <a
            href={api.archiveUrl(projectId)}
            className="inline-flex items-center gap-1.5 rounded-lg border border-[#363741] bg-[#24252D] px-3 py-1.5 text-[12.5px] text-[#F4F3F8] hover:border-[#4A4B59]"
          >
            <Archive className="h-3.5 w-3.5 text-[#A5A3B2]" aria-hidden="true" />
            .tar.gz
          </a>
        </div>
      </div>

      {/* Filter & Column Transform Bar */}
      <div className="surface-card flex flex-wrap items-center justify-between gap-3 rounded-xl p-3.5">
        <div className="flex flex-wrap items-center gap-2">
          <div className="relative">
            <Search
              className="pointer-events-none absolute top-1/2 left-2.5 h-3.5 w-3.5 -translate-y-1/2 text-[#A5A3B2]"
              aria-hidden="true"
            />
            <input
              type="search"
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(1);
              }}
              placeholder="Filter rows..."
              className="w-48 rounded-lg border border-[#363741] bg-[#1D1E25] py-1.5 pr-3 pl-8 text-[12.5px] text-[#F4F3F8]"
            />
          </div>
          <button
            type="button"
            onClick={() => {
              setOnlyStarred((v) => !v);
              setPage(1);
            }}
            className={`inline-flex items-center gap-1 rounded-lg border px-2.5 py-1.5 text-[12px] ${
              onlyStarred
                ? 'border-[#FCD34D] bg-[#2C2D36] text-[#FCD34D]'
                : 'border-[#363741] bg-[#1D1E25] text-[#A5A3B2]'
            }`}
          >
            <Star className="h-3.5 w-3.5" aria-hidden="true" />
            Starred
          </button>
          <button
            type="button"
            onClick={() => {
              setOnlyFlagged((v) => !v);
              setPage(1);
            }}
            className={`inline-flex items-center gap-1 rounded-lg border px-2.5 py-1.5 text-[12px] ${
              onlyFlagged
                ? 'border-[#FCA5A5] bg-[#2C2D36] text-[#FCA5A5]'
                : 'border-[#363741] bg-[#1D1E25] text-[#A5A3B2]'
            }`}
          >
            <Flag className="h-3.5 w-3.5" aria-hidden="true" />
            Flagged
          </button>
          {filterCol && filterVal && (
            <button
              type="button"
              onClick={() => {
                setFilterCol('');
                setFilterVal('');
                setPage(1);
              }}
              className="font-num rounded-lg border border-[#9B8AFB] bg-[#2C2D36] px-2.5 py-1 text-[11.5px] text-[#F4F3F8]"
            >
              {filterCol} = {filterVal} ×
            </button>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            value={transformCol}
            onChange={(e) => setTransformCol(e.target.value)}
            className="font-num rounded-lg border border-[#363741] bg-[#1D1E25] px-2.5 py-1.5 text-[12px] text-[#F4F3F8]"
          >
            {(grid?.columns ?? []).map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>
          <select
            value={transformMode}
            onChange={(e) => setTransformMode(e.target.value)}
            className="rounded-lg border border-[#363741] bg-[#1D1E25] px-2.5 py-1.5 text-[12px] text-[#F4F3F8]"
          >
            <option value="trim">Trim whitespace</option>
            <option value="lower">lowercase</option>
            <option value="upper">UPPERCASE</option>
            <option value="title">Title Case</option>
          </select>
          <button
            type="button"
            onClick={() => void handleTransform()}
            className="inline-flex items-center gap-1 rounded-lg bg-[#9B8AFB] px-3 py-1.5 text-[12px] font-medium text-[#17181D] hover:bg-[#ABA0FC]"
          >
            <Wand2 className="h-3.5 w-3.5" aria-hidden="true" />
            Apply
          </button>
        </div>
      </div>

      {/* Quick Facets */}
      {grid && Object.keys(grid.facets).length > 0 && (
        <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
          {Object.entries(grid.facets)
            .slice(0, 3)
            .map(([col, vals]) => (
              <div key={col} className="surface-card rounded-lg p-3.5">
                <p className="font-num text-[11.5px] font-semibold text-[#9B8AFB] uppercase">
                  Facet: {col}
                </p>
                <div className="mt-2 flex max-h-24 flex-wrap gap-1.5 overflow-y-auto">
                  {vals.slice(0, 6).map((f) => (
                    <button
                      key={f.value}
                      type="button"
                      onClick={() => {
                        setFilterCol(col);
                        setFilterVal(f.value === '<blank>' ? '' : f.value);
                        setPage(1);
                      }}
                      className="font-num rounded border border-[#363741] bg-[#1D1E25] px-2 py-0.5 text-[11px] text-[#F4F3F8] hover:border-[#9B8AFB]"
                    >
                      {f.value} ({f.count})
                    </button>
                  ))}
                </div>
              </div>
            ))}
        </div>
      )}

      {error && (
        <div className="rounded-lg border border-[#FCA5A5]/40 bg-[#FCA5A5]/10 px-4 py-3 text-[13px] text-[#FCA5A5]">
          {error}
        </div>
      )}

      {/* Editable Data Grid */}
      <div className="surface-card rounded-xl">
        <div className="overflow-x-auto">
          <table className="w-full min-w-[780px] border-collapse text-left">
            <thead>
              <tr className="border-b border-[#363741] text-[11px] font-semibold tracking-[0.04em] text-[#A5A3B2] uppercase">
                <th className="w-20 px-3 py-3 text-center">#</th>
                {(grid?.columns ?? []).map((col) => (
                  <th
                    key={col}
                    onClick={() => {
                      if (sortCol === col) setSortDir((d) => (d === 'asc' ? 'desc' : 'asc'));
                      else {
                        setSortCol(col);
                        setSortDir('asc');
                      }
                    }}
                    className="font-num cursor-pointer px-4 py-3 whitespace-nowrap hover:text-[#F4F3F8]"
                  >
                    {col} {sortCol === col ? (sortDir === 'asc' ? '↑' : '↓') : ''}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {loading ? (
                [1, 2, 3, 4].map((r) => (
                  <tr key={r} className="border-b border-[#363741]">
                    <td colSpan={Math.max(2, (grid?.columns.length ?? 4) + 1)} className="px-4 py-3.5">
                      <div className="skeleton h-4 w-full" />
                    </td>
                  </tr>
                ))
              ) : (grid?.rows ?? []).length === 0 ? (
                <tr>
                  <td
                    colSpan={Math.max(2, (grid?.columns.length ?? 4) + 1)}
                    className="px-5 py-10 text-center text-[13px] text-[#A5A3B2]"
                  >
                    No rows match active filters.
                  </td>
                </tr>
              ) : (
                (grid?.rows ?? []).map((row) => (
                  <tr
                    key={row.row_index}
                    className="border-b border-[#363741] last:border-b-0 hover:bg-[#2C2D36]/40"
                  >
                    <td className="px-3 py-2.5 text-center">
                      <div className="inline-flex items-center gap-1.5">
                        <button
                          type="button"
                          onClick={() => void handleToggle(row.row_index, 'starred', !row.starred)}
                          aria-label="Star row"
                        >
                          <Star
                            className="h-3.5 w-3.5"
                            style={{
                              color: row.starred ? '#FCD34D' : '#A5A3B2',
                              fill: row.starred ? '#FCD34D' : 'none',
                            }}
                          />
                        </button>
                        <button
                          type="button"
                          onClick={() => void handleToggle(row.row_index, 'flagged', !row.flagged)}
                          aria-label="Flag row"
                        >
                          <Flag
                            className="h-3.5 w-3.5"
                            style={{
                              color: row.flagged ? '#FCA5A5' : '#A5A3B2',
                              fill: row.flagged ? '#FCA5A5' : 'none',
                            }}
                          />
                        </button>
                        <span className="font-num text-[11px] text-[#A5A3B2]">
                          {row.row_index + 1}
                        </span>
                      </div>
                    </td>
                    {(grid?.columns ?? []).map((col) => {
                      const isEditing = editing?.row === row.row_index && editing.col === col;
                      const cellVal = row.data[col] ?? '';
                      return (
                        <td
                          key={col}
                          onDoubleClick={() =>
                            setEditing({ row: row.row_index, col, val: cellVal })
                          }
                          className="font-num max-w-[200px] truncate px-4 py-2 text-[12.5px] whitespace-nowrap text-[#F4F3F8]"
                          title="Double-click to edit"
                        >
                          {isEditing ? (
                            <input
                              type="text"
                              value={editing.val}
                              onChange={(e) => setEditing({ ...editing, val: e.target.value })}
                              onBlur={() => void handleSaveEdit()}
                              onKeyDown={(e) => {
                                if (e.key === 'Enter') void handleSaveEdit();
                                if (e.key === 'Escape') setEditing(null);
                              }}
                              autoFocus
                              className="w-full rounded border border-[#9B8AFB] bg-[#17181D] px-2 py-0.5 text-[12.5px] text-[#F4F3F8]"
                            />
                          ) : (
                            cellVal || <span className="text-[#A5A3B2]/50">—</span>
                          )}
                        </td>
                      );
                    })}
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        <div className="flex items-center justify-between border-t border-[#363741] px-5 py-3">
          <p className="font-num text-[12.5px] text-[#A5A3B2]">
            Page {page} of {totalPages} ({formatNumber(grid?.total_rows ?? 0)} / {formatNumber(grid?.unfiltered_rows ?? 0)} rows)
          </p>
          <div className="flex items-center gap-2">
            <button
              type="button"
              disabled={page <= 1}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
              className="inline-flex items-center gap-1 rounded-lg border border-[#363741] bg-[#1D1E25] px-2.5 py-1 text-[12px] text-[#F4F3F8] disabled:opacity-40"
            >
              <ChevronLeft className="h-3.5 w-3.5" aria-hidden="true" />
              Prev
            </button>
            <button
              type="button"
              disabled={page >= totalPages}
              onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
              className="inline-flex items-center gap-1 rounded-lg border border-[#363741] bg-[#1D1E25] px-2.5 py-1 text-[12px] text-[#F4F3F8] disabled:opacity-40"
            >
              Next
              <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
