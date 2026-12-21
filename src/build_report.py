"""Build the one-page report from results/summary.json:  uv run python src/build_report.py

Writes report.html, then prints it to report.pdf with headless Chromium (Playwright for Node).
"""
from __future__ import annotations

import base64
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def pct(x: float) -> str:
    return f"{x:.0%}"


def main():
    s = json.loads((ROOT / "results" / "summary.json").read_text())
    h, sc = s["headline"], {r["scenario"]: r for r in s["scenarios"]}
    cred = {r["basis"]: r for r in s["credibility_all"]}
    lag = {(r["data_through"], r["outcome"]): r for r in s["glm_lag_check"]}
    trend = lag[(max(k[0] for k in lag), "in_transport_1mph_plus")]
    tail = {r["who"]: r for r in s["tail"]}
    img = base64.b64encode((ROOT / "figures" / "loss_cost_per_mile_compact.png").read_bytes()).decode()
    pr, inj = cred["police-reported crashes"], cred["injury crashes"]

    html = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>Pricing robotaxi liability</title>
<style>
@page {{ size: Letter; margin: 0.5in 0.6in; }}
body {{ font-family: "Helvetica Neue", Arial, sans-serif; color: #191919; font-size: 9.7pt; line-height: 1.33; }}
h1 {{ font-size: 17pt; margin: 0 0 2px; }}
.sub {{ color: #666; font-size: 9pt; margin-bottom: 10px; }}
h2 {{ font-size: 10.5pt; text-transform: uppercase; letter-spacing: .04em; color: #257de0; margin: 8px 0 2px; }}
p {{ margin: 0 0 5px; }} ul {{ margin: 2px 0 0 0; padding-left: 16px; }} li {{ margin-bottom: 2px; }}
.big {{ font-size: 12pt; }}
img {{ width: 88%; display: block; margin: 2px auto 0; }}
.cap {{ color: #666; font-size: 7.8pt; text-align: center; margin-bottom: 3px; }}
</style></head><body>
<h1>What should insurance for a robotaxi cost per mile?</h1>
<div class="sub">Actuarial portfolio project · Data: NHTSA crash reports and Waymo Safety Impact hub, through {s['data']['hub_data_through'][:7]}</div>

<h2>The question</h2>
<p>If a driverless taxi causes a crash, someone pays for the damage and injuries. How much should that
liability cover cost per mile, compared with a human driver on the same streets, and how sure can we be?</p>

<h2>The method</h2>
<p>I counted the crashes in {s['data']['ro_million_miles_all']:.0f} million miles of Waymo driving with nobody
behind the wheel, using Waymo's public crash list and checking it against federal (NHTSA) crash reports; my own
cleaning of the federal file found {s['sgo']['reconciliation']['share_of_hub_found']:.1%} of Waymo's crashes.
I compared crash rates with human drivers on the same streets, then multiplied each crash type by an average
claim cost for US car insurance (about ${s['severity']['pd_mean']:,.0f} for property damage and
${s['severity']['bi_mean']:,.0f} for an injury, in 2027 dollars). A regression tested whether rates differ by
city and are falling, and a simulation measured the uncertainty.</p>

<h2>The finding</h2>
<p class="big"><b>About {h['cents_per_mile']:.1f}¢ per mile for the robotaxi against {h['human_cents_per_mile']:.1f}¢
for a human driver: {pct(h['pct_of_human'])} of the human cost</b> (95% range {pct(h['pct_low'])} to {pct(h['pct_high'])}).</p>
<img src="data:image/png;base64,{img}">
<div class="cap">Liability loss cost per mile, robotaxi (blue) vs human driver (orange). Bands show uncertainty from crash counts only. Claim costs are assumptions, tested below.</div>
<ul>
<li><b>Stress tests:</b> if robotaxi repairs cost twice as much and injury awards double (product liability),
the cost rises to {pct(sc['Both stresses']['robotaxi_pct_of_human'])} of the human cost. Real insurance claims
(Swiss Re, 2026) point lower, near {pct(sc['Claims-based: Swiss Re 2026 claim reductions']['robotaxi_pct_of_human'])}.</li>
<li><b>Improving:</b> crash rates fell about {1 - trend['yearly_rate_ratio']:.0%} a year
(95% CI {1 - trend['rr_high']:.0%} to {1 - trend['rr_low']:.0%}). Police-reported rates look better still, but
partly because recent police reports have not arrived yet.</li>
<li><b>Not yet fully trustworthy:</b> {pr['claims']} police-reported crashes give {pr['z']:.0%} credibility against the
1,082-claim standard. Full credibility needs about {pr['additional_million_miles']:,.0f} million more miles, and
{inj['additional_million_miles'] / 1000:,.1f} billion more for injury crashes alone.</li>
<li><b>Riskier per dollar:</b> for a fleet driving 100 million miles a year, the 1-in-100-year loss is
{tail['Robotaxi']['var_99'] / tail['Robotaxi']['mean']:.1f}× the average for robotaxis but
{tail['Human benchmark']['var_99'] / tail['Human benchmark']['mean']:.1f}× for human drivers. Fewer claims are
cheaper but less predictable, so the safety margin should be a larger share of the price.</li>
</ul>

<h2>What this cannot tell you</h2>
<ul>
<li>Only Waymo can be priced. Cruise, Zoox and Tesla report driverless crashes but publish no mileage.</li>
<li>Robotaxis drive easier miles: mapped city streets, mostly good weather, almost no freeway.</li>
<li>Claim costs are human-driver averages. Nobody publishes what a robotaxi claim costs.</li>
<li>Crash reports say who was involved, not who was at fault, so I assumed equal fault. That probably overstates the robotaxi cost.</li>
</ul>
</body></html>"""
    out = ROOT / "results" / "report.html"
    out.write_text(html)
    js = ("const {chromium}=require('playwright');(async()=>{const b=await chromium.launch();"
          "const p=await b.newPage();await p.goto('file://'+process.argv[1]);"
          "await p.pdf({path:process.argv[2],format:'Letter',printBackground:true,preferCSSPageSize:true});"
          "await b.close();})();")
    subprocess.run(["node", "-e", js, str(out), str(ROOT / "report.pdf")], check=True)
    print("wrote report.pdf")


if __name__ == "__main__":
    sys.exit(main())
