"""Private, self-contained result view. No JavaScript, remote fonts or tracking."""

import json
from datetime import datetime
from html import escape as h

from . import api, pipeline

STATUS = {
    "pending": "Oczekiwanie na wynik",
    "uncertain": "Sprawdź w ElevenLabs • próba zablokowana przed powtórzeniem",
    "failed": "Połączenie nieudane",
    "opt_out": "Prośba o brak kontaktu • numer zablokowany",
    "declined": "Brak zgody na rozmowę",
    "done": "Odpowiedzi z rozmowy",
    "unverified": "Brak potwierdzonych odpowiedzi",
}
LABELS = {"availability": "Dostępność", "costs": "Koszty", "details": "Ustalenia", "unknown": "Do wyjaśnienia"}


def number(n):
    return f"{n:,.2f}".rstrip("0").rstrip(".").replace(",", " ").replace(".", ",")


def headline(i):
    location = " • ".join(x for x in (i["city"], i["district"]) if x)
    period = "/mies." if i["transaction"] == "rent" else ""
    return f'{location} · {i["rooms"]} pok. · {number(i["area"])} m² · {number(i["price"])} zł{period}'


def comparison(i):
    c = i["comparison"]
    if not c:
        return "Za mało podobnych ofert do porównania"
    return (f'{c["difference_pct"]:+.1f}% względem mediany {number(c["median"])} zł/m² '
            f'({c["scope"]}, {c["count"]} innych ofert)').replace(".", ",")


def timestamp(value):
    return datetime.fromtimestamp(value, pipeline.ZONE).strftime("%d.%m.%Y, %H:%M")


def card(item, call=None, demo=False):
    ident = h(item["id"])
    title = h(headline(item))
    source = f'#{ident}' if demo else (
        f'<a href="{h(item["url"])}" rel="noreferrer">Otwórz ofertę #{ident} ↗</a>')
    caption = "Claude poleca" if item["recommend"] else "Bez rekomendacji"
    if demo:
        caption = "Przykładowa ocena"
    fee = item["monthly_fee"]
    cost = f' · opłaty {number(fee)} zł/mies.' if fee else ""
    if call:
        notes = json.loads(call["notes"])
        extra = f'<h3>{h(STATUS[call["status"]])} · {timestamp(call["started"])}</h3>'
        extra += "".join(f'<p><b>{label}</b> {h(notes[k])}</p>' for k, label in LABELS.items() if notes.get(k))
    else:
        questions = "".join(f'<li>{h(api.QUESTIONS[k])}</li>' for k in item["topics"])
        contact = "Numer w ogłoszeniu" if item.get("contact") else "Brak numeru do rozmowy"
        extra = f'<h3>{contact} · pytania</h3><ul>{questions}</ul>'
    return f"""<article>
    <div class="top"><small>{caption} · {item["score"]}/100</small>{source}</div>
    <h2>{title}</h2><p>{number(item["unit_price"])} zł/m²{cost} · {h(comparison(item))}</p>
    <p>{h(item["reason"])}</p><p><b>Ryzyko</b> {h(item["risk"])}</p>
    <section>{extra}</section></article>"""


STYLE = """
*{box-sizing:border-box}body{margin:0;background:#f3f5f0;color:#172e2b;font:16px/1.5 system-ui}
main{max-width:860px;margin:auto;padding:32px 16px}article{background:white;border:1px solid #dfe5df;
padding:clamp(16px,4vw,28px);border-radius:16px;margin:16px auto;break-inside:avoid;overflow-wrap:anywhere}
.top{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:8px}
small{font-weight:bold;background:#e4f4ec;padding:4px 10px;border-radius:6px;color:#106145}
h1,h2,h3,p{margin:8px 0}h1{font-size:clamp(28px,6vw,42px);line-height:1.15;letter-spacing:-.04em}
h2{font-size:21px;line-height:1.3}h3{font-size:16px}ul{margin:4px 0;padding-left:22px}
section{margin-top:16px;border-top:1px solid #dce1dc;padding-top:6px}
a{color:#124f80;text-underline-offset:3px}aside{font-size:14px;color:#54635d}
"""


def render(db, path, demo=False):
    row, items = pipeline.current(db)
    calls = pipeline.history(db)
    by_id = {c["id"]: c for c in calls}
    ids = {i["id"] for i in items}
    stamp = timestamp(row["fetched"]) if row else "Brak wyszukiwania"
    caption = "DEMO • dane fikcyjne, bez API i połączeń" if demo else "Otodom · Apify · Claude"
    cards = "".join(card(i, by_id.get(i["id"]), demo) for i in items)
    older = "".join(card(json.loads(c["item"]), c, demo) for c in calls if c["id"] not in ids)
    previous = f"<h2>Wcześniejsze połączenia</h2>{older}" if older else ""
    content = f"""<!doctype html><html lang="pl"><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1">
    <meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
    <title>Mieszkania · {stamp}</title><style>{STYLE}</style><main><small>{caption}</small>
    <h1>Ranking mieszkań</h1><p>{stamp} · Ocenione oferty — {len(items)} · Próby kontaktu — {len(calls)}</p>
    <aside>Mediana obejmuje podobne mieszkania z tego wyszukiwania. To ceny ofertowe.
    Oceny i automatyczne notatki z rozmów wymagają weryfikacji.</aside>
    {cards or '<p>Brak dopasowań.</p>'}{previous}</main></html>"""
    path.write_text(content, encoding="utf-8")
    print(f"Raport — {path.resolve()}")
    for i in items:
        print(f'#{i["id"]}  {i["score"]}/100  {headline(i)}')
    for c in calls:
        print(f'#{c["id"]}  {STATUS[c["status"]]}')
