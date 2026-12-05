import type { Metadata } from "next";
import type { ReactNode } from "react";
import { defaultLanguage, locales } from "@/lib/locales";
import "./globals.css";
import "./architecture.css";

const copy = locales[defaultLanguage].workshop;

export const metadata: Metadata = {
  title: `${copy.title} · ${copy.brand}`,
  description: copy.description,
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang={defaultLanguage}>
      <body>{children}</body>
    </html>
  );
}
