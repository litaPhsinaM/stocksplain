// Everyday features: theme, streak, reading progress, quiz, watchlist, ⌘K search, "Today in 60 seconds",
// audio player, share cards, offline app. Personal progress is saved in this browser (localStorage) first;
// account.js syncs it across devices for signed-in users through the window.MD hooks below.
(function () {
  const MD = (window.MD = window.MD || {});
  MD.changed = MD.changed || (() => {}); // account.js replaces these
  MD.track = MD.track || (() => {});
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const base = document.body.dataset.base || "";
  const store = {
    get(k, d) { try { const v = localStorage.getItem("md:" + k); return v ? JSON.parse(v) : d; } catch (e) { return d; } },
    set(k, v) { try { localStorage.setItem("md:" + k, JSON.stringify(v)); } catch (e) {} MD.changed(k); },
  };
  // Last-writer-wins log of toggles (read/unread, star/unstar) so un-doing something on one device syncs correctly.
  function logToggle(key, on) {
    const log = store.get("log", {});
    log[key] = { on, t: Date.now() };
    store.set("log", log);
  }
  const todayLocal = () => new Date().toLocaleDateString("en-CA"); // YYYY-MM-DD

  // US market hours in New York time, wherever the visitor is. Keep these dates in sync with digest/hours.py.
  const CLOSED = ("2026-01-01 2026-01-19 2026-02-16 2026-04-03 2026-05-25 2026-06-19 2026-07-03 2026-09-07 2026-11-26 " +
    "2026-12-25 2027-01-01 2027-01-18 2027-02-15 2027-03-26 2027-05-31 2027-06-18 2027-07-05 2027-09-06 2027-11-25 2027-12-24").split(" ");
  const EARLY = ["2026-11-27", "2026-12-24", "2027-11-26"]; // close at 1 pm ET
  MD.market = (when = new Date()) => {
    const p = Object.fromEntries(new Intl.DateTimeFormat("en-CA", { timeZone: "America/New_York", year: "numeric", month: "2-digit",
      day: "2-digit", hour: "2-digit", minute: "2-digit", hourCycle: "h23", weekday: "short" }).formatToParts(when).map((x) => [x.type, x.value]));
    const day = `${p.year}-${p.month}-${p.day}`, hm = +p.hour * 100 + +p.minute, close = EARLY.includes(day) ? 1300 : 1600;
    const why = p.weekday === "Sat" || p.weekday === "Sun" ? "weekend" : CLOSED.includes(day) ? "holiday" : hm < 930 ? "before" : hm >= close ? "after" : "";
    const label = { weekend: "Market closed for the weekend", holiday: "Market closed today (holiday)",
      before: "Market opens at 9:30 am ET", after: `Market closed at ${close === 1300 ? "1 pm" : "4 pm"} ET` }[why] || "Market open";
    const sinceOpen = Math.floor(hm / 100) * 60 + (hm % 100) - 570; // minutes since 9:30 am ET
    return { open: !why, why, day, label, sinceOpen };
  };
  const esc = (t) => String(t).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

  function toast(msg) {
    const t = $("#toast");
    t.textContent = msg; t.hidden = false;
    // As a popover the toast sits in the top layer, so it shows above an open sheet/dialog (and its blurred backdrop),
    // not behind it. Re-showing it puts it above a dialog opened after it.
    if (t.showPopover) { try { if (t.matches(":popover-open")) t.hidePopover(); t.showPopover(); } catch (e) { /* not supported */ } }
    t.classList.add("on");
    clearTimeout(toast.h); toast.h = setTimeout(() => { t.classList.remove("on"); setTimeout(() => { t.hidden = true; try { t.hidePopover && t.hidePopover(); } catch (e) {} }, 250); }, 2400);
  }

  // ---------- theme ----------
  const themeBtn = $("#theme-btn");
  const effective = () => document.documentElement.dataset.theme || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
  // In the Android/iOS app, keep the phone's status bar in step with the theme (dark icons on light, and vice versa).
  function syncStatusBar() {
    const bar = window.Capacitor && window.Capacitor.Plugins && window.Capacitor.Plugins.StatusBar;
    if (!bar) return;
    const dark = effective() === "dark";
    bar.setStyle({ style: dark ? "DARK" : "LIGHT" }).catch(() => {});
    bar.setBackgroundColor({ color: dark ? "#111110" : "#f4f3ef" }).catch(() => {});
  }
  syncStatusBar();
  // Android's splash screen resets the status bar icons when it fades out (often after this first call), and so can
  // coming back from another app, so set it again once the splash is gone and on every return to the app.
  setTimeout(syncStatusBar, 1500);
  document.addEventListener("visibilitychange", () => { if (!document.hidden) syncStatusBar(); });
  matchMedia("(prefers-color-scheme: dark)").addEventListener("change", syncStatusBar);
  themeBtn && themeBtn.addEventListener("click", () => {
    const next = effective() === "dark" ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    try { localStorage.setItem("theme", next); } catch (e) {}
    syncStatusBar();
  });

  // On a phone the section tabs scroll sideways: make sure the current one (e.g. Play) is in view.
  const curTab = $(".tabs [aria-current=page]");
  if (curTab && curTab.parentElement.scrollWidth > curTab.parentElement.clientWidth) {
    curTab.parentElement.scrollLeft = curTab.offsetLeft - curTab.parentElement.offsetLeft - 8;
  }

  // ---------- streak ----------
  function markActive() {
    const days = new Set(store.get("days", []));
    const before = days.size;
    days.add(todayLocal());
    store.set("days", [...days].sort().slice(-400));
    renderStreak(before !== days.size);
  }
  function streakCount() {
    const days = new Set(store.get("days", []));
    let n = 0;
    const d = new Date();
    if (!days.has(d.toLocaleDateString("en-CA"))) d.setDate(d.getDate() - 1); // streak survives until today ends
    while (days.has(d.toLocaleDateString("en-CA"))) { n++; d.setDate(d.getDate() - 1); }
    return n;
  }
  function renderStreak(bumped) {
    const el = $("#streak"), n = streakCount();
    if (!el || !n) return;
    el.hidden = false; el.querySelector("b").textContent = n;
    el.title = `${n}-day streak: days in a row you've read a story or taken the quiz`;
    if (bumped) { el.classList.remove("pop"); void el.offsetWidth; el.classList.add("pop"); toast(n > 1 ? `🔥 ${n}-day streak! Keep it going.` : "🔥 Streak started! Come back tomorrow."); }
  }
  renderStreak(false);

  // ---------- reading progress ----------
  const actions = $(".actions");
  const day = actions && actions.dataset.day;
  const total = actions ? +actions.dataset.total : 0;
  function renderRead() {
    if (!day) return;
    const read = store.get("read:" + day, []);
    $$("[data-read]").forEach((b) => {
      const on = read.includes(b.dataset.read);
      b.setAttribute("aria-pressed", on);
      b.querySelector(".lbl").textContent = on ? "Read" : "Mark as read";
      b.closest(".ep")?.classList.toggle("is-read", on);
    });
    $$(".sc[data-story]").forEach((c) => c.classList.toggle("is-read", read.includes(c.dataset.story)));
    const n = read.filter((id) => document.getElementById(id)).length;
    if ($("#read-n")) {
      $("#read-n").textContent = n;
      $("#ring-fg").style.strokeDashoffset = 94.25 * (1 - (total ? n / total : 0));
      $("#read-msg").textContent = n === 0 ? "Tap ✓ on each story when you're done" : n < total ? `${total - n} to go · tap for the next` : "All done today 🎉";
    }
  }
  document.addEventListener("click", (e) => {
    const b = e.target.closest("[data-read]");
    if (!b) return;
    const read = new Set(store.get("read:" + day, []));
    const on = !read.has(b.dataset.read);
    on ? (read.add(b.dataset.read), markActive(), MD.track("story_read", { id: b.dataset.read })) : read.delete(b.dataset.read);
    logToggle(`read:${day}:${b.dataset.read}`, on);
    store.set("read:" + day, [...read]);
    renderRead();
    if (read.size === total && total) toast("🎉 You've read everything today!");
    else if (on && b.closest("dialog.sheet")) toast("✓ Marked as read. Tap “Next story” to keep going");
  });
  renderRead();
  // ---------- story sheets: tap a card to read, ✓ to mark read, then on to the next ----------
  const sheets = $$("dialog.sheet.story");   // episode stories: these count toward "N of M read"
  const allSheets = $$("dialog.sheet");      // plus top stories, things to know, concept
  function openStory(id) {
    const d = document.getElementById(id);
    if (!d || !d.classList.contains("sheet")) return false;
    $$("dialog[open]").forEach((x) => x !== d && x.close());
    if (!d.open) d.showModal();
    d.scrollTop = 0;
    history.replaceState(null, "", "#" + id);
    MD.track("story_open", { id });
    return true;
  }
  function nextUnread(afterId) {
    const read = store.get("read:" + day, []);
    const ids = sheets.map((d) => d.id);
    const start = afterId ? ids.indexOf(afterId) + 1 : 0;
    return [...ids.slice(start), ...ids.slice(0, start)].find((id) => !read.includes(id) && id !== afterId);
  }
  function goNext(fromId) {
    const next = nextUnread(fromId);
    if (next) return openStory(next);
    $$("dialog.sheet[open]").forEach((d) => d.close());
    toast("🎉 That's every story. Try the quiz!");
    $("#quiz")?.scrollIntoView({ behavior: "smooth", block: "start" });
  }
  allSheets.forEach((d) => {
    d.addEventListener("click", (e) => { if (e.target === d || e.target.closest("[data-sheet-close]")) d.close(); });
    d.addEventListener("close", () => { if (location.hash === "#" + d.id) history.replaceState(null, "", location.pathname + location.search); });
  });
  document.addEventListener("click", (e) => {
    const card = !e.target.closest("[data-share]") && e.target.closest("[data-story]");  // Share on a card shares, doesn't open
    if (card) return void openStory(card.dataset.story);
    const nx = e.target.closest("[data-next-story]");
    if (nx) return void goNext(nx.closest("dialog").id);
    const a = e.target.closest('a[href^="#"]');
    if (a && a.getAttribute("href").length > 1 && openStory(a.getAttribute("href").slice(1))) {
      e.preventDefault();
      a.closest("dialog:not(.sheet)")?.close();
    }
  });
  addEventListener("hashchange", () => openStory(location.hash.slice(1)));
  if (location.hash.length > 1) setTimeout(() => openStory(decodeURIComponent(location.hash.slice(1))), 0);
  // ---------- swipeable card stack (phones): swipe the top card away, the next comes from behind ----------
  function initStack(root) {
    const cards = $$(".stack-card:not(.stack-end)", root), end = $("[data-stack-end]", root);
    const hint = root.parentElement.querySelector("[data-stack-hint]");
    let i = 0, drag = null, moved = false;
    function layout() {
      [...cards, end].forEach((c, k) => {
        const off = k - i;
        c.style.transition = "transform .35s cubic-bezier(.2,.9,.3,1), opacity .3s";
        if (off < 0) { c.style.opacity = 0; c.style.pointerEvents = "none"; c.classList.remove("top"); return; }
        c.style.transform = `translateY(${Math.min(off, 3) * 14}px) scale(${1 - Math.min(off, 3) * 0.05})`;
        c.style.opacity = off > 2 ? 0 : 1;
        c.style.zIndex = 100 - off;
        c.style.pointerEvents = off === 0 ? "auto" : "none";
        c.classList.toggle("top", off === 0);
      });
    }
    function fling(c, dx, dy) {
      const up = dy < 0 && Math.abs(dy) >= Math.abs(dx);
      c.style.transition = "transform .3s ease-in, opacity .3s ease-in";
      c.style.transform = up ? `translateY(-130%) rotate(${dx * 0.03}deg)` : `translate(${dx > 0 ? 140 : -140}%, ${dy}px) rotate(${dx > 0 ? 18 : -18}deg)`;
      c.style.opacity = 0;
      setTimeout(() => { i++; layout(); }, 220);
      if (hint) hint.hidden = true;
      MD.track("stack_swipe", { n: i + 1 });
    }
    root.addEventListener("pointerdown", (e) => {
      const c = e.target.closest(".stack-card.top");
      if (!c || e.target.closest("button")) return;
      drag = { c, x: e.clientX, y: e.clientY, id: e.pointerId }; moved = false;
      c.style.transition = "none";
      try { c.setPointerCapture(e.pointerId); } catch (err) { /* some browsers refuse; the drag still works without it */ }
    });
    root.addEventListener("pointermove", (e) => {
      if (!drag || e.pointerId !== drag.id) return;
      const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
      if (Math.abs(dx) + Math.abs(dy) > 8) moved = true;
      drag.c.style.transform = `translate(${dx}px, ${Math.min(dy, 40)}px) rotate(${dx * 0.04}deg)`;
    });
    const release = (e) => {
      if (!drag || e.pointerId !== drag.id) return;
      const dx = e.clientX - drag.x, dy = e.clientY - drag.y, c = drag.c;
      drag = null;
      if (dy < -70 || Math.abs(dx) > 90) fling(c, dx, dy); else layout();  // not far enough: spring back
      setTimeout(() => (moved = false), 0);  // only the click fired by this same gesture is ignored
    };
    root.addEventListener("pointerup", release);
    root.addEventListener("pointercancel", release);
    // A drag must not count as a tap (taps open the story through the normal [data-story] handler).
    root.addEventListener("click", (e) => { if (moved) { e.stopPropagation(); e.preventDefault(); moved = false; } }, true);
    root.addEventListener("keydown", (e) => {
      const c = e.target.closest(".stack-card.top");
      if (!c) return;
      if (e.key === "ArrowUp" || e.key === "ArrowRight") { e.preventDefault(); fling(c, 0, -100); }
      if (e.key === "Enter" && c.dataset.story) { e.preventDefault(); c.click(); }
    });
    root.addEventListener("click", (e) => { if (e.target.closest("[data-stack-restart]")) { i = 0; layout(); } });
    layout();
  }
  $$("[data-stack]").forEach(initStack);

  // Yesterday's digest still up (today's not generated yet)? Say so instead of pretending it's today's.
  // Compared with the New York date: the digest is a US-market day, so a visitor abroad isn't told it's late.
  const mkt = MD.market();
  const stale = $("#stale");
  if (stale && stale.dataset.date < mkt.day) {
    stale.hidden = false;
    const live = $("[data-live]", stale);
    if (live && !mkt.open) live.textContent = `${mkt.label}: prices are from the last close. Games and lessons are open.`;
  }
  // Today's call is scored at the first market-hours update 20+ hours later: "tomorrow" only if that's tomorrow.
  const call = $("[data-call-sym]");
  if (call) {
    let t = new Date(Date.now() + 20 * 3600e3);
    for (let i = 0; i < 1500 && !MD.market(t).open; i++) t = new Date(t.getTime() + 15 * 60e3);
    const tmr = MD.market(new Date(Date.now() + 24 * 3600e3)).day;
    if (MD.market(t).day !== tmr) {
      const wd = t.toLocaleDateString("en-US", { timeZone: "America/New_York", weekday: "long" });
      $$("[data-settle]", call).forEach((el) => { el.textContent = el.dataset.settle === "pos" ? `${wd}’s` : wd; });
    }
  }
  // "as of" lines under prices: say whether the market is open, and flag prices that stopped updating.
  $$("[data-asof]").forEach((el) => {
    const age = (Date.now() - new Date(el.dataset.asof)) / 60000;
    const st = $("[data-mkt]", el);
    if (!st || isNaN(age)) return;
    st.textContent = mkt.open && age > 45 && mkt.sinceOpen > 45 ? `⚠ Market open, but these prices are ${age < 90 ? Math.round(age) + " min" : Math.round(age / 60) + " h"} old (update delayed)`
      : mkt.open ? "Market open · updates every 15 min" : `${mkt.label} · updates resume at the next open`;
  });

  // First-visit intro: shown until dismissed or until the visitor has used the app on another day.
  const intro = $("#intro");
  if (intro) {
    const seen = store.get("intro_hidden", false) || store.get("days", []).some((d) => d !== todayLocal());
    intro.hidden = seen;
    intro.addEventListener("click", (e) => { if (e.target.closest("[data-dismiss-intro]")) { intro.hidden = true; store.set("intro_hidden", true); } });
  }

  $("#next-unread") && $("#next-unread").addEventListener("click", () => {
    const next = nextUnread(null);
    next ? openStory(next) : $("#quiz")?.scrollIntoView({ behavior: "smooth", block: "start" });
  });

  // ---------- quiz ----------
  const quiz = $("#quiz");
  if (quiz) {
    const key = "quiz:" + quiz.dataset.day;
    const answers = store.get(key, {});
    const qs = $$(".q", quiz);
    const show = (q, pick, animate) => {
      const right = +q.dataset.answer;
      $$(".q-opt", q).forEach((o) => {
        const i = +o.dataset.opt;
        o.disabled = true;
        o.classList.toggle("right", i === right);
        o.classList.toggle("wrong", i === pick && pick !== right);
      });
      q.classList.add("done", pick === right ? "ok" : "no");
      $(".q-exp", q).hidden = false;
      $(".q-exp", q).dataset.verdict = pick === right ? "Correct!" : "Not quite.";
      if (animate && pick === right) q.classList.add("burst");
    };
    const score = () => {
      const done = Object.keys(answers).length;
      const right = qs.filter((q) => answers[q.dataset.q] === +q.dataset.answer).length;
      const status = $("#quiz-status");
      if (status) status.textContent = done === qs.length ? `You scored ${right}/${qs.length}` : `${qs.length} questions`;
      if (done === qs.length) { const s = $("#quiz-score"); s.hidden = false; s.textContent = `${right} / ${qs.length}`; }
      return { done, right };
    };
    qs.forEach((q) => {
      if (q.dataset.q in answers) show(q, answers[q.dataset.q], false);
      $$(".q-opt", q).forEach((o) => o.addEventListener("click", () => {
        answers[q.dataset.q] = +o.dataset.opt;
        store.set(key, answers);
        show(q, +o.dataset.opt, true);
        markActive();
        const { done, right } = score();
        if (done === qs.length) {
          toast(right === qs.length ? "🏆 Perfect score!" : `Quiz done: ${right}/${qs.length}. See you tomorrow!`);
          MD.track("quiz_done", { right, of: qs.length });
        }
      }));
    });
    score();
    MD.refreshQuiz = () => {  // answers arriving from another device
      Object.assign(answers, store.get(key, {}));
      qs.forEach((q) => { if (q.dataset.q in answers && !q.classList.contains("done")) show(q, answers[q.dataset.q], false); });
      score();
    };
  }

  // ---------- watchlist (stars) ----------
  function renderStars() {
    const stars = store.get("stars", []);
    $$("[data-star]").forEach((b) => {
      const on = stars.includes(b.dataset.star);
      b.setAttribute("aria-pressed", on);
      b.textContent = "starLabel" in b.dataset ? (on ? "★ Following" : `☆ Follow${b.classList.contains("stk-follow") ? " " + b.dataset.star : ""}`) : on ? "★" : "☆";
      b.classList.toggle("on", on);
      b.setAttribute("aria-label", `${on ? "Remove" : "Add"} ${b.dataset.star} ${on ? "from" : "to"} your watchlist`);
    });
    // starred companies float to the top, in the order they were starred
    for (const list of $$(".cos, .earn")) {
      const rows = $$(":scope > li", list);
      rows.sort((a, b) => {
        const ia = stars.indexOf(a.dataset.sym), ib = stars.indexOf(b.dataset.sym);
        return (ia < 0 ? 1e9 : ia) - (ib < 0 ? 1e9 : ib);
      }).forEach((r) => { r.classList.toggle("starred", stars.includes(r.dataset.sym)); list.appendChild(r); });
    }
  }
  document.addEventListener("click", (e) => {
    const b = e.target.closest("[data-star]");
    if (!b) return;
    e.stopPropagation();
    const stars = store.get("stars", []);
    const i = stars.indexOf(b.dataset.star);
    i < 0 ? stars.push(b.dataset.star) : stars.splice(i, 1);
    logToggle("star:" + b.dataset.star, i < 0);
    store.set("stars", stars);
    if (i < 0) MD.track("star", { sym: b.dataset.star });
    renderStars();
    toast(i < 0 ? `★ Following ${b.dataset.star}` : `Stopped following ${b.dataset.star}`);
    // First follow and no daily email yet: offer it right there (that's what makes following useful)
    const fs = $("#follow-sheet");
    const subscribed = $$("[data-daily-mail]").some((c) => c.classList.contains("dm-done"));
    let shown = false;
    try { shown = !!sessionStorage.getItem("fs_shown"); } catch (err) {}
    if (i < 0 && fs && !subscribed && !shown) {
      try { sessionStorage.setItem("fs_shown", "1"); } catch (err) {}
      $$("[data-fs-sym]", fs).forEach((el) => (el.textContent = b.dataset.star));
      fs.showModal();
      MD.track("follow_prompt", { sym: b.dataset.star });
    }
  }, true);
  { const fs = $("#follow-sheet"); fs && fs.addEventListener("click", (e) => { if (e.target === fs || e.target.closest("[data-sheet-close]")) fs.close(); }); }
  renderStars();

  // Redraw everything personal, e.g. after account.js merges in progress from another device.
  Object.assign(MD, { store, toast, todayLocal, logToggle,
    refresh() { renderStreak(false); renderRead(); renderStars(); MD.refreshQuiz && MD.refreshQuiz(); } });

  // ---------- phone tab bar: "More" sheet ----------
  const more = $("#more");
  if (more) {
    document.addEventListener("click", (e) => { if (e.target.closest("[data-more]")) more.showModal(); });
    more.addEventListener("click", (e) => { if (e.target === more || e.target.closest("[data-sheet-close]")) more.close(); });
  }

  // ---------- ⌘K search ----------
  const pal = $("#palette"), palQ = $("#pal-q"), palRes = $("#pal-res"), palHint = $("#pal-hint");
  let index = null, sel = 0;
  async function openSearch() {
    if (!pal) return;
    pal.showModal(); palQ.value = ""; palRes.innerHTML = ""; palHint.hidden = false; palQ.focus();
    if (!index) {
      try { index = await (await fetch(base + "search.json")).json(); } catch (e) { index = []; palHint.textContent = "Search works once the site is online."; }
    }
  }
  function runSearch() {
    const q = palQ.value.trim().toLowerCase();
    const words = q.split(/\s+/).filter(Boolean);
    palHint.hidden = !!q;
    if (!q || !index) { palRes.innerHTML = ""; return; }
    const hits = index.map((r) => {
      const hay = (r.t + " " + r.s + " " + r.m).toLowerCase(), title = r.t.toLowerCase();
      if (!words.every((w) => hay.includes(w))) return null;
      return { r, score: words.reduce((s, w) => s + (title.includes(w) ? 3 : 1), 0) + (title.startsWith(q) ? 5 : 0) };
    }).filter(Boolean).sort((a, b) => b.score - a.score || (b.r.d || "").localeCompare(a.r.d || "")).slice(0, 12);
    sel = 0;
    palRes.innerHTML = hits.length ? hits.map(({ r }, i) => `<li role="option" aria-selected="${i === 0}"><a href="${base + r.u}">
      <span class="pal-k k-${r.k.toLowerCase()}">${esc(r.k)}</span><span class="pal-t">${esc(r.t)}</span>
      <span class="pal-s">${esc(r.s.slice(0, 110))}${r.s.length > 110 ? "…" : ""}</span><span class="pal-m">${esc(r.m)}${r.d ? " · " + r.d : ""}</span></a></li>`).join("")
      : `<li class="pal-none">No results for “${esc(q)}”</li>`;
  }
  function moveSel(d) {
    const items = $$("li[role=option]", palRes);
    if (!items.length) return;
    items[sel].setAttribute("aria-selected", false);
    sel = (sel + d + items.length) % items.length;
    items[sel].setAttribute("aria-selected", true);
    items[sel].scrollIntoView({ block: "nearest" });
  }
  if (pal) {
    palQ.addEventListener("input", runSearch);
    palQ.addEventListener("keydown", (e) => {
      if (e.key === "Escape") { e.preventDefault(); pal.close(); return; }  // one press closes (a search box would clear first)
      if (e.key === "ArrowDown") { e.preventDefault(); moveSel(1); }
      if (e.key === "ArrowUp") { e.preventDefault(); moveSel(-1); }
      if (e.key === "Enter") { const a = $("li[aria-selected=true] a", palRes); if (a) { pal.close(); location.href = a.href; } }
    });
    // close on pick too, so a result on this same page (just a #hash jump) doesn't leave the palette open
    pal.addEventListener("click", (e) => { if (e.target === pal || e.target.closest("a")) pal.close(); });
  }
  $$("[data-search]").forEach((b) => b.addEventListener("click", openSearch));
  document.addEventListener("keydown", (e) => {
    if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") { e.preventDefault(); openSearch(); }
    else if (e.key === "/" && !/input|textarea/i.test(document.activeElement.tagName)) { e.preventDefault(); openSearch(); }
  });

  // ---------- Today in 60 seconds ----------
  const stories = $("#stories");
  const slides = $("#slides-data") ? JSON.parse($("#slides-data").textContent) : [];
  let cur = 0, timer = null, started = 0, paused = false, remaining = 0;
  const DUR = 9000;
  function renderSlide() {
    const s = slides[cur];
    $("#st-bars").innerHTML = slides.map((_, i) => `<span class="${i < cur ? "full" : ""}"><i ${i === cur ? 'class="run"' : ""}></i></span>`).join("");
    const mood = s.mood ? `<div class="st-mood"><b>${s.mood.score}</b> Market mood: ${esc(s.mood.label)}</div>` : "";
    const extra = s.why ? `<p class="st-why"><span>Why it matters</span>${esc(s.why)}</p>` : s.lesson ? `<p class="st-why"><span>The lesson</span>${esc(s.lesson)}</p>` : "";
    const share = s.share ? `<button class="st-share" type="button" data-share data-url="${esc(s.share)}" data-kind="${esc(s.label || "Stocksplain")}" data-title="${esc(s.title)}" data-text="${esc(s.text)}">Share ↗</button>` : "";
    const cta = s.href ? `<a class="st-cta" href="${esc(s.href)}" data-st-close>${s.kind === "quiz" ? "Take the quiz →" : "Read the full story →"}</a>` : "";
    $("#st-card").className = "st-card k-" + s.kind;
    $("#st-card").innerHTML = s.kind === "cover"
      ? `<div class="st-brand">Stocksplain</div><div class="st-label">Today in 60 seconds</div><h2>${esc(s.title)}</h2>${mood}<p>${esc(s.text)}</p><div class="st-tap">Tap the right side for the next card · left to go back · hold to pause</div>`
      : `<div class="st-label">${esc(s.label)}</div><h2>${esc(s.title)}</h2><p>${esc(s.text)}</p>${extra}<div class="st-acts">${cta}${share}</div>`;
    $("#st-card").classList.remove("in"); void $("#st-card").offsetWidth; $("#st-card").classList.add("in");
    schedule(DUR);
  }
  function schedule(ms) {
    clearTimeout(timer); started = Date.now(); remaining = ms;
    const bar = $("#st-bars .run");
    if (bar) { bar.style.animationDuration = ms + "ms"; bar.style.animationPlayState = "running"; }
    timer = setTimeout(() => go(1), ms);
  }
  function go(d) {
    if (cur + d >= slides.length) return closeStories(true);
    cur = Math.max(0, cur + d);
    renderSlide();
  }
  function pause(on) {
    const bar = $("#st-bars .run");
    if (on && !paused) { paused = true; clearTimeout(timer); remaining -= Date.now() - started; if (bar) bar.style.animationPlayState = "paused"; }
    else if (!on && paused) { paused = false; schedule(remaining); if (bar) bar.style.animationPlayState = "running"; }
  }
  let opener = null;
  function openStories() {
    if (!slides.length) return;
    opener = document.activeElement;
    cur = 0; paused = false; stories.hidden = false; document.body.classList.add("noscroll");
    MD.track("stories_open");
    renderSlide(); markActive();
    $("#st-x").focus();
  }
  function closeStories(finished, toStory) {
    clearTimeout(timer); stories.hidden = true; document.body.classList.remove("noscroll");
    if (!toStory && opener && opener.focus) opener.focus({ preventScroll: true });
    if (finished === true) toast("✓ You're caught up for today");
  }
  if (stories) {
    $$("[data-stories]").forEach((b) => b.addEventListener("click", openStories));
    $("#st-x").addEventListener("click", () => closeStories());
    $("#st-next").addEventListener("click", () => go(1));
    $("#st-prev").addEventListener("click", () => go(-1));
    stories.addEventListener("click", (e) => {
      if (e.target.closest("[data-st-close]")) closeStories(false, true);
      if (e.target.closest("[data-share]")) pause(true);  // hold this card while the share sheet is open; the next tap resumes
    });
    let downAt = 0, x0 = 0;
    stories.addEventListener("pointerdown", (e) => { downAt = Date.now(); x0 = e.clientX; pause(true); });
    stories.addEventListener("pointerup", (e) => {
      pause(false);
      const dx = e.clientX - x0;
      if (Math.abs(dx) > 60) go(dx < 0 ? 1 : -1);
    });
    document.addEventListener("keydown", (e) => {
      if (stories.hidden) return;
      if (e.key === "ArrowRight" || e.key === " ") { e.preventDefault(); go(1); }
      if (e.key === "ArrowLeft") go(-1);
      if (e.key === "Escape") closeStories();
      if (e.key === "Tab") { // keep keyboard focus inside the overlay
        const f = $$("button, a[href]", stories), i = f.indexOf(document.activeElement);
        e.preventDefault(); f[(i + (e.shiftKey ? -1 : 1) + f.length) % f.length].focus();
      }
    });
  }

  // ---------- audio player ----------
  const player = $("#player"), audio = $("#audio");
  if (player && audio) {
    const fmt = (s) => isFinite(s) ? `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}` : "0:00";
    const playBtn = $("#pl-play"), seek = $("#pl-seek");
    const speeds = [1, 1.25, 1.5, 0.75];
    const sync = () => { playBtn.textContent = audio.paused ? "▶" : "❚❚"; playBtn.setAttribute("aria-label", audio.paused ? "Play" : "Pause"); };
    $$("[data-listen]").forEach((b) => b.addEventListener("click", () => { player.hidden = false; audio.play(); markActive(); MD.track("listen"); }));
    playBtn.addEventListener("click", () => (audio.paused ? audio.play() : audio.pause()));
    audio.addEventListener("play", sync); audio.addEventListener("pause", sync);
    audio.addEventListener("loadedmetadata", () => ($("#pl-dur").textContent = fmt(audio.duration)));
    audio.addEventListener("timeupdate", () => {
      $("#pl-cur").textContent = fmt(audio.currentTime);
      if (audio.duration) seek.value = (audio.currentTime / audio.duration) * 1000;
    });
    audio.addEventListener("ended", () => toast("✓ Briefing finished. Nice!"));
    seek.addEventListener("input", () => { if (audio.duration) audio.currentTime = (seek.value / 1000) * audio.duration; });
    $("#pl-speed").addEventListener("click", (e) => {
      const next = speeds[(speeds.indexOf(audio.playbackRate) + 1) % speeds.length];
      audio.playbackRate = next; e.currentTarget.textContent = next + "×";
    });
    $("#pl-tx").addEventListener("click", (e) => {
      const s = $("#pl-script"); s.hidden = !s.hidden; e.currentTarget.setAttribute("aria-expanded", !s.hidden);
    });
    $("#pl-x").addEventListener("click", () => { audio.pause(); player.hidden = true; });
  }

  // ---------- share cards ----------
  function wrap(ctx, text, maxW, maxLines) {
    const words = text.split(/\s+/), lines = [];
    let line = "";
    for (const w of words) {
      const test = line ? line + " " + w : w;
      if (ctx.measureText(test).width > maxW && line) { lines.push(line); line = w; } else line = test;
    }
    if (line) lines.push(line);
    if (lines.length > maxLines) { lines.length = maxLines; lines[maxLines - 1] = lines[maxLines - 1].replace(/\s*\S*$/, "…"); }
    return lines;
  }
  async function shareCard(kind, title, text) {
    const W = 1080, H = 1350, c = document.createElement("canvas");
    c.width = W; c.height = H;
    const x = c.getContext("2d");
    const g = x.createLinearGradient(0, 0, W, H);
    g.addColorStop(0, "#0f2a23"); g.addColorStop(1, "#111110");
    x.fillStyle = g; x.fillRect(0, 0, W, H);
    const font = '-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif';
    // brand
    x.fillStyle = "#1f6f5c"; x.beginPath(); x.roundRect(80, 80, 64, 64, 16); x.fill();
    x.strokeStyle = "#fff"; x.lineWidth = 7; x.lineCap = x.lineJoin = "round";
    x.beginPath(); x.moveTo(96, 124); x.lineTo(110, 110); x.lineTo(119, 119); x.lineTo(130, 104); x.stroke();
    x.fillStyle = "#f0efec"; x.font = `700 38px ${font}`; x.fillText("Stocksplain", 166, 125);
    x.fillStyle = "#5cc0a2"; x.font = `700 28px ${font}`; x.fillText(kind.toUpperCase(), 80, 260);
    x.fillStyle = "#ffffff"; x.font = `800 72px ${font}`;
    let y = 350;
    for (const l of wrap(x, title, W - 160, 5)) { x.fillText(l, 80, y); y += 86; }
    x.fillStyle = "#c3c2b7"; x.font = `400 38px ${font}`; y += 30;
    for (const l of wrap(x, text, W - 160, 8)) { x.fillText(l, 80, y); y += 54; }
    x.fillStyle = "#2c2c2a"; x.fillRect(80, H - 170, W - 160, 2);
    x.fillStyle = "#f0efec"; x.font = `700 32px ${font}`; x.fillText("Learn the market in 5 minutes a day", 80, H - 105);
    x.fillStyle = "#8f8e86"; x.font = `400 28px ${font}`; x.fillText(location.host || "market digest", 80, H - 62);
    const blob = await new Promise((r) => c.toBlob(r, "image/png"));
    const file = new File([blob], "market-digest.png", { type: "image/png" });
    if (navigator.canShare && navigator.canShare({ files: [file] })) {
      try { await navigator.share({ files: [file], title, text: `${title}, via Stocksplain` }); return; } catch (e) { if (e.name === "AbortError") return; }
    }
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob); a.download = "market-digest.png"; a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 2000);
    toast("Image saved, ready to post");
  }
  // Share a LINK (not just a picture): the chat shows the story's own preview image and summary, and a tap opens the
  // story's page, so friends can read it, check the sources and see the rest of the day. ?ref=share lets the admin
  // page count how many visitors each share brings in.
  const firstSentence = (t) => ((t || "").match(/^[\s\S]{40,}?[.!?](?=\s|$)/) || [(t || "").slice(0, 160)])[0];
  let shareSheet;
  function shareLink(b) {
    const url = b.dataset.url + (b.dataset.url.includes("?") ? "&" : "?") + "ref=share";
    const title = b.dataset.title, line = firstSentence(b.dataset.text);
    const kind = b.closest("[data-story-page]") ? "page" : b.closest("dialog") ? "sheet" : "card";
    const done = (via) => MD.track("share", { via, kind, path: new URL(b.dataset.url).pathname.slice(0, 80) });
    if (navigator.share) {
      navigator.share({ title, text: `${title}\n${line}`, url })
        .then(() => done("native"), (e) => { if (e.name !== "AbortError") openShareSheet(); });
      return;
    }
    openShareSheet();
    function openShareSheet() {
      if (!shareSheet) {
        shareSheet = document.createElement("dialog");
        shareSheet.className = "sheet share-sheet";
        shareSheet.setAttribute("aria-label", "Share this story");
        document.body.append(shareSheet);
        shareSheet.addEventListener("click", (e) => { if (e.target === shareSheet || e.target.closest("[data-sheet-close]")) shareSheet.close(); });
      }
      const msg = encodeURIComponent(`${title}\n${line}\n${url}`), u = encodeURIComponent(url), t = encodeURIComponent(title);
      const opt = (via, href, label) => `<a class="sh-opt" data-via="${via}" href="${href}" target="_blank" rel="noopener">${label}</a>`;
      shareSheet.innerHTML = `<div class="sheet-grab" aria-hidden="true"></div>
        <div class="sh-head"><b>Share this story</b><button class="close" type="button" data-sheet-close aria-label="Close">×</button></div>
        <p class="sh-title">${esc(title)}</p>
        <div class="sh-grid">
          ${opt("whatsapp", "https://wa.me/?text=" + msg, "💬 WhatsApp")}
          ${opt("telegram", `https://t.me/share/url?url=${u}&text=${t}`, "✈️ Telegram")}
          ${opt("x", `https://x.com/intent/post?text=${t}&url=${u}`, "𝕏 Post")}
          ${opt("email", `mailto:?subject=${t}&body=${msg}`, "✉️ Email")}
          <button class="sh-opt" type="button" data-copy>🔗 Copy link</button>
          <button class="sh-opt" type="button" data-image>🖼 Save image</button>
        </div>`;
      shareSheet.querySelectorAll("a.sh-opt").forEach((a) => a.addEventListener("click", () => { done(a.dataset.via); shareSheet.close(); }));
      shareSheet.querySelector("[data-copy]").addEventListener("click", async () => {
        try { await navigator.clipboard.writeText(url); toast("Link copied, paste it anywhere"); done("copy"); }
        catch (e) { toast("Copy this link: " + url); }
        shareSheet.close();
      });
      shareSheet.querySelector("[data-image]").addEventListener("click", () => {
        shareSheet.close(); shareCard(b.dataset.kind, title, b.dataset.text); done("image");
      });
      shareSheet.showModal();
    }
  }
  document.addEventListener("click", (e) => {
    const b = e.target.closest("[data-share]");
    if (!b) return;
    if (b.dataset.url) shareLink(b);
    else { shareCard(b.dataset.kind, b.dataset.title, b.dataset.text); MD.track("share", { via: "image" }); }
  });

  // ---------- Android app: the BACK button closes whatever is open before it leaves the page or the app ----------
  const capApp = window.Capacitor && window.Capacitor.Plugins && window.Capacitor.Plugins.App;
  if (capApp && capApp.addListener) {
    capApp.addListener("backButton", ({ canGoBack }) => {
      const tip = $("#tip");
      if (tip && !tip.hidden) return void (tip.hidden = true);
      if (stories && !stories.hidden) return closeStories();
      const open = $$("dialog[open]");
      if (open.length) return open[open.length - 1].close();
      if (canGoBack) history.back();
      else capApp.exitApp();
    });
  }

  // ---------- offline / installable app ----------
  if ("serviceWorker" in navigator && location.protocol.startsWith("http")) {
    addEventListener("load", () => navigator.serviceWorker.register(base + "sw.js", { updateViaCache: "none" })
      .then((r) => r.update()).catch(() => {}));
    // When a new version takes over, reload once so the page isn't a mix of old and new.
    // (Only when replacing an older version: a first visit has no controller yet and shouldn't reload.)
    const hadController = !!navigator.serviceWorker.controller;
    let reloaded = false;
    navigator.serviceWorker.addEventListener("controllerchange", () => { if (hadController && !reloaded) { reloaded = true; location.reload(); } });
  }
  // ---------- keep the two columns even on wide screens ----------
  // On quiet news days the sidebar runs far past the stories, leaving an empty gap on the left. Move its last cards
  // under the stories (two side by side) until the columns are about even; put them back on narrow screens.
  const sideCol = $(".col-side"), mainCol = $(".col-main");
  if (sideCol && mainCol) {
    const wide = matchMedia("(min-width: 1081px)");
    const order = [...sideCol.children];
    let more = null;
    const balance = () => {
      if (more) { order.forEach((c) => sideCol.appendChild(c)); more.remove(); more = null; }
      sideCol.classList.remove("tall");
      if (!wide.matches) return;
      const cards = [...sideCol.children];
      while (cards.length > 2 && sideCol.offsetHeight > mainCol.offsetHeight + 120) {
        if (!more) { more = document.createElement("div"); more.className = "side-more"; mainCol.appendChild(more); }
        more.prepend(cards.pop());
      }
      if (sideCol.offsetHeight > innerHeight - 100) sideCol.classList.add("tall");  // too tall to stick in place
    };
    addEventListener("load", () => { balance(); setTimeout(balance, 800); });
    wide.addEventListener("change", balance);
  }
  // "Show all N companies" on the Today page
  document.addEventListener("click", (e) => {
    const b = e.target.closest("[data-co-more]");
    if (!b) return;
    const list = b.parentElement.querySelector(".cos");
    const all = list.classList.toggle("all");
    b.textContent = all ? "Show fewer" : `Show all ${list.children.length} companies`;
  });
  // Play: one pane at a time (Portfolio / Games / Friends) from the sub-tabs; #range, #lb etc. open the pane they're in
  const playApp = $(".play-app");
  if (playApp && $("[data-pane-link]")) {  // panes are off while Games/Friends are paused (one simple Play page)
    const PANES = ["portfolio", "games", "friends"];
    const setPane = (p, fromClick) => {
      playApp.dataset.show = p;
      $$("[data-pane-link]").forEach((a) => (a.dataset.paneLink === p ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current")));
      if (fromClick) { history.replaceState(null, "", "#" + p); scrollTo({ top: 0 }); MD.track("play_pane", { p }); }
    };
    const fromHash = () => {
      const h = decodeURIComponent(location.hash.slice(1));
      if (PANES.includes(h)) return h;
      const el = h && document.getElementById(h);
      const tag = el && (el.closest("[data-pane]") || (["lb"].includes(h) && { dataset: { pane: "friends" } }) || (h === "trendbot" && { dataset: { pane: "games" } }));
      return tag ? tag.dataset.pane.split(" ")[0] : "portfolio";
    };
    setPane(fromHash());
    addEventListener("hashchange", () => setPane(fromHash()));
    document.addEventListener("click", (e) => {
      const a = e.target.closest("[data-pane-link]");
      if (!a) return;
      e.preventDefault();
      setPane(a.dataset.paneLink, true);
    });
  }
  // Today: Market snapshot card, one panel at a time (Mood / Economy / Companies / Earnings)
  const snap = $("[data-snap-box]");
  if (snap) {
    const pick = (k) => {
      $$("[data-snap-tab]", snap).forEach((b) => b.setAttribute("aria-selected", b.dataset.snapTab === k));
      $$("[data-snap]", snap).forEach((p) => (p.hidden = p.dataset.snap !== k));
    };
    snap.addEventListener("click", (e) => { const b = e.target.closest("[data-snap-tab]"); if (b) pick(b.dataset.snapTab); });
    const first = $("[data-snap-tab]", snap);
    first ? pick(first.dataset.snapTab) : (snap.hidden = true);
  }
  // Why stocks moved: badge the moves that weren't there on the last visit (first visit: nothing is "new")
  const wmCards = $$("[data-wm-key]");
  if (wmCards.length) {
    const seen = store.get("wm_seen", null);
    if (seen) wmCards.forEach((c) => {
      if (!seen.includes(c.dataset.wmKey)) $(".wm-name", c)?.insertAdjacentHTML("beforeend", '<span class="wm-new">New</span>');
    });
    const keys = wmCards.map((c) => c.dataset.wmKey);
    setTimeout(() => store.set("wm_seen", [...new Set([...keys, ...(seen || [])])].slice(0, 120)), 4000);
  }
  // "Copy" buttons for ready-made text (admin's post, a stock page's Reddit reply)
  document.addEventListener("click", async (e) => {
    const b = e.target.closest("[data-copy-from]");
    if (!b) return;
    const box = $(b.dataset.copyFrom);
    if (!box) return;
    try { await navigator.clipboard.writeText(box.value || box.textContent); }
    catch (err) { box.select && box.select(); document.execCommand && document.execCommand("copy"); }
    toast("✓ Copied");
    MD.track("copy_text", { from: b.dataset.copyFrom });
  });
  // "Show N more moves" under Why stocks moved
  document.addEventListener("click", (e) => {
    const b = e.target.closest("[data-wm-more]");
    if (!b) return;
    const list = b.parentElement.querySelector(".wm-list");
    const all = list.classList.toggle("all");
    b.textContent = all ? "Show fewer" : `Show ${list.querySelectorAll(".wm-extra").length} more moves`;
  });
  // ---------- pop-ups that always fit the screen (web, Android and iPhone apps) ----------
  const vv = window.visualViewport, root = document.documentElement;
  const fitScreen = () => {
    const h = vv ? vv.height : innerHeight;
    const kb = vv ? Math.max(0, Math.round(innerHeight - vv.height - vv.offsetTop)) : 0;  // on-screen keyboard
    root.style.setProperty("--vvh", Math.round(h) + "px");
    root.style.setProperty("--kb", kb + "px");
  };
  fitScreen();
  if (vv) { vv.addEventListener("resize", fitScreen); vv.addEventListener("scroll", fitScreen); }
  addEventListener("resize", fitScreen);
  addEventListener("orientationchange", () => setTimeout(fitScreen, 300));
  const syncOpen = () => root.classList.toggle("dlg-open", !!document.querySelector("dialog[open]"));
  new MutationObserver(syncOpen).observe(document.body, { subtree: true, attributes: true, attributeFilter: ["open"] });
  document.addEventListener("close", syncOpen, true);
  // a field tapped inside a pop-up scrolls into view once the keyboard has opened
  document.addEventListener("focusin", (e) => {
    if (!e.target.closest || !e.target.closest("dialog") || !e.target.matches("input, textarea, select")) return;
    if (!matchMedia("(pointer: coarse)").matches) return;
    setTimeout(() => { fitScreen(); e.target.scrollIntoView({ block: "center", behavior: "smooth" }); }, 350);
  });
  // ---------- gentle reveal of cards as they scroll into view (off for "reduce motion") ----------
  if ("IntersectionObserver" in window && !matchMedia("(prefers-reduced-motion: reduce)").matches) {
    const SEL = ".card, .src-card, .unit-block, .desk, .sc, .claim, .src-how li, .arch, .lvl, .play-card, .ec li, .story-grid > *";
    const io = new IntersectionObserver((es) => es.forEach((e) => {
      if (e.isIntersecting) { e.target.classList.add("in"); io.unobserve(e.target); }
    }), { rootMargin: "0px 0px -6% 0px" });
    const arm = () => document.querySelectorAll(SEL).forEach((el) => {
      if (el.dataset.rv || el.closest("dialog, .stories, details:not([open])")) return;  // folded content shows instantly when opened
      el.dataset.rv = "1";
      if (el.getBoundingClientRect().top > innerHeight) { el.classList.add("rv"); io.observe(el); }  // only below the fold: no flash
    });
    arm(); setTimeout(arm, 1200);  // cards that scripts add later (Play, Learn) get it too
  }
})();
