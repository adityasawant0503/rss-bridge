// What to Wear: drawn clothes on a rail, chosen by the hourly feels-like temperature and rain where the person is.
const settingsOf = ctx => ctx.settings ?? Object.fromEntries(Object.entries(widget.settings).map(([key, s]) => [key, s.default]));
const FULL = { maxWidth: "infinity", maxHeight: "infinity" };
const GROUND = { light: "#0B4A4F", dark: "#07363A" }, INK = "#FFF3DC", SOFT = "#FFF3DCC8", TRACK = "#FFF3DC26";
const CREAM = "#FFF3DC", CORAL = "#F0705A", MUSTARD = "#F6C453", SKY = "#8CCBEA", NAVY = "#2B3F73", RED = "#DB4A3C", PINK = "#F7A6B4", LEAF = "#7DB46C", WOOD = "#C98B4E";

// DRAWING. Each garment has its own grid: w wide, h tall, 0 at the top of the hook. A layer is [path, fill] or [path, stroke, width].
const toPath = (s, w, h) => s.match(/[A-Z][^A-Z]*/g).map(c => [c[0], ...(c.slice(1).match(/-?[\d.]+/g) || []).map((v, i) => +(v / (i % 2 ? h : w)).toFixed(3))]);
const lines = (ys, x1, x2, sag = 2) => ys.map(y => `M${x1} ${y}Q50 ${y + sag * 2} ${x2} ${y}`).join("");
const dot = (x, y, r = 2) => `M${x - r} ${y}C${x - r} ${y - r * 1.33} ${x + r} ${y - r * 1.33} ${x + r} ${y}C${x + r} ${y + r * 1.33} ${x - r} ${y + r * 1.33} ${x - r} ${y}Z`;
const dots = (list, r) => list.map(([x, y]) => dot(x, y, r)).join("");
const zigzag = (y, x1, x2, step, up) => { let s = `M${x1} ${y}`; for (let x = x1 + step, i = 1; x <= x2; x += step, i++) s += `L${x} ${i % 2 ? y - up : y}`; return s; };
const SLEEVES = "M37 25C42 33 58 33 63 25L80 32C88 36 91 46 93 58L99 91L86 95L78 64L78 113C60 117 40 117 22 113L22 64L14 95L1 91L7 58C9 46 12 36 20 32Z";
const LONG = SLEEVES.replace("78 113C60 117 40 117 22 113", "82 142C62 146 38 146 18 142");
const CUFFS = "M97 82L99 91L86 95L83.500 85.500ZM3 82L1 91L14 95L16.500 85.500Z", FOLDS = "M78 64L75 82M22 64L25 82";
const PANTS = "M7 20L57 20L63 146L38 148L32 62L26 148L1 146Z";
const G = {
  coat: { name: "Coat", w: 100, h: 146, tone: RED, layers: [[LONG, RED], ["M50 33L82 142C72 145 60 145 50 145Z", "#C03A30"], [CUFFS, "#A92F28"], ["M34 23C42 30 58 30 66 23L72 40C62 50 54 46 50 42C46 46 38 50 28 40Z", CREAM], ["M36 34L39 38M44 33L46 38M56 33L54 38M64 34L61 38", "#DDBF93", 1.5],
    ["M20 84C40 88 60 88 80 84L80 93C60 97 40 97 20 93Z", "#8E2620"], ["M45 86L55 86L55 95L45 95Z", MUSTARD, 2], ["M25 106L41 108L41 113L25 111ZM75 106L59 108L59 113L75 111Z", "#8E2620"], [dots([[42, 56], [58, 56], [42, 71], [58, 71], [42, 121], [58, 121]], 3), MUSTARD], [FOLDS, "#A92F28", 1.5]] },
  raincoat: { name: "Raincoat", w: 100, h: 146, tone: MUSTARD, layers: [[LONG, "#FFCB3D"], ["M50 33L82 142C72 145 60 145 50 145Z", "#F2B726"], [CUFFS, "#E09A1B"], ["M32 27C30 14 70 14 68 27L66 41C58 50 42 50 34 41Z", "#F2B726"], ["M38 28C38 20 62 20 62 28C62 42 38 42 38 28Z", "#5B7FB8"],
    ["M50 48L50 143", "#C67F0E", 1.8], [[60, 78, 96].map(y => `M42 ${y}L58 ${y}`).join(""), CREAM, 2], [dots([[41, 60], [59, 60], [41, 78], [59, 78], [41, 96], [59, 96]], 2.8), "#A65A2A"], ["M23 104L42 106L42 114L23 112ZM77 104L58 106L58 114L77 112Z", "#E09A1B"], ["M20 134C40 138 60 138 80 134", CREAM, 2], [FOLDS, "#C67F0E", 1.5]] },
  jacket: { name: "Jacket", w: 100, h: 118, tone: LEAF, layers: [[SLEEVES, LEAF], ["M50 32L78 64L78 113C70 115 60 116 50 116Z", "#6BA15B"], [CUFFS, CORAL], ["M22 105C40 109 60 109 78 105L78 113C60 117 40 117 22 113Z", CORAL], ["M35 24C42 33 58 33 65 24L67 33C58 42 42 42 33 33Z", CORAL], ["M50 39L50 115", CREAM, 2.5],
    ["M28 82L42 78M72 82L58 78", "#40713A", 2.5], ["M58 52L72 52L72 63L58 63Z", CREAM], ["M61 57L69 57M61 60L66 60", CORAL, 1.2], [dot(50, 48, 2.5), MUSTARD], [FOLDS, "#40713A", 1.5]] },
  blazer: { name: "Blazer", w: 100, h: 118, tone: "#6C8BE0", layers: [[SLEEVES, "#4A68BE"], ["M50 80L78 64L78 113C70 115 60 116 52 116Z", "#3D58A6"], ["M38 25C42 31 58 31 62 25L50 78Z", CREAM], ["M37 24L27 42L35 45L31 50L50 82L45 52ZM63 24L73 42L65 45L69 50L50 82L55 52Z", "#6C8BE0"], ["M50 82L52 116", "#22336B", 1.8], [dots([[45, 90], [45, 102]], 2.8), MUSTARD],
    ["M24 92L39 94L39 99L24 97ZM76 92L61 94L61 99L76 97Z", "#2B3F85"], ["M60 60L64 54L67 58L71 54L73 61Z", PINK], [dots([[90, 84], [10, 84]], 1.8), MUSTARD], [FOLDS, "#22336B", 1.5]] },
  sweater: { name: "Sweater", w: 100, h: 118, tone: CORAL, layers: [[SLEEVES, CORAL], [CUFFS, "#C94C3C"], ["M22 104C40 108 60 108 78 104L78 113C60 117 40 117 22 113Z", "#C94C3C"], ["M36 24C42 33 58 33 64 24L66 31C58 40 42 40 34 31Z", "#C94C3C"], ["M23 47L77 47L77 66L23 66Z", CREAM], [zigzag(63, 24, 76, 4, 6), "#0F7C80", 2], [dots([26, 34, 42, 50, 58, 66, 74].map(x => [x, 52]), 2), RED],
    [zigzag(76, 26, 74, 4, 4), MUSTARD, 1.8], [zigzag(98, 26, 74, 4, 4), MUSTARD, 1.8], [[[32, 87], [44, 88], [56, 88], [68, 87]].map(([x, y]) => `M${x - 3} ${y - 3}L${x} ${y}L${x + 3} ${y - 3}`).join(""), CREAM, 1.6], [[30, 38, 46, 54, 62, 70].map(x => `M${x} 108L${x} 113`).join(""), "#F59A86", 1.4], [FOLDS, "#C94C3C", 1.5]] },
  longtee: { name: "Long tee", w: 100, h: 118, tone: CREAM, layers: [[SLEEVES, CREAM], [lines([48, 57, 66, 75, 84, 93, 102], 23, 77), "#35569B", 3], ["M9 52L20 56M7 62L19 66M5 72L17 76M3.500 81L15 85M91 52L80 56M93 62L81 66M95 72L83 76M96.500 81L85 85", "#35569B", 2.6], ["M36 24C42 33 58 33 64 24L66 28C58 38 42 38 34 28Z", "#35569B"], ["M66 38C69 34 74 38 69 43L66 46L63 43C58 38 63 34 66 38Z", RED], [FOLDS, "#D9BF94", 1.5]] },
  tee: { name: "T-shirt", w: 100, h: 106, tone: SKY, layers: [["M36 25C42 35 58 35 64 25L82 31L99 54L84 64L78 56L78 101C60 105 40 105 22 101L22 56L16 64L1 54L18 31Z", SKY], ["M95 49L99 54L84 64L81 59ZM5 49L1 54L16 64L19 59Z", CREAM], ["M35 25C42 35 58 35 65 25L67 29C58 40 42 40 33 29Z", CREAM], [dot(50, 68, 11), MUSTARD],
    ["M50 48L50 53M50 83L50 88M30 68L35 68M65 68L70 68M36 54L39 57M64 54L61 57M36 82L39 79M64 82L61 79", CORAL, 3], [lines([97], 23, 77), "#5AA6CC", 1.5], ["M78 56L76 72M22 56L24 72", "#5AA6CC", 1.5]] },
  shirt: { name: "Shirt", w: 100, h: 118, tone: SKY, layers: [[SLEEVES, "#A9D8F0"], [[27, 32, 37, 42, 58, 63, 68, 73].map(x => `M${x} 44L${x} 111`).join(""), "#74B3D8", 1.3], [CUFFS, CREAM], ["M46 36L54 36L54 115L46 115Z", "#D3ECF8"], [dots([[50, 48], [50, 62], [50, 76], [50, 90], [50, 104]], 1.9), NAVY], ["M37 23L50 35L40 45L31 30ZM63 23L50 35L60 45L69 30Z", CREAM], ["M60 56L73 56L73 69L66.500 73L60 69Z", "#8CC6E6"], ["M61 59L72 59", NAVY, 1.3], [FOLDS, "#5C9FC6", 1.5]] },
  party: { name: "Shirt", w: 100, h: 118, tone: PINK, layers: [[SLEEVES, "#F28BA2"], [dots([[30, 48], [38, 62], [28, 78], [38, 92], [29, 106], [70, 46], [62, 60], [72, 76], [62, 90], [71, 105], [12, 62], [88, 62], [9, 80], [91, 80]], 4), CREAM], [dots([[30, 48], [38, 62], [28, 78], [38, 92], [29, 106], [70, 46], [62, 60], [72, 76], [62, 90], [71, 105], [12, 62], [88, 62], [9, 80], [91, 80]], 1.7), MUSTARD], [CUFFS, "#C9496B"], ["M50 36L50 115", "#C9496B", 1.8], [dots([[50, 50], [50, 65], [50, 80], [50, 95]], 1.9), CREAM], ["M37 23L50 35L40 46L30 30ZM63 23L50 35L60 46L70 30Z", "#C9496B"], [FOLDS, "#C9496B", 1.5]] },
  jeans: { name: "Jeans", w: 64, h: 148, tone: "#7FA9E6", layers: [[PANTS, "#5F8FD6"], ["M32 20L57 20L63 146L38 148L32 62Z", "#5281C8"], ["M7 20L57 20L57.500 29L6.500 29Z", "#3C65A6"], ["M8 32C10 42 18 42 21 30M56 32C54 42 46 42 43 30M32 30L32 58M36 30C37 42 36 46 32 50M8 44L4 134M56 44L60 134", MUSTARD, 1.4], [dot(32, 24.5, 2.3), MUSTARD], ["M1.600 136L27 138L26 148L1 146ZM62.500 136L37 138L38 148L63 146Z", "#BCD5F5"], ["M42 88L54 87L55 100L43 101Z", CORAL], ["M42 92L54 91M43 97L55 96M46 88L47 101M50 87L51 100", CREAM, 1]] },
  chinos: { name: "Chinos", w: 64, h: 148, tone: "#E8BE82", layers: [[PANTS, "#E3B374"], ["M32 20L57 20L63 146L38 148L32 62Z", "#D6A362"], ["M7 20L57 20L57.500 29L6.500 29Z", "#8F4F2B"], ["M28 21L37 21L37 28L28 28Z", MUSTARD, 2], ["M10 32L18 44M54 32L46 44M32 30L32 58M17 50L14 140M47 50L50 140", "#A8743A", 1.5]] },
  shorts: { name: "Shorts", w: 78, h: 88, tone: MUSTARD, layers: [["M12 20L66 20L77 82L43 86L39 58L35 86L1 82Z", MUSTARD], ["M39 20L66 20L77 82L43 86L39 58Z", "#EBB23B"], ["M12 20L66 20L67.500 30L10.500 30Z", CORAL], [dots([[20, 44], [31, 56], [16, 66], [27, 74], [58, 44], [49, 56], [62, 66], [52, 74]], 3.4), CREAM], ["M34 26C30 40 34 42 33 46M44 26C48 38 44 42 46 48", CREAM, 2]] },
  scarf: { name: "Scarf", w: 48, h: 138, tone: PINK, layers: [["M24 22C40 22 45 28 45 38L46 108L27 108L25 40Z", "#E57F95"], ["M24 22C8 22 3 28 3 38L2 126L23 126L25 40C25 30 30 24 24 22Z", PINK], [[44, 64, 84, 104].map(y => `M3 ${y}L24 ${y}L24 ${y + 8}L3 ${y + 8}Z`).join(""), "#C23E57"], [[56, 76, 96].map(y => `M3 ${y}L24 ${y}`).join(""), CREAM, 2.4], [[48, 66, 84].map(y => `M27 ${y}L45.500 ${y}L45.500 ${y + 7}L27 ${y + 7}Z`).join(""), "#A93049"], ["M4 126L4 136M8 126L8 136M12.500 126L12.500 136M17 126L17 136M21 126L21 136M29 108L29 117M34 108L34 117M39 108L39 117M44 108L44 117", CREAM, 2]] },
  umbrella: { name: "Umbrella", w: 48, h: 140, tone: CORAL, bare: true, layers: [["M12 14C12 -2 28 -2 28 12L28 50", WOOD, 5], ["M28 40C36 44 41 58 40 70L31 128L25 128L16 70C15 58 20 44 28 40Z", CORAL], ["M28 40C36 44 41 58 40 70L31 128L28 128Z", "#D2523F"], ["M28 42L28 126M22 48L27 124", "#A93A2C", 1.5], [dots([[22, 62], [34, 60], [24, 78], [34, 80], [28, 96]], 2.6), CREAM], ["M16 70C24 75 32 75 40 70", MUSTARD, 3], ["M28 128L28 138", CREAM, 3]] },
  hat: { name: "Sun hat", w: 92, h: 70, tone: "#F3D48A", layers: [["M46 32C82 32 91 48 91 54C91 64 70 68 46 68C22 68 1 64 1 54C1 48 10 32 46 32Z", "#E5B95C"], ["M24 52C22 30 32 22 46 22C60 22 70 30 68 52C56 58 36 58 24 52Z", "#F3D48A"], ["M24 44C36 51 56 51 68 44L68 52C56 58 36 58 24 52Z", CORAL], ["M30 34C40 39 52 39 62 34M34 28C42 32 50 32 58 28M9 54C24 64 68 64 83 54", "#C4923A", 1.4], ["M66 48L78 58L70 62L64 53Z", "#D2523F"]] },
};
const garment = (key, s) => {
  const g = G[key], size = { width: +(g.w * s).toFixed(1), height: +(g.h * s).toFixed(1) }, c = g.w / 2, flat = g.w < 80;
  const hook = [[`M${c - 7} 10C${c - 7} -1 ${c + 7} -1 ${c + 7} 8C${c + 7} 14 ${c} 13 ${c} 20`, "#E9D3A8", 2.4], ...(g.h > 72 ? [[flat ? `M${c - 18} 21L${c + 18} 21` : `M26 34L${c} 20L74 34`, WOOD, 4]] : [])];
  const paint = ([d, color, lw]) => Path({ d: toPath(d, g.w, g.h), ...size, ...(lw ? { stroke: color, lineWidth: +(lw * s).toFixed(1), lineCap: "round" } : { fill: color }) });
  return ZStack({ ...size, label: g.name }, (g.bare ? g.layers : [...hook, ...g.layers]).map(paint));
};

