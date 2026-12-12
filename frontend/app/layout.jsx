import "./globals.css";

export const metadata = {
  title: "EGX Analytics",
  description: "Quarterly financial statements and company comparisons for the Egyptian Exchange.",
};

export default function RootLayout({ children }) {
  return <html lang="en"><body>{children}</body></html>;
}
