/* ============================================================================
   app.js — application behaviour.

   Organised in clear sections: state, domain rules (which mirror the Django
   backend), small view helpers, the render layer, and user actions. All state
   is held in memory; there is no build step and no server dependency.
   ========================================================================== */

/* ============================ 1. State ============================ */
const state = { role: "approver", view: "dashboard", caseId: null, filter: "all", search: "" };

const getCase = (id) => CASES.find((c) => c.id === id);
const isActive = (c) => !["completed", "rejected"].includes(c.stage);

/* ======================= 2. Domain rules ========================= */
/* These mirror workflow.py / risk.py / ai_review.py on the backend, so the
   product and the system enforce the same guarantees. */

const missingMandatory = (c) => c.documents.filter((d) => d.mandatory && d.status === "missing");
const incompleteReviews = (c) => c.reviews.filter((r) => r.status !== "complete");

function computeRisk(c) {
  let pts = 0;
  const s = c.spend;
  if (s >= 250000) pts += 3; else if (s >= 100000) pts += 2; else if (s >= 25000) pts += 1;
  pts += Math.min(missingMandatory(c).length, 3);
  const vs = c.supplier.verificationStatus;
  if (vs === "not_found" || vs === "mismatch") pts += 3; else if (vs === "not_checked") pts += 1;
  if (c.supplier.companyStatus && c.supplier.companyStatus !== "active") pts += 2;
  if (c.reviews.some((r) => r.outcome === "fail")) pts += 3;
  if (c.reviews.some((r) => r.outcome === "concerns")) pts += 1;
  return pts >= 6 ? "high" : pts >= 3 ? "medium" : "low";
}

function nextStage(stage) {
  const i = STAGES.indexOf(stage);
  return i >= 0 && i < STAGES.length - 1 ? STAGES[i + 1] : null;
}

// The guarded transition: returns whether the case can move forward, and why not.
function canAdvance(c) {
  const target = nextStage(c.stage);
  if (!target) return { ok: false };
  if (target === "review") {
    const m = missingMandatory(c);
    if (m.length) return { ok: false, reason: `Mandatory documents outstanding: ${m.map((d) => d.label).join(", ")}.` };
  }
  if (target === "approval" || target === "completed") {
    const r = incompleteReviews(c);
    if (r.length) return { ok: false, reason: `Reviews incomplete: ${r.map((x) => x.label).join(", ")}.` };
  }
  return { ok: true, target };
}

// Advisory AI briefing generated from the current case facts (mock, offline).
function generateAI(c) {
  const lines = [], flags = [];
  const received = c.documents.filter((d) => ["received", "verified"].includes(d.status));
  const missing = c.documents.filter((d) => d.mandatory && d.status === "missing");

  lines.push(`${c.supplier.legalName} (${TYPE_LABEL[c.supplier.type]}) requested at an estimated ${money(c.spend)} annual spend.`);
  lines.push(`Documentation: ${received.length} of ${c.documents.length} items received.`);
  if (missing.length) {
    const names = missing.map((d) => d.label).join(", ");
    lines.push(`Outstanding mandatory items: ${names}.`);
    flags.push({ level: "warning", msg: `Missing mandatory documents: ${names}.` });
  }

  const done = c.reviews.filter((r) => r.status === "complete");
  lines.push(`Reviews: ${done.length} of ${c.reviews.length} complete.`);
  c.reviews.forEach((r) => {
    if (r.status === "complete" && (r.outcome === "concerns" || r.outcome === "fail")) {
      flags.push({
        level: r.outcome === "fail" ? "critical" : "warning",
        msg: `${r.label} review recorded ${r.outcome === "fail" ? "a failure" : "concerns"}.`,
      });
    }
  });

  const vs = c.supplier.verificationStatus;
  if (vs === "verified" && c.supplier.companyStatus && c.supplier.companyStatus !== "active")
    flags.push({ level: "warning", msg: `Registry shows status '${c.supplier.companyStatus}', not active.` });
  if (vs === "mismatch") flags.push({ level: "critical", msg: "Supplier name does not match the company registry." });
  if (vs === "not_checked") flags.push({ level: "info", msg: "Company verification has not been run yet." });

  if (c.spend >= 100000 && !flags.some((f) => f.level === "critical"))
    lines.push("High estimated spend — confirm budget sign-off before approval.");
  if (!flags.length) lines.push("No inconsistencies detected. Case appears ready for a decision.");

  return { text: lines.join(" "), flags, at: now() };
}