// WEATHER TO CLOTHES. f: the feels-like in °C, moved by the person's "Too cold" and "Too warm".
const PLANS = ["Everyday", "Office", "Evening out"], START = 7, END = 22, STEP = 1.5, MOST = 5;
const hourOf = (w, ms) => Math.floor((ms / 1000 + w.off) / 3600) % 24, dayNo = (w, ms) => Math.floor((ms / 1000 + w.off) / 86400);
const outfit = ctx => {
  const { w, tune, plan } = ctx.state;
  if (!w?.t0) return null;
  const late = hourOf(w, ctx.now) >= END - 1, day = dayNo(w, ctx.now) + (late ? 1 : 0), now = late ? START : Math.max(START, hourOf(w, ctx.now));
  const all = w.feels.map((v, i) => ({ at: w.t0 + i * 3600000, v, rain: w.rain[i] >= 50 || w.code[i] >= 51, sun: w.code[i] <= 2 })).filter(x => Number.isFinite(x.v) && dayNo(w, x.at) === day).map(x => ({ ...x, h: hourOf(w, x.at), f: x.v - tune * STEP })).filter(x => x.h >= START && x.h < END);
  const left = all.filter(x => x.h >= now);
  if (!left.length) return null;
  const min = Math.min(...left.map(x => x.f)), max = Math.max(...left.map(x => x.f)), rain = left.some(x => x.rain), items = [];
  const add = (key, rank, test = () => true) => { const on = all.filter(test).map(x => x.h); if (on.some(h => h >= now)) items.push({ key, rank, on }); };
  // rank: what a small size shows first
  if (min < 8) add("coat", 1, x => x.f < 11); else if (rain && min < 20) add("raincoat", 1, x => x.rain); else if (min < (plan === 1 ? 19 : 15)) add(plan === 1 ? "blazer" : "jacket", 1, x => x.f < (plan === 1 ? 20 : 15));
  if (min < 14) add("sweater", 4, x => x.f < 17);
  add(plan === 1 ? "shirt" : plan === 2 ? "party" : max >= 20 ? "tee" : "longtee", 5);
  add(plan === 1 ? "chinos" : plan === 0 && min >= 21 ? "shorts" : "jeans", 2);
  if (rain && (min < 8 || min >= 20)) add("umbrella", 3, x => x.rain); else if (min < 5) add("scarf", 3, x => x.f < 6); else if (max >= 25) add("hat", 3, x => x.sun && x.f >= 23 && x.h >= 10 && x.h < 17);
  return { items, all, left, now, late, feels: left[0].v, lo: Math.min(...left.map(x => x.v)), hi: Math.max(...left.map(x => x.v)) };
};
const pick = (o, n) => { const keep = [...o.items].sort((a, b) => a.rank - b.rank).slice(0, n); return o.items.filter(i => keep.includes(i)); };
const wornNow = o => { const on = o.items.filter(i => i.on.includes(o.now)); return [on[0], on.find(i => i.rank === 2)]; };   // the outermost layer and the bottom half
const clock = (ctx, h) => (ctx.units.hours === 12 ? (h % 12 || 12) + (h % 24 < 12 ? "AM" : "PM") : h + ":00");
const when = (ctx, o, item) => {   // the run of hours that is on now, or the next one
  const on = item.on.filter(h => h >= o.now); let end = on[0]; while (on.includes(end + 1)) end++; end++;
  if (on[0] === o.now && end === END) return o.now >= 17 ? "Tonight" : "All day";
  return on[0] === o.now ? "to " + clock(ctx, end) : (ctx.units.hours === 12 ? on[0] % 12 || 12 : on[0]) + "–" + clock(ctx, end);
};
const deg = (ctx, c) => Math.round(ctx.units.temperature === "fahrenheit" ? c * 1.8 + 32 : c), unit = ctx => (ctx.units.temperature === "fahrenheit" ? "°F" : "°C");
const range = (ctx, o) => { const a = deg(ctx, o.lo), b = deg(ctx, o.hi); return (a === b ? a : a + (a < 0 || b < 0 ? " to " : "–") + b) + unit(ctx); };
const tuned = n => (n ? "+" + Math.abs(n) + (n > 0 ? " warmer" : " lighter") : "");

