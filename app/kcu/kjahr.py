"""Kicker-Jahresstatistik: Highlights, Fun Facts, Duos, Gegner-Matrix, Platzierungen – live aus der Datenbank.

Idee und Kennzahlen nach der Jahresauswertung 2026 eines Vereinsmitglieds (Weihnachtsfeier).
Gezählt werden nur Kicker-Turniere, die für die Statistik zählen (pro Spielabend der erste Modus).

Namen: Wer in einem Turnier hinter welchem Namen steckt, kommt aus der Zuordnung je Turnier
(kstats.Resolver mit Turnier-ID). Gäste und nicht zugeordnete Namen erscheinen nirgends als Spieler,
ihre Spiele zählen aber für Mit- und Gegenspieler. Platzhalter (Fantasienamen, wenn ein Spieler fehlte)
ebenso – wer mit einem Platzhalter im Team steht, hat allein gespielt.
"""
import io
import json
from collections import Counter, defaultdict
from itertools import permutations

from . import kstats
from .db import get_db

MIN_SPIELE_QUOTE = 15   # Mindestspiele für Quoten-Highlights
MIN_SPIELE_DUO = 4      # Mindestspiele für Duo-/Gegner-Highlights
MIN_TURNIERE = 3        # Mindestturniere für relative Highlights

MONATE = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober",
          "November", "Dezember"]

# Erklärungen für die Seite (Schlüssel = Anfang des Highlight-Titels)
HL_INFO = {
    "Meiste Siege": "Gewonnene Spiele im ganzen Jahr.",
    "Meiste Tore": "Tore des eigenen Teams in allen Spielen.",
    "Häufigster Verlierer": "Die meisten verlorenen Spiele.",
    "Beste Siegquote": "Anteil gewonnener Spiele.",
    "Schlechteste Siegquote": "Anteil gewonnener Spiele – von unten.",
    "Meiste Turniersiege": "Platz 1 in der Abschlusstabelle.",
    "Meiste Podestplätze": "Platz 1 bis 3.",
    "Kicker-Doofer": "Letzter Platz in der Abschlusstabelle.",
    "Beste Tordifferenz": "Tore minus Gegentore.",
    "Meiste Gegentore": "Wer hat am meisten kassiert?",
    "Beste Abwehr": "Wenigste Gegentore pro Spiel.",
    "Längste Siegesserie": "Siege am Stück, über alle Turniere hinweg.",
    "Längste Niederlagenserie": "Niederlagen am Stück, über alle Turniere hinweg.",
    "Meiste Zu-null-Siege": "Siege ohne Gegentor.",
    "Pechvogel": "Niederlagen mit nur einem Tor Unterschied.",
    "Dauerbrenner": "Bei den meisten Turnieren dabei.",
    "Top-Strafenzahler": "Strafen in diesem Jahr (aus der Strafenkasse).",
    "Bestes Duo": "Siegquote zu zweit im selben Team.",
    "Schlechtestes Duo": "Siegquote zu zweit im selben Team – von unten.",
    "Höchste Siege": "Größter Tor-Unterschied in einem Spiel.",
    "Torreichste Spiele": "Die meisten Tore in einem Spiel.",
    "Einzelkämpfer": "Siege allein gegen zwei (Mitspieler war ein Platzhalter).",
}


def pct(a, b):
    return round(100 * a / b, 1) if b else 0.0


def _rec():
    return {"spiele": 0, "siege": 0, "niederlagen": 0, "tore": 0, "gegentore": 0}


def _add(r, tore, gegen):
    r["spiele"] += 1
    r["tore"] += tore
    r["gegentore"] += gegen
    if tore > gegen:
        r["siege"] += 1
    elif tore < gegen:
        r["niederlagen"] += 1


def _finish(r):
    r["siegquote"] = pct(r["siege"], r["spiele"])
    r["tordifferenz"] = r["tore"] - r["gegentore"]
    return r


def years(db=None):
    db = db or get_db()
    return [r[0] for r in db.execute("SELECT DISTINCT substr(date,1,4) FROM kt_tournaments WHERE discipline='kicker' "
                                     "ORDER BY 1 DESC")]


