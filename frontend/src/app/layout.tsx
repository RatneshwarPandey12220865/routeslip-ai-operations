import "@fontsource-variable/schibsted-grotesk";
import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: "Routeslip", template: "%s | Routeslip" },
  description: "Back-office workflows carried out by agents and approved by people",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