const t = (s, font, weight = "semibold", o = {}) => Text(String(s), { font, weight, color: INK, lineLimit: 1, ...o });
const soft = (s, font, o = {}) => t(s, font, "regular", { color: SOFT, ...o });
const missing = ctx => (ctx.state.w?.miss === "city" ? "City not found" : ctx.loadError || ctx.state.w ? "No weather yet" : "Checking the weather");
const tuneButton = (ctx, label, action, height, end) => Button({ action, maxWidth: "infinity" }, t(end ? (action === "tooCold" ? "Warmest" : "Lightest") : label, 15, "semibold", { color: end ? INK : action === "tooCold" ? "#3A1008" : "#3A2A00", background: end ? "#2A6B70" : action === "tooCold" ? "#F58A74" : MUSTARD, height, maxWidth: "infinity", clip: "capsule" }));

// The rail with its clothes: width W from edge to edge, clothes up to H tall, words under them when `words`.
const rail = (ctx, o, items, W, H, { words = false, inset = 18, end = 18, min = 61 } = {}) => {
  const room = W - inset - end; let s = 1.3; const col = i => Math.max(min, G[i.key].w * s * 0.97);
  while (s > 0.3 && (items.reduce((a, i) => a + col(i), 0) > room || Math.max(...items.map(i => G[i.key].h)) * s > H)) s -= 0.01;
  if (words) H = Math.min(H, Math.ceil(Math.max(...items.map(i => G[i.key].h)) * s) + 8);   // the words follow the clothes
  const spare = (room - items.reduce((a, i) => a + col(i), 0)) / items.length;
  return VStack({ spacing: 6, width: W }, ZStack({ align: "top", width: W, height: H, frameAlign: "top" },
    VStack({ spacing: 0, width: W, height: 9, offset: { y: 2 } }, Rectangle({ fill: "#E3AE72", height: 3 }), Rectangle({ fill: WOOD, height: 4 }), Rectangle({ fill: "#8A5426", height: 2 })),
    end < 18 ? Circle({ fill: WOOD, width: 15, height: 15, offset: { x: W / 2 - 4, y: -1 } }) : null,
    HStack({ align: "top", spacing: 0, offset: { x: (inset - end) / 2 } }, items.map(i => ZStack({ align: "top", width: col(i) + spare, height: H, frameAlign: "top" }, garment(i.key, s))))),
    words ? HStack({ align: "top", spacing: 0, offset: { x: (inset - end) / 2 } }, items.map(i => VStack({ spacing: 6, width: col(i) + spare }, t(G[i.key].name, 13), soft(when(ctx, o, i), 13)))) : null);
};
// The hours of the day as 1 line for each item.
const hoursChart = (ctx, o, W, rowH) => {
  const NAME = 72, bar = W - NAME, x = h => (h - START) / (END - START) * bar, marks = [7, 11, 15, 19];
  const runs = on => on.reduce((r, h) => { const last = r[r.length - 1]; if (last && last[1] === h) last[1]++; else r.push([h, h + 1]); return r; }, []);
  const axis = (text, make) => HStack({ spacing: 0 }, soft(text, 13, { width: NAME, frameAlign: "leading" }), ZStack({ align: "topLeading", width: bar, height: 17, frameAlign: "topLeading" }, marks.map(h => make(h, { width: 46, frameAlign: "leading", offset: { x: x(h) } }))));
  const at = h => o.all.find(a => a.h === h);
  return VStack({ spacing: 0, width: W }, axis("Hour", (h, p) => soft(clock(ctx, h), 13, p)), Spacer({ height: 6 }), axis("Feels", (h, p) => t(at(h) ? deg(ctx, at(h).v) + "°" : "–", 13, "semibold", p)), Spacer({ height: 6 }),
    o.items.map(i => HStack({ spacing: 0, height: rowH }, t(G[i.key].name, 13, "semibold", { width: NAME, frameAlign: "leading" }), ZStack({ align: "leading", width: bar, height: 12 }, Capsule({ fill: TRACK, width: bar, height: 12 }), runs(i.on).map(([a, b]) => Capsule({ fill: G[i.key].tone, width: x(b) - x(a), height: 12, offset: { x: x(a) } }))))));
};

