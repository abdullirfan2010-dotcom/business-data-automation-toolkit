import { useMemo, useState } from 'react';
import { ChevronLeft, ChevronRight, Search } from 'lucide-react';
import type { CleanRecord, DatasetBundle, DatasetKey } from '../types';
import { formatNumber, maskEmailValue } from '../utils/format';

interface CleanDataViewProps {
  datasets: DatasetBundle[];
  selectedKey: DatasetKey;
  onSelectKey: (key: DatasetKey) => void;
  maskPii: boolean;
  onSelectRecord: (key: DatasetKey, label: string, record: CleanRecord) => void;
}

const PAGE_SIZE = 10;

export function CleanDataView({
  datasets,
  selectedKey,
  onSelectKey,
  maskPii,
  onSelectRecord,
}: CleanDataViewProps) {
  const [search, setSearch] = useState('');
  const [page, setPage] = useState(1);

  const activeBundle = datasets.find((d) => d.key === selectedKey) ?? datasets[0];
  const derivedNames = useMemo(
    () => new Set(activeBundle.schema.derived_fields.map((f) => f.name)),
    [activeBundle]
  );

  const columns = useMemo(() => {
    const first = activeBundle.clean_rows[0];
    return first ? Object.keys(first) : [];
  }, [activeBundle]);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return activeBundle.clean_rows;
    return activeBundle.clean_rows.filter((row) =>
      Object.values(row).some((val) => String(val ?? '').toLowerCase().includes(q))
    );
  }, [activeBundle, search]);

  const totalPages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
  const safePage = Math.min(page, totalPages);
  const paginated = filtered.slice((safePage - 1) * PAGE_SIZE, safePage * PAGE_SIZE);

  return (
    <div className="animate-view-in space-y-5">
      <div>
        <h2 className="text-[20px] font-semibold tracking-[-0.02em] text-[#F4F3F8]">
          Clean Standardized Datasets
        </h2>
        <p className="mt-1 text-[13.5px] text-[#A5A3B2]">
          100% rule-compliant records produced by <span className="font-num">transformer.py</span>, including derived analytics columns highlighted in violet.
        </p>
      </div>

      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div
          className="inline-flex flex-wrap gap-1 rounded-lg border border-[#363741] bg-[#1D1E25] p-1"
          role="tablist"
          aria-label="Select clean dataset"
        >
          {datasets.map((bundle) => {
            const active = bundle.key === activeBundle.key;
            return (
              <button
                key={bundle.key}
                type="button"
                role="tab"
                aria-selected={active}
                onClick={() => {
                  onSelectKey(bundle.key);
                  setSearch('');
                  setPage(1);
                }}
                className={`rounded-md px-3 py-1.5 text-[12.5px] font-medium transition-colors ${
                  active
                    ? 'bg-[#2C2D36] text-[#F4F3F8]'
                    : 'text-[#A5A3B2] hover:text-[#F4F3F8]'
                }`}
              >
                {bundle.label}{' '}
                <span className="font-num text-[11.5px] text-[#A5A3B2]">
                  ({formatNumber(bundle.clean_rows.length)})
                </span>
              </button>
            );
          })}
        </div>

        <div className="relative">
          <Search
            className="pointer-events-none absolute top-1/2 left-3 h-3.5 w-3.5 -translate-y-1/2 text-[#A5A3B2]"
            aria-hidden="true"
          />
          <input
            type="search"
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setPage(1);
            }}
            placeholder={`Search ${activeBundle.label.toLowerCase()}...`}
            aria-label="Search clean dataset"
            className="w-full rounded-lg border border-[#363741] bg-[#1D1E25] py-1.5 pr-3 pl-8 text-[13px] text-[#F4F3F8] placeholder:text-[#A5A3B2] sm:w-64"
          />
        </div>
      </div>

      <div className="surface-card rounded-xl">
        <div className="overflow-x-auto">
          <table className="w-full min-w-[920px] border-collapse text-left">
            <thead>
              <tr className="border-b border-[#363741] text-[11px] font-semibold tracking-[0.04em] uppercase">
                {columns.map((col) => (
                  <th
                    key={col}
                    className="font-num px-4 py-3 whitespace-nowrap"
                    style={{ color: derivedNames.has(col) ? '#9B8AFB' : '#A5A3B2' }}
                    title={derivedNames.has(col) ? 'Derived column added by transformer' : undefined}
                  >
                    {col}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {paginated.length === 0 ? (
                <tr>
                  <td
                    colSpan={Math.max(1, columns.length)}
                    className="px-5 py-12 text-center text-[13.5px] text-[#A5A3B2]"
                  >
                    No clean records match &ldquo;{search}&rdquo;.
                  </td>
                </tr>
              ) : (
                paginated.map((row, idx) => (
                  <tr
                    key={`${activeBundle.key}-${safePage}-${idx}`}
                    onClick={() => onSelectRecord(activeBundle.key, activeBundle.label, row)}
                    className="cursor-pointer border-b border-[#363741] transition-colors last:border-b-0 hover:bg-[#2C2D36]/60"
                  >
                    {columns.map((col) => {
                      const raw = row[col];
                      const display =
                        raw === null || raw === ''
                          ? '—'
                          : typeof raw === 'boolean'
                            ? raw
                              ? 'true'
                              : 'false'
                            : maskEmailValue(String(raw), maskPii);
                      return (
                        <td
                          key={col}
                          className={`max-w-[190px] truncate px-4 py-3 text-[12.5px] whitespace-nowrap ${
                            typeof raw === 'number' || typeof raw === 'boolean' || col.endsWith('_id') || col.includes('date')
                              ? 'font-num text-[#F4F3F8]'
                              : 'text-[#F4F3F8]/90'
                          }`}
                        >
                          {display}
                        </td>
                      );
                    })}
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        <div className="flex items-center justify-between gap-4 border-t border-[#363741] px-5 py-3">
          <p className="font-num text-[12.5px] text-[#A5A3B2]">
            Page {safePage} of {totalPages} ({formatNumber(filtered.length)} rows)
          </p>
          <div className="flex items-center gap-2">
            <button
              type="button"
              disabled={safePage <= 1}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
              className="inline-flex items-center gap-1 rounded-lg border border-[#363741] bg-[#1D1E25] px-2.5 py-1 text-[12.5px] text-[#F4F3F8] hover:border-[#4A4B59] disabled:cursor-not-allowed disabled:opacity-40"
            >
              <ChevronLeft className="h-3.5 w-3.5" aria-hidden="true" />
              Prev
            </button>
            <button
              type="button"
              disabled={safePage >= totalPages}
              onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
              className="inline-flex items-center gap-1 rounded-lg border border-[#363741] bg-[#1D1E25] px-2.5 py-1 text-[12.5px] text-[#F4F3F8] hover:border-[#4A4B59] disabled:cursor-not-allowed disabled:opacity-40"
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
