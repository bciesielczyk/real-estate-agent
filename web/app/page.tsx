"use client";
import { useEffect, useState } from "react";
import { House, LoaderCircle, PhoneOff, PhoneOutgoing } from "lucide-react";
import { api, modes, type Brief, type State } from "./api";
import BriefForm from "./brief";
import { Approval, History, Listings } from "./results";

const tabs = ["Kryteria", "Ogłoszenia", "Telefon", "Rozmowy"];
const headings = ["Jakiego miejsca szukasz?", "Przegląd ogłoszeń", "Przed rozmową", "Twoje rozmowy"];
const empty: Brief = {
  city: "Szczecin",
  kind: "flat",
  area_min: null,
  rooms_min: null,
  price_max: null,
  radius_km: 0,
  preferences: "",
};

export default function Home() {
  const [state, save] = useState<State | null>(null);
  const [brief, setBrief] = useState<Brief>(empty);
  const [tab, go] = useState(0);
  const [selected, select] = useState("");
  const [busy, wait] = useState("");
  const [error, warn] = useState("");
  const item = state?.listings.find((x) => x.id === selected);

  function navigate(n: number) {
    warn("");
    go(n);
    window.scrollTo({ top: 0 });
  }
  async function run(title: string, fn: () => Promise<void>) {
    wait(title);
    warn("");
    try {
      await fn();
    } catch (e) {
      warn(e instanceof Error ? e.message : "Błąd połączenia. Sprawdź historię przed ponowieniem.");
      window.scrollTo({ top: 0 });
    } finally {
      wait("");
    }
  }
  useEffect(() => {
    void run("Wczytywanie…", async () => {
      const data = await api<State>("state");
      save(data);
      if (data.brief) setBrief(data.brief);
      if (data.calls.some((c) => c.state === "pending")) go(3);
    });
  }, []);
  useEffect(() => {
    const pending = state?.calls.filter((c) => c.state === "pending");
    if (!pending?.length || tab !== 3 || busy || error || state?.call_mode === "simulate") return;
    let cancelled = false;
    const timer = setTimeout(async () => {
      try {
        let latest: State | undefined;
        for (const c of pending) {
          latest = await api<State>("calls/" + c.id + "/sync", {});
          if (cancelled) return;
        }
        if (latest) save(latest);
      } catch (e) {
        if (!cancelled) warn(e instanceof Error ? e.message : "Sprawdź wynik ręcznie.");
      }
    }, 7000);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [state, tab, busy, error]);

  function search() {
    void run(
      state?.search_mode === "live"
        ? "Apify pobiera oferty, Claude ocenia dopasowanie. To może potrwać kilka minut."
        : "Porównuję oferty…",
      async () => {
        save(await api<State>("search", { confirmed: true, brief }));
        select("");
        navigate(1);
      },
    );
  }
  function approve(confirmed: boolean) {
    if (!state || !item) return;
    void run("Zapisuję zlecenie…", async () => {
      await api("listings/" + item.id + "/approve", {
        approved: true,
        contact_confirmed: confirmed,
        mode: state.call_mode,
        caller: state.caller,
        destination: item.destination,
      });
      select("");
      navigate(3);
      save(await api<State>("state"));
    });
  }
  const update = (id: string, action: string) =>
    run("Aktualizuję rozmowę…", async () => save(await api<State>("calls/" + id + "/" + action, {})));
  const disabled = [false, !state?.brief, !item, false];
  return (
    <>
      <header>
        <div className="wrap flex flex-wrap items-center justify-between gap-3 py-5">
          <div className="brand">
            <div className="mark">
              <House size={23} />
            </div>
            Na swoim
          </div>
          {state && (
            <span className="mode">
              {state.call_mode === "simulate" ? <PhoneOff size={15} /> : <PhoneOutgoing size={15} />}
              {state.search_mode === "demo" ? "Demo" : "Otodom"} · {modes[state.call_mode]}
            </span>
          )}
        </div>
      </header>
      <main className="wrap pb-16">
        <nav className="grid grid-cols-4" aria-label="Kroki">
          {tabs.map((name, i) => (
            <button
              key={i}
              aria-current={tab === i ? "step" : undefined}
              disabled={disabled[i] || Boolean(busy)}
              onClick={() => navigate(i)}
            >
              <span className="step">0{i + 1}</span>
              {name}
            </button>
          ))}
        </nav>
        <h1>{headings[tab]}</h1>
        {error && (
          <div className="error mb-6" role="alert">
            {error}{" "}
            <button className="textlink" onClick={() => location.reload()}>
              Odśwież panel
            </button>
          </div>
        )}
        {busy && (
          <div role="status" className="flex gap-3 items-center mb-5">
            <LoaderCircle className="animate-spin shrink-0" size={18} />
            {busy}
          </div>
        )}
        {state && (
          <fieldset disabled={Boolean(busy)}>
            {tab === 0 && (
              <BriefForm state={state} value={brief} set={setBrief} search={search} run={run} />
            )}
            {tab === 1 && (
              <Listings
                state={state}
                edit={() => navigate(0)}
                select={(id) => {
                  select(id);
                  navigate(2);
                }}
              />
            )}
            {tab === 2 && item && (
              <Approval
                key={item.id}
                state={state}
                item={item}
                back={() => {
                  select("");
                  navigate(1);
                }}
                approve={approve}
              />
            )}
            {tab === 3 && (
              <History
                calls={state.calls}
                sync={(id) => update(id, "sync")}
                block={(id) => update(id, "block")}
              />
            )}
          </fieldset>
        )}
      </main>
    </>
  );
}
