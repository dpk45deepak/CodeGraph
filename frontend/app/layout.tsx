import type { Metadata } from 'next';
import './globals.css';

export const metadata: Metadata = {
  title: 'CodeGraph AI — Understand your codebase',
  description: 'Explore code relationships, trace execution paths and understand change impact.',
  icons: {
    icon: [
      {  url: '/workflow-svgrepo-com.svg',  sizes: '32x32',  type: 'image/svg+xml'}
    ]
  }
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" suppressHydrationWarning>
      <body suppressHydrationWarning>{children}</body>
    </html>
  );
}
