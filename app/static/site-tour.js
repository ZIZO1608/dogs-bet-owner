/*! site-tour — guided, talking tours for any website or admin panel.
 *  One file, no dependencies. Load with <script src> or `import "./site-tour.js"`,
 *  then call window.SiteTour.init({...}). See site-tour.d.ts for every option. */
(function () {
  "use strict";
  if (typeof window === "undefined" || typeof document === "undefined") return; // safe on the server

  var RUN_KEY = "siteTour.run", PREF_KEY = "siteTour.prefs", DONE_KEY = "siteTour.done";
  var PAGE_TOUR = "__page";
  var RESUME_MS = 30 * 60 * 1000;

  var STRINGS = {
    en: { launch: "Take a tour", menuTitle: "Where do you want to start?", thisPage: "Explain this page",
      steps: "{n} steps", done: "Seen", next: "Next", back: "Back", finish: "Finish", close: "Close the tour",
      voiceOn: "Voice on", voiceOff: "Voice off", noVoice: "This device has no voice for this language",
      play: "Play by itself", pause: "Pause", progress: "{i} of {n}", tryIt: "Try it: click the highlighted part",
      empty: "No tours for this page yet." },
    ar: { launch: "جولة تعريفية", menuTitle: "من أين تحب أن تبدأ؟", thisPage: "اشرح هذه الصفحة",
      steps: "عدد الخطوات: {n}", done: "تمت", next: "التالي", back: "السابق", finish: "إنهاء", close: "إغلاق الجولة",
      voiceOn: "الصوت يعمل", voiceOff: "الصوت متوقف", noVoice: "لا يوجد صوت لهذه اللغة على هذا الجهاز",
      play: "تشغيل تلقائي", pause: "إيقاف مؤقت", progress: "{i} من {n}", tryIt: "جرّب: اضغط على الجزء المضاء",
      empty: "لا توجد جولات لهذه الصفحة بعد." }
  };
  var RTL = /^(ar|he|fa|ur|ckb|ps|sd)\b/i;

  var ICON = {
    compass: '<circle cx="12" cy="12" r="9"/><path d="m15.5 8.5-2 5-5 2 2-5z"/>',
    x: '<path d="M6 6l12 12M18 6 6 18"/>',
    vol: '<path d="M4 9.5v5h3.5L12 18.5v-13L7.5 9.5z"/><path d="M15.5 9a4 4 0 0 1 0 6M18 6.5a8 8 0 0 1 0 11"/>',
    mute: '<path d="M4 9.5v5h3.5L12 18.5v-13L7.5 9.5z"/><path d="m16 10 4 4m0-4-4 4"/>',
    play: '<path d="M8 5.5v13l10-6.5z"/>', pause: '<path d="M8.5 6v12M15.5 6v12"/>',
    check: '<path d="m5 12.5 4.5 4.5L19 7.5"/>'
  };
  function icon(n) {
    return '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.8" ' +
      'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + ICON[n] + "</svg>";
  }

  var CSS = `
:host{all:initial}
*,*::before,*::after{box-sizing:border-box}
.root{font-family:var(--st-font);color:var(--st-text);font-size:15px;line-height:1.6;-webkit-font-smoothing:antialiased}
[hidden]{display:none!important}
button{font:inherit;color:inherit;background:none;border:0;padding:0;margin:0;cursor:pointer;-webkit-tap-highlight-color:transparent}
button:focus-visible{outline:2px solid var(--st-accent);outline-offset:2px}
.launcher{position:fixed;z-index:1;display:inline-flex;align-items:center;gap:8px;min-height:48px;padding:0 18px 0 14px;
 background:var(--st-accent);color:var(--st-on-accent);border-radius:999px;font-weight:600;pointer-events:auto;
 box-shadow:0 2px 6px rgba(0,0,0,.14),0 8px 24px rgba(0,0,0,.16);transition:transform .15s ease}
[dir=rtl] .launcher{padding:0 14px 0 18px}
.launcher:active,.btn:active{transform:scale(.97)}
.launcher:focus-visible{outline-color:var(--st-text)}
.block{position:fixed;inset:0;pointer-events:auto}
.spot{position:fixed;border-radius:var(--st-spot-radius,10px);pointer-events:none;
 box-shadow:0 0 0 2px var(--st-accent),0 0 0 6px color-mix(in srgb,var(--st-accent) 30%,transparent),0 0 0 200vmax rgba(8,10,16,.58);
 transition:left .28s cubic-bezier(.3,.7,.2,1),top .28s cubic-bezier(.3,.7,.2,1),width .28s cubic-bezier(.3,.7,.2,1),height .28s cubic-bezier(.3,.7,.2,1)}
.spot.none{box-shadow:0 0 0 200vmax rgba(8,10,16,.58)}
.spot.still{transition:none}
.card,.menu{position:fixed;background:var(--st-surface);border-radius:var(--st-radius);pointer-events:auto;
 box-shadow:0 1px 2px rgba(0,0,0,.12),0 16px 48px rgba(0,0,0,.28);text-align:start}
.card{width:min(360px,calc(100vw - 24px));padding:16px;display:flex;flex-direction:column;max-height:min(70vh,520px)}
.card.busy .body{opacity:.45}
.top{display:flex;align-items:center;gap:2px;margin:-6px -6px 4px 0}
[dir=rtl] .top{margin:-6px 0 4px -6px}
.count{flex:1;font-size:13px;color:var(--st-muted);font-variant-numeric:tabular-nums}
.ib{width:40px;height:40px;display:grid;place-items:center;border-radius:10px;color:var(--st-muted)}
.ib:hover{background:var(--st-soft);color:var(--st-text)}
.ib[aria-pressed=true]{color:var(--st-text)}
.ib[disabled]{opacity:.4;cursor:default}
.body{overflow:auto;overscroll-behavior:contain;transition:opacity .15s}
.h{font-size:17px;font-weight:700;line-height:1.35;margin:0 0 6px;text-wrap:balance}
.p{margin:0;white-space:pre-line;text-wrap:pretty}
.try{margin:10px 0 0;font-size:14px;font-weight:600}
.img{display:block;width:100%;border-radius:10px;margin:0 0 10px}
.foot{display:flex;gap:8px;margin-top:14px}
.btn{min-height:44px;padding:0 18px;border-radius:calc(var(--st-radius)*.7);font-weight:600;transition:transform .12s}
.btn.main{background:var(--st-accent);color:var(--st-on-accent);margin-inline-start:auto;min-width:96px}
.btn.ghost{background:var(--st-soft)}
.bar{height:3px;border-radius:3px;background:var(--st-soft);margin-bottom:10px;overflow:hidden;flex:none}
.bar i{display:block;height:100%;background:var(--st-accent);border-radius:3px;transition:width .28s}
.menu{width:min(360px,calc(100vw - 24px));max-height:min(75vh,560px);display:flex;flex-direction:column;padding:12px}
.mh{display:flex;align-items:center;gap:4px;padding:0 4px 4px 4px}
.mh .h{flex:1;margin:0}
.list{overflow:auto;display:flex;flex-direction:column;gap:2px}
.item{display:flex;align-items:center;gap:12px;width:100%;text-align:start;padding:10px 12px;min-height:52px;border-radius:10px}
.item:hover{background:var(--st-soft)}
.item b{display:block;font-weight:600;line-height:1.4}
.item small{display:block;font-size:13px;color:var(--st-muted);line-height:1.45}
.item span:first-child{flex:1;min-width:0}
.seen{display:inline-flex;align-items:center;gap:2px;font-size:13px;color:var(--st-muted);white-space:nowrap}
.in{animation:in .2s ease-out}
@keyframes in{from{opacity:0;transform:translateY(6px)}}
@media (max-width:640px){
 .card{left:12px!important;right:12px;width:auto;max-height:46vh}
 .launcher .lb{display:none}.launcher,[dir=rtl] .launcher{padding:0;width:52px;height:52px;justify-content:center}
}
@media (prefers-reduced-motion:reduce){*,*::before,*::after{animation:none!important;transition:none!important}}
@media print{.root{display:none}}
`;

  /* ---------- small helpers ---------- */
  function store(kind, key, val) {
    try {
      var s = kind === "s" ? sessionStorage : localStorage;
      if (val === undefined) return JSON.parse(s.getItem(key) || "null");
      if (val === null) s.removeItem(key); else s.setItem(key, JSON.stringify(val));
    } catch (e) { /* private mode, blocked storage: the tour still works, it just forgets */ }
    return null;
  }
  function val(v) { return typeof v === "function" ? v() : v; }
  function sleep(ms) { return new Promise(function (r) { setTimeout(r, ms); }); }
  function fill(s, o) { return s.replace(/\{(\w+)\}/g, function (_, k) { return o[k]; }); }
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }
  function clamp(n, a, b) { return Math.max(a, Math.min(b, n)); }

  /** Resolves any CSS colour (oklch, hsl, names) to [r,g,b,a] by painting one pixel. */
  function rgba(color) {
    try {
      var c = document.createElement("canvas"); c.width = c.height = 1;
      var x = c.getContext("2d", { willReadFrequently: true });
      x.fillStyle = color; x.fillRect(0, 0, 1, 1);
      var d = x.getImageData(0, 0, 1, 1).data;
      return [d[0], d[1], d[2], d[3]];
    } catch (e) { return [255, 255, 255, 255]; }
  }
  function lum(c) {
    var f = [c[0], c[1], c[2]].map(function (v) { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); });
    return 0.2126 * f[0] + 0.7152 * f[1] + 0.0722 * f[2];
  }

  function rendered(el) {
    if (!el || !el.isConnected) return false;
    var r = el.getBoundingClientRect();
    if (r.width < 1 || r.height < 1) return false;
    if (el.checkVisibility) return el.checkVisibility({ checkOpacity: true, checkVisibilityCSS: true, opacityProperty: true, visibilityProperty: true });
    var s = getComputedStyle(el); return s.visibility !== "hidden" && s.opacity !== "0";
  }
  function sideways(el) { var r = el.getBoundingClientRect(); return r.right <= 4 || r.left >= innerWidth - 4; }

  /** First match that is really on screen, so one name can be shared by the desktop and the mobile version. */
  function lookup(target) {
    if (!target) return null;
    var list;
    if (typeof target === "function") { var one = target(); list = one ? [one] : []; }
    else { try { list = Array.prototype.slice.call(document.querySelectorAll(target)); } catch (e) { console.warn("[site-tour] bad selector", target); list = []; } }
    list = list.filter(rendered);
    return list.filter(function (e) { return !sideways(e); })[0] || list[0] || null;
  }

  function here() { return { path: location.pathname, search: location.search, hash: location.hash }; }
  function trim(p) { return p.length > 1 ? p.replace(/\/+$/, "") : p; }
  /** Does the current address match a step path? Supports "/orders/:id", "#/route" and "page.php?tab=x". */
  function matches(path, base) {
    if (!path) return true;
    var h = here();
    if (path[0] === "#") return trim(h.hash.split("?")[0] || "#/") === trim(path.split("?")[0]);
    var bits = path.split("#")[0].split("?");
    var want = trim((base || "") + bits[0]).split("/"), got = trim(h.path).split("/");
    if (want.length !== got.length) return false;
    for (var i = 0; i < want.length; i++) if (want[i][0] !== ":" && want[i] !== got[i] && want[i] !== safeDecode(got[i])) return false;
    if (bits[1]) {
      var need = new URLSearchParams(bits[1]), have = new URLSearchParams(h.search), ok = true;
      need.forEach(function (v, k) { if (have.get(k) !== v) ok = false; });
      return ok;
    }
    return true;
  }
  function safeDecode(s) { try { return decodeURIComponent(s); } catch (e) { return s; } }

  /* ---------- the tour ---------- */
  function Tour(config) {
    this.cfg = config;
    this.prefs = Object.assign({ voice: !(config.voice && config.voice.default === "off") }, store("l", PREF_KEY) || {});
    this.run = null; this.token = 0; this.issues = []; this.off = [];
    this.forceLang = null;
    this.mount();
    this.resume();
  }
  var T = Tour.prototype;

  T.lang = function () {
    return this.forceLang || val(this.cfg.lang) || document.documentElement.lang || "en";
  };
  T.pick = function (v) {
    if (v == null) return "";
    if (typeof v === "string") return v;
    var l = this.lang(), s = l.split("-")[0];
    return v[l] || v[s] || v.en || v[Object.keys(v)[0]] || "";
  };
  T.t = function (k, o) {
    var l = this.lang(), s = l.split("-")[0], own = this.cfg.strings || {};
    var str = (own[l] || own[s] || {})[k] || (STRINGS[s] || STRINGS.en)[k];
    return o ? fill(str, o) : str;
  };
  T.allowed = function (x) {
    if (x.when && !x.when()) return false;
    if (!x.roles || !x.roles.length) return true;
    var r = val(this.cfg.role); r = Array.isArray(r) ? r : [r];
    return x.roles.some(function (a) { return r.indexOf(a) > -1; });
  };
  T.tours = function () {
    var me = this;
    return (this.cfg.tours || []).filter(function (t) {
      return me.allowed(t) && (!t.area || trim(location.pathname).indexOf(trim((me.cfg.base || "") + t.area)) === 0);
    });
  };
  T.stepsOf = function (t) {
    var me = this; return t.steps.filter(function (s) { return me.allowed(s); });
  };
  T.pageTour = function () {
    var me = this, seen = {}, steps = [];
    (this.cfg.tours || []).filter(function (t) { return me.allowed(t); }).forEach(function (t) {
      me.stepsOf(t).forEach(function (s) {
        var p = s.path || t.path, key = String(s.target);
        if (!s.target || !p || !matches(p, me.cfg.base) || seen[key] || s.advanceOn) return;
        seen[key] = 1; steps.push(s);
      });
    });
    return { id: PAGE_TOUR, title: this.t("thisPage"), steps: steps };
  };

  /* ---------- DOM ---------- */
  T.mount = function () {
    var me = this, host = document.createElement("site-tour");
    host.style.cssText = "position:fixed;inset:0;z-index:2147483600;pointer-events:none";
    var sh = this.shadow = host.attachShadow({ mode: "open" });
    sh.innerHTML = "<style>" + CSS + '</style><div class="root"><button class="launcher" type="button" aria-haspopup="dialog"></button>' +
      '<div class="block" hidden></div><div class="spot none" hidden></div>' +
      '<div class="menu" role="dialog" aria-modal="true" hidden></div>' +
      '<div class="card" role="dialog" aria-modal="true" aria-labelledby="h" aria-describedby="p" hidden></div></div>';
    this.host = host;
    this.$ = function (s) { return sh.querySelector(s); };
    this.root = this.$(".root"); this.launcher = this.$(".launcher"); this.block = this.$(".block");
    this.spot = this.$(".spot"); this.card = this.$(".card"); this.menu = this.$(".menu");
    // Outside <body>, so dialogs that hide or lock the body's children leave the tour alone.
    document.documentElement.appendChild(host);

    // Keep clicks inside the tour from reaching "click outside to close" handlers of the site.
    ["pointerdown", "mousedown", "touchstart", "click", "focusin"].forEach(function (t) {
      host.addEventListener(t, function (e) { e.stopPropagation(); });
    });
    this.listen(this.launcher, "click", function () { me.toggleMenu(); });
    this.listen(this.block, "click", function () { if (!me.menu.hidden) me.closeMenu(); });
    this.listen(document, "click", function (e) {
      var b = e.target.closest && e.target.closest("[data-tour-start]");
      if (!b) return;
      e.preventDefault();
      var id = b.getAttribute("data-tour-start");
      if (id) me.start(id); else me.toggleMenu();
    });
    this.listen(window, "keydown", function (e) { me.key(e); }, true);
    this.listen(window, "pagehide", function () { me.hush(); });
    var mo = new MutationObserver(function () { me.refresh(); });
    mo.observe(document.documentElement, { attributes: true, attributeFilter: ["lang", "dir", "class", "data-theme"] });
    this.off.push(function () { mo.disconnect(); });
    if (window.speechSynthesis) { speechSynthesis.getVoices(); } // starts loading the list
    this.refresh();
  };
  T.listen = function (el, type, fn, opt) {
    el.addEventListener(type, fn, opt);
    this.off.push(function () { el.removeEventListener(type, fn, opt); });
  };

  T.refresh = function () {
    var l = this.lang(), me = this;
    this.root.setAttribute("dir", RTL.test(l) ? "rtl" : "ltr");
    this.root.setAttribute("lang", l);
    this.theme();
    var L = this.cfg.launcher;
    this.launcher.hidden = L === false || !!this.run || !this.tours().length;
    if (L !== false) {
      L = L || {};
      var label = this.pick(L.label) || this.t("launch");
      this.launcher.innerHTML = icon("compass") + '<span class="lb">' + esc(label) + "</span>";
      this.launcher.setAttribute("aria-label", label);
      var pos = (L.position || "bottom-end").split("-"), off = Object.assign({ x: 20, y: 20 }, L.offset || {});
      var rtl = RTL.test(l), right = (pos[1] === "end") !== rtl;
      this.launcher.style.cssText = pos[0] + ":calc(" + off.y + "px + env(safe-area-inset-" + pos[0] + ",0px));" + (right ? "right:" : "left:") + off.x + "px";
      this.launcherSide = { v: pos[0], right: right, off: off };
    }
    if (this.run && this.run.step && !this.run.busy && this.run.drawnLang !== l) this.draw();
    if (!this.run && !this.resuming && store("s", RUN_KEY)) setTimeout(function () { me.resume(); });
  };

  T.theme = function () {
    var th = this.cfg.theme || {}, s = this.root.style, body = document.body || document.documentElement;
    s.setProperty("--st-probe", th.accent || "#1f5eff");
    var probe = document.createElement("i"); probe.style.color = th.accent || "#1f5eff"; this.root.appendChild(probe);
    var accent = rgba(getComputedStyle(probe).color); probe.remove();
    var bg = rgba(getComputedStyle(body).backgroundColor);
    if (bg[3] < 128) bg = rgba(getComputedStyle(document.documentElement).backgroundColor);
    var dark = th.mode ? th.mode === "dark" : bg[3] > 128 && lum(bg) < 0.18;
    var La = lum(accent), white = 1.05 / (La + 0.05), black = (La + 0.05) / 0.055;
    var set = {
      "--st-accent": th.accent || "#1f5eff",
      // Whichever of white or near-black reads better on the brand colour.
      "--st-on-accent": th.onAccent || (white >= 4.5 || white > black ? "#fff" : "#101318"),
      "--st-surface": th.surface || (dark ? "#1c1f26" : "#ffffff"),
      "--st-text": th.text || (dark ? "#f1f2f5" : "#14171f"),
      "--st-muted": th.muted || (dark ? "#a6acb8" : "#5a6170"),
      "--st-soft": th.soft || (dark ? "#2a2e38" : "#eef0f4"),
      "--st-radius": th.radius || "16px",
      "--st-font": th.font || getComputedStyle(body).fontFamily || "system-ui,sans-serif"
    };
    for (var k in set) s.setProperty(k, set[k]);
    s.removeProperty("--st-probe");
  };

  /* ---------- menu ---------- */
  T.toggleMenu = function () { if (this.menu.hidden) this.openMenu(); else this.closeMenu(); };
  T.openMenu = function () {
    if (this.run) return;
    var me = this, tours = this.tours(), done = store("l", DONE_KEY) || {};
    var page = this.pageTour();
    if (tours.length === 1 && page.steps.length < 2) return this.start(tours[0].id);
    this.returnFocus = deepActive();
    var rows = tours.map(function (t) {
      return { id: t.id, title: me.pick(t.title), sub: me.pick(t.description) || me.t("steps", { n: me.stepsOf(t).length }), done: done[t.id] };
    });
    if (page.steps.length > 1) rows.push({ id: PAGE_TOUR, title: page.title, sub: this.t("steps", { n: page.steps.length }) });
    this.menu.innerHTML = '<div class="mh"><h2 class="h" id="mh">' + esc(this.t("menuTitle")) + "</h2>" +
      '<button type="button" class="ib" data-a="voice"></button><button type="button" class="ib" data-a="close">' + icon("x") + "</button></div>" +
      '<div class="list">' + (rows.length ? rows.map(function (r) {
        return '<button type="button" class="item" data-id="' + esc(r.id) + '"><span><b>' + esc(r.title) + "</b><small>" + esc(r.sub) + "</small></span>" +
          (r.done ? '<span class="seen">' + icon("check") + esc(me.t("done")) + "</span>" : "") + "</button>";
      }).join("") : '<p class="p">' + esc(this.t("empty")) + "</p>") + "</div>";
    this.menu.setAttribute("aria-labelledby", "mh");
    this.menu.querySelector("[data-a=close]").setAttribute("aria-label", this.t("close"));
    this.menu.onclick = function (e) {
      var b = e.target.closest("button"); if (!b) return;
      if (b.dataset.a === "close") me.closeMenu();
      else if (b.dataset.a === "voice") me.setVoice(!me.prefs.voice);
      else { me.closeMenu(true); me.start(b.dataset.id); }
    };
    var S = this.launcherSide, m = this.menu.style, trigger = this.returnFocus, r = trigger && trigger !== document.body && trigger.getBoundingClientRect();
    m.cssText = "";
    this.menu.hidden = false; this.block.hidden = false; this.block.style.clipPath = "";
    this.menu.className = "menu in";
    var w = this.menu.offsetWidth, h = this.menu.offsetHeight;
    if (!r || !r.width) r = S && !this.launcher.hidden ? this.launcher.getBoundingClientRect() : { left: innerWidth / 2, right: innerWidth / 2, top: innerHeight / 2 - h / 2, bottom: innerHeight / 2 - h / 2 };
    m.left = clamp(r.left + w > innerWidth - 12 ? r.right - w : r.left, 12, Math.max(12, innerWidth - w - 12)) + "px";
    m.top = clamp(r.top - h - 10 >= 12 ? r.top - h - 10 : r.bottom + 10, 12, Math.max(12, innerHeight - h - 12)) + "px";
    this.paintVoice();
    var first = this.menu.querySelector(".item") || this.menu.querySelector("[data-a=close]");
    first.focus({ preventScroll: true });
  };
  T.closeMenu = function (silent) {
    this.menu.hidden = true; this.block.hidden = true;
    if (!silent && this.returnFocus && this.returnFocus.focus) this.returnFocus.focus({ preventScroll: true });
  };
  function deepActive() { var a = document.activeElement; while (a && a.shadowRoot && a.shadowRoot.activeElement) a = a.shadowRoot.activeElement; return a; }

  /* ---------- running ---------- */
  T.find = function (id) {
    if (id === PAGE_TOUR) return this.pageTour();
    var me = this;
    return (this.cfg.tours || []).filter(function (t) { return t.id === id && me.allowed(t); })[0];
  };
  T.start = function (id, opt) {
    opt = opt || {};
    var tour = id ? this.find(id) : this.tours()[0];
    if (!tour) { console.warn("[site-tour] no tour called", id, "for this user"); return false; }
    var steps = this.stepsOf(tour);
    if (!steps.length) return false;
    if (this.run) this.stop("restart");
    this.forceLang = opt.lang || null;
    if (opt.voice != null) this.prefs.voice = opt.voice;
    if (!this.menu.hidden) this.closeMenu(true);
    var a = deepActive(); this.returnFocus = a === document.body ? null : a;
    this.run = { tour: tour, steps: steps, i: -1, auto: opt.auto != null ? opt.auto : !!this.cfg.autoPlay, shown: 0, started: Date.now() };
    this.emit("start");
    this.refresh(); this.loop();
    this.go(clamp(opt.step || 0, 0, steps.length - 1), 1);
    return true;
  };
  T.save = function (i) {
    var r = this.run; if (!r) return;
    store("s", RUN_KEY, { id: r.tour.id, i: i, auto: r.auto, lang: this.forceLang, issues: this.issues, shown: r.shown, t: Date.now() });
  };
  T.resume = function () {
    var s = store("s", RUN_KEY);
    if (!s || this.run) return;
    if (Date.now() - s.t > RESUME_MS) return store("s", RUN_KEY, null);
    // The user's role may still be loading: keep the saved state, refresh() tries again.
    if (!this.find(s.id)) return;
    if (s.i >= this.stepsOf(this.find(s.id)).length) return store("s", RUN_KEY, null); // the last step was the click that loaded this page
    this.resuming = true; this.start(s.id, { step: s.i, auto: s.auto, lang: s.lang }); this.resuming = false;
    this.issues = (s.issues || []).concat(this.issues); if (this.run) this.run.shown += s.shown || 0;
  };

  T.go = async function (i, dir) {
    var r = this.run; if (!r) return;
    var my = ++this.token, me = this, alive = function () { return me.run === r && me.token === my; };
    this.hush(); this.unhook(); r.busy = true;
    var left = r.steps[r.i];
    var busyTimer = setTimeout(function () { if (alive()) me.card.classList.add("busy"); }, 350);
    try {
      while (alive()) {
        if (i < 0) { i = 0; dir = 1; }
        if (i >= r.steps.length) return this.stop(r.shown ? "done" : "empty");
        var step = r.steps[i];
        if (left && left !== step) { await this.leave(left, step); left = null; if (!alive()) return; }
        this.save(i);
        var path = step.path || (r.tour.id !== PAGE_TOUR && r.tour.path);
        if (path && !matches(path, this.cfg.base)) {
          if (path.indexOf(":") > 0) { this.issue(step, i, "can't open a pattern path by itself; reach it with advanceOn on the step before"); i += dir; continue; }
          if (!(await this.visit(path, alive))) return; // the page is reloading, resume() takes over
          if (!alive()) return;
        }
        try { if (step.before) await step.before(this.tools()); } catch (e) { this.issue(step, i, "before() failed: " + e.message); }
        if (!alive()) return;
        var el = null;
        if (step.target) {
          el = await this.reach(step, alive);
          if (!alive()) return;
          if (!el) { if (!step.optional) this.issue(step, i, "target not found or not visible: " + step.target); i += dir; continue; }
        }
        r.i = i; r.el = el; r.step = step; r.busy = false; r.shown++;
        this.draw(); this.hook(step, el, i);
        this.emit("step");
        return;
      }
    } finally { clearTimeout(busyTimer); if (alive() || !this.run) this.card.classList.remove("busy"); }
  };
  T.issue = function (step, i, msg) {
    var o = { tour: this.run.tour.id, index: i, target: String(step.target || ""), path: location.pathname, message: msg };
    this.issues.push(o); this.save(i); console.warn("[site-tour] step skipped —", o.tour + " #" + (i + 1) + ":", msg);
    if (this.cfg.onEvent) this.cfg.onEvent(Object.assign({ type: "issue" }, o));
  };
  T.tools = function () {
    var me = this;
    return {
      find: lookup, sleep: sleep, wait: function (s, ms) { return me.waitFor(s, ms || 4000); },
      click: async function (s) { var e = await me.waitFor(s, 4000); if (e) { e.click(); await sleep(80); } return e; }
    };
  };
  T.waitFor = async function (target, ms, alive) {
    var end = Date.now() + ms, el;
    do { el = lookup(target); if (el) return el; await sleep(60); } while (Date.now() < end && (!alive || alive()));
    return null;
  };
  T.visit = async function (path, alive) {
    var full = path[0] === "#" ? path : (this.cfg.base || "") + path;
    if (path[0] === "#") location.hash = path;
    else if (this.cfg.navigate) this.cfg.navigate(path);
    else { location.assign(full); return false; }
    var end = Date.now() + 8000;
    while (!matches(path, this.cfg.base) && Date.now() < end && alive()) await sleep(50);
    if (!matches(path, this.cfg.base) && alive()) console.warn("[site-tour] asked for", path, "but the site is on", location.pathname, "(redirect or no permission?)");
    return true;
  };
  /** Finds the target, opening its menu, tab or drawer first when it is hidden. */
  T.reach = async function (step, alive) {
    var wait = step.wait || 6000, el = await this.waitFor(step.target, step.reveal ? 500 : wait, alive);
    if (el) { await this.scrollTo(el); if (step.reveal && sideways(el)) el = null; }
    if (!el && step.reveal && alive()) {
      var b = lookup(step.reveal);
      if (b) { b.click(); this.run.opened = step.reveal; await sleep(step.revealDelay || 350); }
      el = await this.waitFor(step.target, wait, alive);
      if (el) await this.scrollTo(el);
    }
    return el && !sideways(el) ? el : null;
  };
  T.leave = async function (step, next) {
    try { if (step.after) await step.after(this.tools()); } catch (e) { console.warn("[site-tour] after() failed", e); }
    var r = this.run;
    if (r && r.opened && (!next || next.reveal !== r.opened)) {
      var b = lookup(step.conceal) || document.querySelector(r.opened);
      if (b && r.el && rendered(r.el) && !sideways(r.el)) { b.click(); await sleep(250); }
      r.opened = null;
    }
  };
  T.scrollTo = async function (el) {
    var r = el.getBoundingClientRect(), phone = innerWidth <= 640, tall = r.height > innerHeight * (phone ? 0.42 : 0.7);
    var lo = 70, hi = innerHeight - (phone ? innerHeight * 0.5 : 70);
    if (!tall && r.top >= lo && r.bottom <= hi && !sideways(el)) return;
    if (!tall && phone && r.top >= innerHeight * 0.5 && r.bottom <= innerHeight - (el.closest(".tabbar") ? 8 : 84) && !sideways(el)) return; // 84: our bottom tab bar covers that part
    var sp = el.style.scrollMarginTop; el.style.scrollMarginTop = "84px"; // clears sticky headers
    el.scrollIntoView({ block: tall || phone ? "start" : "center", inline: "center", behavior: "instant" });
    el.style.scrollMarginTop = sp;
    await sleep(60);
  };

  /** When the step says "click here to go on", the real click moves the tour forward. */
  T.hook = function (step, el, i) {
    if (!step.advanceOn || !el) return;
    var me = this, fn = function () {
      me.unhook(); me.save(i + 1); // saved first: the click may load a new page
      setTimeout(function () { me.go(i + 1, 1); }, step.advanceDelay || 250);
    };
    el.addEventListener(step.advanceOn, fn, true);
    this.unhookFn = function () { el.removeEventListener(step.advanceOn, fn, true); };
  };
  T.unhook = function () { if (this.unhookFn) this.unhookFn(); this.unhookFn = null; };
  T.next = function () {
    var r = this.run; if (!r || r.busy) return;
    if (r.step.advanceOn === "click" && r.el && this.unhookFn) return r.el.click();
    this.go(r.i + 1, 1);
  };
  T.prev = function () { var r = this.run; if (r && !r.busy && r.i > 0) this.go(r.i - 1, -1); };
  T.stop = function (why) {
    var r = this.run; if (!r) return;
    this.token++; this.hush(); this.unhook();
    if (r.step) this.leave(r.step, null);
    this.emit(why === "done" ? "finish" : "stop", { reason: why || "closed" });
    if (why === "done" && r.tour.id !== PAGE_TOUR) { var d = store("l", DONE_KEY) || {}; d[r.tour.id] = Date.now(); store("l", DONE_KEY, d); }
    this.run = null; this.forceLang = null; store("s", RUN_KEY, null);
    cancelAnimationFrame(this.raf);
    this.card.hidden = this.block.hidden = this.spot.hidden = true;
    this.refresh();
    var f = this.returnFocus; if (f && f.isConnected && f.focus) f.focus({ preventScroll: true });
  };
  T.emit = function (type, extra) {
    var r = this.run; if (!this.cfg.onEvent || !r) return;
    try { this.cfg.onEvent(Object.assign({ type: type, tour: r.tour.id, index: r.i, total: r.steps.length, ms: Date.now() - r.started }, extra)); }
    catch (e) { console.warn("[site-tour] onEvent failed", e); }
  };

  /* ---------- drawing ---------- */
  T.draw = function () {
    var r = this.run, s = r.step, me = this, c = this.card, n = r.steps.length, last = r.i === n - 1;
    r.drawnLang = this.lang();
    this.root.setAttribute("dir", RTL.test(r.drawnLang) ? "rtl" : "ltr");
    c.innerHTML = '<div class="bar"><i style="width:' + ((r.i + 1) / n) * 100 + '%"></i></div>' +
      '<div class="top"><span class="count">' + esc(this.t("progress", { i: r.i + 1, n: n })) + "</span>" +
      '<button type="button" class="ib" data-a="auto"></button><button type="button" class="ib" data-a="voice"></button>' +
      '<button type="button" class="ib" data-a="close" aria-label="' + esc(this.t("close")) + '">' + icon("x") + "</button></div>" +
      '<div class="body" aria-live="polite">' + (s.image ? '<img class="img" alt="" src="' + esc(this.pick(s.image)) + '">' : "") +
      '<h2 class="h" id="h">' + esc(this.pick(s.title)) + '</h2><p class="p" id="p">' + esc(this.pick(s.text)) + "</p>" +
      (s.advanceOn ? '<p class="try">' + esc(this.pick(s.hint) || this.t("tryIt")) + "</p>" : "") + "</div>" +
      '<div class="foot">' + (r.i > 0 ? '<button type="button" class="btn ghost" data-a="back">' + esc(this.t("back")) + "</button>" : "") +
      '<button type="button" class="btn main" data-a="next">' + esc(this.t(last ? "finish" : "next")) + "</button></div>";
    c.onclick = function (e) {
      var b = e.target.closest("button"); if (!b) return;
      var a = b.dataset.a;
      if (a === "next") me.next(); else if (a === "back") me.prev(); else if (a === "close") me.stop("closed");
      else if (a === "voice") me.setVoice(!me.prefs.voice);
      else if (a === "auto") { r.auto = !r.auto; me.paintVoice(); me.save(r.i); me.speak(); }
    };
    var first = c.hidden;
    c.hidden = this.block.hidden = this.spot.hidden = false;
    this.spot.classList.toggle("still", first);
    if (first) { c.classList.add("in"); requestAnimationFrame(function () { requestAnimationFrame(function () { me.spot.classList.remove("still"); }); }); }
    this.paintVoice(); this.place(true);
    this.$("[data-a=next]").focus({ preventScroll: true });
    this.speak();
  };

  T.loop = function () {
    var me = this;
    (function tick() {
      if (!me.run) return;
      if (!me.card.hidden) me.place();
      me.raf = requestAnimationFrame(tick);
    })();
  };

  T.place = function (force) {
    var r = this.run, s = r.step; if (!s) return;
    if (r.el && !r.busy && !rendered(r.el)) { var again = lookup(s.target); if (again) { r.el = again; this.unhook(); this.hook(s, again, r.i); } }
    var el = r.el && rendered(r.el) ? r.el : null, W = innerWidth, H = innerHeight, c = this.card, pad = s.padding != null ? s.padding : 6;
    var b = el ? el.getBoundingClientRect() : null;
    var key = [b && b.left, b && b.top, b && b.width, b && b.height, W, H, c.offsetHeight, this.root.dir].join();
    if (!force && key === this.lastKey) return;
    this.lastKey = key;
    var sp = this.spot.style, cs = c.style;
    this.spot.classList.toggle("none", !b);
    if (!b) {
      sp.left = W / 2 + "px"; sp.top = H / 2 + "px"; sp.width = sp.height = "0px";
      this.block.style.clipPath = "";
      cs.left = (W - c.offsetWidth) / 2 + "px"; cs.top = Math.max(12, (H - c.offsetHeight) / 2) + "px";
      return;
    }
    var x1 = Math.max(4, b.left - pad), y1 = Math.max(4, b.top - pad), x2 = Math.min(W - 4, b.right + pad), y2 = Math.min(H - 4, b.bottom + pad);
    sp.left = x1 + "px"; sp.top = y1 + "px"; sp.width = Math.max(0, x2 - x1) + "px"; sp.height = Math.max(0, y2 - y1) + "px";
    this.root.style.setProperty("--st-spot-radius", Math.min(24, (parseFloat(getComputedStyle(el).borderTopLeftRadius) || 4) + pad) + "px");
    // Let clicks through the hole only where the step invites them, so nobody saves or deletes by accident.
    this.block.style.clipPath = s.advanceOn || s.interactive
      ? 'path(evenodd,"M0 0H' + W + "V" + H + "H0ZM" + x1 + " " + y1 + "H" + x2 + "V" + y2 + "H" + x1 + 'Z")' : "";

    var w = c.offsetWidth, h = c.offsetHeight, gap = 14, m = 12;
    if (W <= 640) { // phone: dock the card on whichever side hides less of the target
      var below = Math.max(0, y2 - (H - h - m)), above = Math.max(0, m + h - y1);
      cs.left = ""; cs.top = (below <= above ? H - h - m : m) + "px"; return;
    }
    var rtl = this.root.dir === "rtl", room = { bottom: H - y2 - gap - m - h, top: y1 - gap - m - h, right: W - x2 - gap - m - w, left: x1 - gap - m - w };
    var side = function (p) { return p === "start" ? (rtl ? "right" : "left") : p === "end" ? (rtl ? "left" : "right") : p; };
    var order = (s.placement ? [side(s.placement)] : []).concat(["bottom", side("end"), side("start"), "top"]);
    var at = order.filter(function (p) { return room[p] >= 0; })[0], x, y;
    if (at === "bottom" || at === "top") { x = rtl ? x2 - w : x1; y = at === "bottom" ? y2 + gap : y1 - gap - h; }
    else if (at) { x = at === "right" ? x2 + gap : x1 - gap - w; y = y1; }
    else { x = rtl ? x1 + gap : x2 - w - gap; y = y2 - h - gap; } // target fills the screen: sit inside its corner
    cs.left = clamp(x, m, W - w - m) + "px"; cs.top = clamp(y, m, Math.max(m, H - h - m)) + "px";
  };

  /* ---------- keyboard ---------- */
  T.key = function (e) {
    var open = !this.menu.hidden ? this.menu : this.run && !this.card.hidden ? this.card : null;
    if (!open) return;
    var typing = /^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName) || e.target.isContentEditable;
    var eat = function () { e.preventDefault(); e.stopPropagation(); };
    if (e.key === "Escape") { eat(); return open === this.menu ? this.closeMenu() : this.stop("closed"); }
    if (e.key === "Tab") {
      var step = this.run && this.run.step;
      if (step && (step.interactive || step.advanceOn) && open === this.card) return; // the target must stay reachable
      var f = Array.prototype.slice.call(open.querySelectorAll("button:not([disabled])")), k = f.indexOf(this.shadow.activeElement);
      eat(); f[(k + (e.shiftKey ? -1 : 1) + f.length) % f.length].focus(); return;
    }
    if (typing || open !== this.card) return;
    var rtl = this.root.dir === "rtl";
    if (e.key === "ArrowRight") { eat(); rtl ? this.prev() : this.next(); }
    if (e.key === "ArrowLeft") { eat(); rtl ? this.next() : this.prev(); }
  };

  /* ---------- voice ---------- */
  T.voiceFor = function () {
    if (!window.speechSynthesis) return null;
    var l = this.lang().toLowerCase(), s = l.split("-")[0], all = speechSynthesis.getVoices();
    if (!all.length) return undefined; // not loaded yet: let the browser choose
    var fit = all.filter(function (v) { return v.lang.toLowerCase().replace("_", "-").split("-")[0] === s; });
    var want = this.cfg.voice && this.cfg.voice.names && this.cfg.voice.names[s];
    return fit.filter(function (v) { return want && v.name.indexOf(want) > -1; })[0] ||
      fit.filter(function (v) { return /natural|neural|google|premium|enhanced/i.test(v.name); })[0] || fit[0] || null;
  };
  T.canSpeak = function () {
    var s = this.run && this.run.step;
    return !!(s && s.audio && this.pick(s.audio)) || this.voiceFor() !== null;
  };
  T.setVoice = function (on) {
    this.prefs.voice = on; store("l", PREF_KEY, { voice: on }); this.paintVoice();
    if (this.run) this.speak();
  };
  T.paintVoice = function () {
    var me = this, ok = this.canSpeak(), on = this.prefs.voice && ok;
    this.shadow.querySelectorAll("[data-a=voice]").forEach(function (b) {
      b.innerHTML = icon(on ? "vol" : "mute"); b.disabled = !ok; b.setAttribute("aria-pressed", String(on));
      b.title = me.t(!ok ? "noVoice" : on ? "voiceOn" : "voiceOff"); b.setAttribute("aria-label", b.title);
    });
    var a = this.$("[data-a=auto]");
    if (a && this.run) { var p = this.run.auto; a.innerHTML = icon(p ? "pause" : "play"); a.title = this.t(p ? "pause" : "play"); a.setAttribute("aria-label", a.title); a.setAttribute("aria-pressed", String(p)); }
  };
  T.hush = function () {
    this.speech = (this.speech || 0) + 1; clearTimeout(this.dwell);
    if (this.audio) { this.audio.pause(); this.audio = null; }
    if (window.speechSynthesis) speechSynthesis.cancel();
  };
  T.speak = function () {
    this.hush();
    var r = this.run, me = this; if (!r || r.busy) return;
    var s = r.step, id = this.speech, text = this.pick(s.say) || [this.pick(s.title), this.pick(s.text)].filter(Boolean).join(". ").replace(/([.!?؟:])\. /g, "$1 ");
    var advance = function (ms) {
      if (id !== me.speech || !r.auto || s.advanceOn) return; // a step that asks for a click waits for it
      me.dwell = setTimeout(function () { if (id === me.speech && me.run === r) me.next(); }, ms);
    };
    var reading = Math.max(3500, text.length * 65);
    if (!this.prefs.voice || !this.canSpeak()) return advance(reading);
    var file = s.audio && this.pick(s.audio);
    if (file) {
      var au = this.audio = new Audio(file), failed = false, fail = function () { if (!failed) { failed = true; advance(reading); } };
      au.onended = function () { advance(600); }; au.onerror = fail;
      var pr = au.play(); if (pr) pr.catch(fail);
      return;
    }
    // Sentence by sentence: Chrome cuts long speech off after about 15 seconds.
    var parts = text.match(/[^.!?؟\n]+[.!?؟]*/g) || [text], voice = this.voiceFor(), k = 0;
    parts = parts.map(function (p) { return p.trim(); }).filter(Boolean);
    (function say() {
      if (id !== me.speech) return;
      if (k >= parts.length) return advance(600);
      var u = new SpeechSynthesisUtterance(parts[k++]);
      u.lang = voice ? voice.lang : me.lang(); if (voice) u.voice = voice;
      u.rate = (me.cfg.voice && me.cfg.voice.rate) || 1;
      u.onend = say; u.onerror = function (e) { if (id === me.speech && e.error !== "interrupted" && e.error !== "canceled") advance(reading); };
      me.utter = u; // keep a reference, or Chrome may drop it before onend
      speechSynthesis.speak(u);
    })();
  };

  T.destroy = function () {
    this.token++; this.hush(); this.unhook(); cancelAnimationFrame(this.raf); this.run = null;
    this.off.forEach(function (f) { f(); }); this.host.remove();
  };

  /* ---------- public API ---------- */
  var cur = null;
  var api = {
    version: "1.0.0",
    init: function (config) {
      if (cur) cur.destroy();
      cur = new Tour(config);
      if (config.autoStart && !cur.run) {
        var seenKey = "siteTour.auto." + config.autoStart;
        if (!store("l", seenKey) && cur.find(config.autoStart)) { store("l", seenKey, 1); cur.start(config.autoStart, { voice: undefined }); }
      }
      return api;
    },
    start: function (id, opt) { return cur ? cur.start(id, opt) : false; },
    menu: function () { if (cur) cur.openMenu(); },
    next: function () { if (cur) cur.next(); },
    prev: function () { if (cur) cur.prev(); },
    stop: function () { if (cur) cur.stop("closed"); },
    /** Call after login, logout, role change or a language switch that doesn't touch <html lang>. */
    refresh: function () { if (cur) cur.refresh(); },
    destroy: function () { if (cur) cur.destroy(); cur = null; },
    /** Read-only view used by the checker. */
    get state() {
      if (!cur) return null;
      var r = cur.run;
      return { ready: true, running: !!r, busy: !!(r && r.busy), tour: r && r.tour.id, index: r ? r.i : -1, total: r ? r.steps.length : 0, issues: cur.issues,
        tours: (cur.cfg.tours || []).map(function (t) { return { id: t.id, roles: t.roles || null, available: cur.allowed(t), paths: t.steps.map(function (s) { return s.path || t.path || null; }) }; }) };
    },
    get config() { return cur && cur.cfg; }
  };
  window.SiteTour = api;
  window.dispatchEvent(new Event("site-tour:ready"));
})();
