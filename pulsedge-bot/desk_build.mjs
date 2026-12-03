// Build the options desk from the latest snapshot (pulsedge/data/trade/live, written by option_chain.py).
//   desk.json          today's read: regime, levels, and the day's calls. Calls are frozen at the first
//                      snapshot at or after 09:45 IST, so the record can't be edited after the fact.
//   desk_history.json  every frozen call with its entry prices, marked to the chain on each run and
//                      settled at expiry from the Nifty close: the desk's honest track record.
// Usage: node pulsedge-bot/desk_build.mjs [--dir pulsedge/data/trade/live] [--capital 1000000] [--risk 0.01]
import { createRequire } from "module";
import fs from "fs";
import path from "path";
import { fileURLToPath } from "url";

const require = createRequire(import.meta.url);
const here = path.dirname(fileURLToPath(import.meta.url));
const D = require(path.join(here, "..", "pulsedge", "assets", "trade", "desk.js"));
const arg = (k, d) => { const i = process.argv.indexOf(k); return i > 0 ? process.argv[i + 1] : d; };
const DIR = arg("--dir", path.join(here, "..", "pulsedge", "data", "trade", "live"));
const CAP = +arg("--capital", 1000000), RISK = +arg("--risk", 0.01), LOT = 65, FREEZE = "09:45";

const read = (f) => { try { return JSON.parse(fs.readFileSync(path.join(DIR, f), "utf8")); } catch { return null; } };
const chain = read("chain_NIFTY.json"), daily = read("daily.json"), intraday = read("intraday.json");
if (!chain || !daily) { console.log("desk: no snapshot yet, nothing to build"); process.exit(0); }

const t = chain.time ? new Date(chain.time).getTime() : Date.now();
const ist = new Date(t + 5.5 * 3600e3).toISOString(), day = ist.slice(0, 10), hhmm = ist.slice(11, 16);
const A = D.analyse({ chain, t, daily: daily.NIFTY, vix: daily.INDIAVIX, intraday, lot: LOT, capital: CAP, riskPct: RISK });

const r2 = (x) => (Number.isFinite(x) ? Math.round(x * 100) / 100 : null);
const slimPick = (p) => ({ id: p.id, name: p.name, bias: p.bias, expiry: p.expiry, lots: p.lots, overBudget: p.overBudget,
  legs: p.legs.map((l) => ({ side: l.side, opt: l.opt, strike: l.strike, premium: l.premium })),
  netPremium: r2(p.stats.netPremium), maxProfit: r2(p.stats.maxProfit), maxLoss: r2(p.maxLoss), pop: r2(p.stats.pop),
  breakevens: p.stats.breakevens.map(Math.round), mc: { mean: Math.round(p.mc.mean), var95: Math.round(p.mc.var95), pProfit: r2(p.mc.pProfit) },
  score: p.score, reasons: p.reasons, against: p.against, stop: p.stop, target: p.target, levels: p.levels });

// mark a call to the current chain (mid prices), or settle it at expiry
function mark(call) {
  const settled = call.expiry < day || (call.expiry === day && hhmm >= "15:30");
  let pnl = 0, ok = true;
  for (const l of call.legs) {
    let px;
    if (settled) {
      const i = daily.NIFTY.d.indexOf(+call.expiry.replaceAll("-", ""));
      const ST = i >= 0 ? daily.NIFTY.c[i] : null;
      if (ST === null) { ok = false; break; }
      px = Math.max(l.opt === "CE" ? ST - l.strike : l.strike - ST, 0);
    } else {
      const row = chain.rows.find((r) => r.e === call.expiry && r.k === l.strike), side = row && (l.opt === "CE" ? row.ce : row.pe);
      px = D.mid(side);
      if (!Number.isFinite(px)) { ok = false; break; }
    }
    pnl += l.side * (px - l.premium) * LOT * Math.max(call.lots, 1);
  }
  return ok ? { pnl: Math.round(pnl), state: settled ? "settled" : "open", at: settled ? call.expiry : `${day} ${hhmm}` } : null;
}

const hist = read("desk_history.json") || { calls: [] };
const prev = read("desk.json");
let frozen = prev && prev.date === day && prev.frozen ? prev.frozen : null;
if (!frozen && hhmm >= FREEZE && hhmm <= "15:30" && !chain.demo) {
  frozen = { at: hhmm, picks: A.calls.picks.map(slimPick), note: A.calls.picks.length ? null : "No trade met the bar today." };
  for (const p of frozen.picks) hist.calls.push({ date: day, time: hhmm, spot: Math.round(A.S), ...p });
}
for (const c of hist.calls) if (!c.result || c.result.state !== "settled") { const m = mark(c); if (m) c.result = m; }
const done = hist.calls.filter((c) => c.result && c.result.state === "settled");
hist.summary = { calls: hist.calls.length, settled: done.length, wins: done.filter((c) => c.result.pnl > 0).length,
  pnl: done.reduce((a, c) => a + c.result.pnl, 0), updated: `${day} ${hhmm}` };

const rnd = (x) => (Number.isFinite(x) ? Math.round(x) : null);
const out = {
  date: day, time: hhmm, source: chain.source, spot: r2(A.S), impliedSpot: r2(A.Sx), expiry: A.expiry, days: r2(A.days),
  vol: { ivAtm: r2(A.ivAtm * 100), rv10: r2(A.rv10 * 100), rv21: r2(A.rv21 * 100), vix: A.vix, vixRank: r2(A.vixRank), skew: r2(A.skew), vrpOn: A.vrpOn, spike: A.spike,
    term: A.term.map((x) => ({ e: x.e, days: r2(x.days), iv: r2(x.iv * 100) })) },
  move: rnd(A.move), straddle: r2(A.straddle), trend: A.trend, bias: A.bias,
  positioning: { pcr: r2(A.pos.pcr), pcrChange: r2(A.pos.pcrChange), flow: A.pos.flow, maxPain: A.pos.maxPain, callWalls: A.pos.callWalls, putWalls: A.pos.putWalls },
  gamma: { regime: A.gam.regime, netCr: rnd(A.gam.netCr), flip: rnd(A.gam.flip), pin: A.gam.pin, callWall: A.gam.gammaCallWall, putWall: A.gam.gammaPutWall },
  profile: A.prof && { poc: A.prof.poc, vah: A.prof.vah, val: A.prof.val, hvn: A.prof.hvn, lvn: A.prof.lvn, kind: A.prof.kind },
  support: A.lv.support.map((l) => ({ p: rnd(l.p), score: r2(l.score), src: l.src })),
  resistance: A.lv.resistance.map((l) => ({ p: rnd(l.p), score: r2(l.score), src: l.src })),
  live: A.calls.picks.map(slimPick), frozen,
  record: hist.summary,
};
fs.writeFileSync(path.join(DIR, "desk.json"), JSON.stringify(out));
fs.writeFileSync(path.join(DIR, "desk_history.json"), JSON.stringify(hist));
console.log(`desk ${day} ${hhmm} ${chain.source}: spot ${out.spot}, gamma ${out.gamma.regime} (flip ${out.gamma.flip}), max pain ${out.positioning.maxPain},`,
  `PCR ${out.positioning.pcr}; calls: ${out.live.map((p) => p.name).join(", ") || "none"}${frozen ? ` (frozen ${frozen.at}: ${frozen.picks.map((p) => p.name).join(", ") || "none"})` : ""}`);
