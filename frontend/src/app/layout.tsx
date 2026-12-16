import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Wilson Cloud — AI Agent Management Platform",
  description: "Centralized management and multi-channel gateway for Wilson Private AI Agent",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className="dark" suppressHydrationWarning>
      <body className="min-h-screen bg-background text-foreground antialiased">{children}</body>
    </html>
  );
}
