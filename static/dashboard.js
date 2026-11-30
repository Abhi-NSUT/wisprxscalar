// Staff dashboard: live OPD queue per department over Server-Sent Events.
(() => {
  const DEPARTMENTS = ["General Medicine", "Paediatrics", "Gynaecology", "Orthopaedics", "ENT", "Eye",
                       "Skin", "Dental", "Psychiatry"];
  const FLAG_LABELS = {
    chest_pain: "Chest pain", breathlessness: "Breathlessness", unconscious: "Unconscious",
    heavy_bleeding: "Heavy bleeding", stroke_signs: "Stroke signs", pregnancy_bleeding: "Pregnancy bleeding",
    poisoning: "Poisoning / bite", severe_burns: "Severe burns", self_harm: "Self-harm risk",
  };
  const FIELD_LABELS = { name: "Name", age: "Age", gender: "Gender", phone: "Mobile", location: "Village",
                         complaint: "Problem", duration_days: "Days", abha_number: "ABHA" };
  const visits = new Map();
  const fresh = new Set();
  const editing = new Set();
  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  function card(v) {
    const em = v.is_emergency;
    const cls = ["card", em ? "em" : "", v.status, fresh.has(v.id) ? "new" : ""].join(" ");
    const time = new Date(v.created_at).toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit" });
    const who = [v.name || "<i>name?</i>", v.age != null ? `${v.age}y` : "", v.gender || ""].filter(Boolean).join(" · ");
    const flags = (v.red_flags || []).map((f) => `<span class="flag">${esc(FLAG_LABELS[f] || f)}</span>`).join("");
    const review = (v.needs_review || []).length
      ? `<div class="review">⚑ verify: ${v.needs_review.map((f) => esc(FIELD_LABELS[f] || f)).join(", ")}</div>` : "";
    const next = { waiting: ["called", "Call"], called: ["done", "Done"], done: ["waiting", "Reopen"] }[v.status];
    return `<div class="${cls}" data-id="${v.id}">
      <div class="row1"><span class="tok">${esc(v.token_label)}</span><span class="time">${time} · ${esc(v.language || "")}</span></div>
      <div class="who">${who.startsWith("<i>") ? who : esc(who)}</div>
      <div class="what">${esc(v.complaint || "—")}${v.duration_days != null ? ` <span class="meta">· ${v.duration_days} d</span>` : ""}</div>
      <div class="meta">${esc([v.phone, v.location].filter(Boolean).join(" · "))}</div>
      ${flags ? `<div class="flags">${flags}</div>` : ""}${review}
      <div class="actions">
        <button class="primary" data-act="status" data-val="${next[0]}">${next[1]}</button>
        <button data-act="edit">Edit</button>
        ${em ? `<button data-act="clear-em">Not emergency</button>` : `<button data-act="make-em">Emergency</button>`}
        <a href="/token/${v.id}" target="_blank">Parchi</a>
      </div>
      ${editing.has(v.id) ? editForm(v) : ""}
    </div>`;
  }

  function editForm(v) {
    const needs = new Set(v.needs_review || []);
    const input = (key, type = "text") =>
      `<label for="f-${v.id}-${key}">${FIELD_LABELS[key]}</label><input id="f-${v.id}-${key}" name="${key}" type="${type}"
        value="${esc(v[key] ?? "")}" class="${needs.has(key) ? "needs" : ""}">`;
    const deptOpts = [...DEPARTMENTS, "Emergency"].map((d) => `<option ${d === v.department ? "selected" : ""}>${d}</option>`).join("");
    const g = v.gender || "";
    const transcript = (v.transcript || []).map((t) => `<div><b>${t.role}:</b> ${esc(t.text)}</div>`).join("");
    return `<form class="edit" data-id="${v.id}">
      ${input("name")}${input("age", "number")}
      <label>Gender</label><select name="gender" class="${needs.has("gender") ? "needs" : ""}">
        <option value="" ${g === "" ? "selected" : ""}>—</option><option value="M" ${g === "M" ? "selected" : ""}>Male</option>
        <option value="F" ${g === "F" ? "selected" : ""}>Female</option><option value="O" ${g === "O" ? "selected" : ""}>Other</option></select>
      ${input("phone", "tel")}${input("location")}${input("complaint")}${input("duration_days", "number")}${input("abha_number")}
      <label>Dept</label><select name="department">${deptOpts}</select>
      <div class="transcript">${transcript || "no transcript"}</div>
      <div class="err" hidden></div>
      <div class="btns actions"><button class="primary" type="submit">Save</button><button type="button" data-act="cancel">Cancel</button></div>
    </form>`;
  }

  function render() {
    const showDone = $("show-done").checked;
    const all = [...visits.values()].sort((a, b) => a.id - b.id);
    const shown = all.filter((v) => showDone || v.status !== "done");
    const em = shown.filter((v) => v.is_emergency);
    const cols = [`<section class="col emergency"><h2>🚨 Emergency <small>${em.length}</small></h2>
      <div class="cards">${em.map(card).join("") || '<div class="empty">No emergencies</div>'}</div></section>`];
    for (const d of DEPARTMENTS) {
      const list = shown.filter((v) => !v.is_emergency && v.department === d);
      const waiting = all.filter((v) => !v.is_emergency && v.department === d && v.status === "waiting").length;
      cols.push(`<section class="col"><h2>${d} <small>${waiting} waiting</small></h2>
        <div class="cards">${list.map(card).join("") || '<div class="empty">—</div>'}</div></section>`);
    }
    $("board").innerHTML = cols.join("");
    const waiting = all.filter((v) => v.status === "waiting").length;
    const review = all.filter((v) => (v.needs_review || []).length && v.status !== "done").length;
    $("stats").innerHTML = `<span class="stat">${all.length} today</span><span class="stat">${waiting} waiting</span>`
      + `<span class="stat em">${all.filter((v) => v.is_emergency && v.status !== "done").length} emergency</span>`
      + (review ? `<span class="stat">⚑ ${review} to verify</span>` : "");
  }

  async function patch(id, body) {
    const res = await fetch(`/api/visits/${id}`, {
      method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || res.statusText);
    visits.set(data.id, data);
    return data;
  }

  $("board").addEventListener("click", async (e) => {
    const btn = e.target.closest("button[data-act]");
    if (!btn) return;
    const id = Number(btn.closest("[data-id]").dataset.id);
    const act = btn.dataset.act;
    if (act === "edit") { editing.has(id) ? editing.delete(id) : editing.add(id); return render(); }
    if (act === "cancel") { editing.delete(id); return render(); }
    if (act === "status") await patch(id, { status: btn.dataset.val });
    if (act === "clear-em") await patch(id, { is_emergency: false });
    if (act === "make-em") await patch(id, { is_emergency: true, department: "Emergency" });
    render();
  });

  $("board").addEventListener("submit", async (e) => {
    e.preventDefault();
    const form = e.target;
    const id = Number(form.dataset.id);
    const v = visits.get(id);
    const changes = {};
    for (const el of form.elements) {
      if (!el.name) continue;
      const before = v[el.name] ?? "";
      if (String(el.value) !== String(before)) changes[el.name] = el.value;
    }
    try {
      if (Object.keys(changes).length) await patch(id, changes);
      editing.delete(id);
      render();
    } catch (err) {
      const box = form.querySelector(".err");
      box.hidden = false;
      box.textContent = err.message;
    }
  });

  $("show-done").addEventListener("change", render);

  function connect() {
    const es = new EventSource("/api/events");
    es.addEventListener("open", () => { $("dot").classList.add("on"); $("live").textContent = "live"; });
    es.addEventListener("error", () => { $("dot").classList.remove("on"); $("live").textContent = "reconnecting…"; });
    es.addEventListener("snapshot", (e) => {
      visits.clear();
      for (const v of JSON.parse(e.data).visits) visits.set(v.id, v);
      render();
    });
    es.addEventListener("visit", (e) => {
      const v = JSON.parse(e.data);
      if (!visits.has(v.id)) {
        fresh.add(v.id);
        setTimeout(() => { fresh.delete(v.id); }, 3000);
        if (v.is_emergency) document.title = "🚨 EMERGENCY — Parchi";
      }
      visits.set(v.id, v);
      if (!editing.size) render();  // never wipe a form someone is typing in; save/cancel re-renders
    });
  }
  connect();
})();
