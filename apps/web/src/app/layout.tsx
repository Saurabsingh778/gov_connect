import type { Metadata } from "next";
import "./globals.css";
import { Navbar } from "@/components/Navbar";
import { CommandPalette } from "@/components/CommandPalette";
import { BilingualFooter, LanguageProvider } from "@/components/LanguageProvider";

export const metadata: Metadata = {
  title: "GovConnect — Indian Public-Data Intelligence Platform",
  description:
    "Explore Indian government tenders, public investment projects, corrigendum diffs, open data exports, and DPDP-compliant official directories with full source provenance.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-screen flex flex-col text-slate-900">
        <LanguageProvider>
          <Navbar />
          <CommandPalette />
          <main className="flex-1 w-full max-w-[1920px] mx-auto px-4 sm:px-6 lg:px-8 2xl:px-10 py-6 sm:py-7">
            {children}
          </main>
          <BilingualFooter />
        </LanguageProvider>
      </body>
    </html>
  );
}
