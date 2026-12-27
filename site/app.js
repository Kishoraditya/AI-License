"use strict";
// Reads the public log, checks its hash chain in the browser, and prepares a
// record for the visitor to submit themselves. Sends nothing on its own.
const REPO = "https://github.com/Kishoraditya/AI-License";
let contact = ""; // set by the owner through the CONTACT_EMAIL repository variable
const $ = (id) => document.getElementById(id);
const form = $("form");

function canonical(entry) {
  return "{" + Object.keys(entry).filter((k) => k !== "hash").sort()
    .map((k) => JSON.stringify(k) + ":" + JSON.stringify(entry[k])).join(",") + "}";
}
async function sha256(text) {
  const bytes = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return [...new Uint8Array(bytes)].map((b) => b.toString(16).padStart(2, "0")).join("");
}
async function check(entries) {
  let prev = "0".repeat(64);
  for (const [i, e] of entries.entries()) {
    if (e.seq !== i + 1 || e.prev !== prev) return i + 1;
    if (e.type !== "redacted" && (await sha256(canonical(e))) !== e.hash) return i + 1;
    prev = e.hash;
  }
  return 0;
}
function cell(row, text) {
  const td = document.createElement("td");
  td.textContent = text; // never HTML: entries contain text from strangers
  row.append(td);
}
function stat(label, value) {
  const box = document.createElement("div");
  const dt = document.createElement("dt");
  const dd = document.createElement("dd");
  dt.textContent = label;
  dd.textContent = value;
  box.append(dt, dd);
  $("stats").append(box);
}
async function showLog() {
  const reply = await fetch("entries.jsonl", { cache: "no-store" });
  if (!reply.ok) throw new Error("log not found");
  const entries = (await reply.text()).split("\n").filter(Boolean).map((l) => JSON.parse(l));
  const bad = await check(entries);
  $("status").className = bad ? "bad" : "";
  $("status").textContent = bad
    ? `The log fails its check at entry ${bad}. Please report this.`
    : entries.length
      ? "Your browser checked every entry: the chain is intact. The command-line check also covers the signed checkpoints."
      : "No AI use has been recorded yet.";
  const records = entries.filter((e) => e.type === "record");
  const checked = new Set(entries.filter((e) => e.type === "org-verified").map((e) => e.receipt));
  stat("Records", entries.filter((e) => e.type === "record" || e.type === "redacted").length);
  stat("AI systems", new Set(records.flatMap((e) => e.ai_system.toLowerCase().split(",").map((s) => s.trim()))).size);
  stat("Including training", records.filter((e) => e.use.split(", ").includes("Training or fine-tuning")).length);
  for (const e of entries.slice(-200).reverse()) {
    const row = document.createElement("tr");
    cell(row, e.seq);
    if (e.type === "record") {
      cell(row, e.date); cell(row, e.project); cell(row, `${e.ai_system} (${e.provider})`);
      cell(row, e.use);
      cell(row, e.organisation
        ? `${e.organisation} (${checked.has(e.receipt) ? "checked" : "as stated"})` : "Individual");
    } else {
      cell(row, e.date || ""); cell(row, "");
      cell(row, { redacted: "Details removed", redaction: "Removal notice", "org-verified": "Organisation checked" }[e.type]);
      cell(row, e.reason || ""); cell(row, "");
    }
    $("rows").append(row);
  }
}
async function loadProjects() {
  const projects = await (await fetch("projects.json")).json();
  for (const [id, p] of Object.entries(projects)) {
    const option = document.createElement("option");
    option.value = id;
    option.textContent = p.name;
    form.elements.project.append(option);
  }
  const wanted = new URLSearchParams(location.search).get("project");
  if (wanted && Object.hasOwn(projects, wanted)) form.elements.project.value = wanted;
}
form.elements.operator_type.addEventListener("change", (event) => {
  const org = event.target.value === "Organisation";
  $("org").hidden = !org;
  form.elements.organisation.required = org;
  if (!org) form.elements.organisation.value = "";
});
// Checkboxes cannot be "at least one required" in HTML alone.
function checkUses() {
  const boxes = [...form.querySelectorAll("[name=use]")];
  boxes[0].setCustomValidity(boxes.some((b) => b.checked) ? "" : "Choose at least one purpose.");
}
$("uses").addEventListener("change", checkUses);
checkUses();
form.addEventListener("submit", (event) => {
  event.preventDefault();
  const data = Object.fromEntries(new FormData(form));
  data.use = new FormData(form).getAll("use").join(", ");
  data.accepted = form.elements.accepted.checked;
  const title = `[AI access] ${data.project}`;
  if (event.submitter?.value === "email") {
    data.contact = "";
    const body = "Please log this AI access record. My name and contact address are in the contact field below.\n\n"
      + JSON.stringify(data, null, 2);
    location.href = `mailto:${contact}?subject=${encodeURIComponent(title)}&body=${encodeURIComponent(body)}`;
    return;
  }
  const body = "```json\n" + JSON.stringify(data, null, 2) + "\n```";
  location.href = `${REPO}/issues/new?title=${encodeURIComponent(title)}&body=${encodeURIComponent(body)}`;
});
async function loadContact() {
  contact = (await (await fetch("config.json")).json()).contact || "";
  $("private").hidden = !contact;
}
loadContact().catch(() => {});
loadProjects().catch(() => { $("status").textContent = "The project list could not be loaded."; });
showLog().catch(() => {
  $("status").className = "bad";
  $("status").textContent = "The log could not be loaded. Please try again later.";
});
