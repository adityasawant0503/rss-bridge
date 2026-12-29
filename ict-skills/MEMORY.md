# Memory: ICT trading research

Read this first when picking the work back up. Last updated 12 Nov 2026.

## Current mode (12 Nov 2026): paper trading and research only

- **Name (9 Dec 2026):** Aditya calls the assistant **Jane** ("hey Jane, ...").

- **No real-money trading.** On 12 Nov 2026 Aditya decided to stop trading with real money, to work on
  trading psychology, and to use paper trading to look for an edge. Don't suggest going live, real-money
  sizing or a go-live date. If Aditya asks to trade real money, remind them of this decision first.
- **Daily (weekdays):** the "Morning Fade plan" scheduled task (10:05 IST) runs, from the repo root with
  `ICT_DIR=<repo>/ict` (the engine reads `ict/` relative to the working folder), `optbt.py today SENSEX`
  and `NIFTY`, pushes the paper plan and runs `optbt.py archive`. Aditya sends chart screenshots at 10:15
  and at the close; Claude reads the levels off them and logs paper trades with `mmxm.py journal`
  (git-ignored `ict/journal.jsonl`), tagging rule breaks and feelings.
  **Discipline count (Aditya, 16 Dec 2026):** every real-money row gets `discipline.breaks` from
  `no_stop_order`, `held_past_stop` (stop discipline) and `off_plan` (system discipline); count them in each
  Friday summary and the 18 Dec review (definitions in `ict/research/notes.md`; counts stay out of this repo).
  **Real-money lessons (Aditya, 21 Dec 2026):** after a real-money loss he couldn't bring himself to book (held
  past the stop and carried for days), he asked for the takeaways and his state of mind to be kept. They are in
  the private, backed-up `ict/research/real-money-lessons.md` (totals only, no names). Read it whenever he talks
  about a real-money trade, and with the discipline counts each Friday. Add to it rather than rewrite it.
  **Entry convention (Aditya, 2 Dec 2026):** log the entry Aditya marks on the chart (e.g. a line on the 10:15
  candle) and the stop/target he actually trades (usually the pushed levels), not a pixel-read candle open.
  Don't close a trade he says is still open. After his 10:15 screenshot, reply at once with the levels computed from his real
  entry (stop -20%, target +40%, add +15%, average stop); the 10:05 push uses the model's premium, which can be
  10%+ off. If a price on a screenshot is unclear, ask him to confirm it instead of estimating.
- **Morning Fade** (`ict-india/optbt.py`): fade the last 5 sessions' move with an at-the-money weekly
  option at least 4 days from expiry, bought at 10:15; stop -20%, target +40%; pyramid one extra lot at
  +15% and move the stop for both to their average; max 2 lots; out by the close; one trade a day.
  The model prices options with Black-Scholes from India VIX, so real premiums must be checked.
- **Intraday archive:** `optbt.py archive` merges every 5m (Yahoo serves 60 days) and 1m (7 days) bar for
  Nifty, Sensex, Bank Nifty and India VIX into `ict/market/archive/`, in the format
  `mmxm.py backtest --file` reads. Started 12 Nov 2026 with 5m data from 17 Aug 2026.
