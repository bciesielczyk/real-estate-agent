import "@fontsource-variable/atkinson-hyperlegible-next";
import "./globals.css";
import type { Metadata } from "next";
import type { ReactNode } from "react";
import { Nav } from "@/components/nav";

export const metadata: Metadata = { title: "Szukamy domu" };

export default function Layout({ children }: { children: ReactNode }) {
  return (
    <html lang="pl">
      <body className="leading-relaxed">
        <Nav />
        <main className="mx-auto max-w-3xl px-4 pt-8 pb-24 sm:px-7">{children}</main>
      </body>
    </html>
  );
}