/* ======================= 3. View helpers ========================= */
const cap = (s) => s.charAt(0).toUpperCase() + s.slice(1);
const money = (n) => "£" + Number(n).toLocaleString("en-GB");
const fmtDate = (d) => new Date(d).toLocaleDateString("en-GB",
  { day: "2-digit", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });
const dot = () => `<span class="dot" style="background:currentColor"></span>`;

const stageBadge = (s) => `<span class="badge s-${s}">${dot()}${STAGE_LABEL[s]}</span>`;
const riskBadge = (risk, suffix = "") => `<span class="risk-badge r-${risk}">${dot()}${cap(risk)}${suffix}</span>`;

// One reusable card wrapper — every panel on the detail page uses it.
function card(title, body, { tag = "", action = "", cls = "", bodyId = "" } = {}) {
  const right = action || (tag ? `<span class="tag">${tag}</span>` : "");
  const id = bodyId ? ` id="${bodyId}"` : "";
  return `<div class="card ${cls}"><div class="ch"><h3>${title}</h3>${right}</div><div class="cb"${id}>${body}</div></div>`;
}

/* ========================== 4. Render ============================ */
function render() {
  document.getElementById("app").innerHTML =
    state.view === "dashboard" ? dashboardHTML() : detailHTML(getCase(state.caseId));
  window.scrollTo(0, 0);
}

function dashboardHTML() {
  const count = (stage) => CASES.filter((c) => c.stage === stage).length;
  const active = CASES.filter(isActive).length;
  const highRisk = CASES.filter((c) => isActive(c) && computeRisk(c) === "high").length;

  const tiles = [
    { label: "Active onboarding", value: active, color: "" },
    { label: "Collecting info", value: count("information_collection"), color: "amber" },
    { label: "In review", value: count("review"), color: "blue" },
    { label: "Awaiting approval", value: count("approval"), color: "violet" },
    { label: "Completed", value: count("completed"), color: "green" },
  ].map((t) => `
    <div class="stat">
      <div class="n"${t.color ? ` style="color:var(--${t.color})"` : ""}>${t.value}</div>
      <div class="l">${t.color ? `<span class="dot" style="background:var(--${t.color})"></span>` : ""}${t.label}</div>
    </div>`).join("");

  const visible = CASES.filter((c) => {
    if (state.filter !== "all" && c.stage !== state.filter) return false;
    if (state.search) {
      const q = state.search.toLowerCase();
      return c.supplier.legalName.toLowerCase().includes(q) || c.ref.toLowerCase().includes(q);
    }
    return true;
  });
  const rows = visible.length ? visible.map((c) => `
    <div class="row item" onclick="openCase(${c.id})">
      <div class="ref">${c.ref}</div>
      <div><div class="sup">${c.supplier.legalName}</div><div class="sub">${TYPE_LABEL[c.supplier.type]} · ${c.supplier.contactName || "—"}</div></div>
      <div class="col-dept muted">${c.department}</div>
      <div class="col-spend spend">${money(c.spend)}</div>
      <div>${stageBadge(c.stage)}</div>
      <div class="col-risk">${riskBadge(computeRisk(c))}</div>
    </div>`).join("") : `<div class="empty">No cases match this filter.</div>`;

  const chips = ["all", ...STAGES].map((s) =>
    `<button class="chip ${state.filter === s ? "active" : ""}" onclick="setFilter('${s}')">${s === "all" ? "All" : STAGE_LABEL[s]}</button>`).join("");

  const newBtn = state.role === "requester"
    ? `<button class="btn primary" onclick="openModal()">＋ New supplier request</button>`
    : `<button class="btn" disabled title="Switch to the Requester role to create a request">＋ New supplier request</button>`;

  return `
    <div class="page-head">
      <div><h1>Supplier onboarding</h1><p>${active} active cases · ${highRisk} flagged high-risk</p></div>
      ${newBtn}
    </div>
    <div class="stats">${tiles}</div>
    <div class="toolbar">
      <div class="search">
        <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="11" cy="11" r="7"/><path d="M21 21l-4-4"/></svg>
        <input placeholder="Search by supplier or reference…" value="${state.search}" oninput="setSearch(this.value)" />
      </div>
      <div class="chips">${chips}</div>
    </div>
    <div class="table">
      <div class="row head"><div>Reference</div><div>Supplier</div><div class="col-dept">Department</div><div class="col-spend">Est. spend</div><div>Stage</div><div class="col-risk">Risk</div></div>
      ${rows}
    </div>`;
}

