// Learn: a simple catalogue (title, minutes, one button) and a step-by-step lesson player.
// Guests get lesson 1 free (progress saves on the device); the rest unlock with a free sign-in, which also syncs the
// local lesson:* progress so the +$500 rewards land (database trigger in migration 010).
(function () {
  const MD = window.MD;
  const cat = document.getElementById("lx-cat");
  if (!MD || !cat) return;
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const esc = (t) => String(t ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const rich = (t) => esc(t).replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
  const lessons = JSON.parse($("#lx-data").textContent);
  const byId = Object.fromEntries(lessons.map((l) => [l.id, l]));
  const FREE = new Set([lessons[0].id]);
  const get = (id) => MD.store.get("lesson:" + id, {});
  const save = (id, patch) => MD.store.set("lesson:" + id, { ...get(id), ...patch });
  const locked = (id) => !MD.user && !FREE.has(id);

  // ---------- steps: intro, one screen per section, example, one per quiz question, finish ----------
  function steps(l) {
    const out = [{ kind: "intro" }];
    l.sections.forEach((s) => out.push({ kind: "section", s }));
    if (l.example) out.push({ kind: "example" });
    l.quiz.forEach((q, i) => out.push({ kind: "quiz", q, i }));
    out.push({ kind: "finish" });
    return out;
  }

  // ---------- catalogue ----------
  function render() {
    const next = lessons.find((l) => !get(l.id).done);
    $$("[data-lx-row]").forEach((row) => {
      const id = row.dataset.lxRow, st = get(id), btn = $(".lx-go", row);
      const lock = locked(id), started = st.step > 0 && !st.done;
      row.classList.toggle("is-done", !!st.done);
      row.classList.toggle("is-next", !!next && next.id === id && !lock);
      row.classList.toggle("is-locked", lock);
      $(".lx-n", row).textContent = st.done ? "✓" : String(+id.slice(1));
      btn.textContent = lock ? "🔒 Sign in" : st.done ? "Review" : started ? "Continue" : "Start";
      btn.classList.toggle("ghost", lock || !!st.done);
      lock ? btn.setAttribute("data-signin-now", "") : btn.removeAttribute("data-signin-now");
    });
    // "Continue" card: the lesson in progress, else the next one (only once something has been started)
    const cur = lessons.find((l) => get(l.id).step > 0 && !get(l.id).done && !locked(l.id))
      || (lessons.some((l) => get(l.id).done) && next && !locked(next.id) ? next : null);
    const box = $("#lx-continue");
    box.hidden = !cur;
    if (cur) {
      const n = steps(cur).length, at = Math.min(get(cur.id).step || 0, n - 1);
      $("#lx-c-k").textContent = at ? `Continue · step ${at + 1} of ${n}` : "Up next";
      $("#lx-c-t").textContent = `${+cur.id.slice(1)}. ${cur.title}`;
      $("#lx-c-bar").style.width = (100 * at) / n + "%";
      box.dataset.lxOpen = cur.id;
    }
  }

  // ---------- player ----------
  const dlg = $("#lx-player");
  let L = null, S = [], at = 0;
  function open(id) {
    if (!byId[id]) return;
    if (locked(id)) return $("[data-signin-now]")?.click();
    L = byId[id]; S = steps(L);
    const st = get(id);
    at = st.done ? 0 : Math.min(st.step || 0, S.length - 1);
    $$("dialog[open]").forEach((d) => d !== dlg && d.close());
    if (!dlg.open) dlg.showModal();
    history.replaceState(null, "", "#" + id);
    MD.track("lesson_open", { id });
    show();
  }
  function quizRight(l) { const a = get(l.id).quiz || {}; return l.quiz.filter((q, i) => +a[i] === +q.answer).length; }
  function show() {
    const s = S[at], st = get(L.id), n = +L.id.slice(1);
    $("#lx-p-bar").style.width = (100 * (at + 1)) / S.length + "%";
    $("#lx-p-n").textContent = `${at + 1}/${S.length}`;
    const next = $("#lx-p-next");
    next.disabled = false;
    let html = "";
    if (s.kind === "intro") {
      html = `<div class="eyebrow">Lesson ${n} · ${esc(L.unit)} · ${L.minutes} min</div><h2>${esc(L.title)}</h2>
        <p class="lx-hook">${rich(L.hook || "")}</p><p class="muted small">${S.length - L.quiz.length - 2} short screens, then ${L.quiz.length} quick questions. Finish it for <b class="pos">+$500</b> play money.</p>`;
      next.textContent = st.step ? "Continue →" : "Start lesson →";
    } else if (s.kind === "section") {
      html = `<h2>${esc(s.s.heading)}</h2>${s.s.body.map((p) => `<p>${rich(p)}</p>`).join("")}`;
      next.textContent = "Continue";
    } else if (s.kind === "example") {
      html = `<div class="eyebrow">Example</div><h2>${esc(L.example.title)}</h2>${L.example.body.map((p) => `<p>${rich(p)}</p>`).join("")}`;
      next.textContent = "Quiz time →";
    } else if (s.kind === "quiz") {
      const pick = (st.quiz || {})[s.i];
      html = `<div class="eyebrow">Question ${s.i + 1} of ${L.quiz.length}</div><h2 class="lx-q">${esc(s.q.question)}</h2>
        <div class="q" data-answer="${s.q.answer}"><div class="q-opts">${s.q.options.map((o, i) =>
          `<button type="button" class="q-opt" data-opt="${i}"><span class="q-key">${"ABCD"[i]}</span>${esc(o)}</button>`).join("")}</div>
        <p class="q-exp" hidden>${esc(s.q.explanation)}</p></div>`;
      next.textContent = s.i + 1 < L.quiz.length ? "Next question" : "Finish lesson";
      next.disabled = pick === undefined;
    } else {
      const right = quizRight(L), after = lessons[lessons.indexOf(L) + 1];
      const reward = MD.user
        ? `<div class="lx-reward">+$500 <span>play money added to your portfolio</span></div><a class="lx-link" href="play.html">Use it on Play →</a>`
        : `<div class="lx-reward pending">+$500 waiting <span>Sign in free to claim it and unlock ${lessons.length - 1} more lessons and paper trading.</span></div>
           <button class="btn" type="button" data-signin-now>Sign in to claim →</button>`;
      html = `<div class="eyebrow">Lesson ${n} complete · ${right}/${L.quiz.length} right</div><h2>🎓 Nice work</h2>
        ${reward}
        <div class="lx-take"><div class="eyebrow">Remember</div><p>${rich(L.takeaway)}</p></div>
        ${L.try_it ? `<div class="lx-take"><div class="eyebrow">Try it</div><p>${rich(L.try_it)}</p></div>` : ""}
        ${L.resources && L.resources.length ? `<p class="small">Go deeper: ${L.resources.slice(0, 2).map((r) => `<a href="${esc(r.url)}" target="_blank" rel="noopener">${esc(r.title)}</a>`).join(" · ")}</p>` : ""}`;
      next.textContent = after && !locked(after.id) ? `Next: ${after.title} →` : "Done";
      next.dataset.after = after && !locked(after.id) ? after.id : "";
    }
    $("#lx-p-body").innerHTML = html;
    $("#lx-p-body").scrollTop = 0;
    if (s.kind === "quiz") { const pick = (st.quiz || {})[s.i]; if (pick !== undefined) mark($(".q", dlg), pick); }
    if (s.kind === "finish" && !st.done) finish();
    else if (!st.done) save(L.id, { step: at });
  }
  function mark(q, pick) {
    const right = +q.dataset.answer;
    $$(".q-opt", q).forEach((o) => {
      const i = +o.dataset.opt;
      o.disabled = true;
      o.classList.toggle("right", i === right);
      o.classList.toggle("wrong", i === pick && pick !== right);
    });
    q.classList.add("done", pick === right ? "ok" : "no");
    const exp = $(".q-exp", q); exp.hidden = false; exp.dataset.verdict = pick === right ? "Correct!" : "Not quite.";
  }
  function finish() {
    save(L.id, { done: MD.todayLocal(), step: 0 });
    const days = new Set(MD.store.get("days", [])); days.add(MD.todayLocal()); MD.store.set("days", [...days].sort());
    MD.refresh(); MD.track("lesson_done", { id: L.id, right: quizRight(L), signed_in: !!MD.user });
    render();
  }
  dlg.addEventListener("click", (e) => {
    if (e.target === dlg || e.target.closest("[data-lx-close]")) return dlg.close();
    const opt = e.target.closest(".q-opt");
    if (opt && !opt.disabled) {
      const s = S[at], pick = +opt.dataset.opt;
      save(L.id, { quiz: { ...(get(L.id).quiz || {}), [s.i]: pick } });
      mark(opt.closest(".q"), pick);
      if (pick === +s.q.answer) opt.closest(".q").classList.add("burst");
      $("#lx-p-next").disabled = false;
    }
    if (e.target.closest("[data-signin-now]")) dlg.close();
  });
  $("#lx-p-next").addEventListener("click", (e) => {
    if (S[at].kind === "finish") { const a = e.currentTarget.dataset.after; return a ? open(a) : dlg.close(); }
    at++;
    MD.track("lesson_step", { id: L.id, step: at });
    show();
  });
  dlg.addEventListener("close", () => { if (location.hash === "#" + (L && L.id)) history.replaceState(null, "", location.pathname); render(); });

  document.addEventListener("click", (e) => {
    const b = e.target.closest("[data-lx-open]");
    if (b && !b.hasAttribute("data-signin-now")) open(b.dataset.lxOpen);
  });
  const refresh = MD.refresh;
  MD.refresh = () => { refresh(); render(); };  // progress synced in from another device
  document.addEventListener("md:auth", render);
  render();
  const h = location.hash.slice(1);
  if (byId[h]) setTimeout(() => open(h), 300);  // links from lesson pages and "Why stocks moved" (wait for sign-in state)
})();
