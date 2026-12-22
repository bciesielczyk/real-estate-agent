export type Brief = {
  city: string;
  kind: "flat" | "house";
  price_max: number | null;
  rooms_min: number | null;
  area_min: number | null;
  radius_km: number;
  preferences: string;
};
export type Listing = {
  id: string;
  title: string;
  city: string;
  district: string;
  url: string | null;
  price: number | null;
  price_m2: number | null;
  area: number | null;
  rooms: number | null;
  age_days: number | null;
  median_m2: number | null;
  difference: number | null;
  peer_count: number;
  has_phone: boolean;
  score: number;
  fit: number;
  recommended: boolean;
  reason: string;
  questions: Record<string, string>;
  destination: string | null;
  disabled: string | null;
};
type Mode = "simulate" | "family" | "pilot";
export type Call = {
  id: string;
  title: string;
  url: string | null;
  mode: Mode;
  destination: string;
  questions: Record<string, string>;
  created_at: string;
  state: string;
  facts: { topic: string; quote: string; status: string }[];
};
export type State = {
  search_mode: "demo" | "live";
  call_mode: Mode;
  caller: string;
  limit: number;
  brief: Brief | null;
  listings: Listing[];
  calls: Call[];
  created_at: string | null;
};
export const modes = {
  simulate: "Symulacja",
  family: "Telefon testowy",
  pilot: "Telefon do ogłoszeniodawcy",
};
export const currency = (n: number | null) =>
  n ? new Intl.NumberFormat("pl-PL").format(n) + " zł" : "Cena do ustalenia";
export const date = (utc: string) =>
  new Date(utc.replace(" ", "T") + "Z").toLocaleString("pl-PL", {
    dateStyle: "medium",
    timeStyle: "short",
  });

export async function api<T>(path: string, body?: object): Promise<T> {
  const response = await fetch("/api/" + path, {
    method: body ? "POST" : "GET",
    headers: { "X-Home-Search": "1", "Content-Type": "application/json" },
    body: body ? JSON.stringify(body) : undefined,
    cache: "no-store",
  });
  const result = await response.json();
  if (!response.ok) throw new Error(result.detail || "Błąd serwera. Sprawdź zapisane rozmowy.");
  return result;
}
