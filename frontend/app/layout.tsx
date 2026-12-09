import "@mantine/core/styles.css";
import "@mantine/notifications/styles.css";
import "./globals.css";

import { ColorSchemeScript, mantineHtmlProps } from "@mantine/core";
import type { Metadata } from "next";

import Providers from "./providers";

export const metadata: Metadata = {
  title: "Forever Fish & Flip — WoW: Forever AH Sniper & Fishing EV",
  description:
    "Auction House anomaly sniper, Cook vs. Raw arbitrage, and Fishing Zone gold/hr planner for World of Warcraft: Forever.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" {...mantineHtmlProps}>
      <head>
        <ColorSchemeScript defaultColorScheme="dark" />
      </head>
      <body className="min-h-screen antialiased">
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