function detailHTML(c) {
  return `
    <button class="backlink" onclick="goBack()">← All cases</button>
    <div class="detail-head">
      <div>
        <div class="ref">${c.ref}</div>
        <h1>${c.supplier.legalName}</h1>
        <div class="meta">
          <span><b>${TYPE_LABEL[c.supplier.type]}</b></span>
          <span>Dept: <b>${c.department}</b></span>
          <span>Est. spend: <b class="mono">${money(c.spend)}</b></span>
          <span>Requested by <b>Rita Reyes</b></span>
        </div>
      </div>
      <div class="head-badges">${riskBadge(computeRisk(c), " risk")}${stageBadge(c.stage)}</div>
    </div>
    <div class="pipeline"><div class="rail">${railHTML(c)}</div>${gateHTML(c)}</div>
    <div class="grid2">
      <div>${aiCard(c)}${reviewsCard(c)}${documentsCard(c)}${activityCard(c)}</div>
      <div>${decisionCard(c)}${supplierCard(c)}</div>
    </div>`;
}

function railHTML(c) {
  const current = c.stage === "rejected" ? 99 : STAGES.indexOf(c.stage);
  return STAGES.map((s, i) => {
    const cls = i < current ? "done" : i === current ? "active" : "";
    return `<div class="node ${cls}">
      <div class="conn ${i < current ? "done" : ""}"></div>
      <div class="pip">${i < current ? "✓" : i + 1}</div>
      <div class="nm">${STAGE_LABEL[s]}</div>
    </div>`;
  }).join("");
}

function gateHTML(c) {
  if (c.stage === "rejected") return `<div class="gate-note blocked">✕ This request was rejected.</div>`;
  if (c.stage === "completed") return `<div class="gate-note ready">✓ Onboarding complete — supplier approved.</div>`;
  if (c.stage === "approval") return `<div class="gate-note ready">✓ All reviews complete. Awaiting approver decision below.</div>`;
  const adv = canAdvance(c);
  if (!adv.ok) return `<div class="gate-note blocked">⚠ Gate locked — ${adv.reason || "prerequisites incomplete."}</div>`;
  const control = state.role === "requester"
    ? `<button class="btn sm" style="margin-left:auto" onclick="advance(${c.id})">Move to ${STAGE_LABEL[adv.target]} →</button>`
    : `<span style="margin-left:auto;color:var(--muted)">Requester advances this stage.</span>`;
  return `<div class="gate-note ready">✓ Ready to move to ${STAGE_LABEL[adv.target]}. ${control}</div>`;
}

