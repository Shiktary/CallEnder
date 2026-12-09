import type { Metadata } from "next";
import { Schibsted_Grotesk } from "next/font/google";
import { THEME_SCRIPT } from "@/lib/theme";

import "./globals.css";

const schibsted = Schibsted_Grotesk({
  subsets: ["latin"],
  variable: "--font-schibsted",
  display: "swap",
});

export const metadata: Metadata = {
  title: "Google Calendar Assistant",
  description: "Turn a plain-English description into a calendar event.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    // The head script may set data-theme before React loads; the DOM's value is kept.
    <html lang="en" className={schibsted.variable} suppressHydrationWarning>
      <head>
        {/* Applies the remembered theme before the first paint (no flash). */}
        <script dangerouslySetInnerHTML={{ __html: THEME_SCRIPT }} />
      </head>
      <body className="bg-paper font-sans text-ink antialiased">{children}</body>
    </html>
  );
}
