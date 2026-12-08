import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "FieldLens | Field Operations Monitoring",
  description: "Agentic field operations monitoring platform MVP",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className="h-full antialiased">
      <body className="min-h-full flex flex-col font-sans">{children}</body>
    </html>
  );
}