widget = {
  layout: 2,
  settings: { location: { title: "Location", type: "text", default: "", reload: true } },
  perSettings: ["w"],
  initialState: { w: null, tune: 0, plan: 0 },
  refreshMinutes: 30,
  async load(ctx) {
    const typed = String(settingsOf(ctx).location ?? "").trim(); let here;
    if (typed) {
      const find = async name => { const r = await fetch("https://geocoding-api.open-meteo.com/v1/search?count=1&language=en&format=json&name=" + encodeURIComponent(name)); if (!r.ok) throw new Error("HTTP " + r.status + " for city: " + (await r.text()).slice(0, 200)); return (await r.json()).results?.[0]; };
      const words = typed.split(/\s+/), split = n => words.slice(0, -n).join(" ") + ", " + words.slice(-n).join(" ");
      const hit = await find(typed) ?? (typed.includes(",") || words.length < 2 ? null : (await Promise.all([1, 2].filter(n => n < words.length).map(n => find(split(n))))).find(Boolean));
      if (!hit) { ctx.state.w = { miss: "city" }; return; }
      here = { latitude: hit.latitude, longitude: hit.longitude, city: hit.name + ", " + (/^(US|CA|AU)$/.test(hit.country_code) && hit.admin1 ? hit.admin1 : hit.country ?? "") };
    } else {
      try { here = await location.current({ maxAge: 600, place: true }); } catch (e) { if (!ctx.state.w) throw e; ctx.state.w = { miss: "place" }; return; }
      here = { latitude: here.latitude, longitude: here.longitude, city: here.place?.city ?? here.place?.name ?? "" };
    }
    const r = await fetch("https://api.open-meteo.com/v1/forecast?latitude=" + here.latitude.toFixed(2) + "&longitude=" + here.longitude.toFixed(2) + "&hourly=apparent_temperature,precipitation_probability,weather_code&forecast_days=3&timezone=auto&timeformat=unixtime");
    if (!r.ok) throw new Error("HTTP " + r.status + " for forecast: " + (await r.text()).slice(0, 200));
    const d = await r.json(), h = d.hourly;
    ctx.state.w = { t0: h.time[0] * 1000, off: d.utc_offset_seconds ?? 0, city: here.city, feels: h.apparent_temperature, rain: h.precipitation_probability ?? [], code: h.weather_code ?? [] };
  },
  timeline(ctx) { const next = Math.ceil((ctx.now + 1000) / 3600000) * 3600000; return Array.from({ length: 6 }, (_, i) => ({ at: next + i * 3600000, state: {} })); },
  actions: {
    tooCold(ctx) { ctx.state.tune = Math.min(MOST, ctx.state.tune + 1); },
    tooWarm(ctx) { ctx.state.tune = Math.max(-MOST, ctx.state.tune - 1); },
    nextPlan(ctx) { ctx.state.plan = (ctx.state.plan + 1) % PLANS.length; },
  },
  leftOut: { small: ["tooCold", "tooWarm", "nextPlan"], medium: ["nextPlan"] },
  render(ctx) {
    const W = ctx.width, H = ctx.height, f = ctx.family, o = outfit(ctx), { tune, plan, w } = ctx.state;
    const root = { containerBackground: { linear: [GROUND, GROUND] }, tint: MUSTARD, color: INK, design: "rounded", fullBleed: true, padding: 0, align: "topLeading", ...FULL, frameAlign: "topLeading" };
    const at = (x, y, node) => ZStack({ align: "topLeading", offset: { x, y } }, node);
    const shown = o ?? { items: [{ key: "sweater", rank: 1, on: [] }, { key: "jeans", rank: 2, on: [] }], now: 0 };
    const typed = !!String(settingsOf(ctx).location ?? "").trim(), place = w?.city || "Here", cold = height => tuneButton(ctx, "Too cold", "tooCold", height, tune >= MOST), warm = height => tuneButton(ctx, "Too warm", "tooWarm", height, tune <= -MOST);
    if (f === "small") {
      const two = o ? wornNow(o) : shown.items, soon = o && !o.late && !typed ? o.items.find(i => (i.rank === 1 || i.rank === 3) && !i.on.includes(o.now)) : null;   // what to take along for later
      return ZStack(root, at(0, 10, rail(ctx, shown, two, W, 88)), at(20, H - 58, VStack({ align: "leading", spacing: 6, width: W - 40, frameAlign: "leading" },
        t(o ? two.map((i, n) => (n ? G[i.key].name.toLowerCase() : G[i.key].name)).join(", ") : missing(ctx), 15, "semibold", { minScale: 0.85 }), soft(soon ? G[soon.key].name + " " + when(ctx, o, soon) : o ? (typed ? "" : o.late ? "Tomorrow " : "Feels ") + deg(ctx, o.feels) + unit(ctx) + (typed ? " " + place : "") : "What to wear", 13, { minScale: 0.7 }))));
    }
    if (f === "medium") {
      const side = 104, left = W - side - 30;
      return ZStack(root, at(0, 10, rail(ctx, shown, o ? pick(o, 3) : shown.items, left, o ? 84 : 124, { words: !!o, end: 4 })),
        at(W - side - 16, 20, VStack({ align: "leading", spacing: 0, width: side, height: H - 36 }, VStack({ align: "leading", spacing: 8 }, t(o ? (o.late ? "Tmrw " : "Feels ") + deg(ctx, o.feels) + unit(ctx) : "What to wear", 15, "bold", { accentable: true }), soft(o ? (typed ? place : tuned(tune) || place) : missing(ctx), 13, { lineLimit: 2 })), Spacer({ minLength: 0 }), VStack({ spacing: 8 }, cold(32), warm(32)))));
    }
    const xl = f === "extraLarge", wide = f === "extraWide", half = wide ? (W - 32) / 2 : W;
    const head = HStack({ align: "top", spacing: 8, width: half - (wide ? 20 : 36) }, VStack({ align: "leading", spacing: 6, maxWidth: "infinity", frameAlign: "leading" }, soft(o ? place + (o.late ? ", tomorrow" : "") : "What to wear", 15, { minScale: 0.7 }), t(o ? "Feels " + range(ctx, o) : missing(ctx), o ? 28 : 20, "bold", { accentable: true, minScale: 0.7 })),
      Button({ action: "nextPlan" }, t(PLANS[plan], 15, "semibold", { height: 32, width: 112, clip: "capsule", border: { color: "#FFF3DC66", width: 1 } })));
    const buttons = HStack({ spacing: 8, width: half - (wide ? 16 : 32) }, cold(40), soft(tuned(tune) || "Just right", 13, { width: 78, color: INK, minScale: 0.85, contentTransition: "numericText" }), warm(40)), clothesH = xl ? 160 : 156;
    return ZStack(root, at(20, 18, head), at(0, 80, rail(ctx, shown, shown.items, wide ? half + 8 : W, clothesH, { words: !!o })), at(16, H - 56, buttons),
      o && xl ? at(20, 300, hoursChart(ctx, o, W - 40, Math.min(36, Math.floor(142 / o.items.length)))) : null, o && wide ? at(half + 32, 24, hoursChart(ctx, o, half - 20, Math.min(64, Math.floor(250 / o.items.length)))) : null);
  },
  extraWide: ctx => widget.render(ctx),
  lockScreen: {
    circular: ctx => { const o = outfit(ctx); return VStack({ spacing: 0 }, Text("Feels", { font: 13 }), Text(o ? deg(ctx, o.feels) + "°" : "–", { font: 20, weight: "bold", lineLimit: 1, minScale: 0.6 })); },
    rectangular: ctx => { const o = outfit(ctx); return VStack({ align: "leading", spacing: 0, maxWidth: "infinity", frameAlign: "leading" }, Text(o?.late ? "Wear tomorrow" : "Wear now", { font: 15, weight: "semibold", lineLimit: 1 }), Text(o ? wornNow(o).map(i => G[i.key].name).join(", ") : missing(ctx), { font: 15, lineLimit: 1, minScale: 0.8 }), Text(o ? "Feels " + deg(ctx, o.feels) + unit(ctx) : "", { font: 15, lineLimit: 1, color: "secondary" })); },
    inline: ctx => { const o = outfit(ctx); return Text(o ? "Wear " + wornNow(o).map(i => G[i.key].name.toLowerCase()).join(", ") : "What to wear"); },
  },
};
