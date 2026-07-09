"use client";

import { useCallback, useEffect, useState } from "react";
import { api, money, Category, Account, Transaction, TransactionPage } from "@/lib/api";

export default function TransactionsPage() {
  const [page, setPage] = useState(1);
  const [data, setData] = useState<TransactionPage | null>(null);
  const [categories, setCategories] = useState<Category[]>([]);
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [filters, setFilters] = useState({ month: "", category_id: "", account_id: "", q: "", min_amount: "", max_amount: "" });
  const [splitting, setSplitting] = useState<Transaction | null>(null);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    try {
      setError("");
      const params: Record<string, string> = { page: String(page), page_size: "50" };
      Object.entries(filters).forEach(([k, v]) => { if (v) params[k] = v; });
      setData(await api.transactions(params));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load transactions.");
    }
  }, [page, filters]);

  useEffect(() => { load(); }, [load]);
  useEffect(() => {
    api.categories().then(setCategories).catch(() => {});
    api.accounts().then(setAccounts).catch(() => {});
  }, []);

  const setCategory = async (txn: Transaction, categoryId: number) => {
    await api.updateTransaction(txn.id, { category_id: categoryId });
    load();
  };

  const exportUrl = `/api/export${filters.month ? `?month=${filters.month}` : ""}`;
  const pages = data ? Math.max(1, Math.ceil(data.total / data.page_size)) : 1;

  return (
    <div className="space-y-6">
      <div className="flex items-baseline justify-between">
        <h1 className="font-display text-4xl">Transactions</h1>
        <a href={exportUrl} className="btn-quiet">Export CSV</a>
      </div>

      <div className="card grid gap-3 sm:grid-cols-3 lg:grid-cols-6">
        <input className="input" type="month" value={filters.month}
               onChange={(e) => { setPage(1); setFilters({ ...filters, month: e.target.value }); }} />
        <select className="input" value={filters.category_id}
                onChange={(e) => { setPage(1); setFilters({ ...filters, category_id: e.target.value }); }}>
          <option value="">All categories</option>
          {categories.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
        </select>
        <select className="input" value={filters.account_id}
                onChange={(e) => { setPage(1); setFilters({ ...filters, account_id: e.target.value }); }}>
          <option value="">All accounts</option>
          {accounts.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
        </select>
        <input className="input" placeholder="Search merchant, memo…" value={filters.q}
               onChange={(e) => { setPage(1); setFilters({ ...filters, q: e.target.value }); }} />
        <input className="input" type="number" placeholder="Min $" value={filters.min_amount}
               onChange={(e) => { setPage(1); setFilters({ ...filters, min_amount: e.target.value }); }} />
        <input className="input" type="number" placeholder="Max $" value={filters.max_amount}
               onChange={(e) => { setPage(1); setFilters({ ...filters, max_amount: e.target.value }); }} />
      </div>

      {error && <p className="card text-clay">{error}</p>}

      <div className="card overflow-x-auto p-0">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-line text-left text-xs uppercase tracking-wide text-mist">
              <th className="px-4 py-3">Date</th>
              <th className="px-4 py-3">Description</th>
              <th className="px-4 py-3">Category</th>
              <th className="px-4 py-3 text-right">Amount</th>
              <th className="px-4 py-3" />
            </tr>
          </thead>
          <tbody>
            {data?.items.map((t) => (
              <tr key={t.id} className={`border-b border-line last:border-0 ${t.amount === 0 ? "opacity-50" : ""}`}>
                <td className="whitespace-nowrap px-4 py-2 font-mono text-xs">{t.date}</td>
                <td className="px-4 py-2">
                  {t.parent_transaction_id && <span className="mr-1 text-mist">↳</span>}
                  {t.description}
                  {t.is_recurring && <span className="ml-2 rounded bg-tint px-1.5 py-0.5 text-xs text-pine">recurring</span>}
                </td>
                <td className="px-4 py-2">
                  <select
                    className="input py-1"
                    value={t.category_id ?? ""}
                    onChange={(e) => setCategory(t, Number(e.target.value))}
                    aria-label={`Category for ${t.description}`}
                  >
                    <option value="" disabled>Uncategorized</option>
                    {categories.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
                  </select>
                </td>
                <td className={`ledger-figure px-4 py-2 text-right ${t.amount > 0 ? "text-pine" : ""}`}>
                  {money(t.amount)}
                </td>
                <td className="px-4 py-2 text-right">
                  {!t.parent_transaction_id && t.amount !== 0 && (
                    <button className="text-xs text-mist hover:text-ink" onClick={() => setSplitting(t)}>split</button>
                  )}
                </td>
              </tr>
            ))}
            {data && data.items.length === 0 && (
              <tr><td colSpan={5} className="px-4 py-8 text-center text-mist">No transactions match these filters.</td></tr>
            )}
          </tbody>
        </table>
      </div>

      <div className="flex items-center justify-between text-sm text-mist">
        <span>{data?.total ?? 0} transactions</span>
        <div className="flex gap-2">
          <button className="btn-quiet" disabled={page <= 1} onClick={() => setPage(page - 1)}>← prev</button>
          <span className="py-1.5">page {page} of {pages}</span>
          <button className="btn-quiet" disabled={page >= pages} onClick={() => setPage(page + 1)}>next →</button>
        </div>
      </div>

      {splitting && (
        <SplitDialog txn={splitting} categories={categories}
                     onClose={() => setSplitting(null)}
                     onDone={() => { setSplitting(null); load(); }} />
      )}
    </div>
  );
}

function SplitDialog({ txn, categories, onClose, onDone }: {
  txn: Transaction; categories: Category[]; onClose: () => void; onDone: () => void;
}) {
  const [parts, setParts] = useState([
    { amount: txn.amount, category_id: txn.category_id ?? undefined, description: "" },
    { amount: 0, category_id: undefined as number | undefined, description: "" },
  ]);
  const [error, setError] = useState("");
  const total = parts.reduce((s, p) => s + (Number(p.amount) || 0), 0);
  const balanced = Math.abs(total - txn.amount) < 0.01;

  const submit = async () => {
    try {
      await api.splitTransaction(txn.id, parts.map((p) => ({
        amount: Number(p.amount),
        category_id: p.category_id ?? null,
        description: p.description || undefined,
      })));
      onDone();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Split failed.");
    }
  };

  return (
    <div className="fixed inset-0 z-20 flex items-center justify-center bg-ink/40 p-4" role="dialog" aria-modal="true">
      <div className="card w-full max-w-lg space-y-4">
        <h2 className="font-display text-2xl">Split “{txn.description}”</h2>
        <p className="text-sm text-mist">Parts must add up to <span className="ledger-figure">{money(txn.amount)}</span>.</p>
        {parts.map((p, i) => (
          <div key={i} className="grid grid-cols-3 gap-2">
            <input className="input" type="number" step="0.01" value={p.amount}
                   aria-label={`Part ${i + 1} amount`}
                   onChange={(e) => setParts(parts.map((x, j) => j === i ? { ...x, amount: Number(e.target.value) } : x))} />
            <select className="input" value={p.category_id ?? ""}
                    aria-label={`Part ${i + 1} category`}
                    onChange={(e) => setParts(parts.map((x, j) => j === i ? { ...x, category_id: e.target.value ? Number(e.target.value) : undefined } : x))}>
              <option value="">Same category</option>
              {categories.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
            </select>
            <input className="input" placeholder="Description (optional)" value={p.description}
                   onChange={(e) => setParts(parts.map((x, j) => j === i ? { ...x, description: e.target.value } : x))} />
          </div>
        ))}
        <div className="flex items-center justify-between">
          <button className="btn-quiet" onClick={() => setParts([...parts, { amount: 0, category_id: undefined, description: "" }])}>
            + add part
          </button>
          <span className={`ledger-figure text-sm ${balanced ? "text-pine" : "text-clay"}`}>
            total {money(total)}
          </span>
        </div>
        {error && <p className="text-sm text-clay">{error}</p>}
        <div className="flex justify-end gap-2">
          <button className="btn-quiet" onClick={onClose}>Cancel</button>
          <button className="btn" disabled={!balanced} onClick={submit}>Split transaction</button>
        </div>
      </div>
    </div>
  );
}
