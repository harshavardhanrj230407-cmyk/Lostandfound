import type { Metadata } from "next";
import Link from "next/link";
import "./globals.css";

export const metadata: Metadata = {
  title: "FindIt | Lost & Found",
  description: "A safer, privacy-first way to reunite people with lost belongings.",
  manifest: "/manifest.json",
};

const navigation = [
  ["Dashboard", "/dashboard"],
  ["Report lost", "/report-lost"],
  ["Report found", "/report-found"],
  ["Matches", "/matches"],
  ["Verification", "/verification"],
  ["Chat", "/chat"],
  ["Handover", "/handover"],
  ["Profile", "/profile"],
  ["Admin", "/admin"],
];

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <body>
        <header className="site-header">
          <Link className="brand" href="/">FindIt<span>.</span></Link>
          <nav aria-label="Main navigation">
            {navigation.map(([label, href]) => <Link key={href} href={href}>{label}</Link>)}
            <Link href="/login">Sign in</Link>
            <Link href="/signup">Create account</Link>
          </nav>
        </header>
        <main className="page-shell">{children}</main>
        <footer className="site-footer">Keep your proof private. Meet in a safe, public place.</footer>
      </body>
    </html>
  );
}
