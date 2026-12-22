"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { Button, inputStyle, Problem, useAction } from "@/components/ui";
import { api, type Call, phoneText } from "@/lib/api";

const POLL_MS = 4000;
const running = (call: Call) => ["dialing", "in_progress", "analysing"].includes(call.status);

export default function CallsScreen() {
  const { problem, run } = useAction();
  const [calls, setCalls] = useState<Call[] | null>(null);
  const refresh = useCallback(async () => setCalls(await api<Call[]>("/calls")), []);

  useEffect(() => {
    void run("load", refresh);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const replace = (next: Call) => setCalls((all) => all?.map((call) => (call.id === next.id ? next : call)) ?? null);
  const active = calls?.filter(running) ?? [];
  const waiting = calls?.filter((call) => call.status === "pending_approval") ?? [];
  const finished = calls?.some((call) => call.ended_at !== null && !running(call));

  return (
    <>
      <h1 className="text-3xl font-bold">Telefony</h1>
      <Problem text={problem} />
      {calls && active.length + waiting.length === 0 && (
        <p className="mt-2">
          Nic nie czeka na decyzję. Wybierz dom w <Link className="text-water underline" href="/listings">Ogłoszeniach</Link>
          {finished && <> albo zobacz <Link className="text-water underline" href="/results">wyniki rozmów</Link></>}.
        </p>
      )}
      {active.map((call) => <Running key={call.id} call={call} replace={replace} />)}
      {waiting.map((call) => <Approval key={call.id} call={call} replace={replace} refresh={refresh} />)}
    </>
  );
}

function Running({ call, replace }: { call: Call; replace: (call: Call) => void }) {
  const [problem, setProblem] = useState<string | null>(null);

  // Stops after an error: repeating a failed analysis on its own would cost money.
  useEffect(() => {
    if (problem) return;
    const timer = setTimeout(() => {
      api<Call>(`/calls/${call.id}/sync`, "POST").then(replace).catch((error: Error) => setProblem(error.message));
    }, POLL_MS);
    return () => clearTimeout(timer);
  });

  return (
    <section aria-live="polite" className="mt-6 border-l-4 border-line bg-sheet p-5">
      <h2 className="text-xl font-bold">{call.status === "analysing" ? "Czytam rozmowę" : "Agent rozmawia"}</h2>
      <p>{call.listing.title}, <span className="tabular-nums">{phoneText(call.phone)}</span></p>
      <Problem text={problem} />
      {problem && <Button look="plain" onClick={() => setProblem(null)}>Spróbuj ponownie</Button>}
    </section>
  );
}

function Approval({ call, replace, refresh }: { call: Call; replace: (call: Call) => void; refresh: () => Promise<void> }) {
  const { busy, problem, run } = useAction();
  const [questions, setQuestions] = useState(call.questions);

  const approve = () =>
    run("approve", async () => {
      try {
        if (JSON.stringify(questions) !== JSON.stringify(call.questions)) {
          await api(`/calls/${call.id}/questions`, "PUT", { questions: questions.filter((question) => question.trim()) });
        }
        replace(await api<Call>(`/calls/${call.id}/approve`, "POST"));
      } catch (error) {
        await refresh();
        throw error;
      }
    });
  const reject = () => run("reject", async () => replace(await api<Call>(`/calls/${call.id}/reject`, "POST")));

  return (
    <section className="mt-6 bg-sheet p-5 sm:p-7">
      <h2 className="text-xl font-bold">{call.listing.title}</h2>
      <p className="text-quiet">
        {call.callee === "family" ? "Rozmowa próbna z rodziną" : call.listing.advertiser ?? "Ogłoszeniodawca"}
      </p>
      <h3 className="mt-6 font-semibold">Agent zacznie tak</h3>
      <blockquote className="mt-1 max-w-prose border-l-4 border-line pl-4 text-lg">{call.opening}</blockquote>
      <h3 className="mt-6 font-semibold">Potem zapyta</h3>
      <ol className="mt-1 grid gap-2">
        {questions.map((question, index) => (
          <li key={index} className="flex items-start gap-2">
            <textarea
              rows={1}
              aria-label={`Pytanie ${index + 1}`}
              className={`${inputStyle} field-sizing-content resize-none`}
              value={question}
              onChange={(event) => setQuestions(questions.map((old, i) => (i === index ? event.target.value : old)))}
            />
            <Button
              look="plain"
              aria-label={`Usuń pytanie ${index + 1}`}
              disabled={questions.length === 1}
              onClick={() => setQuestions(questions.filter((_, i) => i !== index))}
            >
              Usuń
            </Button>
          </li>
        ))}
      </ol>
      {questions.length < 7 && (
        <Button look="plain" className="mt-2" onClick={() => setQuestions([...questions, ""])}>Dodaj pytanie</Button>
      )}
      <Problem text={problem} />
      <div className="mt-8 flex flex-wrap gap-3">
        <Button look="phone" disabled={busy !== null || !questions.some((question) => question.trim())} onClick={approve}>
          {busy === "approve" ? "Łączę" : `Zadzwoń pod ${phoneText(call.phone)}`}
        </Button>
        <Button look="plain" disabled={busy !== null} onClick={reject}>Nie dzwoń</Button>
      </div>
    </section>
  );
}
