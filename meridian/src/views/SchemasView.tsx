import { useState } from 'react';
import type { DatasetBundle, DatasetKey } from '../types';
import { StatusIndicator } from '../components/StatusIndicator';

interface SchemasViewProps {
  datasets: DatasetBundle[];
}

export function SchemasView({ datasets }: SchemasViewProps) {
  const [selectedKey, setSelectedKey] = useState<DatasetKey>('orders');
  const activeBundle = datasets.find((d) => d.key === selectedKey) ?? datasets[0];
  const schema = activeBundle.schema;

  return (
    <div className="animate-view-in space-y-6">
      <div>
        <h2 className="text-[20px] font-semibold tracking-[-0.02em] text-[#F4F3F8]">
          Declarative Schemas &amp; Rules
        </h2>
        <p className="mt-1 text-[13.5px] text-[#A5A3B2]">
          Loaded directly from <span className="font-num text-[#F4F3F8]">schemas/*.json</span> — new datasets like <span className="font-num text-[#9B8AFB]">invoices</span> require zero core Python changes.
        </p>
      </div>

      <div
        className="inline-flex flex-wrap gap-1 rounded-lg border border-[#363741] bg-[#1D1E25] p-1"
        role="tablist"
        aria-label="Select schema config"
      >
        {datasets.map((bundle) => {
          const active = bundle.key === activeBundle.key;
          return (
            <button
              key={bundle.key}
              type="button"
              role="tab"
              aria-selected={active}
              onClick={() => setSelectedKey(bundle.key)}
              className={`rounded-md px-3 py-1.5 text-[12.5px] font-medium transition-colors ${
                active
                  ? 'bg-[#2C2D36] text-[#F4F3F8]'
                  : 'text-[#A5A3B2] hover:text-[#F4F3F8]'
              }`}
            >
              schemas/{bundle.schema.name}.json
            </button>
          );
        })}
      </div>

      {/* Schema overview card */}
      <div className="surface-card rounded-xl p-5">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <h3 className="text-[16px] font-semibold text-[#F4F3F8]">
              {schema.name}{' '}
              <span className="font-num text-[13px] font-normal text-[#9B8AFB]">
                v{schema.version}
              </span>
            </h3>
            <p className="mt-1 text-[13.5px] text-[#A5A3B2]">{schema.description}</p>
          </div>
          <div className="font-num text-right text-[12.5px]">
            <p className="text-[#A5A3B2]">Primary Key</p>
            <p className="mt-0.5 font-semibold text-[#F4F3F8]">{schema.primary_key}</p>
          </div>
        </div>
      </div>

      {/* Field rules table */}
      <div className="surface-card rounded-xl">
        <div className="border-b border-[#363741] px-5 py-4">
          <h3 className="text-[15px] font-semibold text-[#F4F3F8]">
            Field Rules ({schema.fields.length})
          </h3>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[700px] border-collapse text-left">
            <thead>
              <tr className="border-b border-[#363741] text-[11.5px] font-semibold tracking-[0.04em] text-[#A5A3B2] uppercase">
                <th className="px-5 py-3">Column</th>
                <th className="px-4 py-3">Type</th>
                <th className="px-4 py-3">Required</th>
                <th className="px-4 py-3">Constraints / Allowed Values</th>
                <th className="px-5 py-3">Normalization</th>
              </tr>
            </thead>
            <tbody>
              {schema.fields.map((field) => {
                const constraints: string[] = [];
                if (field.min_value !== undefined) constraints.push(`min: ${field.min_value}`);
                if (field.max_value !== undefined) constraints.push(`max: ${field.max_value}`);
                if (field.allowed_values?.length)
                  constraints.push(`enum: ${field.allowed_values.join(', ')}`);
                if (field.default_if_missing)
                  constraints.push(`default: ${field.default_if_missing}`);

                const norms: string[] = [];
                if (field.uppercase_on_transform) norms.push('UPPERCASE');
                if (field.lowercase_on_transform) norms.push('lowercase');
                if (field.type === 'date') norms.push('ISO YYYY-MM-DD');
                if (field.type === 'name') norms.push('Unicode Title Case');
                if (field.type === 'float') norms.push('Round 2dp');

                return (
                  <tr key={field.name} className="border-b border-[#363741] last:border-b-0">
                    <td className="font-num px-5 py-3.5 text-[13px] font-medium text-[#F4F3F8]">
                      {field.name}
                    </td>
                    <td className="font-num px-4 py-3.5 text-[12.5px] text-[#9B8AFB]">
                      {field.type}
                    </td>
                    <td className="px-4 py-3.5">
                      <StatusIndicator status={field.required ? 'REQUIRED' : 'OPTIONAL'} />
                    </td>
                    <td className="font-num max-w-[300px] px-4 py-3.5 text-[12px] text-[#A5A3B2]">
                      {constraints.length > 0 ? constraints.join(' · ') : '—'}
                    </td>
                    <td className="font-num px-5 py-3.5 text-[12px] text-[#F4F3F8]/85">
                      {norms.length > 0 ? norms.join(', ') : 'trim whitespace'}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>

      {/* Cross-field checks & Derived fields */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <div className="surface-card rounded-xl p-5">
          <h3 className="text-[15px] font-semibold text-[#F4F3F8]">Cross-Field Checks</h3>
          <p className="mt-0.5 text-[12.5px] text-[#A5A3B2]">
            Declarative multi-column math validation rules
          </p>
          <div className="mt-4 space-y-3">
            {schema.cross_field_checks.length === 0 ? (
              <p className="text-[13px] text-[#A5A3B2]">
                No cross-field arithmetic checks configured for this schema.
              </p>
            ) : (
              schema.cross_field_checks.map((chk, idx) => (
                <div
                  key={idx}
                  className="rounded-lg border border-[#363741] bg-[#1D1E25] p-3.5 text-[12.5px]"
                >
                  <p className="font-num font-semibold text-[#FCA5A5]">{chk.error_code}</p>
                  <p className="font-num mt-1 text-[#F4F3F8]">
                    {chk.left} {chk.kind === 'product_equals' ? '×' : '+'} {chk.right} == {chk.target}{' '}
                    <span className="text-[#A5A3B2]">(±{chk.tolerance})</span>
                  </p>
                </div>
              ))
            )}
          </div>
        </div>

        <div className="surface-card rounded-xl p-5">
          <h3 className="text-[15px] font-semibold text-[#F4F3F8]">Derived Analytics Fields</h3>
          <p className="mt-0.5 text-[12.5px] text-[#A5A3B2]">
            Computed columns appended automatically to clean outputs
          </p>
          <div className="mt-4 space-y-3">
            {schema.derived_fields.map((df) => (
              <div
                key={df.name}
                className="rounded-lg border border-[#363741] bg-[#1D1E25] p-3.5 text-[12.5px]"
              >
                <p className="font-num font-semibold text-[#9B8AFB]">{df.name}</p>
                <p className="font-num mt-1 text-[#A5A3B2]">
                  kind: {df.kind}
                  {df.left && df.right ? ` (${df.left}, ${df.right})` : ''}
                  {df.source ? ` (source: ${df.source}${df.length ? `, slice 0:${df.length}` : ''})` : ''}
                </p>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
