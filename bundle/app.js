// DeskripsiKu bundle entry.
// Flow: form -> anna.tools.invoke(<bundled deskripsiku tool> / generate_descriptions)
// -> render 3 variants + selling points + hashtags, each copy-ready.
// The last inputs + result are kept in Anna storage (own-app scope) so the
// window reopens exactly where the seller left it.
import { AnnaAppRuntime } from "/static/anna-apps/_sdk/latest/index.js";

// Resolve the Executa through its stable bundled handle (§6.4): the
// publish flow generates anna-tool-ids.js with the platform-assigned
// tool_id; in local dev the tool-dev- fallback applies.
const EXECUTA_HANDLE = "deskripsiku";
const DEV_FALLBACK_TOOL_ID = "tool-dev-deskripsiku";
const TOOL_ID =
  window.__ANNA_TOOL_IDS__?.[EXECUTA_HANDLE] || DEV_FALLBACK_TOOL_ID;
const STORAGE_KEY = "deskripsiku:last";

const $ = (id) => document.getElementById(id);

let anna = null;
let lastResult = null;

async function copyText(text, btn) {
  try {
    await navigator.clipboard.writeText(text);
  } catch {
    const ta = document.createElement("textarea");
    ta.value = text;
    document.body.appendChild(ta);
    ta.select();
    document.execCommand("copy");
    ta.remove();
  }
  if (btn) {
    const old = btn.textContent;
    btn.textContent = "Tersalin ✓";
    btn.classList.add("done");
    setTimeout(() => {
      btn.textContent = old;
      btn.classList.remove("done");
    }, 1400);
  }
}

function readForm() {
  return {
    product_name: $("f-name").value.trim(),
    category: $("f-category").value,
    features: $("f-features")
      .value.split("\n")
      .map((s) => s.trim())
      .filter(Boolean),
    price: $("f-price").value.trim(),
    marketplace: $("f-marketplace").value,
    tone: $("f-tone").value,
  };
}

function fillForm(v) {
  if (!v) return;
  if (v.product_name) $("f-name").value = v.product_name;
  if (v.category) $("f-category").value = v.category;
  if (Array.isArray(v.features)) $("f-features").value = v.features.join("\n");
  if (v.price) $("f-price").value = v.price;
  if (v.marketplace) $("f-marketplace").value = v.marketplace;
  if (v.tone) $("f-tone").value = v.tone;
}

function render(data) {
  lastResult = data;
  const wrap = $("variants");
  wrap.innerHTML = "";
  for (const v of data.variants || []) {
    const card = document.createElement("div");
    card.className = "card";
    const head = document.createElement("div");
    head.className = "variant-head";
    const h = document.createElement("h3");
    h.textContent = `Varian ${v.label}`;
    const btn = document.createElement("button");
    btn.className = "copy";
    btn.type = "button";
    btn.textContent = "Salin";
    btn.addEventListener("click", () => copyText(v.text, btn));
    head.append(h, btn);
    const pre = document.createElement("p");
    pre.className = "variant-text";
    pre.textContent = v.text;
    card.append(head, pre);
    wrap.appendChild(card);
  }
  $("points").innerHTML = "";
  for (const p of data.selling_points || []) {
    const li = document.createElement("li");
    li.textContent = p;
    $("points").appendChild(li);
  }
  $("tags").textContent = (data.hashtags || []).join(" ");
  const badge = $("source-badge");
  if (data.source === "ai") {
    badge.className = "badge ai";
    badge.textContent = data.model ? `AI · ${data.model}` : "AI";
  } else {
    badge.className = "badge template";
    badge.textContent = "Mode template";
  }
  $("results").classList.remove("hidden");
}

async function persist() {
  if (!anna) return;
  try {
    await anna.storage.set({
      key: STORAGE_KEY,
      value: { inputs: readForm(), result: lastResult },
    });
  } catch {
    /* storage is best-effort */
  }
}

async function restore() {
  if (!anna) return;
  try {
    const saved = await anna.storage.get({ key: STORAGE_KEY });
    const val = saved?.value ?? saved;
    if (val && typeof val === "object") {
      fillForm(val.inputs);
      if (val.result) render(val.result);
    }
  } catch {
    /* nothing saved yet */
  }
}

async function main() {
  const status = $("status");
  const form = $("gen-form");
  const btn = $("generate-btn");
  if (!form) return;

  try {
    anna = await AnnaAppRuntime.connect();
    await anna.window.set_title({ title: "DeskripsiKu" });
    await restore();
  } catch {
    anna = null;
    status.textContent =
      "Pratinjau mandiri — buka DeskripsiKu dari dalam Anna untuk membuat deskripsi.";
    status.classList.add("error");
    btn.disabled = true;
    return;
  }

  $("copy-points").addEventListener("click", (e) => {
    if (lastResult) {
      copyText(
        (lastResult.selling_points || []).map((p) => `✔ ${p}`).join("\n"),
        e.currentTarget,
      );
    }
  });
  $("copy-tags").addEventListener("click", (e) => {
    if (lastResult) copyText((lastResult.hashtags || []).join(" "), e.currentTarget);
  });

  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const args = readForm();
    if (!args.product_name) {
      status.textContent = "Isi dulu nama produknya ya.";
      status.classList.add("error");
      return;
    }
    status.classList.remove("error");
    status.textContent = "Sedang menulis deskripsi…";
    btn.disabled = true;
    try {
      const out = await anna.tools.invoke({
        tool_id: TOOL_ID,
        method: "generate_descriptions",
        args,
      });
      const data = out?.data ?? out;
      if (!data || !Array.isArray(data.variants)) {
        throw new Error("Hasil tidak lengkap, coba lagi.");
      }
      render(data);
      status.textContent = "Selesai — klik Salin untuk memakai teksnya.";
      await persist();
    } catch (e) {
      status.textContent = "Gagal: " + (e?.message || e);
      status.classList.add("error");
    } finally {
      btn.disabled = false;
    }
  });
}

main();