- **Research:** (1) paper-test the Morning Fade and compare real premiums with the model.
  (2) **Morning sweep-and-reclaim** (`ict-india/sweep.py`), written from Aditya's Nifty shorts of 11 and
  13 Nov: sweep of the opening range (09:15-09:30) or the previous day's high/low, a 5m close back inside
  within 30 minutes (entries 09:30-11:00), stop at the sweep extreme plus 0 / 0.05% / 0.10%, target 2R,
  out at 15:10. Rules and the pass bar were fixed before testing (13 Nov). On Aug-Oct data only the
  opening-range version without a buffer passed, on 2 of 3 indices, and its Nifty stops are often 10-20
  points (maybe too tight for options). All six versions are forward-tested from 16 Nov: the 10:05 task
  runs `sweep.py score` (log in `ict/research/`, git-ignored) and on Fridays `sweep.py summary`. Decide
  after 2-3 months; don't tune the rules in between. (The strict 2022 model finds about one setup in 60
  days.) (3) Later: check whether fade days that also show a sweep are the bigger days.
  (4) **Variants side by side** (`ict-india/variants.py`, 17 Nov 2026), from patterns in Aditya's own
  trades. In 2025 (260 index-option round trips), trades with the opening gap made money (PF 2.65), while
  trades against the gap or on flat opens lost on most days. The early-morning edge (before 10:00, +4.6L)
  rests on 20 Oct 2025 alone; without the best 2 days it is negative. Three versions: `fade` (no
  pyramid), `fade-gap` (fade only when the gap of at least 0.1% agrees), `gap` (follow the gap). Each is
  scored per day with the model at 10:15 and with real bhavcopy prices bought at the open (the open is noisy:
  the real column isn't the 10:15 trade). None met the bar set before the test. Out-by-11:15 versions were
  worse and dropped. Forward from 18 Nov: the 10:05 task runs `variants.py today` and `score`, and
  `summary` on Fridays. The paper trade stays the Morning Fade with the pyramid.
  (5) **What the 17-20 Nov research found:** at the index level the 5-day fade is about +4 bp a day (not
  significant) and smaller than option decay; negative-RR exits, liquidity raids (10 years, daily and hourly),
  opening-flush reversals, OI walls and 149 combined morning rules showed no intraday edge that held in both
  halves of the data. The consistent effect is multi-day trend: buying strength beats drift, and trend filters
  halve drawdowns. Aditya wants high-accuracy, negative-RR trading; any such idea must beat the blind-direction /
  same-distance baseline after costs before it counts.
  (6) **Momentum paper portfolio** (`ict-india/momentum.py`, from 30 Nov 2026): each month-end, the 10 Nifty 50
  stocks with the best 12-month return excluding the latest month, equal weight; cash (6%/yr) when Nifty is below
  its 200-day average. Backtest Dec 2017 - Nov 2026 on today's members (survivorship-biased): +21.2%/yr, worst
  fall -15%, vs Nifty +10.7%, -29%; +2.6%/yr over the same list's equal weight in both halves. Tax not modelled.
  The 10:05 task runs `momentum.py rebalance`, which acts only on the first run after a month-end. Update
  `MEMBERS` when NSE changes the Nifty 50 (March, September). Paper only, like everything else.
  (7) **All versions side by side** (`ict-india/versions.py`, rules fixed 25 Nov 2026): each finished day, for
  Nifty and Sensex, the fade's option is priced along the 5m index bars with an IV fitted to the contract's real
  bhavcopy open and close (kept inside the real high/low), and 12 versions are scored in rupees: V1 the current
  pyramid (stop to average), V2 pyramid keeping -20%, V3 1 lot -20/+40, V4 +15% target, V5 pyramid with a +25%
  trail after +40%, V6 1 lot with the trail, V7 1 lot to the close, V8 one strike ITM, E1 fade-gap, E2 gap,
  E3 turn-short, E4 fade only when PulsEdge agrees. Backfill Aug 24 - Nov 23 is context; the forward record from
  26 Nov counts. Review 18 Dec, then keep refining into Jan; real money only after a version shows a real edge.
  The modelled path is smoother than real 1m option prices, so it undercounts quick touches (V4 and stops).
  (8) **Liquidity models** (`ict-india/liquidity.py`, rules fixed 26 Nov 2026, forward from 27 Nov), from Aditya's
  read of 26 Nov (Nifty swept the opening-range low, closed back through the drop's FVGs, held the pullback, ran)
  and the Wyckoff spring. Intraday: sweep of the opening-range or previous-day level -> a close through a
  bearish FVG within 12 bars (IFVG) -> first retest of the IFVG top fills, stop at the sweep extreme, 2R, out at
  15:10; 5m/3m/1m x or/pd, both directions. Added 27 Nov from Aditya's own rules: "close" (enter on the inversion
  candle's close) and "tap" (only if the next candle taps the IFVG top), both targeting the previous swing high with
  the stop to break-even at +1R: 18 intraday versions in all. Backtests (fixed before running) hover around 0R net
  for retest and close, and below 0 for tap except 1m; no edge on its own; on 26 Nov itself the 5m rule missed the morning long (the pullback stopped 5 points short of
  the IFVG) and caught the 11:10 short instead. Multi-day: spring-20/60 (close back above a swept 20/60-session
  low, hold 10 sessions) and upthrust-20 (range <= 6%); one hold at a time. 10 years: worked in 2022-26, not in
  2017-21. The 10:05 task runs `liquidity.py score` daily and `summary` on Fridays. Don't tune the rules.
  Added 3 Dec (Aditya's discretionary real trade that day): **bias + discount** versions `disc-half/pdl-touch/reclaim`
  (fade bias; price against it into the previous day's discount/premium; trade back toward EQ / the previous high;
  news days skipped), forward from 4 Dec. Backtest ~0R at best (reclaim), touch entries lose.
  Added 15 Dec (from Aditya's chart box that day): **disc-box** (higher low inside the discount, stop the previous
  low, target the previous range's 75% level, out 15:15), fixed at 13:15 IST before the first run, forward from
  16 Dec. 5m Aug-Dec about +0.45R on ~36 trades, but from Nov only about +0.1R: small samples, tracked.
  Plus **disc-box-half** (Aditya asked the same day; fixed 13:25 IST before its first run): half at the 75% target,
  half with the stop moved to entry and the previous high as target. Backtest about +0.07R a trade better.
  And **disc-box-run / disc-box-add** (his 2025 habit: book a partial, trail a runner on the last 15 minutes' low,
  optionally add once above the previous high; fixed 13:30 IST before the first run). Backtest: run +0.46R, add
  +0.46R vs half +0.51R and plain +0.44R; the runner wins the big trend days but gives back on ordinary ones.
- **PulsEdge link-up (13 Nov 2026):** Aditya keeps the PulsEdge terminal (their own repo
  `adityasawant0503/pulsedge`, public; GitHub Pages) open next to this chat. A "PulsEdge check before the
  plan" scheduled task (09:50 IST, weekdays) pushes its pre-market sentiment; `ict-india/pulse.py` reads
  `pulsedge/data/premarket.json` from a read-only clone and the 10:05 task logs it next to the fade's
  direction (`ict/research/premarket-log.jsonl`) to test later whether agreement days are better. It
  never changes the plan. Aditya's terminal links carry an owner pass: never store or repeat them.
  **Stale panels (14 Dec):** PulsEdge's bot keeps itself going by booking its next run (a `next` job that
  waits up to 5h40m), so after Friday night and over weekends it depends on GitHub cron, which for this
  repo can skip days (no scheduled run at all from Sat 12 Dec 12:18 IST through Mon 14 Dec noon). A waiting job
  can also die ("hosted runner lost communication", Fri 11 Dec 01:00 relay), which left Friday's 10:05 log
  with the 01:00 IST write. Since then `pulse.py` treats anything written before 08:15 IST as NOT TODAY'S
  and never logs it. When the panel is stale, check the repo's Actions runs (`gh api .../actions/runs`);
  restarting is "Run workflow" on "PulsEdge news" (master), which is Aditya's call, not ours.
- **Backup (14 Nov 2026):** `ict-india/backup.py push` mirrors `ict/journal.jsonl`, `config-india.json`,
  `research/` and `market/archive/` into Aditya's private repo `adityasawant0503/ict-research` (clone at
  `/home/user/ict-research`); the 10:05 task runs it daily. On a fresh machine run
  `backup.py restore` before anything else. `ict/dhan-2025/` and `ict/pdf/` are never backed up.
  Another session (Aditya's options desk, from 3 Dec) also pushes to that repo (`desk/`, and sections in
  `research/notes.md`). Since 4 Dec `backup.py push` fetches and merges first and copies sections it added into the
  local notes, so neither side overwrites the other.
- **Reminders on the phone (16 Nov 2026):** Aditya wants every Claude reminder on their iPhone, not just as
  Claude app pushes. The phone's Reminders app can't be reached from here, so they get an .ics calendar
  file (alerts in the iPhone Calendar app). Whenever a scheduled task is added, changed or paused, send
  an updated `claude-reminders.ics` covering all active tasks. The Torrent options reminders were left
  out pending Aditya's decision to keep or pause them (they conflict with the paper-only decision).
- Results, P&L and anything derived from the statements stay out of this repo.

## Aditya's background

- Aditya Sawant trades Indian index derivatives (Bank Nifty, Nifty, Sensex, Bankex) through **Dhan**.
- About three years ago Aditya studied ICT's YouTube mentorships, mainly the **2022 Mentorship (MMXM)**, plus
  Justin Werlein on psychology and Ali Khan's "ICT Bible". Their handwritten notes (15 pages) are
  transcribed in [`NOTES.md`](NOTES.md).
- Their live-journal pages name their own failure modes: anxiety, not breathing, not booking profits
  at highs, adding quantity while in a loss, entering with all profits, holding against bias, waiting
  for expiry, trading for others.
- Aditya also runs PulsEdge (Indian market news/signals) in this same repo. That project is separate from this one.
- Quant Lab business context (goals, buyers, time, SEBI path, 6-month targets; from a Q&A on 29 Dec 2026) is private: read the "Business context" section of `ict/research/business-plan.md` before planning Quant Lab work.
- Working style: likes visual explanations (infographics) and plain language. They're happy for Claude
  to pick sensible defaults ("do what is best") and explain them afterwards.

## What exists

| Thing | Where |
|---|---|
| Two Claude skills: `ict-india/`, `ict-us-futures/` | branch `claude/relaxed-heisenberg-becpg7` of `adityasawant0503/rss-bridge`, folder `ict-skills/` (not merged to master) |
| Shared engine `mmxm.py` (levels, bias, check/watch, backtest, size, gate, journal) | identical copy in each skill folder, with a test that keeps them in sync |
| Line-by-line transcription of the notebook, plus where the notes conflict | `NOTES.md` |
| 30 offline tests on hand-built sessions | `tests/test_mmxm.py`, run `python3 -m unittest discover -s ict-skills/tests` |
| Infographic "MMXM Playbook" (private to Aditya) | https://claude.ai/artifact/KkvzwqyKSmzxB4qSWxwMMS |
| Personal state (bias, plans, journal) | `ict/`, git-ignored |
| "Quant Lab Live Desk" dashboard (private Data artifact, 10 Dec 2026): next plan, every strategy's record vs the capital bar, fade-version equity, trade log, and an "Add a strategy" form | https://claude.ai/artifact/8pQTeCeaW3qdJuoroaZgEx. Data: `dashboard.py export` → `ict/dashboard/desk.json`, uploaded as an asset; the 10:05 task (step 7b) refreshes it. Ideas saved on the page land in its store at `data/strategies/ideas` (status "new" until backtested). Page source copy: `ict/dashboard/index.html` |
| Selling-side research tools (29 Dec 2026): `backfill.py` (runs the unchanged sweep/IFVG/disc engines on archive days before each forward start → `ict/research/backfill.jsonl`), `sigopt.py` (prices the five forward-bar index signals as at-the-money option trades in rupees after costs → `ict/research/sigopt.jsonl`, forward from 30 Dec), `factsheet.py` (one factsheet per strategy with the bar checks and a 1,000-resample luck check), `report.py` (a 3-page research report PDF per lead strategy → `ict/research/reports/`, linked from the factsheets; not backed up, rebuilt daily) | `ict-skills/ict-india/`; tests in `tests/test_factsheet.py` and `tests/test_sigopt.py`. The 10:05 task runs `sigopt.py build` after the scoring and `report.py build` before `dashboard.py export` |
| Store and Telegram deployments (29 Dec 2026): `catalogue.py` (buyer-facing names and plain descriptions; research codes and rules never leave Quant Lab; Store keys like `sextant-5`), `alerts.py` (paper deployments in `ict/research/deployments.json`; `compose` writes welcome / 10:15 plan / result / Friday messages to `ict/research/telegram-outbox.jsonl`; each deployment has a licence code printed on every message and hidden in it as zero-width characters, `read_fingerprint` recovers it; plan levels follow each fade version's exits, checked against `versions.run_exit`), `tgsend.py` (posts with Telegram's protect_content on), `brand.py` (PulsEdge colours, Anek Latin, the Quant Lab mark) | `ict-skills/ict-india/`; tests in `tests/test_alerts.py`. Sending runs in the private repo: `.github/workflows/telegram.yml` in ict-research sends the outbox lines each backup push adds, dormant until Aditya adds the Actions secrets TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID (api.telegram.org isn't reachable from this session, and the bot token sits in the URL path, so the proxy can't inject it). First deployment: Sextant 5 (V5 pyramid-trail), paper, from 29 Dec. The Quant Lab's Store tab saves deploy/stop requests in its db collection `deploy`; the 10:05 task turns them into `alerts.py deploy|stop <key> --by web` and marks them done |
| Gamma read (29 Dec 2026, Aditya: "use these principles" with ASND's public guide "The 3-Step Read: how to read gamma exposure"): `gex.py`. All three checks or nothing: (1) unreached calls vs puts gamma exposure 2:1 or more (calls above the day's high so far, puts below its low; GEX = Black-Scholes gamma x open interest, each strike's vol implied from its previous close), (2) a 5m close through the key level the same way (gex-or: 09:15-09:30 range; gex-pd: yesterday's high/low; breaks to 13:00), (3) target the biggest unreached strike on that side; stop at the break bar's other end, out at 15:10. Open interest is the previous day's closing figure from the NSE/BSE daily files (India has no free live OI per strike). Also `V5 gamma-skip`: V5 pyramid-trail with no trade when the 10:15 read is against the fade (found on the first run's backfill, so only its forward test counts). `gex.py today` prints the morning read (put support, call resistance) | `ict-skills/ict-india/gex.py`, tests `tests/test_gex.py`; log `ict/research/gex.jsonl` (rebuilt by `gex.py build`, after `versions.py score`); rules fixed before the first run, forward from 30 Dec 2026; Store name Gnomon (gnomon-1 = gex-or, gnomon-2 = gex-pd); results only in the private log and notes |
| "Quant Lab" (renamed from "Nifty Quant Lab" on 29 Dec 2026 and rebuilt as a commercial product in the PulsEdge design system: overview, free tools, research studies, a "Strategies" tab whose rows open a factsheet per strategy at `#fs-<id>` (added 29 Dec: key figures, equity and drawdown, the capital bar as checks, monthly, by index, rules, scoring method, risks), and a Plans page with draft tiers Free / Lab Rs 499 a month or Rs 3,999 a year / Desk after SEBI registration; restyled on 29 Dec 2026 in PulsEdge's new design (one blue #2b10ff, black, greys; Anek Latin wide/normal/narrow; the Quant Lab mark of three cube columns, `brand.py`) and given a "Store" tab: catalogue cards by buyer-facing name, a deploy form (Telegram now; broker auto-trade, Signals and Auto-trade plans shown but off until registration and empanelment), and My deployments with the paper record since deploy and the Telegram messages; the page declares db for the deploy requests) | https://claude.ai/artifact/8NTssThZwDwuYki63hnQFu. The Strategies view and factsheets read its published `data/desk.json`, which is `ict/dashboard/quantlab-desk.json`: the copy `dashboard.py export` writes with paper trades only, no live plan, plus `factsheets` from `factsheet.py` (no real-money rows, because the Quant Lab can be shared by link and sold). The 10:05 task (step 7b) republishes only that file and the report PDFs (`reports/<id>.pdf`); it never changes the page. Page source copy: `ict/dashboard/quantlab-index.html` |

Before this work, we reviewed `github.com/Jakeschincariol/day-trader-skill`: 11 MIT-licensed day-trading
skills for US stocks, a read-only check found no risky code, and it isn't ICT. It was used as a
structural reference only.

## Decisions (and why)

- **Quant Lab goes commercial (Aditya, 29 Dec 2026):** sell the tools and research (option 1) plus the daily research notes (option 3), maybe folded into PulsEdge later. The daily notes are buy/sell calls, so they wait for SEBI Research Analyst registration and for a strategy that clears the capital bar; until then no live plan goes on the Quant Lab, and its pages carry the not-registered and F&O risk disclosures. "Nifty" and "Sensex" stay out of the product name (index owners' trademarks).
- **Gamma read rules are fixed (29 Dec 2026).** Written into `gex.py`'s docstring before the first run and not tuned after it; the only addition after seeing results is V5 gamma-skip, kept as its own version with its own forward test (V5's rules don't change). Don't add more filters found on the same backfill.
- **Strategy protection, names and pricing (Aditya, 29 Dec 2026): "we do not want to give away the strategy itself".** Sell outputs, never logic: buyer-facing text uses catalogue names only (working names, theme "instruments": Sextant, Quadrant, Quadrant Options, Octant, Astrolabe; until Aditya picks and an IP India trademark search clears them), no rules, no research codes, no quoted returns on the Store (SEBI). Sharing happens through referrals (credit, not cash, until a compliance adviser confirms the RA rules). Proposed prices: Paper free; Signals ₹999 a month or ₹9,990 a year per strategy; Auto-trade ₹1,999 a month after empanelment. Model to copy: smallcase-style research house selling black-box strategies through broker algo marketplaces (IIFL, 5paisa, AlgoTest RA Algos). Research and sources: `ict/research/us-algo-sales.md` section 6 (private).
- **Selling the strategies as algos (Aditya, 29 Dec 2026): "make a business out of it".** The plan is in `ict/research/business-plan.md` (private). In short: no strategy has cleared the capital bar, so nothing is sold yet. Selling a black-box algo needs SEBI RA registration plus a research report per algo; any algo sold to retail needs exchange algo-provider empanelment through a broker. Brokers and their algo partners may not quote past or expected algo returns (SEBI, Sep 2022). Unregistered education can't use market prices from the last 3 months, so the Quant Lab stays owner-only until registration. The factsheets are the firm's tear sheets and the base for the per-algo research report. Open decisions for Aditya: register as an individual or a company, and a public 3-month-lag version or not. Black or white box is settled by his 29 Dec ask that buyers must not be able to copy the strategy: black box (signals or broker-hosted execution, rules never handed over). Backfills and rupee versions were approved ("go ahead and build as much as you want") and built the same day. **Finding (29 Dec): every intraday index signal that met the forward bar in risk units loses money once traded as an option or future after retail costs** (stops are a few index points, so costs are 0.3-0.74R a trade). The risk-unit scores are gross of costs, so don't present them as a sellable edge; any cost-aware fix is a new, separately tested version, never a change to a tested rule.
- **Two markets only for now:** Indian indices and US index futures (Aditya's choice, 26 Oct 2026).
- **Indian killzones are an adaptation, not ICT's:** the 09:15–09:30 opening range is the Judas window
  (no trades), AM 09:30–11:00, lunch off, PM 13:15–14:45, flat by 15:15. These need backtesting.
- **US killzones:** NY AM 08:30–11:00 and PM 13:30–15:00 ET, from the notes. In IST that's
  18:00–20:30 in summer and 19:00–21:30 in winter.
- **Where the notes conflict, the defaults are:**
  - the nearer of two FVGs (`fvg_pick`)
  - stop above the swept high (`stop_mode: swing`)
  - wait 2 confirmation candles (`entry_mode: confirm`)
  - the dealing-range filter blocks the wrong side of 50% and only warns inside 0.25–0.75 (`dr_filter: half`)
  - 0.5% risk until Aditya marks themselves profitable, then 1%
- **Sizing:** EP-41's "x / 5" is the MES point value. In general, contracts = RPT ÷ (stop × point value).
  India uses lots, and options via delta.
- **The gate blocks adding to an open position unless its stop is at break-even.** This comes straight
  from the journal ("added quantity", "holding in loss").

## Known gaps

- **Market data:** Yahoo works from the `rss-bridge` cloud environment (`mmxm.YAHOO_UA = "Mozilla/5.0"`;
  a full browser user agent gets HTTP 429). Yahoo only keeps about 60 days of 5m bars, so the archive
  above has to grow day by day to reach the 6 months the notes ask for.
- **Expiry holidays (fixed 17 Nov 2026):** `optbt.weekly_expiry` moves an expiry that falls on a holiday to
  the trading day before, using `pulsedge/data/calendar.json`. The plan printed NIFTY 24 NOV on 17 Nov, but
  that day is a holiday and the real contract is 23 NOV. The calendar only lists 2026: add NSE's 2027 list
  in December, or plans from January will ignore holidays again. Backtests before 2026 ignore holidays.
- Lot sizes in `ict-india/profile.json` (NIFTY 65, BANKNIFTY 30, SENSEX 20) came from memory of the
  January 2026 revision and need checking against Dhan.
- **Moving to its own repo is blocked.** Creating a GitHub repo from the session failed with a 403. Waiting for
  Aditya to create an empty private repo (suggested name `ict-mmxm-skills`). Then push `ict-skills/` there
  and remove it from the rss-bridge branch.
- PulsEdge has an open SEBI Research Analyst wording question (see `pulsedge/ROADMAP.md`). Don't publish
  these setups as calls there until it's settled.

## Next: Dhan 2025 trade review

- **Waiting on:** Aditya's Dhan trade book and contract notes for **June, August, September, October and
  November 2025** (July not included).
- **What Aditya said about them (26 Oct 2026, unverified):** about **₹5–6 lakh a month**, with typical
  trading days of ₹30k–₹80k profit and about 12 losing trades in total. Aditya also mentioned "5–6
  minutes", possibly the typical holding time (to confirm). Check all of this against the data and
  don't repeat it as fact before then.
- **Source:** the statements came from a former business partner's email, not Aditya's. Keep raw files in
  the git-ignored `ict/` folder. At Aditya's request (2 Nov 2026), no names, account IDs or other personal
  details from them are kept anywhere, and no results from them go into this repo (it may be public).
  Totals live in Aditya's private Notion memory ("2025 trade review").
- **Goal:** tally every trade, find the traits that made those months work, compare them with the MMXM
  rules, then tune `ict-india` (windows, filters, sizing) to what actually worked.
- **Plan:**
  1. Parse the tradebook export (Excel/CSV). Pair buys and sells into round trips (FIFO per contract)
     and take charges from the contract notes (PDF, usually password-protected with the PAN).
  2. Work out P&L per trade, per day and per month, with win rate, average win and loss, and the largest loss.
  3. Slice the results by instrument, CE/PE or futures, direction, entry hour, weekday, expiry day or not,
     holding time, premium bucket and size.
  4. Check entries against the killzones and, where 5m index history for those dates can be
     obtained (Yahoo doesn't go back that far, so try the Dhan historical-data API or a chart export),
     against sweep → MSS → FVG.
- **Aim (29 Oct 2026):** combine the real P&L with the ICT notes into one strategy that fits Aditya, keeping
  the ICT structure as the framework.
- **Tool ready:** `ict-india/trades.py report <files>` reads Dhan Excel/CSV tradebooks. It builds round
  trips, tags them by ICT window, hour, weekday, days to expiry, instrument, CE/PE, direction and holding
  time, and replays the notes' rules on the real trades. `--bars` adds sweep/MMXM checks. It's tested on
  synthetic Dhan-style files only; the real column names are unknown until the files arrive, so the
  header detection may need a tweak.
- **Contract notes (30 Oct 2026):** Aditya worried that unlocking each password-locked note would be tedious.
  `trades.py` now unlocks and reads them in bulk (a zip plus one password, via pdftotext/pypdf). The
  easiest route is still Dhan's single tradebook Excel export for the whole period. Screenshots are only
  good for checking monthly totals, not for the trade-by-trade analysis.
- **Network:** this cloud environment blocks Yahoo, Dhan, NSE and Stooq (checked 29 Oct 2026). Aditya needs
  to allow them in the environment's network settings, or the index bars have to come as files.
- **Reminder:** a scheduled task in the original session fires on 27 Oct 2026 at 18:30 IST to ask
  Aditya for the files.