def compute(year, db=None, strafen=None):
    """strafen: Strafen mit auswerten (None = Einstellung „rueckblick_strafen“)."""
    db = db or get_db()
    if strafen is None:
        from .logic import wrapped_show_strafen
        strafen = wrapped_show_strafen()
    res = kstats.Resolver(db)
    year = str(year)
    keep = kstats.counted_ids(db)
    trows = [t for t in db.execute(
        "SELECT * FROM kt_tournaments WHERE discipline='kicker' AND substr(date,1,4)=? ORDER BY date, id", (year,))
        if t["id"] in keep]
    labels = {}
    used = Counter((m["short"] or m["name"]) for m in res.members.values())
    for mid, m in res.members.items():
        lb = m["short"] or m["name"]
        labels[mid] = lb if used[lb] == 1 else f"{lb} ({m['name']})"
    name_mid = {v: k for k, v in labels.items()}

    GAST, PH = "\u2063gast:", "\u2063ph:"   # unsichtbare Präfixe für Nicht-Mitglieder

    unassigned = defaultdict(set)

    def canon(raw, tid):
        mid, kind, _ = res.lookup(raw, tid)
        if mid:
            return labels[mid]
        if kind == "platzhalter":
            return PH + raw
        if kind == "unbekannt":
            unassigned[tid].add(raw)
        return GAST + raw

    def is_ph(n):
        return n.startswith(PH)

    def is_member(n):
        return not n.startswith("\u2063")

    spieler = defaultdict(lambda: {
        **_rec(), "turniere": 0, "turniersiege": 0, "podest": 0, "letzte_plaetze": 0, "platz_summe": 0,
        "zu_null_siege": 0, "zu_null_niederlagen": 0, "knappe_siege": 0, "knappe_niederlagen": 0,
        "verlauf": [], "pro_turnier": {}, "allein": _rec(), "rohnamen": set()})
    duos = defaultdict(_rec)
    gegner = defaultdict(_rec)
    alle_spiele = []
    turnier_out = []

    for t in trows:
        tid = t["id"]
        monat = MONATE[int(t["date"][5:7]) - 1]
        matches = [dict(r) for r in db.execute(
            "SELECT * FROM kt_matches WHERE tournament_id=? AND status='fertig' AND score1 IS NOT NULL "
            "ORDER BY stage DESC, round_no, seq", (tid,))]
        # Bilanz je Turnier aus den Spielen (für Tabelle und pro_turnier)
        tb = defaultdict(_rec)
        for m in matches:
            m["t1"], m["t2"] = json.loads(m["team1"]), json.loads(m["team2"])
            for side, a, b in ((m["t1"], m["score1"], m["score2"]), (m["t2"], m["score2"], m["score1"])):
                for raw in side:
                    _add(tb[canon(raw, tid)], a, b)
        stand = db.execute("SELECT * FROM kt_standings WHERE tournament_id=? AND place IS NOT NULL ORDER BY place",
                           (tid,)).fetchall()
        tabelle = []
        for s in stand:
            raws = json.loads(s["players"]) if s["players"] else [s["name"]]
            for raw in raws:
                n = canon(raw, tid)
                tabelle.append({"platz": s["place"], "name": n, "rohname": raw, **_finish(dict(tb.get(n) or _rec()))})
        if not tabelle:   # ohne Abschlusstabelle: nach Siegen, Tordifferenz
            order = sorted(tb.items(), key=lambda kv: (-kv[1]["siege"], -(kv[1]["tore"] - kv[1]["gegentore"])))
            tabelle = [{"platz": i, "name": n, "rohname": n, **_finish(dict(v))} for i, (n, v) in enumerate(order, 1)]
        n_teil = max((r["platz"] for r in tabelle), default=0)
        for row in tabelle:
            if not is_member(row["name"]):
                continue
            s = spieler[row["name"]]
            s["turniere"] += 1
            s["platz_summe"] += row["platz"]
            s["turniersiege"] += row["platz"] == 1
            s["podest"] += row["platz"] <= 3
            s["letzte_plaetze"] += row["platz"] == n_teil
            s["rohnamen"].add(row["rohname"])
            s["pro_turnier"][tid] = {"platz": row["platz"], "siege": row["siege"], "niederlagen": row["niederlagen"]}
        tore_ges = 0
        for m in matches:
            t1 = [canon(n, tid) for n in m["t1"]]
            t2 = [canon(n, tid) for n in m["t2"]]
            g1, g2 = m["score1"], m["score2"]
            tore_ges += g1 + g2
            for team, gteam, a, b in ((t1, t2, g1, g2), (t2, t1, g2, g1)):
                solo = any(is_ph(p) for p in team)
                for p in team:
                    if not is_member(p):
                        continue
                    s = spieler[p]
                    _add(s, a, b)
                    if solo:
                        _add(s["allein"], a, b)
                    s["verlauf"].append("S" if a > b else "N" if a < b else "U")
                    if a > b and b == 0:
                        s["zu_null_siege"] += 1
                    if a < b and a == 0:
                        s["zu_null_niederlagen"] += 1
                    if abs(a - b) == 1:
                        s["knappe_siege" if a > b else "knappe_niederlagen"] += 1
                    for o in gteam:
                        if is_member(o):
                            _add(gegner[(p, o)], a, b)
                if len(team) == 2 and all(is_member(p) for p in team):
                    _add(duos[frozenset(team)], a, b)
            alle_spiele.append({"tid": tid, "turnier": t["name"], "monat": monat, "datum": t["date"],
                                "runde": m["round_label"] or m["round_no"], "team1": t1, "team2": t2,
                                "tore1": g1, "tore2": g2})
        gew = [r for r in tabelle if is_member(r["name"])]
        turnier_out.append({"id": tid, "name": t["name"], "datum": t["date"], "monat": monat, "teilnehmer": n_teil,
                            "personen": sum(not is_ph(r["name"]) for r in tabelle), "spiele": len(matches),
                            "tore": tore_ges, "sieger": gew[0]["name"] if gew else None,
                            "tabelle": tabelle, "offen": sorted(unassigned.get(tid, ()))})

    def serie(verlauf, ch):
        best = cur = 0
        for v in verlauf:
            cur = cur + 1 if v == ch else 0
            best = max(best, cur)
        return best

    pen = {r["member_id"]: (r["s"], r["c"]) for r in db.execute(
        "SELECT member_id, SUM(amount) s, COUNT(*) c FROM penalties WHERE substr(date,1,4)=? GROUP BY member_id", (year,))} \
        if strafen else {}

    R = []
    for name, s in spieler.items():
        _finish(s)
        partner = [(next(iter(k - {name})), _finish(dict(v))) for k, v in duos.items() if name in k]
        opp = [(o, _finish(dict(v))) for (p, o), v in gegner.items() if p == name]

        def best_of(lst, key, min_sp=MIN_SPIELE_DUO):
            c = [x for x in lst if x[1]["spiele"] >= min_sp] or lst
            if not c:
                return None
            n, v = sorted(c, key=lambda x: (key(x[1]), x[1]["spiele"]), reverse=True)[0]
            return {"name": n, "spiele": v["spiele"], "siege": v["siege"], "niederlagen": v["niederlagen"],
                    "siegquote": v["siegquote"]}

        mid = name_mid.get(name)
        st_sum, st_n = pen.get(mid, (0.0, 0))
        r = {
            "name": name, "mid": mid,
            "turniere": s["turniere"], "turniersiege": s["turniersiege"], "podestplaetze": s["podest"],
            "letzte_plaetze": s["letzte_plaetze"],
            "durchschnittsplatz": round(s["platz_summe"] / s["turniere"], 2) if s["turniere"] else None,
            "spiele": s["spiele"], "siege": s["siege"], "niederlagen": s["niederlagen"], "siegquote": s["siegquote"],
            "tore": s["tore"], "gegentore": s["gegentore"], "tordifferenz": s["tordifferenz"],
            "tore_pro_spiel": round(s["tore"] / s["spiele"], 2) if s["spiele"] else 0,
            "gegentore_pro_spiel": round(s["gegentore"] / s["spiele"], 2) if s["spiele"] else 0,
            "zu_null_siege": s["zu_null_siege"], "zu_null_niederlagen": s["zu_null_niederlagen"],
            "knappe_siege": s["knappe_siege"], "knappe_niederlagen": s["knappe_niederlagen"],
            "laengste_siegesserie": serie(s["verlauf"], "S"), "laengste_niederlagenserie": serie(s["verlauf"], "N"),
            "bester_partner": best_of(partner, lambda v: v["siegquote"]),
            "schlechtester_partner": best_of(partner, lambda v: -v["siegquote"]),
            "haeufigster_partner": best_of(partner, lambda v: v["spiele"], min_sp=0),
            "lieblingsgegner": best_of(opp, lambda v: v["siegquote"]),
            "angstgegner": best_of(opp, lambda v: -v["siegquote"]),
            "pro_turnier": s["pro_turnier"],
            "allein": _finish(dict(s["allein"])) if s["allein"]["spiele"] else None,
            "strafen": round(st_sum or 0, 2), "strafen_anzahl": st_n or 0,
            "rohnamen": sorted(s["rohnamen"]),
        }
        sp, tu = r["spiele"] or 1, r["turniere"] or 1
        r["relativ"] = {
            "gewertet": r["spiele"] >= MIN_SPIELE_QUOTE and r["turniere"] >= MIN_TURNIERE,
            "siege_pro_spiel": round(r["siege"] / sp, 3), "niederlagen_pro_spiel": round(r["niederlagen"] / sp, 3),
            "tore_pro_spiel": round(r["tore"] / sp, 2), "gegentore_pro_spiel": round(r["gegentore"] / sp, 2),
            "tordifferenz_pro_spiel": round(r["tordifferenz"] / sp, 2),
            "zu_null_siege_pro_spiel": round(r["zu_null_siege"] / sp, 3),
            "knappe_niederlagen_pro_spiel": round(r["knappe_niederlagen"] / sp, 3),
            "spiele_pro_turnier": round(r["spiele"] / tu, 2), "siege_pro_turnier": round(r["siege"] / tu, 2),
            "tore_pro_turnier": round(r["tore"] / tu, 2), "turniersiege_quote": pct(r["turniersiege"], tu),
            "podest_quote": pct(r["podestplaetze"], tu), "letzter_platz_quote": pct(r["letzte_plaetze"], tu),
            "teilnahme_quote": pct(r["turniere"], len(trows)),
            "strafen_pro_turnier": round(r["strafen"] / tu, 2),
        }
        R.append(r)
    R.sort(key=lambda r: (-r["siege"], -r["siegquote"], -r["tordifferenz"]))
    for i, r in enumerate(R, 1):
        r["rang"] = i

    duo_list = []
    for k, v in duos.items():
        a, b = sorted(k, key=str.lower)
        duo_list.append({"spieler1": a, "spieler2": b, **_finish(dict(v))})
    duo_list.sort(key=lambda d: (-d["siegquote"], -d["spiele"]))
    h2h = sorted(({"spieler": p, "gegner": o, **_finish(dict(v))} for (p, o), v in gegner.items()),
                 key=lambda x: (x["spieler"].lower(), -x["spiele"]))

    # ---- Highlights
    quali = [r for r in R if r["spiele"] >= MIN_SPIELE_QUOTE]
    duo_q = [d for d in duo_list if d["spiele"] >= MIN_SPIELE_DUO]

    def who_of(x):
        if "spieler1" in x:
            return [x["spieler1"], x["spieler2"]]
        if "team1" in x:
            return [p for p in x["team1"] + x["team2"] if is_member(p)]
        return [x["name"]]

    def top(lst, key, label, wert, n=3, hinweis=lambda x: None):
        pl = []
        for x in sorted(lst, key=key, reverse=True)[:n]:
            e = {"name": wert(x)[0], "wert": wert(x)[1], "who": who_of(x)}
            if hinweis(x):
                e["hinweis"] = hinweis(x)
            pl.append(e)
        return {"titel": label, "plaetze": pl, "info": next((v for k, v in HL_INFO.items() if label.startswith(k)), "")}

    def has_guest(g):
        return any(p.startswith(GAST) for p in g["team1"] + g["team2"])

    spiele_hl = [g for g in alle_spiele if not has_guest(g)] or alle_spiele

    def team_txt(team):
        echt = [p for p in team if is_member(p)] or [p.split(":", 1)[-1] for p in team]
        return " & ".join(echt) + (" (allein)" if any(is_ph(p) for p in team) else "")

    def spiel_txt(g):
        return f'{team_txt(g["team1"])} {g["tore1"]}:{g["tore2"]} {team_txt(g["team2"])} ({g["monat"]})'

    highlights = [
        top(R, lambda r: (r["siege"], r["siegquote"]), "Meiste Siege", lambda r: (r["name"], r["siege"])),
        top(R, lambda r: (r["tore"], r["tore_pro_spiel"]), "Meiste Tore", lambda r: (r["name"], r["tore"])),
        top(R, lambda r: (r["niederlagen"], -r["siegquote"]), "Häufigster Verlierer",
            lambda r: (r["name"], r["niederlagen"])),
        top(quali, lambda r: (r["siegquote"], r["spiele"]), f"Beste Siegquote (ab {MIN_SPIELE_QUOTE} Spielen)",
            lambda r: (r["name"], f'{r["siegquote"]} %')),
        top(quali, lambda r: (-r["siegquote"], r["spiele"]), f"Schlechteste Siegquote (ab {MIN_SPIELE_QUOTE} Spielen)",
            lambda r: (r["name"], f'{r["siegquote"]} %')),
        top(R, lambda r: (r["turniersiege"], r["podestplaetze"]), "Meiste Turniersiege",
            lambda r: (r["name"], r["turniersiege"])),
        top(R, lambda r: (r["podestplaetze"], r["turniersiege"]), "Meiste Podestplätze",
            lambda r: (r["name"], r["podestplaetze"])),
        top(R, lambda r: (r["letzte_plaetze"], -r["siegquote"]), "Kicker-Doofer (meiste letzte Plätze)",
            lambda r: (r["name"], r["letzte_plaetze"])),
        top(R, lambda r: (r["tordifferenz"],), "Beste Tordifferenz", lambda r: (r["name"], f'{r["tordifferenz"]:+d}')),
        top(R, lambda r: (r["gegentore"],), "Meiste Gegentore (Fliegenfänger)", lambda r: (r["name"], r["gegentore"])),
        top(quali, lambda r: (-r["gegentore_pro_spiel"],), f"Beste Abwehr (ab {MIN_SPIELE_QUOTE} Spielen)",
            lambda r: (r["name"], f'{r["gegentore_pro_spiel"]} pro Spiel')),
        top(R, lambda r: (r["laengste_siegesserie"],), "Längste Siegesserie",
            lambda r: (r["name"], r["laengste_siegesserie"])),
        top(R, lambda r: (r["laengste_niederlagenserie"],), "Längste Niederlagenserie",
            lambda r: (r["name"], r["laengste_niederlagenserie"])),
        top(R, lambda r: (r["zu_null_siege"],), "Meiste Zu-null-Siege", lambda r: (r["name"], r["zu_null_siege"])),
        top(R, lambda r: (r["knappe_niederlagen"],), "Pechvogel (meiste knappe Niederlagen)",
            lambda r: (r["name"], r["knappe_niederlagen"])),
        top(R, lambda r: (r["turniere"], r["spiele"]), "Dauerbrenner (meiste Turniere)",
            lambda r: (r["name"], r["turniere"])),
        top(duo_q, lambda d: (d["siegquote"], d["spiele"]), f"Bestes Duo (ab {MIN_SPIELE_DUO} Spielen)",
            lambda d: (f'{d["spieler1"]} & {d["spieler2"]}', f'{d["siegquote"]} % ({d["siege"]}-{d["niederlagen"]})')),
        top(duo_q, lambda d: (-d["siegquote"], d["spiele"]), f"Schlechtestes Duo (ab {MIN_SPIELE_DUO} Spielen)",
            lambda d: (f'{d["spieler1"]} & {d["spieler2"]}', f'{d["siegquote"]} % ({d["siege"]}-{d["niederlagen"]})')),
        top(spiele_hl, lambda g: (abs(g["tore1"] - g["tore2"]), g["tore1"] + g["tore2"]), "Höchste Siege",
            lambda g: (spiel_txt(g), abs(g["tore1"] - g["tore2"]))),
        top(spiele_hl, lambda g: (g["tore1"] + g["tore2"],), "Torreichste Spiele",
            lambda g: (spiel_txt(g), g["tore1"] + g["tore2"])),
    ]
    if any(r["strafen"] for r in R):
        highlights.insert(16, top([r for r in R if r["strafen"]], lambda r: (r["strafen"], r["strafen_anzahl"]),
                                  "Top-Strafenzahler", lambda r: (r["name"], f'{r["strafen"]:.2f} €'.replace(".", ","))))
    if any(r["allein"] for r in R):
        highlights.append(top([r for r in R if r["allein"]], lambda r: (r["allein"]["siege"], r["allein"]["siegquote"]),
                              "Einzelkämpfer (meiste Siege allein gegen zwei)",
                              lambda r: (r["name"], f'{r["allein"]["siege"]} ({r["allein"]["siege"]}-{r["allein"]["niederlagen"]})')))
    highlights = [h for h in highlights if h["plaetze"]]

    rq = [r for r in R if r["relativ"]["gewertet"]]

    def rel(key, label, fmt=lambda v: v, low=False):
        k = (lambda r: (-r["relativ"][key], r["spiele"])) if low else (lambda r: (r["relativ"][key], r["spiele"]))
        return top(rq, k, label, lambda r: (r["name"], fmt(r["relativ"][key])))

    p3 = lambda v: f"{round(100 * v, 1)} %"  # noqa: E731
    pz = lambda v: f"{v} %"  # noqa: E731
    highlights_relativ = [h for h in [
        rel("siege_pro_spiel", "Siege pro Spiel (Siegquote)", p3),
        rel("tore_pro_spiel", "Tore pro Spiel"),
        rel("niederlagen_pro_spiel", "Häufigster Verlierer (Niederlagen pro Spiel)", p3),
        rel("gegentore_pro_spiel", "Fliegenfänger (Gegentore pro Spiel)"),
        rel("gegentore_pro_spiel", "Beste Abwehr (wenigste Gegentore pro Spiel)", low=True),
        rel("tordifferenz_pro_spiel", "Tordifferenz pro Spiel"),
        rel("zu_null_siege_pro_spiel", "Zu-null-Siege pro Spiel", p3),
        rel("knappe_niederlagen_pro_spiel", "Pechvogel (knappe Niederlagen pro Spiel)", p3),
        rel("turniersiege_quote", "Turniersiege pro Turnier", pz),
        rel("podest_quote", "Podestplätze pro Turnier", pz),
        rel("letzter_platz_quote", "Kicker-Doofer (letzte Plätze pro Turnier)", pz),
        rel("siege_pro_turnier", "Siege pro Turnier"),
        rel("tore_pro_turnier", "Tore pro Turnier"),
        *([rel("strafen_pro_turnier", "Strafen pro Turnier", lambda v: f"{v:.2f} €".replace(".", ","))]
          if any(r["strafen"] for r in R) else []),
    ] if h["plaetze"]]

    offen = sorted({n for t in turnier_out for n in t["offen"]})
    return {
        "year": year,
        "meta": {"turniere": len(trows), "spiele": len(alle_spiele), "tore": sum(g["tore1"] + g["tore2"] for g in alle_spiele),
                 "spieler": len(R), "min_spiele_quote": MIN_SPIELE_QUOTE, "min_spiele_duo": MIN_SPIELE_DUO,
                 "min_turniere": MIN_TURNIERE, "offen": offen,
                 "ungeprueft": sum(1 for t in trows if not t["names_checked"] and t["source"] != "live")},
        "highlights": highlights, "highlights_relativ": highlights_relativ,
        "fun_facts": fun_facts(R, h2h, alle_spiele, turnier_out, is_member, is_ph),
        "rangliste": R, "duos": duo_list, "head_to_head": h2h, "turniere": turnier_out,
        "termine": [dict(e) for e in db.execute(
            "SELECT id, title, date, label, note, kind FROM events WHERE substr(date,1,4)=? AND COALESCE(cancelled,0)=0 "
            "ORDER BY date", (year,))],
        "_spiele": alle_spiele,
    }