function aiCard(c) {
  let body;
  if (c.aiSummary) {
    const flags = c.aiSummary.flags.length
      ? c.aiSummary.flags.map((f) => `<div class="flag ${f.level}"><span class="fi">${f.level === "critical" ? "!!" : f.level === "warning" ? "!" : "i"}</span><span>${f.msg}</span></div>`).join("")
      : `<div class="flag info"><span class="fi">i</span><span>No inconsistencies detected.</span></div>`;
    body = `<div class="ai-body">${c.aiSummary.text}</div>
      <div class="flags">${flags}</div>
      <div class="ai-foot">Generated ${fmtDate(c.aiSummary.at)} · mock-reviewer-v1 · advisory only — the approver decides.</div>`;
  } else {
    body = `<div class="ai-empty">No summary yet. Generate an approver briefing from the current documents, reviews and verification status.</div>`;
  }
  const action = `<button class="btn sm" onclick="runAI(${c.id})">${c.aiSummary ? "Regenerate" : "Generate summary"}</button>`;
  return card(`◆ AI reviewer <span class="ai-badge">assist</span>`, body, { action, cls: "ai-card", bodyId: `ai-body-${c.id}` });
}

function reviewsCard(c) {
  const rows = c.reviews.map((r) => {
    const canAct = state.role === r.type && r.status !== "complete" && ["information_collection", "review"].includes(c.stage);
    const outClass = r.status === "complete" ? `out-${r.outcome === "not_set" ? "pending" : r.outcome}` : "out-pending";
    const outText = r.status === "complete" ? cap(r.outcome === "not_set" ? "done" : r.outcome.replace("_", " ")) : "Pending";
    const control = canAct
      ? `<div class="dec-row"><button class="btn sm" onclick="completeReview(${c.id},'${r.type}','pass')">Pass</button><button class="btn sm dec-info" onclick="completeReview(${c.id},'${r.type}','concerns')">Concerns</button></div>`
      : `<span class="out ${outClass}">${outText}</span>`;
    return `<div class="review">
      <div class="rl">
        <div class="rtype rt-${r.type}">${r.label.slice(0, 2).toUpperCase()}</div>
        <div><div class="name">${r.label} review</div><div class="owner">${r.owner ? "Reviewed by " + r.owner : "Unassigned"}</div></div>
      </div>
      <div class="rstat">${control}</div>
    </div>`;
  }).join("");
  const done = c.reviews.filter((r) => r.status === "complete").length;
  return card("Review tasks", rows, { tag: `${done}/${c.reviews.length} complete` });
}

function documentsCard(c) {
  const canToggle = ["information_collection", "requested"].includes(c.stage) && state.role === "requester";
  const rows = c.documents.map((d) => {
    const tag = d.mandatory ? `<span class="req">required</span>` : `<span class="muted" style="font-size:11px">optional</span>`;
    const toggle = canToggle
      ? `<button onclick="toggleDoc(${c.id},'${d.type}')">${d.status === "missing" ? "Mark received" : "Mark missing"}</button>` : "";
    return `<div class="doc">
      <div class="dl">${d.label} ${tag}</div>
      <div style="display:flex;align-items:center;gap:10px"><span class="dstat d-${d.status}">${cap(d.status)}</span>${toggle}</div>
    </div>`;
  }).join("");
  const missing = missingMandatory(c).length;
  return card("Documents", rows, { tag: missing ? `${missing} mandatory missing` : "all mandatory received" });
}

function activityCard(c) {
  const rows = c.activity.map((e) =>
    `<div class="ev"><div class="line"></div><div class="pin"></div><div class="txt"><div class="d">${e.desc}</div><div class="m">${e.actor} · ${fmtDate(e.at)}</div></div></div>`).join("");
  return card("Activity history", `<div class="timeline">${rows}</div>`);
}

function supplierCard(c) {
  const s = c.supplier;
  const vStyle = { verified: "var(--green)", mismatch: "var(--red)", not_found: "var(--red)", pending: "var(--amber)", not_checked: "var(--faint)" }[s.verificationStatus];
  const vLabel = { verified: "Verified", mismatch: "Name mismatch", not_found: "Not found", pending: "Pending", not_checked: "Not checked" }[s.verificationStatus];
  const canVerify = state.role === "requester" || state.role === "operations";
  const kv = (k, v, cls = "") => `<div class="kv"><span class="k">${k}</span><span class="v ${cls}">${v}</span></div>`;
  const verifyBtn = s.verificationStatus === "not_checked" && canVerify
    ? `<button class="btn verify-btn" onclick="verify(${c.id})">Run company verification</button>` : "";
  const body =
    kv("Registration no.", s.registrationNumber || "—", "mono") +
    kv("Registered country", s.registeredCountry || "—") +
    kv("Registry status", s.companyStatus ? cap(s.companyStatus) : "—") +
    kv("Verification", `<span class="verif" style="color:${vStyle}">${dot()}${vLabel}</span>`) +
    kv("Primary contact", s.contactName || "—") +
    kv("Contact email", s.contactEmail || "—", "mono") + verifyBtn;
  return card("Supplier & verification", body);
}

