import { useEffect, useState } from 'react';
import {
  ClipboardPaste,
  Database,
  Eye,
  FileSpreadsheet,
  Globe,
  HardDrive,
  Sparkles,
} from 'lucide-react';
import { api, type PreviewResponse, type SavedSqlConnection } from '../utils/api';
import { formatNumber } from '../utils/format';

type ImportSource = 'local' | 'url' | 'clipboard' | 'sql' | 'gsheet';

interface ImportStudioViewProps {
  onProjectCreated: (projectId: string) => void;
  onNotify: (msg: string, tone?: 'success' | 'info' | 'warning') => void;
}

const SOURCE_TABS: Array<{ id: ImportSource; label: string; Icon: typeof HardDrive }> = [
  { id: 'local', label: 'Local / Archive', Icon: HardDrive },
  { id: 'url', label: 'Web URLs', Icon: Globe },
  { id: 'clipboard', label: 'Clipboard', Icon: ClipboardPaste },
  { id: 'sql', label: 'SQLite / SQL', Icon: Database },
  { id: 'gsheet', label: 'Google Sheet URL', Icon: FileSpreadsheet },
];

export function ImportStudioView({ onProjectCreated, onNotify }: ImportStudioViewProps) {
  const [source, setSource] = useState<ImportSource>('local');
  const [projectName, setProjectName] = useState('');
  const [tags, setTags] = useState('');
  const [description, setDescription] = useState('');

  // Parsing options
  const [formatOverride, setFormatOverride] = useState('auto');
  const [separator, setSeparator] = useState('');
  const [headerRow, setHeaderRow] = useState(1);
  const [skipRows, setSkipRows] = useState(0);
  const [rowLimit, setRowLimit] = useState(0);
  const [encoding, setEncoding] = useState('auto');
  const [sheetName, setSheetName] = useState('');
  const [storeArchiveFile, setStoreArchiveFile] = useState(false);

  // Source-specific inputs
  const [selectedFiles, setSelectedFiles] = useState<File[]>([]);
  const [urlText, setUrlText] = useState('');
  const [clipboardText, setClipboardText] = useState('');
  const [dbPath, setDbPath] = useState('');
  const [sqlEngine, setSqlEngine] = useState('sqlite');
  const [sqlConnName, setSqlConnName] = useState('Local SQLite DB');
  const [sqlQuery, setSqlQuery] = useState('SELECT * FROM orders LIMIT 200');
  const [sqlTables, setSqlTables] = useState<string[]>([]);
  const [savedConns, setSavedConns] = useState<SavedSqlConnection[]>([]);
  const [gsheetUrl, setGsheetUrl] = useState('');

  const [preview, setPreview] = useState<PreviewResponse | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .listSqlConnections()
      .then((res) => setSavedConns(res.connections))
      .catch(() => {});
  }, []);

  const buildFileForm = () => {
    const form = new FormData();
    selectedFiles.forEach((f) => form.append('files', f));
    form.append('name', projectName.trim() || selectedFiles[0]?.name || 'Local Import');
    form.append('tags', tags);
    form.append('description', description);
    form.append('format_override', formatOverride);
    form.append('separator', separator);
    form.append('header_row', String(headerRow));
    form.append('skip_rows', String(skipRows));
    form.append('row_limit', String(rowLimit));
    form.append('encoding', encoding);
    form.append('sheet_name', sheetName);
    form.append('store_archive_file', String(storeArchiveFile));
    return form;
  };

  const handlePreview = async () => {
    setBusy(true);
    setError(null);
    setPreview(null);
    try {
      let res: PreviewResponse;
      if (source === 'local') {
        if (selectedFiles.length === 0) throw new Error('Select one or more local files or archives first.');
        res = await api.previewFiles(buildFileForm());
      } else if (source === 'clipboard') {
        res = await api.previewClipboard({
          text: clipboardText,
          format_override: formatOverride,
          separator: separator || null,
          header_row: headerRow,
          skip_rows: skipRows,
          row_limit: rowLimit || null,
          encoding,
        });
      } else if (source === 'url' || source === 'gsheet') {
        const urls = (source === 'gsheet' ? [gsheetUrl] : urlText.split('\n'))
          .map((u) => u.trim())
          .filter(Boolean);
        res = await api.previewUrls({
          urls,
          allow_gsheets: source === 'gsheet',
          format_override: formatOverride,
          separator: separator || null,
          header_row: headerRow,
          skip_rows: skipRows,
          row_limit: rowLimit || null,
          encoding,
        });
      } else {
        const sqlRes = await api.querySql({
          engine: sqlEngine,
          database: dbPath,
          query: sqlQuery,
          row_limit: rowLimit || 1000,
        });
        setSqlTables(sqlRes.tables);
        res = sqlRes;
      }
      setPreview(res);
      onNotify(`Preview ready: ${formatNumber(res.total_rows)} rows detected.`, 'info');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Preview failed');
    } finally {
      setBusy(false);
    }
  };

  const handleCreateProject = async () => {
    setBusy(true);
    setError(null);
    try {
      let projectId: string;
      if (source === 'local') {
        if (selectedFiles.length === 0) throw new Error('Select at least one file to import.');
        const res = await api.importFiles(buildFileForm());
        projectId = res.project.project_id;
      } else if (source === 'clipboard') {
        const res = await api.importClipboard({
          text: clipboardText,
          name: projectName.trim() || 'Clipboard Import',
          tags: tags.split(',').map((t) => t.trim()).filter(Boolean),
          description,
          format_override: formatOverride,
          separator: separator || null,
          header_row: headerRow,
          skip_rows: skipRows,
          row_limit: rowLimit || null,
          encoding,
        });
        projectId = res.project.project_id;
      } else if (source === 'url' || source === 'gsheet') {
        const urls = (source === 'gsheet' ? [gsheetUrl] : urlText.split('\n'))
          .map((u) => u.trim())
          .filter(Boolean);
        const res = await api.importUrls({
          urls,
          allow_gsheets: source === 'gsheet',
          name: projectName.trim() || (source === 'gsheet' ? 'Google Sheet Import' : 'Web URL Import'),
          tags: tags.split(',').map((t) => t.trim()).filter(Boolean),
          description,
          format_override: formatOverride,
          separator: separator || null,
          header_row: headerRow,
          skip_rows: skipRows,
          row_limit: rowLimit || null,
          encoding,
        });
        projectId = res.project.project_id;
      } else {
        const res = await api.importSql({
          engine: sqlEngine,
          database: dbPath,
          query: sqlQuery,
          project_name: projectName.trim() || 'SQLite Query Import',
          tags: tags.split(',').map((t) => t.trim()).filter(Boolean),
          row_limit: rowLimit || 1000,
        });
        projectId = res.project.project_id;
      }
      onNotify('Isolated workspace created (original source untouched).', 'success');
      onProjectCreated(projectId);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Project creation failed');
    } finally {
      setBusy(false);
    }
  };

  const handleTestSql = async () => {
    setError(null);
    try {
      const res = await api.testSql({
        name: sqlConnName,
        engine: sqlEngine,
        database: dbPath,
        save_connection: true,
      });
      setSqlTables(res.tables);
      if (res.saved_connections) setSavedConns(res.saved_connections);
      onNotify(`Connected read-only! Found ${res.tables.length} table(s).`, 'success');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'SQL connection test failed');
    }
  };

  return (
    <div className="animate-view-in space-y-6">
      <div>
        <h2 className="text-[20px] font-semibold tracking-[-0.02em] text-[#F4F3F8]">
          Import Studio
        </h2>
        <p className="mt-1 text-[13.5px] text-[#A5A3B2]">
          Preview up to 100 rows, configure encoding/headers/merge options, then initialize an isolated non-destructive workspace.
        </p>
      </div>

      {/* 5 Import Source Tabs */}
      <div
        className="inline-flex flex-wrap gap-1 rounded-lg border border-[#363741] bg-[#1D1E25] p-1"
        role="tablist"
        aria-label="Import sources"
      >
        {SOURCE_TABS.map(({ id, label, Icon }) => {
          const active = source === id;
          return (
            <button
              key={id}
              type="button"
              role="tab"
              aria-selected={active}
              onClick={() => {
                setSource(id);
                setPreview(null);
                setError(null);
              }}
              className={`inline-flex items-center gap-2 rounded-md px-3 py-1.5 text-[12.5px] font-medium transition-colors ${
                active
                  ? 'bg-[#2C2D36] text-[#F4F3F8]'
                  : 'text-[#A5A3B2] hover:text-[#F4F3F8]'
              }`}
            >
              <Icon className="h-3.5 w-3.5" style={{ color: active ? '#9B8AFB' : undefined }} aria-hidden="true" />
              {label}
            </button>
          );
        })}
      </div>

      {error && (
        <div className="rounded-lg border border-[#FCA5A5]/40 bg-[#FCA5A5]/10 px-4 py-3 text-[13px] text-[#FCA5A5]">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        {/* Source Input Panel */}
        <section className="surface-card rounded-xl p-5 lg:col-span-7">
          {source === 'local' && (
            <div className="space-y-4">
              <div>
                <h3 className="text-[15px] font-semibold text-[#F4F3F8]">
                  This Computer (Files &amp; Archives)
                </h3>
                <p className="mt-0.5 text-[12.5px] text-[#A5A3B2]">
                  CSV, TSV, TXT, JSON, XML, XLSX, plus archives (<span className="font-num">.zip, .tar.gz, .tgz, .tar.bz2, .gz, .bz2</span>). <span className="text-[#FCA5A5]">.rar is rejected cleanly.</span>
                </p>
              </div>
              <input
                type="file"
                multiple
                onChange={(e) => {
                  const list = Array.from(e.target.files ?? []);
                  setSelectedFiles(list);
                  if (!projectName && list[0]) {
                    setProjectName(list[0].name.replace(/\.[^.]+$/, ''));
                  }
                }}
                className="block w-full cursor-pointer rounded-lg border border-dashed border-[#4A4B59] bg-[#1D1E25] p-5 text-[13px] text-[#A5A3B2] file:mr-4 file:rounded-md file:border-0 file:bg-[#2C2D36] file:px-3 file:py-1.5 file:text-[12.5px] file:font-medium file:text-[#F4F3F8]"
              />
              {selectedFiles.length > 0 && (
                <div className="text-[12.5px] text-[#A5A3B2]">
                  Selected ({selectedFiles.length}):{' '}
                  <span className="font-num text-[#F4F3F8]">
                    {selectedFiles.map((f) => f.name).join(', ')}
                  </span>
                </div>
              )}
              <label className="inline-flex cursor-pointer items-center gap-2 text-[13px] text-[#F4F3F8]">
                <input
                  type="checkbox"
                  checked={storeArchiveFile}
                  onChange={(e) => setStoreArchiveFile(e.target.checked)}
                  className="accent-[#9B8AFB]"
                />
                Store archive file column (track originating archive)
              </label>
            </div>
          )}

          {source === 'url' && (
            <div className="space-y-3">
              <h3 className="text-[15px] font-semibold text-[#F4F3F8]">Web Addresses (URLs)</h3>
              <p className="text-[12.5px] text-[#A5A3B2]">
                Paste one or more direct HTTP(S) file URLs (one per line). Do not paste Google Sheets links here.
              </p>
              <textarea
                rows={4}
                value={urlText}
                onChange={(e) => setUrlText(e.target.value)}
                placeholder="https://example.com/orders.csv"
                className="font-num w-full rounded-lg border border-[#363741] bg-[#1D1E25] p-3 text-[12.5px] text-[#F4F3F8] placeholder:text-[#A5A3B2]/60"
              />
            </div>
          )}

          {source === 'clipboard' && (
            <div className="space-y-3">
              <h3 className="text-[15px] font-semibold text-[#F4F3F8]">Clipboard Paste</h3>
              <p className="text-[12.5px] text-[#A5A3B2]">
                Paste raw CSV, tab-separated Excel rows, or line-delimited plain text lists.
              </p>
              <textarea
                rows={6}
                value={clipboardText}
                onChange={(e) => setClipboardText(e.target.value)}
                placeholder={"order_id,customer,amount\nORD-1,Ayesha Khan,250.00\nORD-2,Bilal Ahmed,480.00"}
                className="font-num w-full rounded-lg border border-[#363741] bg-[#1D1E25] p-3 text-[12.5px] text-[#F4F3F8] placeholder:text-[#A5A3B2]/60"
              />
            </div>
          )}

          {source === 'sql' && (
            <div className="space-y-4">
              <div>
                <h3 className="text-[15px] font-semibold text-[#F4F3F8]">Database (Read-Only SQL)</h3>
                <p className="mt-0.5 text-[12.5px] text-[#A5A3B2]">
                  Local SQLite (<span className="font-num">.db/.sqlite</span>) opens strictly in read-only mode. Modifying queries (<span className="font-num">INSERT/UPDATE/DELETE/DROP</span>) are blocked.
                </p>
              </div>
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <select
                  value={sqlEngine}
                  onChange={(e) => setSqlEngine(e.target.value)}
                  className="rounded-lg border border-[#363741] bg-[#1D1E25] px-3 py-2 text-[13px] text-[#F4F3F8]"
                >
                  <option value="sqlite">SQLite (Local .db / .sqlite)</option>
                  <option value="postgresql">PostgreSQL (Driver required)</option>
                  <option value="mysql">MySQL / MariaDB (Driver required)</option>
                </select>
                <input
                  type="text"
                  value={sqlConnName}
                  onChange={(e) => setSqlConnName(e.target.value)}
                  placeholder="Connection nickname"
                  className="rounded-lg border border-[#363741] bg-[#1D1E25] px-3 py-2 text-[13px] text-[#F4F3F8]"
                />
              </div>
              <div className="flex gap-2">
                <input
                  type="text"
                  value={dbPath}
                  onChange={(e) => setDbPath(e.target.value)}
                  placeholder="C:\path\to\sample.db"
                  className="font-num flex-1 rounded-lg border border-[#363741] bg-[#1D1E25] px-3 py-2 text-[12.5px] text-[#F4F3F8]"
                />
                <button
                  type="button"
                  onClick={() => void handleTestSql()}
                  className="rounded-lg border border-[#363741] bg-[#2C2D36] px-3.5 py-2 text-[12.5px] font-medium text-[#F4F3F8] hover:border-[#4A4B59]"
                >
                  Test &amp; Save
                </button>
              </div>
              {savedConns.length > 0 && (
                <div className="flex flex-wrap items-center gap-2 text-[12px] text-[#A5A3B2]">
                  <span>Saved:</span>
                  {savedConns.map((c) => (
                    <button
                      key={c.id}
                      type="button"
                      onClick={() => {
                        setDbPath(c.database);
                        setSqlConnName(c.name);
                      }}
                      className="rounded border border-[#363741] bg-[#1D1E25] px-2 py-0.5 text-[#F4F3F8] hover:border-[#9B8AFB]"
                    >
                      {c.name}
                    </button>
                  ))}
                </div>
              )}
              {sqlTables.length > 0 && (
                <p className="font-num text-[12px] text-[#6EE7B7]">
                  Tables: {sqlTables.join(', ')}
                </p>
              )}
              <textarea
                rows={3}
                value={sqlQuery}
                onChange={(e) => setSqlQuery(e.target.value)}
                className="font-num w-full rounded-lg border border-[#363741] bg-[#1D1E25] p-3 text-[12.5px] text-[#F4F3F8]"
              />
            </div>
          )}

          {source === 'gsheet' && (
            <div className="space-y-3">
              <h3 className="text-[15px] font-semibold text-[#F4F3F8]">
                Google Sheet by URL
              </h3>
              <p className="text-[12.5px] text-[#A5A3B2]">
                Paste a link-shared Google Sheets URL. (Full Drive OAuth browsing requires separate Google Cloud client credentials and is noted in the roadmap.)
              </p>
              <input
                type="url"
                value={gsheetUrl}
                onChange={(e) => setGsheetUrl(e.target.value)}
                placeholder="https://docs.google.com/spreadsheets/d/..."
                className="font-num w-full rounded-lg border border-[#363741] bg-[#1D1E25] px-3 py-2 text-[12.5px] text-[#F4F3F8]"
              />
            </div>
          )}

          <div className="mt-5 flex flex-wrap items-center gap-3 border-t border-[#363741] pt-4">
            <button
              type="button"
              disabled={busy}
              onClick={() => void handlePreview()}
              className="inline-flex items-center gap-2 rounded-lg border border-[#363741] bg-[#2C2D36] px-4 py-2 text-[13px] font-medium text-[#F4F3F8] hover:border-[#4A4B59] disabled:opacity-50"
            >
              <Eye className="h-4 w-4 text-[#9B8AFB]" aria-hidden="true" />
              {busy ? 'Working...' : 'Preview (first 100 rows)'}
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => void handleCreateProject()}
              className="inline-flex items-center gap-2 rounded-lg bg-[#9B8AFB] px-4 py-2 text-[13px] font-medium text-[#17181D] hover:bg-[#ABA0FC] disabled:opacity-50"
            >
              <Sparkles className="h-4 w-4" aria-hidden="true" />
              Create Project
            </button>
          </div>
        </section>

        {/* Parsing & Naming Panel */}
        <section className="surface-card space-y-4 rounded-xl p-5 lg:col-span-5">
          <h3 className="text-[15px] font-semibold text-[#F4F3F8]">Parsing &amp; Project Setup</h3>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <label className="text-[12px] text-[#A5A3B2]">Project Name</label>
              <input
                type="text"
                value={projectName}
                onChange={(e) => setProjectName(e.target.value)}
                placeholder="Q4 Vendor Orders"
                className="mt-1 w-full rounded-lg border border-[#363741] bg-[#1D1E25] px-3 py-1.5 text-[13px] text-[#F4F3F8]"
              />
            </div>
            <div>
              <label className="text-[12px] text-[#A5A3B2]">Tags (comma-separated)</label>
              <input
                type="text"
                value={tags}
                onChange={(e) => setTags(e.target.value)}
                placeholder="finance, q4"
                className="mt-1 w-full rounded-lg border border-[#363741] bg-[#1D1E25] px-3 py-1.5 text-[13px] text-[#F4F3F8]"
              />
            </div>
          </div>

          <div>
            <label className="text-[12px] text-[#A5A3B2]">Description</label>
            <input
              type="text"
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Optional workspace notes"
              className="mt-1 w-full rounded-lg border border-[#363741] bg-[#1D1E25] px-3 py-1.5 text-[13px] text-[#F4F3F8]"
            />
          </div>

          <div className="grid grid-cols-2 gap-3 border-t border-[#363741] pt-3">
            <div>
              <label className="text-[12px] text-[#A5A3B2]">Parse data as</label>
              <select
                value={formatOverride}
                onChange={(e) => setFormatOverride(e.target.value)}
                className="mt-1 w-full rounded-lg border border-[#363741] bg-[#1D1E25] px-2.5 py-1.5 text-[12.5px] text-[#F4F3F8]"
              >
                <option value="auto">Auto-detect</option>
                <option value="csv">CSV</option>
                <option value="tsv">TSV</option>
                <option value="txt">Plain Text</option>
                <option value="json">JSON</option>
                <option value="xml">XML</option>
                <option value="xlsx">Excel (.xlsx)</option>
              </select>
            </div>
            <div>
              <label className="text-[12px] text-[#A5A3B2]">Encoding</label>
              <select
                value={encoding}
                onChange={(e) => setEncoding(e.target.value)}
                className="mt-1 w-full rounded-lg border border-[#363741] bg-[#1D1E25] px-2.5 py-1.5 text-[12.5px] text-[#F4F3F8]"
              >
                <option value="auto">Auto-detect</option>
                <option value="utf-8">UTF-8</option>
                <option value="utf-8-sig">UTF-8-SIG</option>
                <option value="utf-16">UTF-16</option>
                <option value="latin-1">Latin-1</option>
                <option value="ascii">ASCII</option>
              </select>
            </div>
            <div>
              <label className="text-[12px] text-[#A5A3B2]">Header row (0 = none)</label>
              <input
                type="number"
                min={0}
                value={headerRow}
                onChange={(e) => setHeaderRow(Number(e.target.value) || 0)}
                className="font-num mt-1 w-full rounded-lg border border-[#363741] bg-[#1D1E25] px-2.5 py-1.5 text-[12.5px] text-[#F4F3F8]"
              />
            </div>
            <div>
              <label className="text-[12px] text-[#A5A3B2]">Ignore top rows</label>
              <input
                type="number"
                min={0}
                value={skipRows}
                onChange={(e) => setSkipRows(Number(e.target.value) || 0)}
                className="font-num mt-1 w-full rounded-lg border border-[#363741] bg-[#1D1E25] px-2.5 py-1.5 text-[12.5px] text-[#F4F3F8]"
              />
            </div>
            <div>
              <label className="text-[12px] text-[#A5A3B2]">Custom separator</label>
              <input
                type="text"
                value={separator}
                onChange={(e) => setSeparator(e.target.value)}
                placeholder="e.g. | or ; or \t"
                className="font-num mt-1 w-full rounded-lg border border-[#363741] bg-[#1D1E25] px-2.5 py-1.5 text-[12.5px] text-[#F4F3F8]"
              />
            </div>
            <div>
              <label className="text-[12px] text-[#A5A3B2]">Row limit (0 = all)</label>
              <input
                type="number"
                min={0}
                value={rowLimit}
                onChange={(e) => setRowLimit(Number(e.target.value) || 0)}
                className="font-num mt-1 w-full rounded-lg border border-[#363741] bg-[#1D1E25] px-2.5 py-1.5 text-[12.5px] text-[#F4F3F8]"
              />
            </div>
          </div>

          {preview?.worksheets && preview.worksheets.length > 0 && (
            <div className="border-t border-[#363741] pt-3">
              <label className="text-[12px] text-[#A5A3B2]">Excel Worksheet (single sheet)</label>
              <select
                value={sheetName}
                onChange={(e) => setSheetName(e.target.value)}
                className="mt-1 w-full rounded-lg border border-[#363741] bg-[#1D1E25] px-2.5 py-1.5 text-[12.5px] text-[#F4F3F8]"
              >
                {preview.worksheets.map((ws) => (
                  <option key={`${ws.file}-${ws.name}`} value={ws.name}>
                    {ws.name} ({ws.row_count} rows)
                  </option>
                ))}
              </select>
            </div>
          )}
        </section>
      </div>

      {/* Preview Table (First 100 rows) */}
      {preview && (
        <section className="surface-card rounded-xl">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#363741] px-5 py-4">
            <div>
              <h3 className="text-[15px] font-semibold text-[#F4F3F8]">
                Preview Window (first {preview.preview_rows.length} of {formatNumber(preview.total_rows)} rows)
              </h3>
              <p className="font-num mt-0.5 text-[12px] text-[#A5A3B2]">
                {preview.columns.length} columns detected
                {preview.files && preview.files.length > 1 ? ' · Multi-file merge active (source_file prepended)' : ''}
              </p>
            </div>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[680px] border-collapse text-left">
              <thead>
                <tr className="border-b border-[#363741] text-[11px] font-semibold tracking-[0.04em] text-[#A5A3B2] uppercase">
                  {preview.columns.map((col) => (
                    <th
                      key={col}
                      className="font-num px-4 py-2.5 whitespace-nowrap"
                      style={{ color: col === 'source_file' || col === 'archive_file' ? '#9B8AFB' : undefined }}
                    >
                      {col}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {preview.preview_rows.map((row, idx) => (
                  <tr key={idx} className="border-b border-[#363741] last:border-b-0">
                    {preview.columns.map((col) => (
                      <td
                        key={col}
                        className="font-num max-w-[200px] truncate px-4 py-2 text-[12px] whitespace-nowrap text-[#F4F3F8]/90"
                      >
                        {row[col] || '—'}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </div>
  );
}
