/* PulsEdge Trade: the derivatives desk.
   Reads an option chain (strikes with OI, change in OI, volume, IV, prices), daily and intraday bars,
   and turns them into the levels and regime a derivatives desk trades off:
     positioning   max pain, put-call ratio, call/put OI walls, OI build-up near the money
     gamma         dealer gamma exposure (GEX) by strike, net GEX, the gamma-flip level, regime
     profile       volume profile of recent sessions: point of control, value area, high/low-volume nodes
     levels        support and resistance merged from pivots, swing points, averages, profile and options
   then proposes at most two trades for the day, each priced off the chain, sized to a risk budget and
   stress-tested with a Monte Carlo of Nifty's own historical daily moves (bootstrapped, scaled to IV).

   GEX convention (the usual one, e.g. SpotGamma): option writers/dealers are long the calls and short
   the puts that the public trades, so call gamma counts +, put gamma −. Positive net GEX: hedging flows
   damp moves (buy dips, sell rips). Negative: hedging adds to moves. It is a model of who holds what, not
   an observed fact; read it as a regime, not a price target.                                           */
(function (root) {
  "use strict";
  const QL = typeof module !== "undefined" && module.exports ? require("./quant.js") : root.QL;
  const R = 0.06, Q = 0.013;
  const sum = (a) => a.reduce((x, y) => x + y, 0);
  const round = (x, s) => Math.round(x / s) * s;

  /* ---------------- chain helpers ---------------- */
  // chain: {symbol, source, time, spot, expiries:[iso], rows:[{k, e, ce:{oi,chOi,vol,iv,ltp,bid,ask}, pe:{...}}]}
  function strikesFor(chain, expiry) {
    return chain.rows.filter((r) => r.e === expiry && r.k > 0).sort((a, b) => a.k - b.k);
  }
  const step = (rows) => {
    const d = rows.slice(1).map((r, i) => r.k - rows[i].k).filter((x) => x > 0);
    return d.length ? Math.min(...d) : 50;
  };
  const oiOf = (side) => (side ? side.oi : 0);
  function mid(side) {
    if (!side) return NaN;
    if (side.bid > 0 && side.ask > 0 && side.ask >= side.bid) return (side.bid + side.ask) / 2;
    return side.ltp > 0 ? side.ltp : NaN;
  }
  const yearsTo = (expiry, t) => Math.max((new Date(expiry + "T15:30:00+05:30") - t) / 31557600000, 0.25 / 365);

  // the spot the option prices actually imply (put-call parity at the strikes nearest the money):
  // NSE quotes IV against the cash index, which makes calls look richer than puts when futures trade
  // at a premium. Pricing off the implied forward puts both sides on the same footing.
  function impliedSpot(rows, S, T) {
    const near = rows.filter((r) => r.ce && r.pe && mid(r.ce) > 0 && mid(r.pe) > 0).sort((a, b) => Math.abs(a.k - S) - Math.abs(b.k - S)).slice(0, 3);
    if (!near.length) return S;
    const F = near.reduce((a, r) => a + r.k + (mid(r.ce) - mid(r.pe)) * Math.exp(R * T), 0) / near.length;
    const s = F * Math.exp(-(R - Q) * T);
    return Math.abs(s / S - 1) < 0.02 ? s : S;
  }

  // implied vol by strike for one expiry, from out-of-the-money mid prices against the implied spot;
  // the chain's own IV only where there is no usable price
  function ivCurve(rows, S, T, Seff = impliedSpot(rows, S, T)) {
    const pts = [];
    for (const r of rows) {
      const otm = r.k >= Seff ? r.ce : r.pe, kind = r.k >= Seff ? "call" : "put";
      let iv = NaN;
      if (otm && mid(otm) > 0.5) iv = QL.impliedVol(mid(otm), Seff, r.k, T, R, kind, Q);
      if (!Number.isFinite(iv) && otm && otm.iv > 1 && otm.iv < 150) iv = otm.iv / 100;
      if (Number.isFinite(iv) && iv > 0.03 && iv < 1.5 && Math.abs(Math.log(r.k / S)) < 0.12) pts.push([r.k, iv]);
    }
    if (!pts.length) return () => 0.14;
    return (k) => {                        // linear interpolation, flat beyond the ends
      if (k <= pts[0][0]) return pts[0][1];
      if (k >= pts.at(-1)[0]) return pts.at(-1)[1];
      let i = 1;
      while (pts[i][0] < k) i++;
      const [k0, v0] = pts[i - 1], [k1, v1] = pts[i];
      return v0 + (v1 - v0) * (k - k0) / (k1 - k0);
    };
  }

  /* ---------------- positioning ---------------- */
  function maxPain(rows) {
    let best = null;
    for (const x of rows) {
      let pay = 0;
      for (const r of rows) pay += oiOf(r.ce) * Math.max(x.k - r.k, 0) + oiOf(r.pe) * Math.max(r.k - x.k, 0);
      if (!best || pay < best.pay) best = { k: x.k, pay };
    }
    return best ? best.k : NaN;
  }

  function positioning(rows, S) {
    const callOI = sum(rows.map((r) => oiOf(r.ce))), putOI = sum(rows.map((r) => oiOf(r.pe)));
    const callCh = sum(rows.map((r) => (r.ce ? r.ce.chOi : 0))), putCh = sum(rows.map((r) => (r.pe ? r.pe.chOi : 0)));
    const above = rows.filter((r) => r.k >= S), below = rows.filter((r) => r.k <= S);
    const top = (arr, f, n) => arr.slice().sort((a, b) => f(b) - f(a)).slice(0, n).map((r) => ({ k: r.k, oi: f(r) }));
    const callWalls = top(above, (r) => oiOf(r.ce), 3), putWalls = top(below, (r) => oiOf(r.pe), 3);
    // build-up within ±5 strikes of the money
    const st = step(rows), near = rows.filter((r) => Math.abs(r.k - S) <= 5 * st);
    const nCall = sum(near.map((r) => (r.ce ? r.ce.chOi : 0))), nPut = sum(near.map((r) => (r.pe ? r.pe.chOi : 0)));
    let flow = "balanced";
    if (nPut > 0 && nPut > 1.3 * Math.max(nCall, 0)) flow = "put writing";        // writers defending below: supportive
    else if (nCall > 0 && nCall > 1.3 * Math.max(nPut, 0)) flow = "call writing"; // writers capping above: bearish lean
    else if (nCall < 0 && nPut < 0) flow = "unwinding";
    return { callOI, putOI, pcr: callOI ? putOI / callOI : NaN, pcrChange: callCh ? putCh / callCh : NaN,
      callCh, putCh, nearCallCh: nCall, nearPutCh: nPut, flow, callWalls, putWalls, maxPain: maxPain(rows) };
  }

  /* ---------------- gamma exposure ---------------- */
  // rupees of delta dealers must trade for a 1% move, per strike, summed over expiries
  function gexAt(x, legs, t) {
    let tot = 0;
    for (const L of legs) {
      const T = yearsTo(L.e, t), g = QL.bsGreeks(x, L.k, T, R, L.iv, "call", Q).gamma;   // call and put gamma are equal
      tot += L.sign * g * L.oi * x * x * 0.01;
    }
    return tot;
  }
  function gamma(chain, S, t, unit) {
    const legs = [], byStrike = new Map();
    for (const e of chain.expiries) {
      const rows = strikesFor(chain, e), T = yearsTo(e, t), iv = ivCurve(rows, S, T);
      for (const r of rows) {
        if (Math.abs(r.k / S - 1) > 0.10) continue;
        const v = iv(r.k);
        for (const [side, sign] of [[r.ce, 1], [r.pe, -1]]) {
          if (!side || !side.oi) continue;
          const L = { k: r.k, e, iv: v, oi: side.oi * unit, sign };
          legs.push(L);
          const g = sign * QL.bsGreeks(S, r.k, T, R, v, "call", Q).gamma * L.oi * S * S * 0.01;
          const b = byStrike.get(r.k) || { k: r.k, call: 0, put: 0 };
          if (sign > 0) b.call += g; else b.put += g;
          byStrike.set(r.k, b);
        }
      }
    }
    const strikes = [...byStrike.values()].sort((a, b) => a.k - b.k).map((b) => ({ ...b, net: b.call + b.put }));
    const net = gexAt(S, legs, t);
    // gamma flip: where net GEX changes sign as spot moves, nearest to spot
    const grid = [];
    for (let x = S * 0.94; x <= S * 1.06; x += S * 0.002) grid.push([x, gexAt(x, legs, t)]);
    let flip = NaN, bestD = Infinity;
    for (let i = 1; i < grid.length; i++) {
      const [x0, g0] = grid[i - 1], [x1, g1] = grid[i];
      if (g0 === 0 || Math.sign(g0) !== Math.sign(g1)) {
        const x = x0 + (x1 - x0) * (g0 / (g0 - g1));
        if (Math.abs(x - S) < bestD) { bestD = Math.abs(x - S); flip = x; }
      }
    }
    const pin = strikes.length ? strikes.reduce((a, b) => (Math.abs(b.net) > Math.abs(a.net) ? b : a)).k : NaN;
    const callWall = strikes.filter((s) => s.k >= S).reduce((a, b) => (!a || b.call > a.call ? b : a), null);
    const putWall = strikes.filter((s) => s.k <= S).reduce((a, b) => (!a || b.put < a.put ? b : a), null);
    // within 0.3% of the flip the sign can change on a small move: call it a transition, not a regime
    const regime = Number.isFinite(flip) && Math.abs(S / flip - 1) < 0.003 ? "transition" : net >= 0 ? "positive" : "negative";
    return { strikes, net, netCr: net / 1e7, flip, pin, regime, curve: grid, gammaCallWall: callWall && callWall.k, gammaPutWall: putWall && putWall.k };
  }

  /* ---------------- volume profile ---------------- */
  // bars: {t[], o[], h[], l[], c[], v[]} (5-minute); sessions: how many recent sessions to include
  function sessionsOf(bars) {
    const day = (ts) => new Date((ts + 19800) * 1000).toISOString().slice(0, 10);
    const out = [];
    bars.t.forEach((ts, i) => {
      const d = day(ts);
      if (!out.length || out.at(-1).d !== d) out.push({ d, idx: [] });
      out.at(-1).idx.push(i);
    });
    return out;
  }
  function profile(bars, { sessions = 5, bin = 10, area = 0.7 } = {}) {
    const ss = sessionsOf(bars).slice(-sessions);
    const useVol = sum(ss.flatMap((s) => s.idx.map((i) => bars.v[i] || 0))) > 0;
    const hist = new Map();
    for (const s of ss) for (const i of s.idx) {
      const lo = Math.floor(bars.l[i] / bin) * bin, hi = Math.floor(bars.h[i] / bin) * bin, n = (hi - lo) / bin + 1;
      const w = (useVol ? bars.v[i] || 0 : 1) / n;
      for (let p = lo; p <= hi; p += bin) hist.set(p, (hist.get(p) || 0) + w);
    }
    const levels = [...hist.entries()].sort((a, b) => a[0] - b[0]).map(([p, v]) => ({ p: p + bin / 2, v }));
    if (!levels.length) return null;
    const tot = sum(levels.map((x) => x.v));
    let pi = 0;
    levels.forEach((x, i) => { if (x.v > levels[pi].v) pi = i; });
    let lo = pi, hi = pi, acc = levels[pi].v;            // value area: grow from the POC toward the bigger side
    while (acc < area * tot && (lo > 0 || hi < levels.length - 1)) {
      const dn = lo > 0 ? levels[lo - 1].v : -1, up = hi < levels.length - 1 ? levels[hi + 1].v : -1;
      if (up >= dn) acc += levels[++hi].v; else acc += levels[--lo].v;
    }
    // nodes: local peaks/troughs of the smoothed histogram
    const sm = levels.map((x, i) => sum(levels.slice(Math.max(0, i - 2), i + 3).map((y) => y.v)) / Math.min(5, levels.length));
    const hvn = [], lvn = [];
    for (let i = 3; i < sm.length - 3; i++) {
      if (sm[i] >= Math.max(...sm.slice(i - 3, i + 4)) && sm[i] > 1.2 * tot / levels.length) hvn.push(levels[i].p);
      if (sm[i] <= Math.min(...sm.slice(i - 3, i + 4)) && sm[i] < 0.6 * tot / levels.length) lvn.push(levels[i].p);
    }
    return { levels, poc: levels[pi].p, vah: levels[hi].p, val: levels[lo].p, hvn, lvn, sessions: ss.map((s) => s.d),
      kind: useVol ? "volume" : "time", bin };
  }

  /* ---------------- support / resistance ---------------- */
  function swings(h, l, n = 60, w = 3) {
    const out = [], s = Math.max(w, h.length - n);
    for (let i = s; i < h.length - w; i++) {
      const hs = h.slice(i - w, i + w + 1), ls = l.slice(i - w, i + w + 1);
      if (h[i] === Math.max(...hs)) out.push({ p: h[i], src: "swing high" });
      if (l[i] === Math.min(...ls)) out.push({ p: l[i], src: "swing low" });
    }
    return out;
  }
  const sma = (a, n) => (a.length >= n ? sum(a.slice(-n)) / n : NaN);

  // candidates: [{p, src, w}] -> clusters within tol, scored by summed weight
  function cluster(cands, S, tol) {
    const cs = cands.filter((c) => Number.isFinite(c.p) && Math.abs(c.p / S - 1) < 0.06).sort((a, b) => a.p - b.p);
    const out = [];
    for (const c of cs) {
      const g = out.at(-1);
      if (g && c.p - g.hi <= tol) { g.items.push(c); g.hi = c.p; } else out.push({ items: [c], hi: c.p });
    }
    return out.map((g) => {
      const w = sum(g.items.map((i) => i.w));
      const p = sum(g.items.map((i) => i.p * i.w)) / w;
      return { p, score: w, src: [...new Set(g.items.map((i) => i.src))] };
    });
  }

  function levels({ S, daily, prof, pos, gam }) {
    const n = daily.c.length, c = [];
    if (n >= 2) {
      const H = daily.h[n - 2], L = daily.l[n - 2], C = daily.c[n - 2], P = (H + L + C) / 3;
      // when the last bar is today's (in progress), pivots come from yesterday; Yahoo includes today
      c.push({ p: H, src: "prev high", w: 2 }, { p: L, src: "prev low", w: 2 }, { p: C, src: "prev close", w: 1 },
        { p: P, src: "pivot", w: 1 }, { p: 2 * P - L, src: "R1", w: 1 }, { p: 2 * P - H, src: "S1", w: 1 },
        { p: P + (H - L), src: "R2", w: 0.5 }, { p: P - (H - L), src: "S2", w: 0.5 });
    }
    for (const s of swings(daily.h, daily.l)) c.push({ ...s, w: 1.5 });
    for (const m of [20, 50, 200]) c.push({ p: sma(daily.c, m), src: m + "-day avg", w: m === 200 ? 2 : 1 });
    if (prof) {
      c.push({ p: prof.poc, src: "POC", w: 2.5 }, { p: prof.vah, src: "VAH", w: 1.5 }, { p: prof.val, src: "VAL", w: 1.5 });
      for (const p of prof.hvn) c.push({ p, src: "HVN", w: 1 });
    }
    if (pos) {
      pos.callWalls.forEach((x, i) => c.push({ p: x.k, src: "call OI wall", w: [3, 1.5, 1][i] }));
      pos.putWalls.forEach((x, i) => c.push({ p: x.k, src: "put OI wall", w: [3, 1.5, 1][i] }));
      c.push({ p: pos.maxPain, src: "max pain", w: 1.5 });
    }
    if (gam) {
      c.push({ p: gam.flip, src: "gamma flip", w: 2 }, { p: gam.pin, src: "max gamma", w: 1.5 });
    }
    const cl = cluster(c, S, S * 0.0025);
    const sup = cl.filter((x) => x.p < S - S * 0.0005).sort((a, b) => b.p - a.p);
    const res = cl.filter((x) => x.p > S + S * 0.0005).sort((a, b) => a.p - b.p);
    const strong = (arr) => arr.filter((x) => x.score >= 3).slice(0, 4);
    return { support: strong(sup).length ? strong(sup) : sup.slice(0, 3), resistance: strong(res).length ? strong(res) : res.slice(0, 3), all: cl };
  }

  /* ---------------- Monte Carlo risk (bootstrapped Nifty moves, scaled to IV) ---------------- */
  function mcRisk(legs, S, T, ivAtm, closes, lot, { paths = 4000, seed = 11 } = {}) {
    const rets = [];
    for (let i = Math.max(1, closes.length - 1500); i < closes.length; i++) rets.push(Math.log(closes[i] / closes[i - 1]));
    const sd = Math.sqrt(sum(rets.map((x) => x * x)) / rets.length), scale = ivAtm / Math.sqrt(252) / sd;
    const days = Math.max(1, Math.round(T * 252)), g = QL.rng(seed), pnl = [];
    for (let p = 0; p < paths; p++) {
      let x = 0;
      for (let d = 0; d < days; d++) x += rets[Math.floor(g.uni() * rets.length)] * scale;
      pnl.push(QL.strategyPayoff(legs, S * Math.exp(x), lot));
    }
    pnl.sort((a, b) => a - b);
    return { mean: sum(pnl) / paths, var95: -pnl[Math.floor(0.05 * paths)], cvar95: -sum(pnl.slice(0, Math.floor(0.05 * paths))) / Math.floor(0.05 * paths),
      pProfit: pnl.filter((x) => x > 0).length / paths, days };
  }

  /* ---------------- the desk call ---------------- */
  // ctx: {chain, expiry (weekly to trade), t, daily:{c,h,l}, vix:{c[]}, intraday, lot, capital, riskPct, vrp}
  function analyse(ctx) {
    const { chain, t = Date.now(), lot = 65 } = ctx;
    const S = chain.spot, expiry = ctx.expiry || chain.expiries[0];
    const rows = strikesFor(chain, expiry), T = yearsTo(expiry, t), st = step(rows);
    const Sx = impliedSpot(rows, S, T);                               // the spot option prices imply
    const iv = ivCurve(rows, S, T, Sx), atm = round(S, st), ivAtm = iv(atm);
    const byDelta = (opt, d) => { let best = atm, bd = 9; for (const r of rows) { const g = QL.bsGreeks(Sx, r.k, T, R, iv(r.k), opt, Q).delta; if (Math.abs(Math.abs(g) - d) < bd) { bd = Math.abs(Math.abs(g) - d); best = r.k; } } return best; };
    const k25p = byDelta("put", 0.25), k25c = byDelta("call", 0.25), skew = (iv(k25p) - iv(k25c)) * 100;
    const unit = chain.oiUnit === "units" ? 1 : lot;              // NSE reports OI in contracts
    const pos = positioning(rows, S);
    const gam = gamma(chain, S, t, unit);
    const prof = ctx.intraday ? profile(ctx.intraday, { sessions: ctx.profileSessions || 5 }) : null;
    const today = ctx.intraday ? profile(ctx.intraday, { sessions: 1 }) : null;
    const lv = levels({ S, daily: ctx.daily, prof, pos, gam });
    const c = ctx.daily.c, rv = (n) => { const r = []; for (let i = c.length - n; i < c.length; i++) r.push(Math.log(c[i] / c[i - 1])); const m = sum(r) / n; return Math.sqrt(sum(r.map((x) => (x - m) ** 2)) / (n - 1) * 252); };
    const vixC = ctx.vix ? ctx.vix.c : [], vix = vixC.at(-1), vixAvg10 = vixC.length >= 10 ? sum(vixC.slice(-10)) / 10 : vix;
    const yr = vixC.slice(-252), vixRank = yr.length ? (vix - Math.min(...yr)) / (Math.max(...yr) - Math.min(...yr) || 1) : 0.5;
    const rv21 = rv(21), rv10 = rv(10);
    const ma20 = sma(c, 20), ma50 = sma(c, 50), ma200 = sma(c, 200), ret20 = S / c[c.length - 21] - 1;
    const sg = (x, b) => (x > b) - (x < -b);
    const tScore = sg(S / ma20 - 1, 0.005) + sg(ma20 / ma50 - 1, 0.0025) + sg(ret20, 0.015);
    const trend = tScore >= 2 ? "up" : tScore <= -2 ? "down" : "range";
    const spike = vix / vixAvg10 - 1 > 0.10;
    const vrpOn = vix / 100 > rv21 && !spike;
    const move = S * ivAtm * Math.sqrt(T);
    const ce = (k) => rows.find((r) => r.k === k), straddle = (mid((ce(atm) || {}).ce) || 0) + (mid((ce(atm) || {}).pe) || 0);
    // term structure: ATM IV per expiry
    const term = chain.expiries.map((e) => { const rr = strikesFor(chain, e), TT = yearsTo(e, t); return { e, days: TT * 365, iv: ivCurve(rr, S, TT)(round(S, step(rr))) }; });
    const A = { S, Sx, k25p, k25c, skew, expiry, T, days: T * 365, step: st, atm, ivAtm, iv, rv10, rv21, vix, vixAvg10, vixRank, spike, vrpOn, trend, tScore,
      ma20, ma50, ma200, ret20, move, straddle, pos, gam, prof, today, lv, term, lot, unit, rows,
      bias: biasOf({ S, trend, pos, gam, prof }), source: chain.source, time: chain.time };
    A.calls = desk(A, ctx);
    return A;
  }

  // directional lean from flows and structure, -3..+3
  function biasOf({ S, trend, pos, gam, prof }) {
    let b = 0; const why = [];
    if (trend === "up") { b++; why.push("uptrend"); } else if (trend === "down") { b--; why.push("downtrend"); }
    if (pos.flow === "put writing") { b++; why.push("fresh put writing near the money"); } else if (pos.flow === "call writing") { b--; why.push("fresh call writing near the money"); }
    if (Number.isFinite(gam.flip)) { if (S > gam.flip) { b += 0.5; why.push("spot above the gamma flip"); } else { b -= 0.5; why.push("spot below the gamma flip"); } }
    if (prof) { if (S > prof.vah) { b += 0.5; why.push("accepted above value"); } else if (S < prof.val) { b -= 0.5; why.push("trading below value"); } }
    return { score: b, label: b >= 1.5 ? "bullish" : b <= -1.5 ? "bearish" : "neutral", why };
  }

  // price a structure off the chain (mid), falling back to the IV curve
  function priceLegs(A, spec) {
    return spec.map(([side, opt, k]) => {
      const r = A.rows.find((x) => x.k === k), sd = r && (opt === "CE" ? r.ce : r.pe), m = mid(sd);
      const model = QL.bsPrice(A.Sx, k, A.T, R, A.iv(k), opt === "CE" ? "call" : "put", Q);
      const prem = Number.isFinite(m) && m > 0 ? m : model;
      return { side, opt, type: opt === "CE" ? "call" : "put", strike: k, lots: 1, premium: +prem.toFixed(2),
        liquid: !!(sd && sd.oi > 0 && (sd.vol > 0 || sd.bid > 0)) };
    });
  }
  const has = (A, k) => A.rows.some((r) => r.k === k);
  const snap = (A, k, dir) => {        // nearest listed strike on the given side (dir +1 up, -1 down)
    const ks = A.rows.map((r) => r.k);
    const c = dir > 0 ? ks.filter((x) => x >= k) : ks.filter((x) => x <= k).reverse();
    return c.length ? c[0] : round(k, A.step);
  };

  function desk(A, ctx) {
    const cap = ctx.capital || 1000000, riskPct = ctx.riskPct || 0.01, budget = cap * riskPct;
    const S = A.S, W = 2 * A.step * 2;                  // 200-point wings on Nifty
    const sup = A.lv.support[0], res = A.lv.resistance[0];
    // stop levels: just beyond the nearest level, with room for noise when spot is sitting on it
    const room = 0.12 * A.move;
    const stopBelow = sup ? Math.round((S - sup.p < room ? sup.p - room : sup.p) / 5) * 5 : Math.round((S - 0.4 * A.move) / 5) * 5;
    const stopAbove = res ? Math.round((res.p - S < room ? res.p + room : res.p) / 5) * 5 : Math.round((S + 0.4 * A.move) / 5) * 5;
    const cWall = A.pos.callWalls[0] && A.pos.callWalls[0].k, pWall = A.pos.putWalls[0] && A.pos.putWalls[0].k;
    const posG = A.gam.regime === "positive", negG = A.gam.regime === "negative", transG = A.gam.regime === "transition";
    const cands = [];
    const add = (o) => cands.push(o);

    // short strikes go just beyond the strongest level in a zone measured in expected moves:
    // close enough to collect real premium, behind a level the market has to break first
    const zone = (dir, lo, hi) => {
      const list = (dir > 0 ? A.lv.resistance : A.lv.support).concat(A.lv.all).filter((l) => dir * (l.p - S) >= lo * A.move && dir * (l.p - S) <= hi * A.move);
      return list.length ? list.reduce((a, b) => (b.score > a.score ? b : a)) : null;
    };
    const zc = zone(1, 0.6, 1.5), zp = zone(-1, 0.6, 1.5);
    const outCall = snap(A, zc ? zc.p + 0.2 * A.step : S + A.move, 1);
    const outPut = snap(A, zp ? zp.p - 0.2 * A.step : S - A.move, -1);

    // 1. range / pin: iron condor around the walls (positive gamma, premium rich enough, not spiking)
    add({ id: "condor", name: "Iron condor", bias: "Neutral · sell premium",
      spec: [[-1, "CE", outCall], [1, "CE", outCall + W], [-1, "PE", outPut], [1, "PE", outPut - W]],
      score: [[posG, 2, "positive gamma: hedging flows damp moves, ranges hold"], [A.vrpOn, 2, "India VIX above realised vol and not spiking (the backtested selling rule)"],
        [A.trend === "range", 1, "no trend on 20/50-day averages"], [A.bias.label === "neutral", 1, "flows balanced"],
        [A.vixRank > 0.2, 1, `VIX rank ${(A.vixRank * 100).toFixed(0)}: premium worth selling`], [A.spike, -4, "VIX spiking"], [negG, -2, "negative gamma: breakouts run"], [transG, -1, "spot sitting on the gamma flip: regime can turn"]],
      stop: `Close if Nifty trades through ${Math.round(outPut + A.step)} or ${Math.round(outCall - A.step)} (one strike before a short), or the loss reaches the credit`,
      target: "Take profit at 50% of the credit, or hold to expiry if both shorts stay well out of the money",
      levels: [`Short call ${outCall} behind ${zc ? zc.src.join(" + ") + " " + Math.round(zc.p) : "one expected move"}`, `Short put ${outPut} behind ${zp ? zp.src.join(" + ") + " " + Math.round(zp.p) : "one expected move"}`] });

    // 2. expiry pin: iron butterfly at the max-gamma / max-pain strike, last two days only
    const local = A.gam.strikes.filter((x) => Math.abs(x.k - S) <= 0.5 * A.move);
    const lpin = local.length ? local.reduce((a, b) => (Math.abs(b.net) > Math.abs(a.net) ? b : a)).k : A.atm;
    const pinK = round(Math.abs(lpin - A.pos.maxPain) <= 2 * A.step ? (lpin + A.pos.maxPain) / 2 : lpin, A.step);
    add({ id: "fly", name: "Iron butterfly at the pin", bias: "Neutral · expiry pin",
      spec: [[-1, "CE", pinK], [-1, "PE", pinK], [1, "CE", pinK + W], [1, "PE", pinK - W]],
      score: [[A.days <= 2.2, 2, `${A.days.toFixed(1)} days to expiry: pinning is strongest at expiry`], [posG, 2, "positive gamma pins price near large-gamma strikes"],
        [Math.abs(pinK - S) <= 1.5 * A.step, 1, `spot within ${Math.round(Math.abs(pinK - S))} pts of the pin`], [Math.abs(A.pos.maxPain - pinK) <= 2 * A.step, 1, `max pain ${A.pos.maxPain} agrees`],
        [A.days > 3, -3, "too far from expiry for a pin trade"], [A.spike || negG, -3, "unstable regime"], [transG, -1, "spot sitting on the gamma flip"]],
      stop: `Close if Nifty moves ${Math.round(0.6 * W)} pts from ${pinK}`, target: "Take 30–40% of the credit; do not hold through the last hour",
      levels: [`Max gamma strike ${A.gam.pin}, max pain ${A.pos.maxPain}`] });

    // 3. bullish credit: bull put spread below support
    const bz = zone(-1, 0.3, 1.2), bpK = snap(A, bz ? bz.p - 0.2 * A.step : S - 0.7 * A.move, -1);
    add({ id: "bps", name: "Bull put spread", bias: "Bullish · sell premium",
      spec: [[-1, "PE", bpK], [1, "PE", bpK - W]],
      score: [[A.bias.label === "bullish", 2, "bullish lean: " + A.bias.why.join(", ")], [A.pos.flow === "put writing", 1, "put writers adding near the money"],
        [posG, 1, "positive gamma limits downside follow-through"], [A.vrpOn, 1, "selling rule on"], [!!bz && bz.score >= 3, 1, `short strike behind support ${bz ? Math.round(bz.p) : ""} (${bz ? bz.src.join(", ") : ""})`],
        [A.bias.label === "bearish", -3, "bearish lean"], [A.spike, -3, "VIX spiking"]],
      stop: `Exit if Nifty closes below ${Math.round(bz ? bz.p : bpK + A.step)}`, target: "Take 50–60% of the credit",
      levels: [`Short put ${bpK} behind ${bz ? bz.src.join(" + ") + " " + Math.round(bz.p) : "0.7 expected moves"}`] });

    // 4. bearish credit: bear call spread above resistance
    const rz = zone(1, 0.3, 1.2), bcK = snap(A, rz ? rz.p + 0.2 * A.step : S + 0.7 * A.move, 1);
    add({ id: "bcs", name: "Bear call spread", bias: "Bearish · sell premium",
      spec: [[-1, "CE", bcK], [1, "CE", bcK + W]],
      score: [[A.bias.label === "bearish", 2, "bearish lean: " + A.bias.why.join(", ")], [A.pos.flow === "call writing", 1, "call writers adding near the money"],
        [posG, 1, "positive gamma caps rallies near walls"], [A.vrpOn, 1, "selling rule on"], [!!rz && rz.score >= 3, 1, `short strike behind resistance ${rz ? Math.round(rz.p) : ""} (${rz ? rz.src.join(", ") : ""})`],
        [A.bias.label === "bullish", -3, "bullish lean"], [A.spike, -3, "VIX spiking"]],
      stop: `Exit if Nifty closes above ${Math.round(rz ? rz.p : bcK - A.step)}`, target: "Take 50–60% of the credit",
      levels: [`Short call ${bcK} behind ${rz ? rz.src.join(" + ") + " " + Math.round(rz.p) : "0.7 expected moves"}`] });

    // 5. trend in negative gamma: debit spreads toward the next level
    const upT = snap(A, res ? Math.max(res.p, A.atm + A.step * 2) : A.atm + W, 1), dnT = snap(A, sup ? Math.min(sup.p, A.atm - A.step * 2) : A.atm - W, -1);
    add({ id: "bcall", name: "Bull call spread", bias: "Bullish · buy direction",
      spec: [[1, "CE", A.atm], [-1, "CE", upT]],
      score: [[A.bias.label === "bullish", 2, "bullish lean: " + A.bias.why.join(", ")], [negG, 2, "negative gamma: moves extend, buying direction pays"],
        [A.vixRank < 0.35 || !A.vrpOn, 1, "options not expensive"], [A.trend === "up", 1, "uptrend"], [A.bias.label !== "bullish", -3, "no bullish lean"]],
      stop: `Exit if Nifty closes below ${stopBelow}${sup ? ` (under support ${Math.round(sup.p)}: ${sup.src.slice(0, 3).join(", ")})` : ""}, or the spread loses half its value`, target: `Nifty at ${upT} (next resistance)`,
      levels: [`Target ${upT}: ${res ? res.src.join(", ") : "next strike cluster"}`] });
    add({ id: "bput", name: "Bear put spread", bias: "Bearish · buy direction",
      spec: [[1, "PE", A.atm], [-1, "PE", dnT]],
      score: [[A.bias.label === "bearish", 2, "bearish lean: " + A.bias.why.join(", ")], [negG, 2, "negative gamma: selling begets selling"],
        [A.vixRank < 0.35 || !A.vrpOn, 1, "options not expensive"], [A.trend === "down", 1, "downtrend"], [A.bias.label !== "bearish", -3, "no bearish lean"]],
      stop: `Exit if Nifty closes above ${stopAbove}${res ? ` (over resistance ${Math.round(res.p)}: ${res.src.slice(0, 3).join(", ")})` : ""}, or the spread loses half its value`, target: `Nifty at ${dnT} (next support)`,
      levels: [`Target ${dnT}: ${sup ? sup.src.join(", ") : "next strike cluster"}`] });

    // 6. long volatility: negative gamma, cheap options, no direction
    add({ id: "straddle", name: "Long straddle", bias: "Neutral · buy volatility",
      spec: [[1, "CE", A.atm], [1, "PE", A.atm]],
      score: [[negG, 2, "negative gamma: dealer hedging amplifies moves"], [transG, 1, "spot on the gamma flip: a break either way can accelerate"], [!A.vrpOn || A.vix / 100 < A.rv10, 2, "implied vol at or below realised"],
        [A.vixRank < 0.2, 1, "VIX near a one-year low"], [A.bias.label === "neutral", 1, "no clear direction"], [posG, -2, "positive gamma pins price"], [A.days < 1, -2, "too little time left"]],
      stop: "Exit if the straddle loses 35% of its cost", target: `A move past ${Math.round(A.atm - A.straddle)} / ${Math.round(A.atm + A.straddle)} (the breakevens)`,
      levels: [`Breakevens ${Math.round(A.atm - A.straddle)} / ${Math.round(A.atm + A.straddle)}`] });

    // score, price, size, stress-test
    const out = [];
    for (const c of cands) {
      if (!c.spec.every(([, , k]) => has(A, k))) continue;
      const pts = c.score.filter(([on]) => on), score = sum(pts.map(([, w]) => w));
      const legs = priceLegs(A, c.spec);
      const stats = QL.strategyStats(legs, A.Sx, A.T, R, A.ivAtm, Q, A.lot);
      const greeks = QL.strategyGreeks(legs, A.Sx, A.T, R, A.ivAtm, Q, A.lot);
      const maxLoss = Number.isFinite(stats.maxLoss) ? -stats.maxLoss : Infinity;
      // lots within the risk budget; one lot is allowed up to twice the budget, and flagged
      let lots = Number.isFinite(maxLoss) && maxLoss > 0 ? Math.floor(budget / maxLoss) : 0;
      const over = lots === 0 && Number.isFinite(maxLoss) && maxLoss <= 2 * budget;
      if (over) lots = 1;
      const mc = mcRisk(legs, A.Sx, A.T, A.ivAtm, ctx.daily.c, A.lot);
      const credit = stats.netPremium > 0;
      const rr = Number.isFinite(stats.maxProfit) && Number.isFinite(maxLoss) && maxLoss > 0 ? stats.maxProfit / maxLoss : null;
      // quality gates: enough edge per unit of risk, liquid strikes
      let q = score;
      if (credit && rr !== null && rr < 0.18) { q -= 2; pts.push([true, -2, "credit too small for the risk"]); }
      if (!legs.every((l) => l.liquid)) { q -= 1; pts.push([true, -1, "a strike has little trading"]); }
      if (mc.mean < 0 && credit) { q -= 1; pts.push([true, -1, "Monte Carlo expectancy negative"]); }
      out.push({ id: c.id, name: c.name, bias: c.bias, legs, stats, greeks, mc, lots, overBudget: over, riskPct: lots ? lots * maxLoss / cap : maxLoss / cap, maxLoss, rr, score: q,
        reasons: pts.filter(([, w]) => w > 0).map(([, , t]) => t), against: pts.filter(([, w]) => w < 0).map(([, , t]) => t),
        stop: c.stop, target: c.target, levels: c.levels, expiry: A.expiry });
    }
    out.sort((a, b) => b.score - a.score || b.mc.mean - a.mc.mean);
    const picks = [];
    for (const o of out) {
      if (o.score < 4 || picks.length >= 2) continue;
      if (picks.some((p) => p.bias.split(" · ")[0] !== o.bias.split(" · ")[0] && p.bias.split(" · ")[0] !== "Neutral" && o.bias.split(" · ")[0] !== "Neutral")) continue; // no opposite directions
      if (picks.some((p) => p.id === "condor" && o.id === "fly" || p.id === "fly" && o.id === "condor")) continue;
      picks.push(o);
    }
    return { picks, considered: out, budget };
  }

  /* ---------------- demo chain (no live data): model OI, clearly labelled ---------------- */
  function demoChain({ S, expiries, ivFn, t = Date.now(), lot = 65 }) {
    const rows = [];
    expiries.forEach((e, j) => {
      const T = yearsTo(e, t), scale = j === 0 ? 1 : 0.55 / j;
      for (let k = round(S * 0.92, 50); k <= S * 1.08; k += 50) {
        const z = Math.log(k / S) / (0.14 * Math.sqrt(Math.max(T, 2 / 365)));
        const roundness = k % 500 === 0 ? 2.2 : k % 100 === 0 ? 1.4 : 0.8;
        const base = 90000 * scale * roundness;
        const cOI = base * Math.exp(-0.5 * ((z - 0.9) / 0.9) ** 2), pOI = base * 1.1 * Math.exp(-0.5 * ((z + 0.9) / 0.9) ** 2);
        const iv = ivFn(k, T);
        const cp = QL.bsPrice(S, k, T, R, iv, "call", Q), pp = QL.bsPrice(S, k, T, R, iv, "put", Q);
        const side = (oi, p) => ({ oi: Math.round(oi), chOi: Math.round(oi * 0.08), vol: Math.round(oi * 3), iv: iv * 100, ltp: +p.toFixed(2), bid: +(p * 0.995).toFixed(2), ask: +(p * 1.005).toFixed(2) });
        rows.push({ k, e, ce: side(cOI, cp), pe: side(pOI, pp) });
      }
    });
    return { symbol: "NIFTY", source: "demo model", time: new Date(t).toISOString(), spot: S, expiries, rows, oiUnit: "contracts", demo: true };
  }

  const api = { analyse, impliedSpot, positioning, maxPain, gamma, profile, levels, cluster, mcRisk, ivCurve, strikesFor, demoChain, yearsTo, mid };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.PEDesk = api;
})(typeof globalThis !== "undefined" ? globalThis : this);
