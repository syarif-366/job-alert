const BULAN = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"];
const HARI = ["Minggu", "Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu"];
const SLOT_NAMA = { pagi: "Pagi", siang: "Siang", malam: "Malam" };
const KEY = "jobalert-marks";

let jobs = [];
let marks = JSON.parse(localStorage.getItem(KEY) || "{}");
const filt = { cat: "", slot: "", status: "aktif", q: "" };

const $ = (s) => document.querySelector(s);

function wib(iso) {
  // Tampilkan jam dalam WIB, apa pun zona waktu perangkat.
  const d = new Date(new Date(iso).getTime() + 7 * 3600 * 1000);
  return { d, hh: String(d.getUTCHours()).padStart(2, "0"), mm: String(d.getUTCMinutes()).padStart(2, "0") };
}
function tanggal(ymd) {
  const [y, m, d] = ymd.split("-").map(Number);
  const dt = new Date(Date.UTC(y, m - 1, d));
  return `${HARI[dt.getUTCDay()]}, ${d} ${BULAN[m - 1]} ${y}`;
}

async function load() {
  try {
    const r = await fetch("data/jobs.json", { cache: "no-store" });
    const data = await r.json();
    jobs = data.jobs || [];
    if (data.updated) {
      const w = wib(data.updated);
      const ls = data.last_slot;
      $("#updated").textContent = `Terakhir diperbarui ${w.d.getUTCDate()} ${BULAN[w.d.getUTCMonth()]} ${w.hh}.${w.mm} WIB` +
        (ls ? ` | alert ${SLOT_NAMA[ls.name] || ls.name}: ${ls.count} loker baru` : "");
    } else {
      $("#updated").textContent = "Belum ada data. Alert pertama akan mengisi halaman ini.";
    }
  } catch (e) {
    $("#updated").textContent = "Gagal memuat data. Coba muat ulang.";
  }
  render();
}

function visible(j) {
  const m = marks[j.id];
  if (filt.status === "aktif" && m) return false;
  if (filt.status === "dilamar" && m !== "dilamar") return false;
  if (filt.status === "sembunyi" && m !== "sembunyi") return false;
  if (filt.cat && j.category !== filt.cat) return false;
  if (filt.slot && j.slot !== filt.slot) return false;
  if (filt.q) {
    const hay = `${j.title} ${j.snippet} ${j.source} ${(j.matched || []).join(" ")}`.toLowerCase();
    if (!hay.includes(filt.q)) return false;
  }
  return true;
}

function render() {
  const base = jobs.filter((j) => filt.status === "semua" || (filt.status === "aktif" ? !marks[j.id] : marks[j.id] === filt.status));
  const count = (c) => base.filter((j) => j.category === c).length;
  $("#stats").innerHTML = ["tinggi", "sedang", "rendah"]
    .map((c) => `<div class="stat ${c}"><b>${count(c)}</b><span>${c[0].toUpperCase() + c.slice(1)}</span></div>`).join("");

  const list = $("#list");
  list.innerHTML = "";
  const shown = jobs.filter(visible).sort((a, b) => (b.found_at > a.found_at ? 1 : b.found_at < a.found_at ? -1 : b.score - a.score));
  if (!shown.length) {
    list.innerHTML = `<p class="empty">Tidak ada loker untuk filter ini.</p>`;
    return;
  }
  let group = "";
  const tpl = $("#card");
  for (const j of shown) {
    const g = `${j.slot_date}|${j.slot}`;
    if (g !== group) {
      group = g;
      const h = document.createElement("div");
      h.className = "day";
      h.textContent = `${tanggal(j.slot_date)} | Alert ${SLOT_NAMA[j.slot] || j.slot} (${j.slot_label})`;
      list.appendChild(h);
    }
    const el = tpl.content.firstElementChild.cloneNode(true);
    if (marks[j.id]) el.classList.add("done");
    el.querySelector(".score").classList.add(j.category);
    el.querySelector(".pct").textContent = `${j.score}%`;
    el.querySelector(".cat").textContent = j.category;
    const a = el.querySelector(".title");
    a.textContent = j.title;
    a.href = j.url;
    el.querySelector(".snippet").textContent = j.snippet || "";
    const w = wib(j.found_at);
    el.querySelector(".meta").textContent = `${j.source} | ditemukan ${w.hh}.${w.mm} WIB`;
    el.querySelector(".matched").textContent = j.matched && j.matched.length ? `Cocok: ${j.matched.join(", ")}` : "";
    const bA = el.querySelector(".mark-apply"), bH = el.querySelector(".mark-hide");
    bA.textContent = marks[j.id] === "dilamar" ? "Batal dilamar" : "Tandai dilamar";
    bH.textContent = marks[j.id] === "sembunyi" ? "Tampilkan lagi" : "Sembunyikan";
    bA.onclick = () => toggle(j.id, "dilamar");
    bH.onclick = () => toggle(j.id, "sembunyi");
    list.appendChild(el);
  }
}

function toggle(id, val) {
  if (marks[id] === val) delete marks[id]; else marks[id] = val;
  localStorage.setItem(KEY, JSON.stringify(marks));
  render();
}

document.querySelectorAll("#cat-chips button").forEach((b) => {
  b.onclick = () => {
    document.querySelectorAll("#cat-chips button").forEach((x) => x.classList.remove("on"));
    b.classList.add("on");
    filt.cat = b.dataset.cat;
    render();
  };
});
$("#slot").onchange = (e) => { filt.slot = e.target.value; render(); };
$("#status").onchange = (e) => { filt.status = e.target.value; render(); };
$("#q").oninput = (e) => { filt.q = e.target.value.trim().toLowerCase(); render(); };

// Install sebagai aplikasi (Android/Chrome). Di iPhone: Share > Add to Home Screen.
let deferred;
window.addEventListener("beforeinstallprompt", (e) => {
  e.preventDefault();
  deferred = e;
  $("#install").hidden = false;
});
$("#install").onclick = async () => {
  if (!deferred) return;
  deferred.prompt();
  await deferred.userChoice;
  deferred = null;
  $("#install").hidden = true;
};
if ("serviceWorker" in navigator) navigator.serviceWorker.register("sw.js");

load();
