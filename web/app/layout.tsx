import type { Metadata } from "next";
import type { ReactNode } from "react";
import { SiteNav } from "./site-nav";
import "./globals.css";

export const metadata: Metadata = {
  title: "Issue triage desk",
  description: "Submit a ticket and inspect the triage result, citations, and execution trace.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en-GB">
      <body>
        <SiteNav />
        {children}
      </body>
    </html>
  );
}
