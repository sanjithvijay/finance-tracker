"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  PieChart, Pie, Cell, Tooltip, ResponsiveContainer,
  LineChart, Line, XAxis, YAxis, CartesianGrid,
} from "recharts";
import { api, money, currentMonth, MonthlyDashboard, TrendPoint, RecurringItem } from "@/lib/api";

function shiftMonth(month: string, delta: number): string {
  const [y, m] = month.split("-").map(Number);
  const d = new Date(y, m - 1 + delta, 1);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
}

export default function Dashboard() {
  const [month, setMonth] = useState(currentMonth());
  const [dash, setDash] = useState<MonthlyDashboard | null>(null);
  const [trend, setTrend] = useState<TrendPoint[]>([]);
  const [recurring, setRecurring] = useState<RecurringItem[]>([]);
  const [error, setError] = useState("");

  const load = useCallback(async (m: string) => {
    try {
      setError("");
      const [d, t, r] = await Promise.all([api.dashboard(m), api.trend(12), api.recurring()]);
      setDash(d); setTrend(t); setRecurring(r);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not reach the backend. Is uvicorn running on port 8000?");
    }
  }, []);

  useEffect(() => { load(month); }, [month, load]);

  if (error) return <p className="card text-clay">{error}</p>;
  if (!dash) return <p className="text-mist">Loading…</p>;

  const empty = dash.income === 0 && dash.expenses === 0;

  return (
    <div className="space-y-8">
      <div className="flex items-baseline justify-between">
        <h1 className="font-display text-4xl">{month}</h1>
        <div className="flex gap-2">
          <button className="btn-quiet" onClick={() => setMonth(shiftMonth(month, -1))}>← prev</button>
          <button className="btn-quiet" onClick={() => setMonth(shiftMonth(month, 1))}>next →</button>
        </div>
      </div>

      {/* Signature: monthly summary as a ruled ledger strip */}
      <div className="card divide-y divide-line p-0">
        {[
          { label: "Income", value: dash.income, sign: "+" },
          { label: "Expenses", value: dash.expenses, sign: "−" },
          { label: "Savings (net cash flow)", value: dash.savings, sign: dash.savings >= 0 ? "+" : "−" },
        ].map((row) => (
          <div key={row.label} className="flex items-baseline justify-between px-5 py-4">
            <span className="text-sm text-mist">{row.label}</span>
            <span className={`ledger-figure text-xl ${row.sign === "+" ? "text-pine" : "text-clay"}`}>
              {row.sign} {money(Math.abs(row.value))}
            </span>
          </div>
        ))}
      </div>

      {empty && (
        <p className="card text-mist">
          No transactions in {month} yet. <Link href="/import" className="text-pine underline">Import a bank CSV</Link> to get started.
        </p>
      )}

      <div className="grid gap-6 md:grid-cols-2">
        <section className="card">
          <h2 className="mb-3 text-sm font-medium text-mist">Spending by category</h2>
          {dash.category_breakdown.length === 0 ? (
            <p className="text-sm text-mist">Nothing to chart yet.</p>
          ) : (
            <>
              <div className="h-56">
                <ResponsiveContainer>
                  <PieChart>
                    <Pie data={dash.category_breakdown} dataKey="amount" nameKey="category"
                         innerRadius={55} outerRadius={90} paddingAngle={2}>
                      {dash.category_breakdown.map((c) => <Cell key={c.category} fill={c.color} />)}
                    </Pie>
                    <Tooltip formatter={(v: number) => money(v)} />
                  </PieChart>
                </ResponsiveContainer>
              </div>
              <ul className="mt-2 space-y-1 text-sm">
                {dash.category_breakdown.slice(0, 6).map((c) => (
                  <li key={c.category} className="flex justify-between">
                    <span className="flex items-center gap-2">
                      <span className="h-2.5 w-2.5 rounded-full" style={{ background: c.color }} />
                      {c.category}
                    </span>
                    <span className="ledger-figure">{money(c.amount)}</span>
                  </li>
                ))}
              </ul>
            </>
          )}
        </section>

        <section className="card">
          <h2 className="mb-3 text-sm font-medium text-mist">12-month trend</h2>
          <div className="h-72">
            <ResponsiveContainer>
              <LineChart data={trend} margin={{ left: 8, right: 8, top: 8 }}>
                <CartesianGrid stroke="#E4E7E1" vertical={false} />
                <XAxis dataKey="month" tick={{ fontSize: 11 }} tickLine={false} />
                <YAxis tick={{ fontSize: 11 }} tickLine={false} axisLine={false} width={60} />
                <Tooltip formatter={(v: number) => money(v)} />
                <Line dataKey="income" stroke="#1F7A5C" strokeWidth={2} dot={false} />
                <Line dataKey="expenses" stroke="#A63D2F" strokeWidth={2} dot={false} />
                <Line dataKey="net" stroke="#14231F" strokeWidth={1.5} strokeDasharray="4 3" dot={false} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </section>

        <section className="card">
          <h2 className="mb-3 text-sm font-medium text-mist">Largest expenses · {month}</h2>
          <ol className="space-y-2 text-sm">
            {dash.top_merchants.map((m, i) => (
              <li key={m.merchant} className="flex justify-between border-b border-line pb-1 last:border-0">
                <span><span className="mr-2 text-mist">{i + 1}.</span>{m.merchant}
                  <span className="ml-1 text-xs text-mist">×{m.count}</span></span>
                <span className="ledger-figure">{money(m.amount)}</span>
              </li>
            ))}
            {dash.top_merchants.length === 0 && <li className="text-mist">No expenses recorded.</li>}
          </ol>
        </section>

        <section className="space-y-6">
          <div className="card">
            <h2 className="mb-3 text-sm font-medium text-mist">Recurring</h2>
            <ul className="space-y-2 text-sm">
              {recurring.slice(0, 6).map((r) => (
                <li key={r.merchant} className="flex justify-between">
                  <span>{r.merchant}<span className="ml-1 text-xs text-mist">{r.months} mo</span></span>
                  <span className={`ledger-figure ${r.average_amount >= 0 ? "text-pine" : ""}`}>
                    {money(r.average_amount)}
                  </span>
                </li>
              ))}
              {recurring.length === 0 && <li className="text-mist">Detected after 3 months of history.</li>}
            </ul>
          </div>
          <div className="card">
            <h2 className="mb-3 text-sm font-medium text-mist">Account balances</h2>
            <ul className="space-y-2 text-sm">
              {dash.account_balances.map((a) => (
                <li key={a.account} className="flex justify-between">
                  <span>{a.account}</span>
                  <span className="ledger-figure">{money(a.balance)}</span>
                </li>
              ))}
            </ul>
          </div>
        </section>
      </div>
    </div>
  );
}
