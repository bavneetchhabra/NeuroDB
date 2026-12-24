"""Static local report. All charts use the same unrounded ledger values as JSON."""

from html import escape
from pathlib import Path

POLICY = {
    "random": "Random",
    "largest": "Largest amount",
    "margin": "Smallest score gap",
    "guaranteed": "Guaranteed reduction",
}
MODEL = {
    "forest": "Isolation Forest",
    "rules": "Rules",
    "graph": "GraphSAGE",
    "xgboost": "XGBoost",
    "cost": "Planner cost",
    "median": "Template median",
}
SOURCE = {
    "synthetic": "Synthetic",
    "olist": "Olist",
    "rel-f1": "RelBench F1",
    "salt": "SAP SALT",
}


def pct(x):
    return f"{x:.1%}"


def money(n):
    return f"₹{n//100:,}.{n%100:02}"


def table(head, rows):
    titles = "".join(f"<th scope='col'>{escape(k)}</th>" for k in head)
    body = "".join(
        "<tr>" + "".join(f"<td>{escape(str(v))}</td>" for v in r) + "</tr>"
        for r in rows
    )
    return f'<div class="scroll"><table><thead><tr>{titles}</tr></thead><tbody>{body}</tbody></table></div>'


def graph(items):
    return "".join(
        f"""<div class="bar"><span>{escape(label)}</span>
        <svg aria-hidden="true" viewBox="0 0 100 4" preserveAspectRatio="none">
        <rect width="100" height="4" rx="1" fill="#e3edef"/>
        <rect width="{100*v:.8f}" height="4" rx="1" fill="#006963"/></svg>
        <b>{pct(v)}</b></div>"""
        for label, v in items
    )


