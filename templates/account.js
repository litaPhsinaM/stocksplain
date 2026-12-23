// Optional accounts + cross-device sync (Supabase), and anonymous usage events.
// Everything works signed out; signing in merges this device's progress with the account's and keeps
// every open device in step (live updates via Supabase Realtime).
(function () {
  const MD = window.MD, body = document.body;
  const url = body.dataset.sbUrl, key = body.dataset.sbKey;
  if (!MD || !url || !key || !window.supabase) return;
  const $ = (s, r = document) => r.querySelector(s);
  const native = !!(window.Capacitor && window.Capacitor.isNativePlatform && window.Capacitor.isNativePlatform());
  const platform = native ? window.Capacitor.getPlatform() : matchMedia("(display-mode: standalone)").matches ? "pwa" : "web";
  const sb = supabase.createClient(url, key, { auth: { persistSession: true, autoRefreshToken: true, detectSessionInUrl: true, flowType: "implicit" } });
  // "implicit" (tokens in the link) rather than PKCE: a PKCE link only works in the same browser storage that asked
  // for it, so opening the email on another device or tab silently failed.
  let user = null, channel = null;
  MD.sb = sb;
  // Where sign-in links should come back to. A page opened as a local file can't be returned to, so the
  // email's 6-digit code is the way in there (and in the native app).
  // Always the full page address, so Supabase sends sign-in links back to the live site.
  const LIVE = "https://stocksplain.app/";
  const here = /^https?:$/.test(location.protocol) && !/^https?:\/\/localhost(:\d+)?$/.test(location.origin) || location.port === "8765"
    ? location.origin + location.pathname : LIVE;

  // ---------- anonymous usage events ----------
  let device;
  MD.device = () => device;
  try { device = localStorage.getItem("device") || crypto.randomUUID(); localStorage.setItem("device", device); } catch (e) { device = "unknown"; }
  const day = ($(".actions") || {}).dataset?.day || null;
  // Don't count robots: search-engine renderers, link previews and automated test browsers.
  const robot = navigator.webdriver || /bot|crawl|spider|slurp|headless|lighthouse|preview|facebookexternalhit/i.test(navigator.userAgent);
  MD.track = (event, props = {}) => {
    if (robot) return;
    fetch(url + "/rest/v1/events", {
      method: "POST", keepalive: true,
      headers: { apikey: key, Authorization: "Bearer " + key, "Content-Type": "application/json", Prefer: "return=minimal" },
      body: JSON.stringify({ event, day, device: device.slice(0, 40), platform, signed_in: !!user, props }),
    }).catch(() => {});
  };
  // Where a visitor first came from: links like stocksplain.app/?ref=reddit (short lowercase tags only).
  let src = null;
  try {
    const ref = new URLSearchParams(location.search).get("ref");
    if (ref && /^[a-z0-9_-]{2,24}$/.test(ref) && !localStorage.getItem("src")) localStorage.setItem("src", ref);
    src = localStorage.getItem("src");
  } catch (e) {}
  try {
    // Which site sent this visit (reddit.com, google.com…): the referrer's host only, never the full URL.
    let rh = null;
    try { const h = document.referrer ? new URL(document.referrer).hostname.replace(/^www\.|^old\.|^out\./, "") : "";
          if (h && h !== location.hostname) rh = h.slice(0, 40); } catch (e) {}
    if (localStorage.getItem("opened") !== MD.todayLocal()) {
      localStorage.setItem("opened", MD.todayLocal());
      MD.track("open", Object.assign({}, src ? { src } : {}, rh ? { from: rh } : {}));
    }
  } catch (e) {}

  // ---------- progress document ----------
  const SYNCED = (k) => k === "days" || k === "stars" || k === "log" || k.startsWith("read:") || k.startsWith("quiz:") || k.startsWith("lesson:") || k.startsWith("practice:");
  function collect() {
    const doc = {};
    for (let i = 0; i < localStorage.length; i++) {
      const k = localStorage.key(i);
      if (k.startsWith("md:") && SYNCED(k.slice(3))) { try { doc[k.slice(3)] = JSON.parse(localStorage.getItem(k)); } catch (e) {} }
    }
    return doc;
  }
  // Merge two progress documents. Streak days and quiz answers only ever grow; read/star toggles resolve by
  // the most recent change (the "log"), so un-starring on one device also un-stars on the others.
  function merge(a, b) {
    const out = {}, log = { ...(a.log || {}) };
    for (const [k, v] of Object.entries(b.log || {})) if (!log[k] || v.t > log[k].t) log[k] = v;
    out.log = log;
    out.days = [...new Set([...(a.days || []), ...(b.days || [])])].sort().slice(-400);
    const keys = new Set([...Object.keys(a), ...Object.keys(b)]);
    for (const k of keys) {
      if (k.startsWith("practice:")) out[k] = { best: Math.max(a[k]?.best || 0, b[k]?.best || 0), rounds: Math.max(a[k]?.rounds || 0, b[k]?.rounds || 0) };
      if (k.startsWith("quiz:") || k.startsWith("lesson:")) out[k] = { ...(b[k] || {}), ...(a[k] || {}) };
      if (k.startsWith("read:")) {
        const ids = new Set([...(a[k] || []), ...(b[k] || [])]);
        for (const [lk, v] of Object.entries(log)) if (lk.startsWith(k + ":")) v.on ? ids.add(lk.slice(k.length + 1)) : ids.delete(lk.slice(k.length + 1));
        out[k] = [...ids];
      }
    }
    const stars = [...new Set([...(a.stars || []), ...(b.stars || [])])].filter((s) => !log["star:" + s] || log["star:" + s].on);
    for (const [lk, v] of Object.entries(log)) if (lk.startsWith("star:") && v.on && !stars.includes(lk.slice(5))) stars.push(lk.slice(5));
    out.stars = stars.sort((x, y) => (log["star:" + x]?.t || 0) - (log["star:" + y]?.t || 0));
    return out;
  }
  function apply(doc) {
    try { for (const [k, v] of Object.entries(doc)) localStorage.setItem("md:" + k, JSON.stringify(v)); } catch (e) {}
    MD.refresh();
    renderAccount();
  }

  // ---------- sync ----------
  let pushTimer = null, syncing = false;
  async function sync() {
    if (!user || syncing) return;
    syncing = true; setStatus("Syncing…");
    try {
      const { data, error } = await sb.from("user_state").select("state").eq("user_id", user.id).maybeSingle();
      if (error) throw error;
      const merged = merge((data && data.state) || {}, collect());
      apply(merged);
      const { error: e2 } = await sb.from("user_state").upsert({ user_id: user.id, state: merged, updated_at: new Date().toISOString() });
      if (e2) throw e2;
      setStatus("Synced across your devices");
    } catch (e) {
      setStatus(navigator.onLine ? "Sync failed, will retry" : "Offline: changes are saved and will sync later");
    } finally { syncing = false; }
  }
  MD.changed = (k) => {
    if (!user || !SYNCED(k)) return;
    clearTimeout(pushTimer); pushTimer = setTimeout(sync, 700);
  };
  addEventListener("online", () => sync());

  function listen() {
    if (channel) sb.removeChannel(channel);
    channel = sb.channel("state-" + user.id)
      .on("postgres_changes", { event: "*", schema: "public", table: "user_state", filter: `user_id=eq.${user.id}` }, (p) => {
        if (p.new && p.new.state) apply(merge(p.new.state, collect()));
      })
      .subscribe();
  }

  // ---------- UI ----------
  const btn = $("#acct-btn"), dlg = $("#acct"), statusEl = () => $("#acct-status");
  function setStatus(t) { const s = statusEl(); if (s) s.textContent = t; }
  function stats() {
    const doc = collect();
    const read = Object.entries(doc).filter(([k]) => k.startsWith("read:")).reduce((n, [, v]) => n + v.length, 0);
    const quizzes = Object.entries(doc).filter(([k]) => k.startsWith("quiz:")).length;
    return { read, quizzes, days: (doc.days || []).length };
  }
  function renderAccount() {
    if (!btn) return;
    btn.hidden = false;
    const name = user && (user.user_metadata?.full_name || user.email || "");
    btn.classList.toggle("in", !!user);
    btn.innerHTML = user
      ? (user.user_metadata?.avatar_url ? `<img src="${user.user_metadata.avatar_url}" alt="" referrerpolicy="no-referrer">` : `<span>${(name[0] || "?").toUpperCase()}</span>`)
      : `<svg viewBox="0 0 20 20" aria-hidden="true"><circle cx="10" cy="7" r="3.5"/><path d="M3.5 17c1-3.3 3.5-5 6.5-5s5.5 1.7 6.5 5"/></svg><span class="lbl">Sign in</span>`;
    btn.setAttribute("aria-label", user ? "Your account" : "Sign in to sync your progress");
    $("#acct-out").hidden = !!user;
    $("#acct-in").hidden = !user;
    if (user) {
      const s = stats();
      $("#acct-name").textContent = user.user_metadata?.full_name || user.email;
      $("#acct-email").textContent = user.email || "";
      $("#acct-stats").innerHTML = `<div><b>${s.days}</b><span>days active</span></div><div><b>${s.read}</b><span>stories read</span></div><div><b>${s.quizzes}</b><span>quizzes</span></div>`;
    }
  }
  btn && btn.addEventListener("click", () => { renderAccount(); dlg.showModal(); });
  dlg && dlg.addEventListener("click", (e) => { if (e.target === dlg || e.target.closest("[data-acct-close]")) dlg.close(); });

  // Google sign-in (only shown once it's switched on in Supabase; in the native app Google blocks embedded sign-in).
  fetch(url + "/auth/v1/settings", { headers: { apikey: key } }).then((r) => r.json()).then((s) => {
    if (s.external && s.external.google && !native) $("#acct-google").hidden = false;
  }).catch(() => {});
  $("#acct-google") && $("#acct-google").addEventListener("click", () => {
    sb.auth.signInWithOAuth({ provider: "google", options: { redirectTo: here } });
  });

  // Email: a sign-in link, or the 6-digit code from the same email (works inside the app and across devices).
  let email = "";
  $("#acct-email-form") && $("#acct-email-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    email = $("#acct-email-in").value.trim();
    const b = e.submitter || $("#acct-email-form button"); b.disabled = true;
    let error;
    try { ({ error } = await sb.auth.signInWithOtp({ email, options: { emailRedirectTo: here } })); }
    catch (err) { error = err; } finally { b.disabled = false; }
    if (error) { setMsg(mailError(error, "sign_in")); return; }
    $("#acct-code-form").hidden = false;
    setMsg(`📬 Check ${email} and tap “Sign in” (look in spam if it's not there). If the email shows a 6-digit code, you can type it below instead.`);
    if (!matchMedia("(pointer: coarse)").matches) $("#acct-code-in").focus();  // on phones the keyboard would cover the pop-up
  });
  $("#acct-code-form") && $("#acct-code-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const b = e.submitter || $("#acct-code-form button"); b.disabled = true;
    let error;
    try { ({ error } = await sb.auth.verifyOtp({ email, token: $("#acct-code-in").value.trim(), type: "email" })); }
    catch (err) { error = err; } finally { b.disabled = false; }
    if (error) setMsg(/expired|invalid/i.test(error.message || "")
      ? "That code didn't work: it may have expired. Check you typed the newest one, or tap the link in the email instead."
      : "Couldn't check the code right now. Please try again in a minute.");
  });
  function setMsg(t) { const m = $("#acct-msg"); m.textContent = t; m.hidden = !t; }
  // Supabase's own wording ("Error sending magic link email", "email rate limit exceeded") means nothing to a reader,
  // and these failures were invisible to us: say what to do, and log the real message for the admin page.
  function mailError(error, where) {
    MD.track("signin_email_error", { where, msg: String(error.message || error).slice(0, 120) });
    return /rate limit|too many|security purposes/i.test(error.message || "")
      ? "Too many sign-in emails just now. Please wait a few minutes and try again."
      : "We couldn't send the email right now. Please try again in a few minutes; if it keeps failing, tell us at the About page.";
  }
  $("#acct-signout") && $("#acct-signout").addEventListener("click", async () => {
    await sb.auth.signOut();
    MD.toast("Signed out. Your progress stays on this device.");
    dlg.close();
  });

  // A link that failed (expired, already used) comes back with an error in the URL; say so instead of failing silently.
  const urlErr = new URLSearchParams(location.hash.slice(1) || location.search).get("error_description");
  if (urlErr) {
    setTimeout(() => MD.toast("Sign-in link didn't work: " + urlErr.replace(/\+/g, " ") + ". Please request a new one."), 400);
    history.replaceState(null, "", location.pathname);
  }

  // ---------- daily email ----------
  // Signing up = the normal email sign-in link, so the address is confirmed by its owner before anything is sent.
  const DAILY_FLAG = "want_daily_email";
  const flag = (v) => { try { if (v === undefined) return localStorage.getItem(DAILY_FLAG) === "1"; v ? localStorage.setItem(DAILY_FLAG, "1") : localStorage.removeItem(DAILY_FLAG); } catch (e) {} return false; };
  async function setDaily(on) {
    const { data, error } = await sb.rpc("set_daily_email", { p_on: on });
    // The database answers false when it doesn't see a signed-in user (e.g. the session hasn't arrived yet): that
    // saved nothing, so don't say "subscribed".
    if (error || data !== on) {
      MD.track("daily_email_failed", { on, why: error ? String(error.message).slice(0, 80) : "not signed in" });
      MD.toast("Couldn't update the daily email. Please sign in and try again."); return false;
    }
    const box = $("#acct-daily"); if (box) box.checked = on;
    document.querySelectorAll("[data-daily-mail]").forEach((c) => c.classList.toggle("dm-done", on));
    return true;
  }
  async function dailyOnAuth() {
    if (!user) return;
    const q = new URLSearchParams(location.search);
    if (flag() || q.get("daily") === "1") {
      flag(false);
      if (q.get("daily")) { q.delete("daily"); history.replaceState(null, "", location.pathname + (q.toString() ? "?" + q : "") + location.hash); }
      if (await setDaily(true)) { MD.toast("✓ You're subscribed: the daily lesson arrives each weekday morning"); MD.track("daily_email_on", {}); }
      return;
    }
    const { data } = await sb.from("email_prefs").select("daily").maybeSingle();
    const on = !!(data && data.daily);
    const box = $("#acct-daily"); if (box) box.checked = on;
    document.querySelectorAll("[data-daily-mail]").forEach((c) => c.classList.toggle("dm-done", on));
  }
  $("#acct-daily") && $("#acct-daily").addEventListener("change", async (e) => {
    const on = e.target.checked;
    if (await setDaily(on)) { MD.toast(on ? "✓ Daily email on" : "Daily email off"); MD.track(on ? "daily_email_on" : "daily_email_off", {}); }
    else e.target.checked = !on;
  });
  document.querySelectorAll("[data-dm-form]").forEach((f) => {
    const card = f.closest("[data-daily-mail]"), msg = card.querySelector("[data-dm-msg]");
    const say = (t) => { msg.textContent = t; msg.hidden = !t; };
    // Fill in the signed-in person's address (the sign-in state arrives after this script runs).
    const fill = () => { const i = f.querySelector("[data-dm-email]"); if (user && user.email && !i.value) i.value = user.email; };
    fill(); document.addEventListener("md:auth", fill);
    f.addEventListener("submit", async (e) => {
      e.preventDefault();
      const email = f.querySelector("[data-dm-email]").value.trim();
      const b = f.querySelector("button"); b.disabled = true;
      if (user && user.email && user.email.toLowerCase() === email.toLowerCase()) {
        if (await setDaily(true)) { say("✓ You're subscribed. See you tomorrow morning."); MD.track("daily_email_on", {}); }
        b.disabled = false; return;
      }
      flag(true);
      let error;
      try { ({ error } = await sb.auth.signInWithOtp({ email, options: { emailRedirectTo: here + "?daily=1" } })); }
      catch (err) { error = err; } finally { b.disabled = false; }
      if (error) { flag(false); say(mailError(error, "daily_email")); return; }
      say(`📬 One step left: open the email we just sent to ${email} and tap the link to confirm (check spam if it's not there). That also signs you in, so your progress syncs.`);
      MD.track("daily_email_request", {});
    });
  });

  sb.auth.onAuthStateChange((event, session) => {
    const was = user;
    user = session ? session.user : null;
    MD.user = user;
    MD.authReady = true;  // scripts that load after this point check it, so they never miss the first sign-in state
    document.dispatchEvent(new CustomEvent("md:auth", { detail: { user, event } }));
    renderAccount();
    if (user && (!was || was.id !== user.id)) {
      // Developer tools appear only for admins (the database decides; this just shows the links).
      sb.rpc("is_admin").then(({ data }) => {
        MD.isAdmin = !!data;
        const dev = $("#acct-dev"); if (dev) dev.hidden = !data;
        document.querySelectorAll("[data-admin-only]").forEach((el) => (el.hidden = !data));
      });
      sync(); listen(); dailyOnAuth();
      // Supabase also reports SIGNED_IN when it restores a saved session on page load; only count a real sign-in once.
      let seen = null; try { seen = localStorage.getItem("signed_in_as"); } catch (e) {}
      if (event === "SIGNED_IN" && seen !== user.id) {
        try { localStorage.setItem("signed_in_as", user.id); } catch (e) {}
        MD.toast("✓ Signed in, your progress now syncs"); MD.track("sign_in", src ? { src } : {});
      }
      if (event === "SIGNED_IN" && dlg.open) dlg.close();
    }
    if (!user && channel) { sb.removeChannel(channel); channel = null; }
    if (!user) { MD.isAdmin = false; document.querySelectorAll("[data-admin-only]").forEach((el) => (el.hidden = true)); const dev = $("#acct-dev"); if (dev) dev.hidden = true; }
  });
  renderAccount();
})();
