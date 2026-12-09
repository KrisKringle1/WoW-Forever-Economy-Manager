import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Forever Fish & Flip — WoW: Forever AH Sniper & Fishing EV",
  description:
    "Auction House anomaly sniper, Cook vs. Raw arbitrage, and Fishing Zone gold/hr planner for World of Warcraft: Forever.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-screen antialiased">{children}</body>
    </html>
  );
}
