import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "智慧研究決策與實驗任務規劃系統",
  description: "把研究問題變成有資料依據、有執行順序的實驗計畫。",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="zh-Hant">
      <body>{children}</body>
    </html>
  );
}