def render(d):
    p = d["policies"]
    c = d["cases"]
    e = d["evidence"]
    comparison = d["comparison"]

    def head(n, title):
        return f'<header>NeuroDB &nbsp; / &nbsp; Evidence v1 · {escape(d["id"])} <b>0{n} / 04</b></header><h1>{title}</h1>'

    policy_table = table(
        [
            "Checks",
            "Policy",
            "Narrower",
            "SD",
            "Unresolved",
            "Contained",
            "To zero",
            "ms",
        ],
        [
            (
                r["budget"],
                POLICY[r["policy"]],
                pct(r["reduction"]),
                pct(r["block_sd"]),
                pct(r["unresolved"]),
                pct(r["contains"]),
                "—" if r["checks_to_zero"] is None else f"{r['checks_to_zero']:.2f}",
                f"{r['elapsed_ms']:.3f}",
            )
            for r in p
        ],
    )
    panels = "".join(
        f"<div><h3>{n} check{'s' if n>1 else ''}</h3>"
        + graph([(POLICY[r["policy"]], r["reduction"]) for r in p if r["budget"] == n])
        + "</div>"
        for n in (1, 3)
    )
    evidence = ""
    for title, w in zip(("Low", "High"), e["worlds"], strict=True):
        evidence += f"""<div class="panel"><h3>{title} world · {escape(e['city'])}</h3>
        <strong data-paise="{w['total_paise']}">{money(w['total_paise'])}</strong>"""
        for link in w["links"]:
            evidence += f"""<p>{link['receipt']} → {link['order']} · {escape(link['city'])} · {money(link['amount_paise'])}</p>"""
        evidence += "</div>"
    assumptions = "".join(f"<li>{escape(rule)}</li>" for rule in e["assumptions"])

    def label(r):
        name = MODEL.get(
            r["model"], "Recent team" if r["source"] == "rel-f1" else "Nearest time"
        )
        return name + (" *" if r["selected"] else "")

    def measurements(tasks, columns):
        rows = []
        for r in comparison:
            if r["task"] not in tasks:
                continue
            src = SOURCE[r["source"]]
            if r["task"].startswith("stress"):
                src += " · " + r["task"].split("-")[1] + "%"
            rows.append(
                [src, label(r), r["n"]]
                + [f"{r['means'][k]:.4f}" for k in columns]
                + [f"{r['sd'][columns[-1]]:.4f}"]
            )
        return rows

    rank = table(
        ["Task", "Ranker", "Masks", "Coverage", "Top 1", "R@3", "MRR", "SD"],
        measurements(
            ["ranking", "stress-1", "stress-15"], ["coverage", "top1", "recall3", "mrr"]
        ),
    )
    detect = table(
        ["Source", "Model", "Rows", "Precision", "Recall", "AP", "SD"],
        measurements(
            ["amount", "anomaly"], ["precision", "recall", "average_precision"]
        ),
    )
    latency = table(
        ["Source", "Predictor", "Medians", "MAE (ms)", "Q-error", "SD"],
        measurements(["runtime"], ["mae_ms", "q_error"]),
    )
    shared = graph(
        [
            (SOURCE[r["source"]] + " · " + label(r), r["means"]["recall"])
            for r in comparison
            if r["task"] == "amount"
        ]
    )
    trials = [
        trial
        for j in d["records"]
        if j["task"] == "runtime"
        for trial in j["trials"]
        if trial["variant"] != "baseline"
    ]
    sources = "".join(
        f"<li>{SOURCE[k]} · {escape(str(v))}</li>" for k, v in d["sources"].items()
    )
    unavailable = " ".join(
        f"{SOURCE[r['source']]} runtime pending. {r['reason']}."
        for r in d["unavailable"]
    )
    css = Path(__file__).with_name("report.css").read_text()
    return f"""<!doctype html><html lang="en"><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1">
    <title>NeuroDB · Blind evidence · {escape(d["id"])}</title><style>{css}</style>
    <nav><a href="evidence.json" download>JSON</a><a href="measurements.csv" download>Measurements CSV</a><button onclick="window.print()">Print / Save PDF</button></nav>
    <main><section>{head(1,"Which receipt should we check?")}
    <p class="lead">Mean reduction in the possible city total range, on the same {c['eligible']} ambiguous cases.</p>
    <div class="pair">{panels}</div>
    <h2>What changed after each budget?</h2>{policy_table}
    <p>We generated {d['fresh']} new cases and used {d['frozen']} frozen controls. {c['initially_resolved']} had zero starting width ({c['initial_misses']} misses).
    {c['excluded']} had no feasible match. Both groups are excluded from reduction averages. Random uses {d['random_repeats']} streams per case.</p>
    <p>SD measures spread across seed blocks. “To zero” averages checks only when the true total was resolved.
    Times include reconstruction, decisions and any model scoring. The score gap is uncalibrated.
    Guaranteed reduction abstains if every single check could leave width unchanged, even when two checks together could help.</p>
    <aside>{escape(d['ablation'])}</aside></section>
    <section>{head(2,"Two worlds, one observation")}
    <p class="lead">An unscored example with {e['scenarios']} feasible assignments. Both worlds include {money(e['fixed_paise'])} already linked to {escape(e['city'])}.</p>
    <div class="pair">{evidence}</div>
    <h2>What counts as correct?</h2>
    <p>Width is the highest possible city total minus the lowest. A narrower interval removes possibilities under the stated rules.
    Containment asks whether the hidden total lies inside. An exact correct answer requires both endpoints to equal the hidden total.
    Several order assignments can still yield the same city total.</p>
    <aside>Credit is (starting width − remaining width) / starting width. Missing the truth earns zero credit, even for a single point. These bounds have no statistical confidence level.</aside>
    <h2>Assumptions · INR in integer paise</h2><ul>{assumptions}</ul>
    <h2>Paired one-check comparison</h2>
    {table(["Compared with","Guaranteed minus policy","Paired standard error","Abstained"],[(POLICY[r["policy"]],pct(r["paired_gain"]),pct(r["paired_se"]),pct(r["abstained"])) for r in p if r["budget"]==1])}
    <p>Cases have the same hidden receipts across policies. Original controls include tied times. Fresh cases vary legal order times. These small synthetic cases cannot establish performance on real receipts.</p></section>
    <section>{head(3,"Held-out model comparisons")}
    <p>Means over three seeds, with sample SD for the last metric. Row counts sum evaluations across seeds, including repeated real records. An asterisk marks the validation choice.</p>
    <h2>Missing links · all eligible candidates</h2>{rank}
    <p>Synthetic receipts use the standard 5% mask plus 1% and 15% stress tests. F1 predicts historical constructors separately. Missing candidates earn zero. Tied scores share rank credit. MRR is mean reciprocal rank.</p>
    <h2>Unusual amounts · recall at 5% review</h2>{shared}
    {detect}
    <p>First four rows compare a tenfold amount change on 1% of payments. The last two use mixed synthetic errors. AP is average precision. Fractional ties meet the same rounded-up budget. Real Olist amounts are in BRL centavos.</p></section>
    <section>{head(4,"Reserved PostgreSQL workloads")}
    <p>Paired baseline and index measurements from the isolated lab. Each target is the median client time for one configuration, seed and side. Features use pre-execution estimates only. Lower error is better.</p>
    {latency}
    <p>SD is across seed-level median Q-errors. Q-error uses a 0.1 ms floor. For an unseen template the median predictor falls back to the training median.
    Of {len(trials)} paired trials, {sum(t['gain_pct']>0 for t in trials)} were faster with an index and {sum(t['gain_pct']<0 for t in trials)} slower.
    This measures physical tuning separately from the correctness of payment links.</p>
    <h2>Provenance and limits</h2><ul>{sources}</ul>
    <p>Only training projections supplied real workload inputs. SALT is eligible for runtime data only. {unavailable} Olist and F1 lack compatible city receipt labels. No claim of generalization to unseen merchants, other machines or independent publisher test sets.</p>
    <aside>Baselines {d['selection']['s07']} · GraphSAGE {d['selection']['id']}<br>{escape(d['hardware'])} · {escape(d['recorded_utc'])}<br>Base {escape(d['commit'])}<br>Selection SHA-256 {escape(d['selection_sha256'])}</aside>
    </section></main></html>"""
