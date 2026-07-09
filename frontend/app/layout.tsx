import type { Metadata } from "next";
import Link from "next/link";
import "./globals.css";

export const metadata: Metadata = {
  title: "Ledger — Personal Finance Tracker",
  description: "Local-first personal finance tracker with bank CSV imports",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-paper font-body text-ink antialiased">
        <header className="border-b border-line bg-paper/90 backdrop-blur sticky top-0 z-10">
          <div className="mx-auto flex max-w-6xl items-baseline gap-8 px-6 py-4">
            <Link href="/" className="font-display text-2xl tracking-tight">
              Ledger<span className="text-pine">.</span>
            </Link>
            <nav className="flex gap-6 text-sm text-mist">
              <Link href="/" className="hover:text-ink">Dashboard</Link>
              <Link href="/transactions" className="hover:text-ink">Transactions</Link>
              <Link href="/import" className="hover:text-ink">Import CSV</Link>
            </nav>
            <span className="ml-auto hidden text-xs text-mist sm:block">
              stored locally · works offline
            </span>
          </div>
        </header>
        <main className="mx-auto max-w-6xl px-6 py-8">{children}</main>
      </body>
    </html>
  );
}