def fun_facts(R, h2h, spiele, turniere, is_member, is_ph):
    """Automatisch berechnete Auffälligkeiten. Jede Regel liefert nur etwas, wenn die Daten es hergeben."""
    ff = []
    tids = [t["id"] for t in turniere]
    mon = {t["id"]: t["monat"] for t in turniere}
    n_t = {t["id"]: t["teilnehmer"] for t in turniere}

    def fact(titel, wert, text):
        ff.append({"titel": titel, "wert": str(wert), "text": text})

    ohne = [r for r in R if r["turniersiege"] == 0 and r["podestplaetze"] >= 2]
    if ohne:
        r = max(ohne, key=lambda r: (r["siege"], r["podestplaetze"]))
        zweite = sum(v["platz"] == 2 for v in r["pro_turnier"].values())
        fact("Der ewige Zweite", f"{zweite}× Platz 2", f'{r["name"]} holt {r["siege"]} Siege (Rang {r["rang"]} im Jahr) '
             f'und steht {r["podestplaetze"]}× auf dem Podest – aber kein einziger Turniersieg.')
    top = R[0] if R else None
    if top and top["letzte_plaetze"]:
        m = [mon[t] for t, v in top["pro_turnier"].items() if v["platz"] == n_t[t]]
        fact("Vom Thron zum Kicker-Doofer", "Rang 1",
             f'Ausgerechnet {top["name"]}, die Nummer 1 des Jahres, wird im {", ".join(m)} Kicker-Doofer.')
    k = [r for r in R if r["turniere"] >= 4]
    if k:
        r = max(k, key=lambda r: (min(v["platz"] for v in r["pro_turnier"].values()), r["turniere"]))
        best = min(v["platz"] for v in r["pro_turnier"].values())
        if best >= 5:
            pl = ", ".join(str(r["pro_turnier"][t]["platz"]) for t in tids if t in r["pro_turnier"])
            fact("Konstant hinten", f"nie besser als {best}.", f'{r["name"]} in {r["turniere"]} Turnieren: Plätze {pl}.')
    last = tids[-4:]
    if len(tids) >= 6:
        cnt = Counter(t["sieger"] for t in turniere if t["id"] in last and t["sieger"])
        if cnt and cnt.most_common(1)[0][1] >= 2:
            n, c = cnt.most_common(1)[0]
            fact("Jahresendspurt", f"{c} von {len(last)}", f'{n} gewinnt {c} der letzten {len(last)} Turniere '
                 f'({", ".join(t["monat"] for t in turniere if t["id"] in last and t["sieger"] == n)}).')
    sel = [r for r in R if r["turniere"] <= 3 and r["turniersiege"] >= 1]
    if sel:
        r = max(sel, key=lambda r: (r["turniersiege"] / r["turniere"], r["turniersiege"]))
        fact("Selten da, oft vorne", f'{r["turniersiege"]} von {r["turniere"]}',
             f'{r["name"]} spielt nur {r["turniere"]} Turniere – und gewinnt {r["turniersiege"]} davon.')
    cand = [(v["siege"] - v["niederlagen"], v["siege"], r["name"], t, v) for r in R for t, v in r["pro_turnier"].items()]
    if cand:
        _, _, n, t, v = max(cand)
        fact("Turnier des Jahres", f'{v["siege"]}-{v["niederlagen"]}',
             f'{n} im {mon[t]}: {v["siege"]} Siege, {v["niederlagen"]} Niederlage{"n" if v["niederlagen"] != 1 else ""}, '
             f'Platz {v["platz"]}. Bestes Einzelturnier des Jahres.')
    falls = []
    for r in R:
        seq = [(t, r["pro_turnier"][t]["platz"]) for t in tids if t in r["pro_turnier"]]
        for (t1, p1), (t2, p2) in zip(seq, seq[1:]):
            falls.append((p2 - p1, r["name"], t1, p1, t2, p2))
    if falls:
        d, n, t1, p1, t2, p2 = max(falls)
        if d >= 6:
            fact("Freier Fall", f"{p1}. → {p2}.", f"{n} wird im {mon[t1]} {p1}., beim nächsten Mal im {mon[t2]} nur {p2}."
                 + (" Letzter Platz." if p2 == n_t[t2] else ""))
    H = {(x["spieler"], x["gegner"]): x for x in h2h}
    names = [r["name"] for r in R]
    best = None
    for a, b, c in permutations(names, 3):
        if not (a < b and a < c):
            continue
        tri = [H.get(p) for p in ((a, b), (b, c), (c, a))]
        if all(x and x["spiele"] >= 4 and x["siege"] > x["niederlagen"] for x in tri):
            score = min(x["siege"] - x["niederlagen"] for x in tri)
            if not best or score > best[0]:
                best = (score, a, b, c, tri)
    if best:
        _, a, b, c, tri = best
        fact("Schere, Stein, Papier", "A > B > C > A",
             f'{a} schlägt {b} ({tri[0]["siege"]}-{tri[0]["niederlagen"]}), {b} schlägt {c} ({tri[1]["siege"]}-'
             f'{tri[1]["niederlagen"]}), {c} schlägt {a} ({tri[2]["siege"]}-{tri[2]["niederlagen"]}).')
    eins = [x for x in h2h if x["spiele"] >= 8]
    if eins:
        x = min(eins, key=lambda x: (x["siegquote"], -x["spiele"]))
        fact("Lieblingsopfer", f'{x["niederlagen"]}-{x["siege"]}',
             f'{x["gegner"]} gegen {x["spieler"]}: {x["niederlagen"]} Siege, {x["siege"]} Niederlage'
             f'{"n" if x["siege"] != 1 else ""} in {x["spiele"]} Spielen. Die einseitigste Bilanz des Jahres.')
    ung = sorted([x for x in h2h if x["niederlagen"] == 0 and x["spiele"] >= 4], key=lambda x: (-x["siege"], x["spieler"]))
    if ung:
        by = defaultdict(list)
        for x in ung:
            by[x["spieler"]].append(x)
        n, xs = max(by.items(), key=lambda kv: (len(kv[1]), sum(x["siege"] for x in kv[1])))
        fact("Angstfrei", f"{len(xs)}× ungeschlagen",
             f'{n} hat gegen {" und ".join(x["gegner"] + " (" + str(x["siege"]) + "-0)" for x in xs)} noch nie verloren.')
    patt = [x for x in h2h if x["siege"] == x["niederlagen"] and x["spiele"] >= 8 and x["spieler"] < x["gegner"]]
    if patt:
        x = max(patt, key=lambda x: x["spiele"])
        fact("Ewiges Patt", f'{x["siege"]}:{x["niederlagen"]}',
             f'{x["spieler"]} und {x["gegner"]} spielen {x["spiele"]}× gegeneinander – und stehen exakt gleich.')

    def won(g, p):
        return (p in g["team1"] and g["tore1"] > g["tore2"]) or (p in g["team2"] and g["tore2"] > g["tore1"])
    eff = []
    for a in names:
        mine = [g for g in spiele if a in g["team1"] + g["team2"]]
        base = sum(won(g, a) for g in mine) / len(mine) if mine else 0
        for b in names:
            if a == b:
                continue
            w = [g for g in mine if (a in g["team1"] and b in g["team1"]) or (a in g["team2"] and b in g["team2"])]
            if len(w) >= 5:
                q = sum(won(g, a) for g in w) / len(w)
                eff.append((round(100 * (q - base)), a, b, len(w), sum(won(g, a) for g in w)))
    if eff:
        d, a, b, n, sw = max(eff)
        if d > 0:
            fact("Glücksbringer", f"+{d} %-Punkte",
                 f"Mit {b} im Team gewinnt {a} {sw} von {n} Spielen – {d} Prozentpunkte über dem eigenen Schnitt.")
        d, a, b, n, sw = min(eff)
        if d < 0:
            fact("Pechbringer", f"{d} %-Punkte",
                 f"Mit {b} im Team gewinnt {a} nur {sw} von {n} Spielen – {-d} Prozentpunkte unter dem eigenen Schnitt.")
    met = set()
    for g in spiele:
        ps = g["team1"] + g["team2"]
        met |= {frozenset((x, y)) for x in ps for y in ps if x != y}
    never = [(a, b) for i, a in enumerate(names) for b in names[i + 1:] if frozenset((a, b)) not in met]
    if never and len(never) <= 3:
        fact("Nie begegnet", f'{len(never)} {"Paar" if len(never) == 1 else "Paare"}',
             " · ".join(f"{a} und {b}" for a, b in never) + " standen das ganze Jahr nie zusammen am Tisch – "
             "weder im selben Team noch gegeneinander.")
    res = Counter(tuple(sorted((g["tore1"], g["tore2"]), reverse=True)) for g in spiele)
    if res:
        (a, b), c = res.most_common(1)[0]
        unent = sum(g["tore1"] == g["tore2"] for g in spiele)
        fact("Lieblingsergebnis", f"{a}:{b}", f"{c} von {len(spiele)} Spielen enden {a}:{b}. "
             + ("Unentschieden gab es kein einziges." if not unent else f"Unentschieden: {unent}×."))
    allein = [r for r in R if r.get("allein")]
    if allein:
        ges = sum(r["allein"]["spiele"] for r in allein)
        sie = sum(r["allein"]["siege"] for r in allein)
        r = max(allein, key=lambda r: (r["allein"]["siege"], r["allein"]["siegquote"]))
        fact("Allein gegen zwei", f"{sie} von {ges}",
             f'Wenn ein Spieler fehlte, stand ein Platzhalter im Team – der Mitspieler war allein. {ges} solcher Spiele '
             f'gab es, {sie} davon wurden gewonnen. Bester Einzelkämpfer: {r["name"]} mit {r["allein"]["siege"]}-'
             f'{r["allein"]["niederlagen"]}.')
    nick = [r for r in R if len(r["rohnamen"]) >= 3]
    if nick:
        r = max(nick, key=lambda r: (len(r["rohnamen"]), r["name"]))
        fact("Spitznamenkönig", f'{len(r["rohnamen"])} Namen',
             f'{r["name"]} trägt sich jedes Mal anders ein: {", ".join(r["rohnamen"])}.')
    return ff


