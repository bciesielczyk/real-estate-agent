import { useState } from "react";
import {
  ArrowUpRight,
  ArrowLeft,
  PhoneOutgoing,
  RefreshCw,
  ShieldBan,
  SlidersHorizontal,
  CircleCheck,
} from "lucide-react";
import { currency, date, modes, type Call, type Listing, type State } from "./api";

function Original({ url }: { url: string | null }) {
  return url ? (
    <a className="textlink" target="_blank" rel="noopener noreferrer" href={url}>
      Otodom <ArrowUpRight size={16} />
    </a>
  ) : null;
}
function age(days: number | null) {
  if (days === null) return "Brak daty";
  return days === 0 ? "Dzisiaj" : days === 1 ? "Wczoraj" : days + " dni temu";
}

export function Listings({
  state,
  select,
  edit,
}: {
  state: State;
  select: (id: string) => void;
  edit: () => void;
}) {
  const [only, setOnly] = useState(false);
  const rows = state.listings.filter((row) => !only || row.recommended);
  return (
    <>
      <div className="flex flex-wrap gap-4 justify-between items-center mb-5">
        <div>
          <b>
            {state.brief?.city} · {state.brief?.kind === "flat" ? "Mieszkania" : "Domy"} ·{" "}
            {state.listings.length}
          </b>
          <div className="note">
            {state.created_at && date(state.created_at)} ·{" "}
            {state.search_mode === "demo" ? "Dane fikcyjne" : "Otodom przez Apify"}
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-5">
          <label className="check">
            <input type="checkbox" checked={only} onChange={(e) => setOnly(e.target.checked)} />
            Tylko polecane
          </label>
          <button className="secondary" onClick={edit}>
            <SlidersHorizontal size={16} />
            Zmień kryteria
          </button>
        </div>
      </div>
      {!rows.length && (
        <p className="sheet">
          {only
            ? "Żadne ogłoszenie nie spełnia progu rekomendacji. Wyłącz filtr, aby zobaczyć pozostałe."
            : "Brak wyników. Zmień kryteria i wyszukaj ponownie."}
        </p>
      )}
      <div className="space-y-4">
        {rows.map((item) => (
          <article key={item.id} className="sheet grid gap-5 md:grid-cols-[1fr_235px]">
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-3 mb-3">
                <span className={item.recommended ? "chip positive" : "chip"}>
                  {item.score}/100 · {item.recommended ? "Polecane" : "Do sprawdzenia"}
                </span>
                <span className="note">
                  {[item.city, item.district].filter(Boolean).join(", ")} · {age(item.age_days)}
                </span>
              </div>
              <h2>{item.title}</h2>
              <p className="my-2 font-semibold">
                {item.area ? item.area + " m²" : "Brak metrażu"} ·{" "}
                {item.rooms
                  ? item.rooms +
                    " " +
                    (item.rooms === 1 ? "pokój" : item.rooms <= 4 ? "pokoje" : "pokoi")
                  : "Brak liczby pokoi"}{" "}
                · Dopasowanie {item.fit}%
              </p>
              <p className="note">{item.reason}</p>
              {state.search_mode === "live" && (
                <p className="note mt-2">
                  {item.has_phone
                    ? "Numer dostępny w danych ogłoszenia."
                    : "Brak numeru w danych ogłoszenia."}
                </p>
              )}
              {item.url && (
                <div className="mt-3">
                  <Original url={item.url} />
                </div>
              )}
            </div>
            <div className="flex flex-col items-start justify-between gap-4 border-t pt-4 md:border-l md:border-t-0 md:pl-6 md:pt-0 border-[var(--line)]">
              <div>
                <strong className="text-xl">{currency(item.price)}</strong>
                <p className="note">
                  {item.price_m2 ? currency(item.price_m2) + "/m²" : "Brak ceny za m²"}
                </p>
                <p className="note mt-2">
                  {item.difference !== null
                    ? (item.difference > 0 ? "+" : "") +
                      item.difference +
                      "% względem mediany " +
                      currency(item.median_m2) +
                      "/m²"
                    : "Za mało danych do porównania"}
                </p>
                <small>Podobne ogłoszenia · {item.peer_count}</small>
              </div>
              {item.disabled ? (
                <p className="note">{item.disabled}</p>
              ) : (
                <button className="primary" onClick={() => select(item.id)}>
                  <PhoneOutgoing size={16} />
                  Przygotuj rozmowę
                </button>
              )}
            </div>
          </article>
        ))}
      </div>
    </>
  );
}

