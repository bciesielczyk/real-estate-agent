"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Button, Field, inputStyle, Problem, useAction } from "@/components/ui";
import { api, type Brief, type BriefForm, type PropertyType } from "@/lib/api";

const kinds: [PropertyType, string][] = [
  ["apartment", "mieszkanie"],
  ["terraced", "szeregowiec"],
  ["semi_detached", "bliźniak"],
  ["detached", "dom wolnostojący"],
];

type Draft = Omit<BriefForm, "locations" | "must_have" | "nice_to_have"> & {
  locations: string;
  must_have: string;
  nice_to_have: string;
};

const toDraft = (form: BriefForm): Draft => ({
  ...form,
  locations: form.locations.join(", "),
  must_have: form.must_have.join(", "),
  nice_to_have: form.nice_to_have.join(", "),
});
const split = (text: string) => text.split(",").map((part) => part.trim()).filter(Boolean);
const toForm = (draft: Draft): BriefForm => ({
  ...draft,
  locations: split(draft.locations),
  must_have: split(draft.must_have),
  nice_to_have: split(draft.nice_to_have),
});

export default function BriefScreen() {
  const router = useRouter();
  const { busy, problem, run } = useAction();
  const [text, setText] = useState("");
  const [brief, setBrief] = useState<Brief | null>(null);
  const [draft, setDraft] = useState<Draft | null>(null);

  function show(next: Brief | null) {
    setBrief(next);
    setDraft(next && toDraft(next.form));
    if (next) setText(next.description);
  }

  useEffect(() => {
    void run("load", async () => show(await api<Brief | null>("/briefs/latest")));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const read = () => run("read", async () => show(await api<Brief>("/briefs", "POST", { description: text })));
  const confirm = () =>
    run("confirm", async () => {
      if (!brief || !draft) return;
      const form = toForm(draft);
      // Saving an unchanged Brief would throw away its scores.
      if (JSON.stringify(form) !== JSON.stringify(brief.form)) await api(`/briefs/${brief.id}`, "PUT", form);
      await api(`/briefs/${brief.id}/confirm`, "POST");
      router.push("/listings");
    });

  const number = (key: "max_price_pln" | "min_area_m2" | "min_rooms") => (
    <input
      className={inputStyle}
      type="number"
      min={0}
      inputMode="numeric"
      value={draft?.[key] ?? ""}
      onChange={(event) =>
        draft && setDraft({ ...draft, [key]: event.target.value ? Math.round(Number(event.target.value)) : null })}
    />
  );
  const list = (key: "locations" | "must_have" | "nice_to_have") => (
    <input
      className={inputStyle}
      value={draft?.[key] ?? ""}
      onChange={(event) => draft && setDraft({ ...draft, [key]: event.target.value })}
    />
  );

  return (
    <>
      <h1 className="text-3xl font-bold">Jakiego domu szukasz?</h1>
      <p className="mt-2 max-w-prose text-quiet">Napisz własnymi słowami. Claude zamieni to na formularz do poprawienia.</p>
      <textarea
        aria-label="Opis domu, którego szukasz"
        className={`${inputStyle} mt-4 min-h-32`}
        placeholder="Np. bliźniak lub dom z ogrodem, co najmniej 5 pokoi, do 1,2 mln, najchętniej północ Szczecina, szkoła w pobliżu"
        value={text}
        onChange={(event) => setText(event.target.value)}
      />
      <Button className="mt-3" look={draft ? "plain" : "primary"} disabled={busy !== null || text.trim().length < 10} onClick={read}>
        {busy === "read" ? "Czytam opis" : draft ? "Zamień na nowy formularz" : "Zamień na formularz"}
      </Button>
      <Problem text={problem} />

      {draft && (
        <section className="mt-10 border-t border-ink pt-6">
          <h2 className="text-xl font-bold">Tak to rozumiem</h2>
          <fieldset className="mt-4">
            <legend className="font-semibold">Rodzaj</legend>
            <div className="mt-1 flex flex-wrap gap-x-6">
              {kinds.map(([kind, name]) => (
                <label key={kind} className="flex min-h-11 items-center gap-2">
                  <input
                    type="checkbox"
                    className="size-5 accent-ink"
                    checked={draft.property_types.includes(kind)}
                    onChange={(event) =>
                      setDraft({
                        ...draft,
                        property_types: event.target.checked
                          ? [...draft.property_types, kind]
                          : draft.property_types.filter((other) => other !== kind),
                      })}
                  />
                  {name}
                </label>
              ))}
            </div>
          </fieldset>
          <div className="mt-4 grid gap-4 sm:grid-cols-3">
            <Field label="Cena do (zł)">{number("max_price_pln")}</Field>
            <Field label="Metraż od (m²)">{number("min_area_m2")}</Field>
            <Field label="Pokoje od">{number("min_rooms")}</Field>
          </div>
          <div className="mt-4 grid gap-4">
            <Field label="Okolica" hint="świetny dom poza nią też pokażę">{list("locations")}</Field>
            <Field label="Musi mieć" hint="po przecinku">{list("must_have")}</Field>
            <Field label="Miło, gdyby miał" hint="po przecinku">{list("nice_to_have")}</Field>
          </div>
          <Button className="mt-6" disabled={busy !== null || draft.property_types.length === 0} onClick={confirm}>
            {busy === "confirm" ? "Zapisuję" : "Zatwierdź Brief"}
          </Button>
        </section>
      )}
    </>
  );
}
