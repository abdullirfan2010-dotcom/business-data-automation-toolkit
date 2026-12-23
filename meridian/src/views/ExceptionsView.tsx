import { useMemo, useState } from 'react';
import { ArrowUpDown, ChevronLeft, ChevronRight, Search } from 'lucide-react';
import type { DatasetScope, DecoratedException } from '../types';
import { formatNumber, maskEmailValue } from '../utils/format';

interface ExceptionsViewProps {
  exceptions: DecoratedException[];
  maskPii: boolean;
  onSelectException: (exc: DecoratedException) => void;
}

type SortKey = 'row_number' | 'record_id' | 'column' | 'error_code';
type SortDir = 'asc' | 'desc';

const SCOPE_TABS: Array<{ id: DatasetScope; label: string }> = [
  { id: 'all', label: 'All' },
  { id: 'orders', label: 'Orders' },
  { id: 'customers', label: 'Customers' },
  { id: 'invoices', label: 'Invoices' },
];

const PAGE_SIZE = 10;

export function ExceptionsView({
  exceptions,
  maskPii,
  onSelectException,
}: ExceptionsViewProps) {
  const [scope, setScope] = useState<DatasetScope>('all');
  const [codeFilter, setCodeFilter] = useState('ALL');
  const [search, setSearch] = useState('');
  const [sortKey, setSortKey] = useState<SortKey>('row_number');
  const [sortDir, setSortDir] = useState<SortDir>('asc');
  const [page, setPage] = useState(1);

  const errorCodes = useMemo(() => {
    const set = new Set<string>();
    for (const exc of exceptions) set.add(exc.error_code);
    return ['ALL', ...Array.from(set).sort()];
  }, [exceptions]);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    const list = exceptions.filter((exc) => {
      if (scope !== 'all' && exc.datasetKey !== scope) return false;
      if (codeFilter !== 'ALL' && exc.error_code !== codeFilter) return false;
      if (
        q &&
        !exc.record_id.toLowerCase().includes(q) &&
        !exc.column.toLowerCase().includes(q) &&
        !exc.error_code.toLowerCase().includes(q) &&
        !exc.reason.toLowerCase().includes(q) &&
        !exc.original_value.toLowerCase().includes(q)
      ) {
        return false;
      }
      return true;
    });

    return [...list].sort((a, b) => {
      let cmp = 0;
      if (sortKey === 'row_number') cmp = a.row_number - b.row_number;
      else cmp = a[sortKey].localeCompare(b[sortKey]);
      return sortDir === 'asc' ? cmp : -cmp;
    });
  }, [exceptions, scope, codeFilter, search, sortKey, sortDir]);

  const totalPages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
  const safePage = Math.min(page, totalPages);
  const paginated = filtered.slice((safePage - 1) * PAGE_SIZE, safePage * PAGE_SIZE);

  const toggleSort = (key: SortKey) => {
    if (sortKey === key) setSortDir((d) => (d === 'asc' ? 'desc' : 'asc'));
    else {
      setSortKey(key);
      setSortDir('asc');
    }
    setPage(1);
  };

  const clearFilters = () => {
    setScope('all');
    setCodeFilter('ALL');
    setSearch('');
    setPage(1);
  };

  const renderSortBtn = (label: string, key: SortKey) => {
    const active = sortKey === key;
    return (
      <button
        type="button"
        onClick={() => toggleSort(key)}
        className={`inline-flex items-center gap-1 text-[11.5px] font-semibold tracking-[0.04em] uppercase transition-colors hover:text-[#F4F3F8] ${
          active ? 'text-[#F4F3F8]' : 'text-[#A5A3B2]'
        }`}
      >
        {label}
        <ArrowUpDown
          className="h-3 w-3"
          style={{ color: active ? '#9B8AFB' : undefined }}
          aria-hidden="true"
        />
      </button>
    );
  };

  return (
    <div className="animate-view-in space-y-5">
      <div>
        <h2 className="text-[20px] font-semibold tracking-[-0.02em] text-[#F4F3F8]">
          Exception Report Explorer
        </h2>
        <p className="mt-1 text-[13.5px] text-[#A5A3B2]">
          Showing <span className="font-num font-medium text-[#F4F3F8]">{formatNumber(filtered.length)}</span> of{' '}
          <span className="font-num font-medium text-[#F4F3F8]">{formatNumber(exceptions.length)}</span> total rule violations with full <span className="font-num">raw_payload</span> capture.
        </p>
      </div>

      <div className="flex flex-col gap-3 xl:flex-row xl:items-center xl:justify-between">
        <div
          className="inline-flex flex-wrap gap-1 rounded-lg border border-[#363741] bg-[#1D1E25] p-1"
          role="tablist"
          aria-label="Filter exceptions by dataset"
        >
          {SCOPE_TABS.map((tab) => {
            const active = scope === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                role="tab"
                aria-selected={active}
                onClick={() => {
                  setScope(tab.id);
                  setPage(1);
                }}
                className={`rounded-md px-3 py-1.5 text-[12.5px] font-medium transition-colors ${
                  active
                    ? 'bg-[#2C2D36] text-[#F4F3F8]'
                    : 'text-[#A5A3B2] hover:text-[#F4F3F8]'
                }`}
              >
                {tab.label}
              </button>
            );
          })}
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <div className="relative flex-1 sm:flex-none">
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
              placeholder="Search ID, column, reason..."
              aria-label="Search exceptions"
              className="w-full rounded-lg border border-[#363741] bg-[#1D1E25] py-1.5 pr-3 pl-8 text-[13px] text-[#F4F3F8] placeholder:text-[#A5A3B2] sm:w-64"
            />
          </div>

          <select
            value={codeFilter}
            onChange={(e) => {
              setCodeFilter(e.target.value);
              setPage(1);
            }}
            aria-label="Filter by error code"
            className="font-num rounded-lg border border-[#363741] bg-[#1D1E25] px-3 py-1.5 text-[12.5px] text-[#F4F3F8]"
          >
            {errorCodes.map((code) => (
              <option key={code} value={code}>
                {code === 'ALL' ? 'All Error Codes' : code}
              </option>
            ))}
          </select>
        </div>
      </div>

      <div className="surface-card rounded-xl">
        <div className="overflow-x-auto">
          <table className="w-full min-w-[880px] border-collapse text-left">
            <thead>
              <tr className="border-b border-[#363741]">
                <th className="px-5 py-3 text-[11.5px] font-semibold tracking-[0.04em] text-[#A5A3B2] uppercase">
                  Dataset
                </th>
                <th className="px-4 py-3">{renderSortBtn('Row / Idx', 'row_number')}</th>
                <th className="px-4 py-3">{renderSortBtn('Record ID', 'record_id')}</th>
                <th className="px-4 py-3">{renderSortBtn('Column', 'column')}</th>
                <th className="px-4 py-3">{renderSortBtn('Error Code', 'error_code')}</th>
                <th className="px-4 py-3 text-[11.5px] font-semibold tracking-[0.04em] text-[#A5A3B2] uppercase">
                  Reason
                </th>
                <th className="px-5 py-3 text-[11.5px] font-semibold tracking-[0.04em] text-[#A5A3B2] uppercase">
                  Value
                </th>
              </tr>
            </thead>
            <tbody>
              {paginated.length === 0 ? (
                <tr>
                  <td colSpan={7} className="px-5 py-12 text-center">
                    <p className="text-[14px] font-medium text-[#F4F3F8]">
                      No exceptions match these filters
                    </p>
                    <button
                      type="button"
                      onClick={clearFilters}
                      className="mt-4 rounded-lg border border-[#363741] bg-[#2C2D36] px-4 py-1.5 text-[13px] font-medium text-[#F4F3F8] hover:border-[#4A4B59]"
                    >
                      Clear filters
                    </button>
                  </td>
                </tr>
              ) : (
                paginated.map((exc) => (
                  <tr
                    key={exc.uid}
                    onClick={() => onSelectException(exc)}
                    className="cursor-pointer border-b border-[#363741] transition-colors last:border-b-0 hover:bg-[#2C2D36]/60"
                  >
                    <td className="px-5 py-3.5 text-[13px] font-medium text-[#F4F3F8]">
                      {exc.datasetLabel}
                    </td>
                    <td className="font-num px-4 py-3.5 text-[12.5px] text-[#A5A3B2]">
                      {exc.row_number} <span className="text-[#363741]">/</span> {exc.row_index}
                    </td>
                    <td className="font-num px-4 py-3.5 text-[12.5px] text-[#F4F3F8]">
                      {exc.record_id}
                    </td>
                    <td className="font-num px-4 py-3.5 text-[12.5px] text-[#A5A3B2]">
                      {exc.column}
                    </td>
                    <td className="font-num px-4 py-3.5 text-[12px] font-medium whitespace-nowrap text-[#FCA5A5]">
                      {exc.error_code}
                    </td>
                    <td className="max-w-[260px] truncate px-4 py-3.5 text-[12.5px] text-[#F4F3F8]/90">
                      {exc.reason}
                    </td>
                    <td className="font-num max-w-[160px] truncate px-5 py-3.5 text-[12.5px] text-[#A5A3B2]">
                      {exc.original_value === ''
                        ? '<blank>'
                        : maskEmailValue(exc.original_value, maskPii)}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        <div className="flex items-center justify-between gap-4 border-t border-[#363741] px-5 py-3">
          <p className="font-num text-[12.5px] text-[#A5A3B2]">
            Page {safePage} of {totalPages} ({filtered.length} violations)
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
