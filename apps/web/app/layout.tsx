import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Stock Analyst · M1",
  description: "AI 股票投研平台 — 财务质量与证据链",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="zh-CN">
      <body>
        <div className="shell">
          <header className="topbar">
            <a href="/" className="brand">
              Stock Analyst
            </a>
            <nav className="nav">
              <a href="/disclaimer">免责声明</a>
            </nav>
          </header>
          <main className="main">{children}</main>
        </div>
      </body>
    </html>
  );
}
