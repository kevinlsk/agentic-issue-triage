"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

export function SiteNav() {
  const pathname = usePathname();
  const ticketCurrent = pathname === "/";
  const evalCurrent = pathname === "/evals";

  return (
    <nav className="site-nav" aria-label="Demo views">
      <Link href="/" aria-current={ticketCurrent ? "page" : undefined}>
        Ticket Desk
      </Link>
      <Link href="/evals" aria-current={evalCurrent ? "page" : undefined}>
        Eval Metrics
      </Link>
    </nav>
  );
}
