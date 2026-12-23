import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Omnas Labs — Lead Tracker",
  description: "Local lead tracking and outreach pipeline for Omnas Labs LLC",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className="dark">
      <body className="bg-zinc-950 text-zinc-100 antialiased selection:bg-white selection:text-zinc-950">
        {children}
      </body>
    </html>
  );
}
