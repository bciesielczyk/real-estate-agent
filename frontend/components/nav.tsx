"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { api, type Status } from "@/lib/api";

const screens = [
  ["/", "Brief"],
  ["/listings", "Ogłoszenia"],
  ["/calls", "Telefony"],
  ["/results", "Wyniki"],
] as const;

export function Nav() {
  const path = usePathname();
  const [status, setStatus] = useState<Status | null>(null);
  useEffect(() => {
    api<Status>("/status").then(setStatus).catch(() => setStatus(null));
  }, []);
  const missing = status ? [...new Set([...status.missing_for_search, ...status.missing_for_calls])] : [];

  return (
    <header className="border-b border-ink bg-sheet">
      <nav aria-label="Ekrany" className="mx-auto flex max-w-3xl overflow-x-auto px-2 sm:px-3">
        {screens.map(([href, name]) => (
          <Link
            key={href}
            href={href}
            aria-current={path === href ? "page" : undefined}
            className="border-b-4 border-transparent px-2 py-3 whitespace-nowrap text-quiet hover:text-ink aria-[current=page]:border-ink aria-[current=page]:font-bold aria-[current=page]:text-ink sm:px-4"
          >
            {name}
          </Link>
        ))}
      </nav>
      {status?.demo && (
        <p className="bg-meadow px-4 py-2 text-center text-sm">
          Tryb demo: ogłoszenia są zmyślone, a rozmowy symulowane. Nikt nie odbierze telefonu.
        </p>
      )}
      {missing.length > 0 && (
        <p className="border-t border-boundary px-4 py-2 text-center text-sm text-alert">
          Uzupełnij w backend/.env: {missing.join(", ")}
        </p>
      )}
    </header>
  );
}