function decisionCard(c) {
  if (c.decision) {
    const label = { approve: "Approved", reject: "Rejected" }[c.decision.decision] || "Recorded";
    const cls = c.decision.decision === "approve" ? "approve" : "reject";
    const body = `<div class="decided ${cls}"><b>${label}</b> by ${c.decision.by}<br><span style="opacity:.85">${c.decision.reason}</span></div>`;
    return card("Approval decision", body);
  }
  let body;
  if (c.stage !== "approval") {
    body = `<div class="locked-note">🔒 Decisions are recorded once the case reaches the Approval stage. Current stage: <b>${STAGE_LABEL[c.stage]}</b>.</div>`;
  } else if (state.role !== "approver") {
    body = `<div class="locked-note">🔒 Only the Approver can record a decision. Switch role to Anya (Approver) to act.</div>`;
  } else if (incompleteReviews(c).length) {
    body = `<div class="locked-note">⚠ Cannot approve while reviews are incomplete: ${incompleteReviews(c).map((r) => r.label).join(", ")}.</div>`;
  } else {
    body = `
      <textarea class="reason" id="reason-${c.id}" placeholder="Record the reason for this decision (required)…"></textarea>
      <div class="decision-actions" style="margin-top:10px">
        <button class="btn dec-btn dec-approve" onclick="decide(${c.id},'approve')">Approve supplier</button>
        <div class="dec-row">
          <button class="btn dec-btn dec-info" onclick="decide(${c.id},'request_info')">Request more info</button>
          <button class="btn dec-btn dec-reject" onclick="decide(${c.id},'reject')">Reject</button>
        </div>
      </div>`;
  }
  return card("Approval decision", body);
}

/* ========================== 5. Actions =========================== */
const log = (c, desc) => c.activity.unshift({ actor: PEOPLE[state.role].name, desc, at: now() });

function toast(msg) {
  const t = document.getElementById("toast");
  t.textContent = msg;
  t.classList.add("show");
  clearTimeout(t._timer);
  t._timer = setTimeout(() => t.classList.remove("show"), 2200);
}

function setRole(r) { state.role = r; document.getElementById("avatar").textContent = PEOPLE[r].initials; render(); }
function openCase(id) { state.view = "detail"; state.caseId = id; render(); }
function goBack() { state.view = "dashboard"; state.caseId = null; render(); }
function setFilter(f) { state.filter = f; render(); }
function setSearch(v) { state.search = v; render(); document.querySelector(".search input")?.focus(); }

function advance(id) {
  const c = getCase(id), adv = canAdvance(c);
  if (!adv.ok) return toast(adv.reason || "Cannot advance.");
  if (state.role !== "requester") return toast("Switch to the Requester role to advance this stage.");
  c.stage = adv.target;
  log(c, `Stage moved to ${STAGE_LABEL[adv.target]}.`);
  toast(`Moved to ${STAGE_LABEL[adv.target]}`);
  render();
}

function completeReview(id, type, outcome) {
  const c = getCase(id), r = c.reviews.find((x) => x.type === type);
  if (state.role !== type) return toast("Only the matching reviewer can complete this review.");
  Object.assign(r, { status: "complete", outcome, owner: PEOPLE[type].name, completedAt: now() });
  log(c, `${r.label} review completed (${outcome}).`);
  toast(`${r.label} review completed`);
  render();
}