def excel(d):
    """Excel-Datei (bytes) mit allen Tabellen."""
    from openpyxl import Workbook
    from openpyxl.styles import Font
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    wb.remove(wb.active)
    bold = Font(bold=True)

    def sheet(title, header, rows, widths=None, freeze=None, autofilter=False):
        ws = wb.create_sheet(title[:31])
        ws.append(header)
        for c in ws[1]:
            c.font = bold
        for r in rows:
            ws.append(list(r))
        for i, w in enumerate(widths or [], 1):
            ws.column_dimensions[get_column_letter(i)].width = w
        if freeze:
            ws.freeze_panes = freeze
        if autofilter and rows:
            ws.auto_filter.ref = ws.dimensions
        return ws

    rows = []
    for h in d["highlights"]:
        rows.append([h["titel"]])
        rows += [[f"{i}.", p["name"], p["wert"]] for i, p in enumerate(h["plaetze"], 1)]
        rows.append([])
    sheet("Highlights", ["Kategorie", "Name / Spiel", "Wert"], rows, [44, 70, 18])
    sheet("Fun Facts", ["Fun Fact", "Wert", "Beschreibung"], [[f["titel"], f["wert"], f["text"]] for f in d["fun_facts"]],
          [28, 20, 120])
    m = d["meta"]
    rows = [[f'Nur Spieler mit mind. {m["min_spiele_quote"]} Spielen und {m["min_turniere"]} Turnieren'], []]
    for h in d["highlights_relativ"]:
        rows.append([h["titel"]])
        rows += [[f"{i}.", p["name"], p["wert"]] for i, p in enumerate(h["plaetze"], 1)]
        rows.append([])
    sheet("Highlights relativ", ["Kategorie", "Spieler", "Wert"], rows, [48, 20, 14])
    pn = lambda p: p["name"] if p else ""  # noqa: E731
    pq = lambda p: f'{p["siegquote"]} % ({p["siege"]}-{p["niederlagen"]})' if p else ""  # noqa: E731
    hdr = ["Rang", "Spieler", "Turniere", "Turniersiege", "Podest", "Letzter", "Ø Platz", "Spiele", "Siege",
           "Niederlagen", "Siegquote %", "Tore", "Gegentore", "Tordiff.", "Tore/Spiel", "Gegentore/Spiel",
           "Zu-null-Siege", "Zu-null-Niederl.", "Knappe Siege", "Knappe Niederl.", "Längste Siegesserie",
           "Längste Niederlagenserie", "Strafen €", "Bester Partner", "Bilanz", "Schlechtester Partner", "Bilanz",
           "Häufigster Partner", "Spiele", "Lieblingsgegner", "Bilanz", "Angstgegner", "Bilanz"]
    rows = [[r["rang"], r["name"], r["turniere"], r["turniersiege"], r["podestplaetze"], r["letzte_plaetze"],
             r["durchschnittsplatz"], r["spiele"], r["siege"], r["niederlagen"], r["siegquote"], r["tore"],
             r["gegentore"], r["tordifferenz"], r["tore_pro_spiel"], r["gegentore_pro_spiel"], r["zu_null_siege"],
             r["zu_null_niederlagen"], r["knappe_siege"], r["knappe_niederlagen"], r["laengste_siegesserie"],
             r["laengste_niederlagenserie"], r["strafen"], pn(r["bester_partner"]), pq(r["bester_partner"]),
             pn(r["schlechtester_partner"]), pq(r["schlechtester_partner"]), pn(r["haeufigster_partner"]),
             r["haeufigster_partner"]["spiele"] if r["haeufigster_partner"] else "", pn(r["lieblingsgegner"]),
             pq(r["lieblingsgegner"]), pn(r["angstgegner"]), pq(r["angstgegner"])] for r in d["rangliste"]]
    sheet("Rangliste", hdr, rows, [6, 16] + [11] * 21 + [16, 14] * 5, "C2", True)
    rel_keys = [("Siege/Spiel", "siege_pro_spiel"), ("Niederl./Spiel", "niederlagen_pro_spiel"),
                ("Tore/Spiel", "tore_pro_spiel"), ("Gegentore/Spiel", "gegentore_pro_spiel"),
                ("Tordiff./Spiel", "tordifferenz_pro_spiel"), ("Zu-null-Siege/Spiel", "zu_null_siege_pro_spiel"),
                ("Knappe Niederl./Spiel", "knappe_niederlagen_pro_spiel"), ("Spiele/Turnier", "spiele_pro_turnier"),
                ("Siege/Turnier", "siege_pro_turnier"), ("Tore/Turnier", "tore_pro_turnier"),
                ("Turniersieg-Quote %", "turniersiege_quote"), ("Podest-Quote %", "podest_quote"),
                ("Letzter-Platz-Quote %", "letzter_platz_quote"), ("Teilnahme-Quote %", "teilnahme_quote"),
                ("Strafen € pro Turnier", "strafen_pro_turnier")]
    rs = sorted(d["rangliste"], key=lambda r: (not r["relativ"]["gewertet"], -r["relativ"]["siege_pro_spiel"]))
    sheet("Rangliste relativ", ["Rang", "Spieler", "Gewertet", "Turniere", "Spiele"] + [h for h, _ in rel_keys],
          [[i, r["name"], "ja" if r["relativ"]["gewertet"] else "nein (zu wenige Spiele)", r["turniere"], r["spiele"]]
           + [r["relativ"][k] for _, k in rel_keys] for i, r in enumerate(rs, 1)],
          [6, 16, 22, 9, 8] + [14] * len(rel_keys), "C2", True)
    tids = [t["id"] for t in d["turniere"]]
    sheet("Platzierungen", ["Spieler"] + [t["monat"] for t in d["turniere"]],
          [[r["name"]] + [r["pro_turnier"].get(t, {}).get("platz", "") for t in tids] for r in d["rangliste"]],
          [16] + [12] * len(tids), "B2")
    names = [r["name"] for r in d["rangliste"]]
    h = {(x["spieler"], x["gegner"]): x for x in d["head_to_head"]}
    sheet("Gegner-Matrix", ["Zeile vs. Spalte (S-N)"] + names,
          [[a] + [f'{h[(a, b)]["siege"]}-{h[(a, b)]["niederlagen"]}' if (a, b) in h else ("—" if a == b else "")
                  for b in names] for a in names], [22] + [9] * len(names), "B2")
    hk = ["Spiele", "Siege", "Niederlagen", "Siegquote %", "Tore", "Gegentore", "Tordiff."]
    vals = lambda x: [x["spiele"], x["siege"], x["niederlagen"], x["siegquote"], x["tore"], x["gegentore"], x["tordifferenz"]]  # noqa: E731
    sheet("Duos", ["Spieler 1", "Spieler 2"] + hk, [[x["spieler1"], x["spieler2"]] + vals(x) for x in d["duos"]],
          [16, 16] + [12] * 7, "A2", True)
    sheet("Gegner", ["Spieler", "Gegner"] + hk, [[x["spieler"], x["gegner"]] + vals(x) for x in d["head_to_head"]],
          [16, 16] + [12] * 7, "A2", True)
    sheet("Turniere", ["Datum", "Turnier", "Teilnehmer", "Spiele", "Tore", "Sieger"],
          [[t["datum"], t["name"], t["teilnehmer"], t["spiele"], t["tore"], t["sieger"] or ""] for t in d["turniere"]],
          [12, 26, 11, 8, 8, 16])
    show = lambda n: n.split(":", 1)[-1] + (" (Gast)" if n.startswith("\u2063gast:") else " (Platzhalter)") \
        if n.startswith("\u2063") else n  # noqa: E731
    rows = [[t["datum"], t["name"], r["platz"], show(r["name"]), r["rohname"], r["spiele"], r["siege"], r["niederlagen"],
             r["tore"], r["gegentore"]] for t in d["turniere"] for r in t["tabelle"]]
    sheet("Turniertabellen", ["Datum", "Turnier", "Platz", "Spieler", "Name im Turnier", "Spiele", "Siege", "Niederlagen",
                              "Tore", "Gegentore"], rows, [12, 26, 7, 18, 22, 8, 8, 11, 8, 10], "A2", True)
    team = lambda ps: " & ".join(show(p) for p in ps)  # noqa: E731
    rows = [[g["datum"], g["turnier"], g["runde"], team(g["team1"]), g["tore1"], g["tore2"], team(g["team2"])]
            for t in d["turniere"] for g in d["_spiele"] if g["tid"] == t["id"]] if d.get("_spiele") else []
    if rows:
        sheet("Alle Spiele", ["Datum", "Turnier", "Runde", "Team 1", "Tore 1", "Tore 2", "Team 2"], rows,
              [12, 24, 7, 32, 8, 8, 32], "A2", True)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
