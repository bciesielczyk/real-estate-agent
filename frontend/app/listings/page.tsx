"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { Button, Field, inputStyle, Problem, useAction } from "@/components/ui";
import { api, type Brief, type Call, type Listing, money, phoneText, plural, type Status } from "@/lib/api";

const groups = [
  ["call", "Warto zadzwonić"],
  ["maybe", "Do rozważenia"],
  [null, "Jeszcze bez oceny"],
  ["skip", "Nie pasuje"],
] as const;

export default function ListingsScreen() {
  const { busy, problem, run } = useAction();
  const [brief, setBrief] = useState<Brief | null | undefined>();
  const [listings, setListings] = useState<Listing[]>([]);
  const [advertisers, setAdvertisers] = useState(false);
  const [text, setText] = useState("");
  const [note, setNote] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    const latest = await api<Brief | null>("/briefs/latest");
    if (latest) setListings(await api<Listing[]>(`/briefs/${latest.id}/listings`));
    setBrief(latest);
  }, []);

  useEffect(() => {
    void run("load", async () => {
      await refresh();
      setAdvertisers((await api<Status>("/status")).advertiser_calls);
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const collect = (kind: "search" | "import") =>
    run(kind, async () => {
      setNote(null);
      try {
        const body = kind === "import" ? { text } : undefined;
        const { found, added } = await api<{ found: number; added: number }>(`/briefs/${brief!.id}/${kind}`, "POST", body);
        setNote(found ? `Znalezione: ${found}, w tym nowe: ${added}.` : "Nic nie znalazłem. Poszerz okolicę lub podnieś cenę w Briefie.");
        if (kind === "import") setText("");
      } finally {
        await refresh(); // Listings are saved even when scoring fails afterwards
      }
    });

  if (brief === undefined) return <Problem text={problem} />;
  if (!brief?.confirmed) {
    return (
      <>
        <h1 className="text-3xl font-bold">Ogłoszenia</h1>
        <p className="mt-2">
          Zacznij od <Link className="text-water underline" href="/">zatwierdzenia Briefu</Link>, wtedy będzie wiadomo, czego szukać.
        </p>
      </>
    );
  }

  return (
    <>
      <h1 className="text-3xl font-bold">Ogłoszenia</h1>
      <div className="mt-4 flex flex-wrap items-center gap-x-4 gap-y-2">
        <Button disabled={busy !== null} onClick={() => collect("search")}>
          {busy === "search" ? "Szukam na stronach biur" : "Szukaj ogłoszeń"}
        </Button>
        <p aria-live="polite" className="text-quiet">
          {busy === "search" ? "To może potrwać kilka minut." : note}
        </p>
      </div>
      <details className="mt-4">
        <summary className="cursor-pointer text-water underline">Dodaj ogłoszenie z portalu</summary>
        <div className="mt-3">
          <Field label="Treść ogłoszenia lub maila z powiadomieniem" hint="Otodom, OLX, Gratka i inne">
            <textarea className={`${inputStyle} min-h-28`} value={text} onChange={(event) => setText(event.target.value)} />
          </Field>
          <Button look="plain" className="mt-2" disabled={busy !== null || text.trim().length < 30} onClick={() => collect("import")}>
            {busy === "import" ? "Czytam ogłoszenie" : "Dodaj ogłoszenie"}
          </Button>
        </div>
      </details>
      <Problem text={problem} />

      {groups.map(([verdict, name]) => {
        const members = listings.filter((listing) => listing.verdict === verdict);
        return members.length > 0 && (
          <details key={name} open={verdict !== "skip"} className="mt-10">
            <summary className="cursor-pointer border-b border-ink pb-2 text-xl font-bold">
              {name} <span className="font-normal text-quiet">({members.length})</span>
            </summary>
            <ul>
              {members.map((listing) => <Row key={listing.id} listing={listing} advertisers={advertisers} />)}
            </ul>
          </details>
        );
      })}
    </>
  );
}

function priceNote({ price_signal, median_per_m2, peers }: Listing) {
  if (price_signal === "unknown") return "za mało podobnych, by ocenić cenę";
  const level = { attractive: "poniżej", fair: "blisko", expensive: "powyżej" }[price_signal];
  return `${level} mediany ${money(median_per_m2!)}/m² z ${peers} podobnych`;
}

function Row({ listing, advertisers }: { listing: Listing; advertisers: boolean }) {
  const [open, setOpen] = useState(false);
  const size = [
    listing.area_m2 && `${listing.area_m2.toLocaleString("pl-PL")} m²`,
    listing.rooms && plural(listing.rooms, "pokój", "pokoje", "pokoi"),
  ].filter(Boolean).join(", ");
  const age = listing.age_days === null ? "Data publikacji nieznana"
    : listing.age_days === 0 ? "Dodane dzisiaj" : `Dodane ${plural(listing.age_days, "dzień", "dni", "dni")} temu`;

  return (
    <li className="border-b border-boundary py-5">
      <div className="flex flex-wrap items-baseline justify-between gap-x-6">
        <h3 className="text-lg font-bold">
          {listing.url ? (
            <a className="text-water underline" href={listing.url} target="_blank" rel="noreferrer">{listing.title}</a>
          ) : listing.title}
        </h3>
        <p className="text-lg font-bold tabular-nums">{listing.price_pln ? money(listing.price_pln) : "Cena nieznana"}</p>
      </div>
      <p>{[listing.location, size].filter(Boolean).join(", ")}</p>
      {listing.reason && <p className="mt-2 max-w-prose">{listing.reason}</p>}
      <p className="mt-2 text-sm text-quiet">
        {listing.price_per_m2 && <>{money(listing.price_per_m2)}/m², {priceNote(listing)}. </>}
        {listing.over_budget && <strong className="text-alert">Ponad budżet. </strong>}
        {age}.
      </p>
      {open ? (
        <CallForm listing={listing} advertisers={advertisers} close={() => setOpen(false)} />
      ) : (
        <Button look="plain" className="mt-3" onClick={() => setOpen(true)}>Przygotuj telefon</Button>
      )}
    </li>
  );
}

function CallForm({ listing, advertisers, close }: { listing: Listing; advertisers: boolean; close: () => void }) {
  const router = useRouter();
  const { busy, problem, run } = useAction();
  const [callee, setCallee] = useState<Call["callee"]>("family");
  const [phone, setPhone] = useState("");
  const known = callee === "advertiser" ? listing.phone : null;

  const prepare = () =>
    run("prepare", async () => {
      await api("/calls", "POST", { listing_id: listing.id, callee, phone: known ?? phone });
      router.push("/calls");
    });

  return (
    <div className="mt-3 border-l-4 border-line bg-sheet p-4">
      <fieldset>
        <legend className="font-semibold">Do kogo dzwonimy?</legend>
        {([["family", "Rodzina, rozmowa próbna"], ["advertiser", listing.advertiser ?? "Ogłoszeniodawca"]] as const).map(([value, name]) => (
          <label key={value} className="flex min-h-11 items-center gap-2">
            <input
              type="radio"
              name={`callee-${listing.id}`}
              className="size-5 accent-ink"
              disabled={value === "advertiser" && !advertisers}
              checked={callee === value}
              onChange={() => setCallee(value)}
            />
            <span className={value === "advertiser" && !advertisers ? "text-quiet" : ""}>
              {name}{value === "advertiser" && !advertisers && " (wyłączone do czasu Pilota)"}
            </span>
          </label>
        ))}
      </fieldset>
      {known ? (
        <p className="mt-2">Numer z ogłoszenia: <strong className="tabular-nums">{phoneText(known)}</strong></p>
      ) : (
        <div className="mt-2 max-w-60">
          <Field label="Numer telefonu">
            <input className={inputStyle} type="tel" autoComplete="off" value={phone} onChange={(event) => setPhone(event.target.value)} />
          </Field>
        </div>
      )}
      <Problem text={problem} />
      <div className="mt-4 flex flex-wrap gap-3">
        <Button disabled={busy !== null || !(known ?? phone).trim()} onClick={prepare}>Dalej do zatwierdzenia</Button>
        <Button look="plain" onClick={close}>Anuluj</Button>
      </div>
    </div>
  );
}
