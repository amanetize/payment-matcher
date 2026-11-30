import "./globals.css";

export const metadata = {
  title: "Payment Matcher",
  description: "Match bank payments to invoices",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
