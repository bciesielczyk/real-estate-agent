"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Problem, useAction } from "@/components/ui";
import { api, type Call, type Fact, phoneText } from "@/lib/api";

const factLabel: Record<Fact["status"], string> = { answered: "odpowiedź", unknown: "nie wie", refused: "odmówił" };
const outcome: Partial<Record<Call["status"], string>> = {
  no_answer: "Nikt nie odebrał albo włączyła się poczta głosowa.",
  failed: "Połączenie się nie udało.",
};

export default function ResultsScreen() {
  const { problem, run } = useAction();
  const [calls, setCalls] = useState<Call[] | null>(null);
  useEffect(() => {
    void run("load", async () =>
      setCalls((await api<Call[]>("/calls")).filter((call) => ["done", "no_answer", "failed"].includes(call.status))));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <>
      <h1 className="text-3xl font-bold">Wyniki</h1>
      <Problem text={problem} />
      {calls?.length === 0 && (
        <p className="mt-2">
          Tu trafią odpowiedzi z rozmów. Pierwszą zatwierdzisz w <Link className="text-water underline" href="/calls">Telefonach</Link>.
        </p>
      )}
      {calls?.map((call) => (
        <article key={call.id} className="mt-6 bg-sheet p-5 sm:p-7">
          <h2 className="text-xl font-bold">
            {call.listing.url ? (
              <a className="text-water underline" href={call.listing.url} target="_blank" rel="noreferrer">{call.listing.title}</a>
            ) : call.listing.title}
          </h2>
          <p className="text-quiet">
            {new Date(call.ended_at ?? call.created_at).toLocaleString("pl-PL", { dateStyle: "long", timeStyle: "short" })},{" "}
            {call.callee === "family" ? "rodzina" : call.listing.advertiser ?? "ogłoszeniodawca"}, {phoneText(call.phone)}
          </p>
          {call.opted_out && <p className="mt-3 font-semibold text-alert">Prosi, żeby nie dzwonić. Numer jest na liście blokad.</p>}
          {outcome[call.status] && <p className="mt-3">{outcome[call.status]} {call.error}</p>}
          {call.facts.length > 0 && (
            <dl className="mt-4">
              {call.facts.map((fact) => (
                <div key={fact.question} className="border-t border-boundary py-3">
                  <dt className="text-quiet">{fact.question}</dt>
                  <dd>
                    {fact.status === "answered"
                      ? <strong>{fact.answer}</strong>
                      : <span className="bg-meadow px-2 py-0.5">{factLabel[fact.status]}</span>}
                    {fact.quote && (
                      <q className="mt-1 block text-quiet">{fact.quote}</q>
                    )}
                    {fact.quote && !fact.quote_verified && (
                      <span className="text-sm text-alert">Tego cytatu nie ma w zapisie rozmowy. Sprawdź odpowiedź.</span>
                    )}
                  </dd>
                </div>
              ))}
            </dl>
          )}
          {call.transcript && (
            <details className="mt-3">
              <summary className="cursor-pointer text-water underline">Zapis rozmowy, znika po 30 dniach</summary>
              <ol className="mt-3 grid gap-2">
                {call.transcript.map((turn, index) => (
                  <li key={index}>
                    <strong>{turn.role === "agent" ? "Agent: " : "Rozmówca: "}</strong>{turn.text}
                  </li>
                ))}
              </ol>
            </details>
          )}
        </article>
      ))}
    </>
  );
}
