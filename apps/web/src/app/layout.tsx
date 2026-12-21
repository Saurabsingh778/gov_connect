import type { Metadata } from "next";
import "./globals.css";
import { Navbar } from "@/components/Navbar";
import { BilingualFooter, LanguageProvider } from "@/components/LanguageProvider";

export const metadata: Metadata = {
  title: "GovConnect — Indian Public-Data Intelligence Platform",
  description:
    "Explore Indian government tenders, public investment projects, corrigendum diffs, open data exports, and DPDP-compliant official directories with full source provenance.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-screen flex flex-col bg-slate-50 text-slate-900">
        <LanguageProvider>
          <Navbar />
          <main className="flex-1 max-w-[1600px] w-full mx-auto px-4 sm:px-6 lg:px-8 xl:px-10 py-6">
            {children}
          </main>
          <BilingualFooter />
        </LanguageProvider>
      </body>
    </html>
  );
}
