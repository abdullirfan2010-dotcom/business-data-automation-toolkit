import { useCallback, useEffect, useRef, useState } from 'react';
import {
  Archive,
  ArrowUpDown,
  FolderOpen,
  Pencil,
  Plus,
  Search,
  Trash2,
  Upload,
} from 'lucide-react';
import { api, type ProjectMeta } from '../utils/api';
import { formatNumber, formatTimestamp } from '../utils/format';

interface ProjectsViewProps {
  onOpenProject: (projectId: string) => void;
  onGoToImport: () => void;
  onNotify: (msg: string, tone?: 'success' | 'info' | 'warning') => void;
  onDataChanged: () => void;
}

export function ProjectsView({ onOpenProject, onGoToImport, onNotify, onDataChanged }: ProjectsViewProps) {
  const [projects, setProjects] = useState<ProjectMeta[]>([]);
  const [sortBy, setSortBy] = useState<'updated_at' | 'name' | 'row_count'>('updated_at');
  const [search, setSearch] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [renamingId, setRenamingId] = useState<string | null>(null);
  const [renameValue, setRenameValue] = useState('');
  const archiveInputRef = useRef<HTMLInputElement>(null);

  const loadProjects = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.listProjects(sortBy, sortBy !== 'name');
      setProjects(res.projects);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to reach backend API');
    } finally {
      setLoading(false);
    }
  }, [sortBy]);

  useEffect(() => {
    void loadProjects();
  }, [loadProjects]);

  const filtered = projects.filter((p) => {
    const q = search.trim().toLowerCase();
    if (!q) return true;
    return (
      p.name.toLowerCase().includes(q) ||
      p.project_id.toLowerCase().includes(q) ||
      p.tags.some((t) => t.toLowerCase().includes(q)) ||
      p.description.toLowerCase().includes(q)
    );
  });

  const handleRenameSubmit = async (projectId: string) => {
    if (!renameValue.trim()) return;
    try {
      await api.renameProject(projectId, renameValue.trim());
      setRenamingId(null);
      onNotify('Project renamed.', 'success');
      onDataChanged();
      void loadProjects();
    } catch (err) {
      onNotify(err instanceof Error ? err.message : 'Rename failed', 'warning');
    }
  };

  const handleDelete = async (proj: ProjectMeta) => {
    const ok = window.confirm(
      `Permanently delete "${proj.name}" (${proj.project_id}) and its isolated workspace folder?`
    );
    if (!ok) return;
    try {
      await api.deleteProject(proj.project_id);
      onNotify(`Deleted ${proj.name}.`, 'info');
      onDataChanged();
      void loadProjects();
    } catch (err) {
      onNotify(err instanceof Error ? err.message : 'Delete failed', 'warning');
    }
  };

  const handleImportArchive = async (file: File) => {
    try {
      const res = await api.importArchive(file);
      onNotify(`Imported archive as "${res.project.name}".`, 'success');
      onDataChanged();
      void loadProjects();
    } catch (err) {
      onNotify(err instanceof Error ? err.message : 'Archive import failed', 'warning');
    }
  };

  return (
    <div className="animate-view-in space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h2 className="text-[20px] font-semibold tracking-[-0.02em] text-[#F4F3F8]">
            Open Project Workspaces
          </h2>
          <p className="mt-1 text-[13.5px] text-[#A5A3B2]">
            Non-destructive isolated workspaces with full Undo/Redo history and <span className="font-num">.tar.gz</span> archive portability.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <input
            ref={archiveInputRef}
            type="file"
            accept=".tar.gz,.tgz"
            className="hidden"
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) void handleImportArchive(f);
              e.target.value = '';
            }}
          />
          <button
            type="button"
            onClick={() => archiveInputRef.current?.click()}
            className="inline-flex items-center gap-2 rounded-lg border border-[#363741] bg-[#24252D] px-3.5 py-2 text-[13px] font-medium text-[#F4F3F8] hover:border-[#4A4B59]"
          >
            <Upload className="h-3.5 w-3.5 text-[#9B8AFB]" aria-hidden="true" />
            Import Archive (.tar.gz)
          </button>
          <button
            type="button"
            onClick={onGoToImport}
            className="inline-flex items-center gap-2 rounded-lg bg-[#9B8AFB] px-4 py-2 text-[13px] font-medium text-[#17181D] hover:bg-[#ABA0FC]"
          >
            <Plus className="h-4 w-4" aria-hidden="true" />
            New Project (Import)
          </button>
        </div>
      </div>

      {error && (
        <div className="surface-card rounded-xl border-[#FCA5A5]/40 p-5">
          <p className="text-[14px] font-semibold text-[#FCA5A5]">Python Backend Disconnected</p>
          <p className="mt-1 text-[13px] text-[#A5A3B2]">{error}</p>
          <pre className="font-num mt-3 overflow-x-auto rounded-lg border border-[#363741] bg-[#17181D] px-3.5 py-2.5 text-[12px] text-[#F4F3F8]">
            python -m uvicorn datakit.api:app --reload --port 8000
          </pre>
          <button
            type="button"
            onClick={() => void loadProjects()}
            className="mt-3 rounded-lg border border-[#363741] bg-[#2C2D36] px-3.5 py-1.5 text-[12.5px] font-medium text-[#F4F3F8] hover:border-[#4A4B59]"
          >
            Retry Connection
          </button>
        </div>
      )}

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="relative">
          <Search
            className="pointer-events-none absolute top-1/2 left-3 h-3.5 w-3.5 -translate-y-1/2 text-[#A5A3B2]"
            aria-hidden="true"
          />
          <input
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search name, ID, or tags..."
            className="w-64 rounded-lg border border-[#363741] bg-[#1D1E25] py-1.5 pr-3 pl-8 text-[13px] text-[#F4F3F8] placeholder:text-[#A5A3B2]"
          />
        </div>

        <div className="inline-flex items-center gap-2 text-[12.5px] text-[#A5A3B2]">
          <ArrowUpDown className="h-3.5 w-3.5" aria-hidden="true" />
          <select
            value={sortBy}
            onChange={(e) => setSortBy(e.target.value as 'updated_at' | 'name' | 'row_count')}
            aria-label="Sort projects"
            className="rounded-lg border border-[#363741] bg-[#1D1E25] px-3 py-1.5 text-[13px] text-[#F4F3F8]"
          >
            <option value="updated_at">Last Modified</option>
            <option value="name">Title (A–Z)</option>
            <option value="row_count">Row Count</option>
          </select>
        </div>
      </div>

      <div className="surface-card rounded-xl">
        <div className="overflow-x-auto">
          <table className="w-full min-w-[780px] border-collapse text-left">
            <thead>
              <tr className="border-b border-[#363741] text-[11.5px] font-semibold tracking-[0.04em] text-[#A5A3B2] uppercase">
                <th className="px-5 py-3">Project / ID</th>
                <th className="px-4 py-3">Tags</th>
                <th className="px-4 py-3 text-right">Rows</th>
                <th className="px-4 py-3 text-right">History</th>
                <th className="px-4 py-3">Updated</th>
                <th className="px-5 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody>
              {loading ? (
                [1, 2, 3].map((i) => (
                  <tr key={i} className="border-b border-[#363741] last:border-b-0">
                    <td colSpan={6} className="px-5 py-4">
                      <div className="skeleton h-4 w-full" />
                    </td>
                  </tr>
                ))
              ) : filtered.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-5 py-12 text-center">
                    <p className="text-[14px] font-medium text-[#F4F3F8]">
                      No project workspaces yet
                    </p>
                    <p className="mt-1 text-[13px] text-[#A5A3B2]">
                      Projects must be initialized by importing data from Import Studio or a <span className="font-num">.tar.gz</span> archive.
                    </p>
                    <button
                      type="button"
                      onClick={onGoToImport}
                      className="mt-4 rounded-lg bg-[#9B8AFB] px-4 py-1.5 text-[13px] font-medium text-[#17181D] hover:bg-[#ABA0FC]"
                    >
                      Open Import Studio
                    </button>
                  </td>
                </tr>
              ) : (
                filtered.map((proj) => (
                  <tr
                    key={proj.project_id}
                    className="border-b border-[#363741] transition-colors last:border-b-0 hover:bg-[#2C2D36]/50"
                  >
                    <td className="px-5 py-3.5">
                      {renamingId === proj.project_id ? (
                        <div className="flex items-center gap-2">
                          <input
                            type="text"
                            value={renameValue}
                            onChange={(e) => setRenameValue(e.target.value)}
                            className="rounded border border-[#9B8AFB] bg-[#17181D] px-2 py-1 text-[13px] text-[#F4F3F8]"
                            onKeyDown={(e) => {
                              if (e.key === 'Enter') void handleRenameSubmit(proj.project_id);
                              if (e.key === 'Escape') setRenamingId(null);
                            }}
                            autoFocus
                          />
                          <button
                            type="button"
                            onClick={() => void handleRenameSubmit(proj.project_id)}
                            className="text-[12px] font-medium text-[#6EE7B7]"
                          >
                            Save
                          </button>
                        </div>
                      ) : (
                        <button
                          type="button"
                          onClick={() => onOpenProject(proj.project_id)}
                          className="text-left"
                        >
                          <p className="text-[13.5px] font-medium text-[#F4F3F8] hover:text-[#ABA0FC]">
                            {proj.name}
                          </p>
                          <p className="font-num mt-0.5 text-[11.5px] text-[#A5A3B2]">
                            {proj.project_id}
                          </p>
                        </button>
                      )}
                    </td>
                    <td className="px-4 py-3.5 text-[12px] text-[#A5A3B2]">
                      {proj.tags.length > 0 ? proj.tags.join(', ') : '—'}
                    </td>
                    <td className="font-num px-4 py-3.5 text-right text-[13px] text-[#F4F3F8]">
                      {formatNumber(proj.row_count)}
                    </td>
                    <td className="font-num px-4 py-3.5 text-right text-[12.5px] text-[#A5A3B2]">
                      {proj.undo_count} edit(s)
                    </td>
                    <td className="font-num px-4 py-3.5 text-[12.5px] text-[#A5A3B2]">
                      {formatTimestamp(proj.updated_at)}
                    </td>
                    <td className="px-5 py-3.5 text-right">
                      <div className="inline-flex items-center gap-1.5">
                        <button
                          type="button"
                          onClick={() => onOpenProject(proj.project_id)}
                          className="inline-flex items-center gap-1 rounded-md border border-[#363741] bg-[#1D1E25] px-2.5 py-1 text-[12px] font-medium text-[#9B8AFB] hover:border-[#4A4B59]"
                        >
                          <FolderOpen className="h-3.5 w-3.5" aria-hidden="true" />
                          Open
                        </button>
                        <button
                          type="button"
                          onClick={() => {
                            setRenamingId(proj.project_id);
                            setRenameValue(proj.name);
                          }}
                          title="Rename project"
                          className="rounded-md border border-[#363741] bg-[#1D1E25] p-1.5 text-[#A5A3B2] hover:border-[#4A4B59] hover:text-[#F4F3F8]"
                        >
                          <Pencil className="h-3.5 w-3.5" aria-hidden="true" />
                        </button>
                        <a
                          href={api.archiveUrl(proj.project_id)}
                          title="Export .tar.gz archive (data + history)"
                          className="rounded-md border border-[#363741] bg-[#1D1E25] p-1.5 text-[#A5A3B2] hover:border-[#4A4B59] hover:text-[#6EE7B7]"
                        >
                          <Archive className="h-3.5 w-3.5" aria-hidden="true" />
                        </a>
                        <button
                          type="button"
                          onClick={() => void handleDelete(proj)}
                          title="Permanently delete project"
                          className="rounded-md border border-[#363741] bg-[#1D1E25] p-1.5 text-[#A5A3B2] hover:border-[#4A4B59] hover:text-[#FCA5A5]"
                        >
                          <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                        </button>
                      </div>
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
