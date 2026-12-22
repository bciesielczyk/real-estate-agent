import "@fontsource-variable/manrope";
import "@fontsource-variable/source-serif-4";
import "./style.css";

export const metadata = { title: "Na swoim · Wyszukiwanie nieruchomości", robots: "noindex,nofollow" };
export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="pl">
      <body>{children}</body>
    </html>
  );
}
