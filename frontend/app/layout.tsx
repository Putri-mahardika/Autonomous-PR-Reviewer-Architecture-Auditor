import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Autonomous PR Reviewer & Architecture Auditor",
  description: "AI-powered automated GitHub Pull Request reviewer and architecture auditor",
};

/** Root layout aplikasi Next.js dengan tema gelap default sesuai desain blueprint. */
export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className="dark">
      <body className="min-h-screen antialiased">{children}</body>
    </html>
  );
}
