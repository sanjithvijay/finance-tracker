"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { api, Account } from "@/lib/api";

type Result = { batch_id: number; imported: number; duplicates: number; detected_mapping: Record<string, string> };

export default function ImportPage() {
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [accountId, setAccountId] = useState<number | undefined>();
  const [dragging, setDragging] = useState(false);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<Result | null>(null);
  const [error, setError] = useState("");
  const fileInput = useRef<HTMLInputElement>(null);

  useEffect(() => {
    api.accounts().then((a) => { setAccounts(a); setAccountId(a[0]?.id); }).catch(() => {});
  }, []);

  const upload = async (file: File) => {
    setBusy(true); setError(""); setResult(null);
    try {
      setResult(await api.importCsv(file, accountId));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Import failed.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="mx-auto max-w-2xl space-y-6">
      <h1 className="font-display text-4xl">Import a bank CSV</h1>
      <p className="text-sm text-mist">
        Drop an export from any bank. Column names, delimiters, and date formats are detected
        automatically; debits become negative amounts and duplicates are skipped.
      </p>

      <label className="block text-sm">
        <span className="text-mist">Import into account</span>
        <select className="input mt-1 block w-full" value={accountId ?? ""}
                onChange={(e) => setAccountId(Number(e.target.value))}>
          {accounts.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
        </select>
      </label>

      <div
        className={`flex h-48 cursor-pointer flex-col items-center justify-center rounded-lg border-2 border-dashed transition-colors
          ${dragging ? "border-pine bg-tint" : "border-line bg-white hover:border-mist"}`}
        onClick={() => fileInput.current?.click()}
        onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => {
          e.preventDefault(); setDragging(false);
          const file = e.dataTransfer.files[0];
          if (file) upload(file);
        }}
        role="button"
        tabIndex={0}
        onKeyDown={(e) => { if (e.key === "Enter") fileInput.current?.click(); }}
        aria-label="Upload a CSV file"
      >
        <span className="font-display text-xl">{busy ? "Importing…" : "Drop CSV here"}</span>
        <span className="mt-1 text-sm text-mist">or click to browse</span>
        <input ref={fileInput} type="file" accept=".csv,text/csv" className="hidden"
               onChange={(e) => { const f = e.target.files?.[0]; if (f) upload(f); e.target.value = ""; }} />
      </div>

      {error && <p className="card text-clay">{error}</p>}

      {result && (
        <div className="card space-y-2">
          <p>
            <span className="ledger-figure text-pine">{result.imported}</span> transactions imported,{" "}
            <span className="ledger-figure">{result.duplicates}</span> duplicates skipped.
          </p>
          <p className="text-xs text-mist">
            Detected columns: {Object.entries(result.detected_mapping).map(([k, v]) => `${k} ← “${v}”`).join(", ")}
          </p>
          <Link href="/transactions" className="btn inline-block">Review transactions</Link>
        </div>
      )}
    </div>
  );
}
