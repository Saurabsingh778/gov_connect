import type { Metadata } from "next";
import "./globals.css";
import { Navbar } from "@/components/Navbar";

export const metadata: Metadata = {
  title: "GovConnect — Indian Public-Data Intelligence Platform",
  description:
    "Explore Indian government tenders, public investment projects, corrigendum diffs, and DPDP-compliant official directories with full source provenance.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-screen flex flex-col bg-slate-50 text-slate-900">
        <Navbar />
        <main className="flex-1 max-w-[1600px] w-full mx-auto px-4 sm:px-6 lg:px-8 xl:px-10 py-6">
          {children}
        </main>
        <footer className="border-t border-slate-200 bg-white mt-12">
          <div className="max-w-[1600px] mx-auto px-4 sm:px-6 lg:px-8 xl:px-10 py-5 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-2 text-xs text-slate-500">
            <p>
              <strong className="text-slate-700">GovConnect</strong> — Independent open civic-data platform. Not affiliated with any government agency.
            </p>
            <p>
              DPDP Act 2023 compliant: personal PII is scrubbed prior to indexing; every record links to its archived source.
            </p>
          </div>
        </footer>
      </body>
    </html>
  );
}
