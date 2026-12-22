const API = process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000";

export type PropertyType = "apartment" | "terraced" | "semi_detached" | "detached";

export type BriefForm = {
  property_types: PropertyType[];
  locations: string[];
  max_price_pln: number | null;
  min_area_m2: number | null;
  min_rooms: number | null;
  must_have: string[];
  nice_to_have: string[];
};

export type Brief = { id: number; description: string; form: BriefForm; confirmed: boolean };

export type Listing = {
  id: number;
  source: "web" | "pasted";
  url: string | null;
  title: string;
  price_pln: number | null;
  area_m2: number | null;
  rooms: number | null;
  location: string | null;
  advertiser: string | null;
  phone: string | null;
  verdict: "call" | "maybe" | "skip" | null;
  fit: number | null;
  reason: string | null;
  price_signal: "attractive" | "fair" | "expensive" | "unknown";
  price_per_m2: number | null;
  median_per_m2: number | null;
  peers: number;
  age_days: number | null;
  over_budget: boolean;
};

export type Fact = {
  question: string;
  status: "answered" | "unknown" | "refused";
  answer: string | null;
  quote: string | null;
  quote_verified: boolean;
};

export type CallStatus =
  | "pending_approval" | "rejected" | "dialing" | "in_progress" | "analysing" | "done" | "no_answer" | "failed";

export type Call = {
  id: number;
  callee: "family" | "advertiser";
  phone: string;
  questions: string[];
  status: CallStatus;
  error: string | null;
  opted_out: boolean;
  created_at: string;
  ended_at: string | null;
  opening: string;
  listing: { id: number; title: string; url: string | null; advertiser: string | null };
  facts: Fact[];
  transcript: { role: "agent" | "user"; text: string }[] | null;
};

export type Status = {
  demo: boolean;
  advertiser_calls: boolean;
  missing_for_search: string[];
  missing_for_calls: string[];
};

export async function api<T>(path: string, method = "GET", body?: unknown): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API}/api${path}`, {
      method,
      headers: body === undefined ? undefined : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new Error("Backend nie odpowiada. Uruchom go w katalogu backend i spróbuj ponownie.");
  }
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = data?.detail;
    throw new Error(typeof detail === "string" ? detail : "Sprawdź wpisane dane i spróbuj ponownie.");
  }
  return data as T;
}

export const money = (value: number) => `${value.toLocaleString("pl-PL")} zł`;

export const phoneText = (phone: string) => phone.replace(/^\+48(\d{3})(\d{3})(\d{3})$/, "+48 $1 $2 $3");

export function plural(n: number, one: string, few: string, many: string) {
  if (n === 1) return `${n} ${one}`;
  const last = n % 10;
  const teen = n % 100 >= 12 && n % 100 <= 14;
  return `${n} ${last >= 2 && last <= 4 && !teen ? few : many}`;
}
