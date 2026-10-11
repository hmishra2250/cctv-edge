import type { Metadata } from "next";
import "./styles.css";

export const metadata: Metadata = {
  title: "CCTV Edge",
  description: "Private, local-first camera monitoring",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="en"><body>{children}</body></html>;
}
