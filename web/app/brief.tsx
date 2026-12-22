import { useState } from "react";
import { ArrowRight, Building2, House, Sparkles } from "lucide-react";
import { api, type Brief, type State } from "./api";

function Facade() {
  return (
    <svg
      viewBox="0 0 340 142"
      aria-hidden="true"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.2"
      strokeLinejoin="round"
      strokeLinecap="round"
      className="w-full"
    >
      <circle cx="252" cy="38" r="23" fill="var(--gold)" stroke="none" />
      <path
        d="M5 122h330M18 127h83m157 0h62M51 132h22m130 0h68M3 111q49-32 89-10m172-7q33-11 71 9"
        opacity=".65"
      />
      {[29, 56, 299, 320].map((x, i) => (
        <g key={x} transform={"translate(" + x + ",122) scale(" + (i === 1 || i === 2 ? 1 : 0.62) + ")"}>
          <path d="M0 0v-62m0-14c-17 42-19 63 0 63s17-21 0-63Z" fill="var(--forest)" />
          <path d="M0 0v-59m0 36-9-11m9 3 9-12m-9 4-6-9" />
        </g>
      ))}
      <path fill="var(--forest)" d="M82 122V65l46-43h69l42 43v57z" />
      <path d="m75 69 53-50h70l46 50H180L128 19m0 6L83 69m99 0v53M78 73h107m-44-42h64m-50 13h63m-49 13h61" />
      <path fill="var(--forest)" d="M190 122V84l26-30h42l27 30v38z" />
      <path d="m184 85 32-35h43l32 35H245l-29-35m29 35v37m-16-58h42m-35 9h43M86 78h92" />
      <path d="M121 122V88h20v34m-5-17h1M112 120h38m-40 2h42M120 63V47h17v16zM128 47v16m-8-8h17" />
      {[91, 150, 206, 256].map((x, i) => (
        <g key={x} transform={"translate(" + x + "," + (i >= 2 ? 92 : 87) + ")"}>
          <path d="M0 0h19v23H0zm9.5 0v23M0 9h19m-2 17H-2" />
        </g>
      ))}
    </svg>
  );
}

type Props = {
  state: State;
  value: Brief;
  set: (b: Brief) => void;
  search: () => void;
  run: (title: string, fn: () => Promise<void>) => void;
};
export default function BriefForm({ state, value, set, search, run }: Props) {
  const live = state.search_mode === "live";
  const [description, describe] = useState("");
  const [drafted, setDrafted] = useState(false);
  const numeric = (
    key: "price_max" | "area_min" | "rooms_min",
    title: string,
    placeholder: string,
    max: number,
  ) => (
    <label>
      {title}
      <input
        type="number"
        min={1}
        max={max}
        inputMode="numeric"
        placeholder={placeholder}
        value={value[key] ?? ""}
        onChange={(e) => set({ ...value, [key]: e.target.value ? Number(e.target.value) : null })}
      />
    </label>
  );
  return (
    <div className="grid gap-6 lg:grid-cols-[1.7fr_1fr] items-start">
      <form
        className="sheet space-y-6"
        onSubmit={(e) => {
          e.preventDefault();
          search();
        }}
      >
        {live && (
          <div className="space-y-3 pb-5 border-b border-[var(--line)]">
            <label>
              Opisz swoje potrzeby
              <textarea
                maxLength={1200}
                rows={3}
                placeholder="Np. szukam mieszkania w Szczecinie, od 70 m². Zależy mi na windzie i parku w pobliżu."
                value={description}
                onChange={(e) => {
                  describe(e.target.value);
                  setDrafted(false);
                }}
              />
            </label>
            <button
              className="secondary"
              type="button"
              disabled={description.trim().length < 3}
              onClick={() =>
                run("Claude odczytuje kryteria…", async () => {
                  set(await api<Brief>("brief", { text: description }));
                  setDrafted(true);
                })
              }
            >
              <Sparkles size={16} /> Uzupełnij z Claude
            </button>
            {drafted && <p className="note">Sprawdź i popraw poniższe pola przed wyszukaniem.</p>}
          </div>
        )}
        <div>
          <p className="label">Co chcesz kupić?</p>
          <div className="grid grid-cols-2 gap-3 mt-2">
            {(["flat", "house"] as const).map((kind) => (
              <button
                type="button"
                key={kind}
                aria-pressed={kind === value.kind}
                className="choice"
                onClick={() => set({ ...value, kind })}
              >
                {kind === "flat" ? (
                  <>
                    <Building2 size={20} />
                    Mieszkanie
                  </>
                ) : (
                  <>
                    <House size={20} />
                    Dom
                  </>
                )}
              </button>
            ))}
          </div>
        </div>
        <div className="grid grid-cols-[1.5fr_1fr] gap-4">
          <label>
            Miejscowość
            <input
              required
              minLength={2}
              maxLength={70}
              value={value.city}
              onChange={(e) => set({ ...value, city: e.target.value })}
              placeholder="np. Szczecin"
            />
          </label>
          <label>
            Promień
            <select
              value={value.radius_km}
              onChange={(e) => set({ ...value, radius_km: Number(e.target.value) })}
            >
              {[0, 5, 10, 15, 25, 50, 75].map((n) => (
                <option key={n} value={n}>
                  {n ? "+ " + n + " km" : "0 km"}
                </option>
              ))}
            </select>
          </label>
        </div>
        <div className="grid grid-cols-2 sm:grid-cols-3 gap-4">
          <div className="col-span-2 sm:col-span-1">
            {numeric("price_max", "Budżet do (zł)", "Bez limitu", 1000000000)}
          </div>
          {numeric("area_min", "Metraż od (m²)", "Dowolny", 10000)}
          {numeric("rooms_min", "Pokoje od", "Dowolnie", 10)}
        </div>
        {live ? (
          <label>
            Dzielnice i pozostałe preferencje
            <textarea
              maxLength={1200}
              rows={2}
              placeholder="Balkon, cicha ulica, dobra komunikacja…"
              value={value.preferences}
              onChange={(e) => set({ ...value, preferences: e.target.value })}
            />
          </label>
        ) : (
          <p className="note">
            Demo zawiera pięć fikcyjnych ogłoszeń. Możesz zmienić metraż, cenę i liczbę pokoi. Opis dla
            Claude’a i wyszukiwanie w okolicy są dostępne w trybie live.
          </p>
        )}
        <div className="flex items-center flex-wrap gap-4">
          <button className="primary" type="submit">
            {live ? "Zatwierdź i szukaj" : "Pokaż przykładowe oferty"} <ArrowRight size={18} />
          </button>
          {live && <small>Do {state.limit} ofert · płatne API</small>}
        </div>
      </form>
      <aside className="dark">
        <Facade />
        <h2 className="mt-5 mb-3">Skąd bierze się ocena?</h2>
        {[
          [60, "Dopasowanie do potrzeb"],
          [25, "Cena za metr kwadratowy"],
          [15, "Wiek ogłoszenia"],
        ].map(([n, name]) => (
          <div key={n} className="flex justify-between gap-2 py-3 border-b border-white/15 text-sm">
            <span>{name}</span>
            <b>{n} pkt</b>
          </div>
        ))}
        <p className="text-sm mt-5 text-[#d0dfd7]">
          Cenę porównujemy z medianą co najmniej trzech podobnych ogłoszeń z bieżących wyników.
        </p>
      </aside>
    </div>
  );
}
