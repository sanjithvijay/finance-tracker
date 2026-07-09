export type Category = { id: number; name: string; color: string; is_income: boolean };
export type Account = { id: number; name: string; bank_name: string; account_type: string; currency: string };

export type Transaction = {
  id: number;
  date: string;
  description: string;
  merchant: string;
  amount: number;
  category_id: number | null;
  account_id: number | null;
  parent_transaction_id: number | null;
  is_recurring: boolean;
  notes: string;
};

export type TransactionPage = { total: number; page: number; page_size: number; items: Transaction[] };

export type MonthlyDashboard = {
  month: string;
  income: number;
  expenses: number;
  savings: number;
  net_cash_flow: number;
  category_breakdown: { category: string; color: string; amount: number }[];
  top_merchants: { merchant: string; amount: number; count: number }[];
  account_balances: { account: string; balance: number }[];
};

export type TrendPoint = { month: string; income: number; expenses: number; net: number };
export type RecurringItem = {
  merchant: string; average_amount: number; occurrences: number;
  months: number; last_date: string; category: string | null;
};

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, init);
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.detail || `Request failed (${res.status})`);
  }
  return res.json();
}

export const api = {
  dashboard: (month: string) => request<MonthlyDashboard>(`/api/dashboard/monthly?month=${month}`),
  trend: (months = 12) => request<TrendPoint[]>(`/api/dashboard/trend?months=${months}`),
  recurring: () => request<RecurringItem[]>(`/api/recurring`),
  categories: () => request<Category[]>(`/api/categories`),
  accounts: () => request<Account[]>(`/api/accounts`),
  transactions: (params: Record<string, string>) =>
    request<TransactionPage>(`/api/transactions?${new URLSearchParams(params)}`),
  updateTransaction: (id: number, body: Partial<Transaction>) =>
    request<Transaction>(`/api/transactions/${id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }),
  splitTransaction: (id: number, parts: { amount: number; category_id?: number | null; description?: string }[]) =>
    request<Transaction[]>(`/api/transactions/${id}/split`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ parts }),
    }),
  importCsv: async (file: File, accountId?: number) => {
    const form = new FormData();
    form.append("file", file);
    if (accountId) form.append("account_id", String(accountId));
    const res = await fetch("/api/import", { method: "POST", body: form });
    if (!res.ok) {
      const body = await res.json().catch(() => ({}));
      throw new Error(body.detail || "Import failed");
    }
    return res.json() as Promise<{ batch_id: number; imported: number; duplicates: number; detected_mapping: Record<string, string> }>;
  },
};

export const money = (n: number) =>
  n.toLocaleString("en-US", { style: "currency", currency: "USD" });

export const currentMonth = () => new Date().toISOString().slice(0, 7);