function toggleDoc(id, type) {
  const c = getCase(id), d = c.documents.find((x) => x.type === type);
  d.status = d.status === "missing" ? "received" : "missing";
  log(c, `${d.label} marked ${d.status}.`);
  render();
}

function runAI(id) {
  const c = getCase(id);
  document.getElementById(`ai-body-${id}`).innerHTML =
    `<div class="ai-foot" style="margin:0"><span class="thinking"><i></i><i></i><i></i></span> Reading case, checking documents, reviews and verification…</div>`;
  setTimeout(() => {
    c.aiSummary = generateAI(c);
    log(c, `AI review generated (${c.aiSummary.flags.length} flag(s)).`);
    render();
    toast("AI summary generated");
  }, 900);
}

function verify(id) {
  const c = getCase(id);
  toast("Verifying with company registry…");
  setTimeout(() => {
    Object.assign(c.supplier, {
      verificationStatus: "verified", companyStatus: "active",
      registeredCountry: c.supplier.registeredCountry || "United Kingdom",
    });
    log(c, `Company verification: verified (status 'active', ${c.supplier.registeredCountry}).`);
    render();
    toast("Supplier verified");
  }, 800);
}

function decide(id, decision) {
  const c = getCase(id);
  if (state.role !== "approver") return toast("Only the Approver can decide.");
  const reason = (document.getElementById(`reason-${id}`)?.value || "").trim();
  if (!reason) return toast("A reason is required for every decision.");
  if (decision === "approve" && incompleteReviews(c).length) return toast("Cannot approve — reviews incomplete.");

  c.stage = { approve: "completed", reject: "rejected", request_info: "information_collection" }[decision];
  c.decision = decision === "request_info" ? null : { decision, reason, by: PEOPLE.approver.name, at: now() };
  const label = { approve: "Approved", reject: "Rejected", request_info: "Requested more information" }[decision];
  log(c, `${label}. ${reason}`);
  toast(label);
  render();
}

/* ---- create-request modal ---- */
const val = (id) => document.getElementById(id).value.trim();
const mark = (id) => document.getElementById(id).closest(".field").classList.add("invalid");
const clearErrors = () => document.querySelectorAll(".field.invalid").forEach((f) => f.classList.remove("invalid"));

function openModal() { document.getElementById("overlay").classList.add("open"); }
function closeModal() { document.getElementById("overlay").classList.remove("open"); clearErrors(); }

function submitRequest() {
  clearErrors();
  const name = val("f_name"), dept = val("f_dept"), reason = val("f_reason"), spendRaw = val("f_spend");
  let bad = false;
  if (!name) { mark("f_name"); bad = true; }
  if (!dept) { mark("f_dept"); bad = true; }
  if (!reason) { mark("f_reason"); bad = true; }
  const spend = Number(spendRaw);
  if (spendRaw === "" || isNaN(spend) || spend < 0) { mark("f_spend"); bad = true; }
  if (bad) return;

  const id = Math.max(...CASES.map((c) => c.id)) + 1;
  CASES.unshift({
    id, ref: newRef(),
    supplier: {
      legalName: name, type: val("f_type"), registrationNumber: val("f_reg"),
      registeredCountry: "", companyStatus: "", verificationStatus: "not_checked",
      contactName: val("f_contact"), contactEmail: val("f_email"),
    },
    department: dept, businessReason: reason, spend, stage: "requested",
    documents: seedDocs("none"), reviews: seedReviews([]), aiSummary: null, decision: null,
    activity: [{ actor: PEOPLE[state.role].name, desc: `Onboarding request created for ${name}.`, at: now() }],
  });
  closeModal();
  ["f_name", "f_dept", "f_reason", "f_spend", "f_reg", "f_contact", "f_email"].forEach((i) => (document.getElementById(i).value = ""));
  toast(`Created ${CASES[0].ref}`);
  openCase(id);
}

/* ============================ 6. Init ============================ */
document.getElementById("overlay").addEventListener("click", (e) => { if (e.target.id === "overlay") closeModal(); });
render();