export function Approval({
  state,
  item,
  back,
  approve,
}: {
  state: State;
  item: Listing;
  back: () => void;
  approve: (confirmed: boolean) => void;
}) {
  const [checked, check] = useState(false);
  const real = state.call_mode !== "simulate";
  return (
    <div className="grid gap-6 lg:grid-cols-[1.5fr_1fr] items-start">
      <div className="sheet">
        <button className="textlink mb-5" onClick={back}>
          <ArrowLeft size={16} />
          Wróć do ogłoszeń
        </button>
        <h2>{item.title}</h2>
        <p className="note my-2">
          {item.city} · {currency(item.price)} {item.area && " · " + item.area + " m²"}
        </p>
        <Original url={item.url} />
        <h3 className="mt-7 mb-3">Pytania do rozmówcy</h3>
        <ol>
          {Object.values(item.questions).map((question, i) => (
            <li className="flex gap-4 py-4 border-t border-[var(--line)]" key={question}>
              <span className="tabular-nums text-[#577265]">0{i + 1}</span> {question}
            </li>
          ))}
        </ol>
        <p className="note">
          Agent przedstawia się jako AI, informuje o transkrypcji i pyta o zgodę. Nie negocjuje ceny i
          nie umawia spotkań.
        </p>
      </div>
      <div className="sheet space-y-5">
        <div>
          <p className="eyebrow mb-2">{modes[state.call_mode]}</p>
          <h2>{real ? item.destination : "Bez połączenia"}</h2>
        </div>
        <p>
          W imieniu kupującego
          <br />
          <strong>{state.caller}</strong>
        </p>
        {real ? (
          <>
            <p className="note">
              Jedno płatne połączenie przez ElevenLabs i Twilio. Maksymalnie 3 minuty. Tekst rozmowy
              zostanie przeanalizowany przez Claude’a.
            </p>
            <label className="check">
              <input type="checkbox" checked={checked} onChange={(e) => check(e.target.checked)} />
              {state.call_mode === "family"
                ? "Osoba testująca zgodziła się na ten telefon od AI."
                : "Potwierdzam numer w ogłoszeniu, zamiar kupna i spełnienie warunków kontaktu, w tym wymaganych zgód na telefon AI."}
            </label>
          </>
        ) : (
          <p className="note">Zobaczysz przykładowe odpowiedzi. Aplikacja nie wykona telefonu.</p>
        )}
        {item.disabled && <p className="error">{item.disabled}</p>}
        <button
          className="primary w-full"
          disabled={Boolean(item.disabled) || (real && !checked)}
          onClick={() => approve(checked)}
        >
          <PhoneOutgoing size={17} />
          {real ? "Zatwierdź i zadzwoń" : "Uruchom symulację"}
        </button>
        <button className="secondary w-full" onClick={back}>
          Anuluj
        </button>
      </div>
    </div>
  );
}

const labels: Record<string, string> = {
  pending: "W toku",
  starting: "Wysyłanie",
  done: "Zakończona",
  blocked: "Numer zablokowany",
  unknown: "Sprawdź w ElevenLabs",
  failed: "Połączenie nieudane",
  no_reply: "Brak odpowiedzi",
};
export function History({
  calls,
  sync,
  block,
}: {
  calls: Call[];
  sync: (id: string) => void;
  block: (id: string) => void;
}) {
  return (
    <div className="space-y-5">
      {!calls.length && (
        <p className="sheet">Nie ma jeszcze rozmów. Wybierz ogłoszenie, aby przygotować pierwszą.</p>
      )}
      {calls.map((call) => (
        <article className="sheet" key={call.id}>
          <div className="flex gap-3 flex-wrap items-center justify-between mb-4">
            <span className="note">
              {modes[call.mode]} · {date(call.created_at)}
              {call.mode !== "simulate" && " · " + call.destination}
            </span>
            <span className={"chip " + (call.state === "done" ? "positive" : "")}>
              {call.state === "done" && <CircleCheck size={14} />}
              {labels[call.state]}
            </span>
          </div>
          <h2 className="mb-2">{call.title}</h2>
          <Original url={call.url} />
          {(call.state === "done" || call.facts.length > 0) && (
            <div className="mt-4">
              {call.mode === "simulate" && <p className="note mb-3">Fikcyjne odpowiedzi z symulacji.</p>}
              {Object.entries(call.questions).map(([topic, q]) => {
                const fact = call.facts.find((f) => f.topic === topic);
                return (
                  <div className="border-t border-[var(--line)] py-4" key={topic}>
                    <p className="font-bold mb-1">{q}</p>
                    {fact ? (
                      <p>
                        <span className="chip mr-2">{fact.status}</span>„{fact.quote}”
                      </p>
                    ) : (
                      <p className="note">Brak potwierdzonej odpowiedzi.</p>
                    )}
                  </div>
                );
              })}
            </div>
          )}
          {["unknown", "starting"].includes(call.state) && (
            <p className="error mt-4">
              Nie znamy wyniku zlecenia. Sprawdź historię w ElevenLabs. Aplikacja nie powtórzy telefonu.
            </p>
          )}
          {call.state === "pending" && (
            <button className="secondary mt-4" onClick={() => sync(call.id)}>
              <RefreshCw size={16} />
              Sprawdź wynik
            </button>
          )}
          {call.mode !== "simulate" && call.state !== "blocked" && (
            <div className="mt-4">
              <button
                className="textlink"
                onClick={() => {
                  if (window.confirm("Trwale zablokować kolejne telefony na ten numer?")) block(call.id);
                }}
              >
                <ShieldBan size={16} />
                Zablokuj numer
              </button>
            </div>
          )}
        </article>
      ))}
    </div>
  );
}
