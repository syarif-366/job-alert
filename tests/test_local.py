"""Uji lokal tanpa internet dan tanpa akun. Contoh di sini buatan untuk pengujian, bukan loker asli.

Jalankan: python tests/test_local.py
"""
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import alert  # noqa: E402
from scoring import Scorer  # noqa: E402

scorer = Scorer(json.loads((ROOT / "profile.json").read_text(encoding="utf-8")))
fails = 0


def check(name, cond, detail=""):
    global fails
    print(("OK   " if cond else "GAGAL"), name, detail)
    if not cond:
        fails += 1


# 1. Penilaian kata kunci
CASES = [
    ("Sales Supervisor FMCG", "PT Contoh Distributor, Pekanbaru. Min 2 tahun pengalaman, paham SFA dan NOO.", "tinggi"),
    ("Salesman Taking Order", "Distributor consumer goods, Pekanbaru, Riau", "tinggi"),
    ("Sales Canvasser", "Kampar, Riau. Memiliki kendaraan pribadi dan SIM C.", "tinggi"),
    ("Account Officer", "Perusahaan pembiayaan, Pekanbaru", "sedang"),
    ("Sales Executive", "Jakarta Selatan, pengalaman 3 tahun", "sedang"),
    ("Marketing", "Medan", "rendah"),
    ("Area Sales Manager", "Pekanbaru, min 5 tahun sebagai ASM", "rendah"),
    ("Sales Supervisor", "Pekanbaru, minimal 6 tahun pengalaman", "rendah"),
    ("Software Engineer", "Pekanbaru, remote", None),
    ("Perawat", "Klinik di Pekanbaru", None),
]
for title, body, want in CASES:
    r = scorer.score(title, body)
    check(f"skor '{title}' -> {want}", r["category"] == want, f"(dapat {r['score']}% {r['category']} {r['parts']})")

# 2. Pembaca email HTML (format meniru email job alert dengan link pelacak)
html_mail = """
<html><head><style>.x{}</style></head><body><table>
<tr><td><a href="https://www.linkedin.com/comm/jobs/view/4012345678/?trackingId=abc">Sales Supervisor</a></td></tr>
<tr><td>PT Contoh Makmur</td></tr><tr><td>Pekanbaru, Riau, Indonesia</td></tr>
<tr><td><a href="https://www.linkedin.com/comm/jobs/view/4012345678/?x=1">View job</a></td></tr>
<tr><td><a href="https://click.example.com/r?u=https%3A%2F%2Fid.jobstreet.com%2Fid%2Fjob%2F81234567%3Fref%3Dmail">Salesman Canvas</a></td></tr>
<tr><td>CV Contoh Jaya - Kampar</td></tr>
<tr><td><a href="https://www.linkedin.com/help">Bantuan</a></td></tr>
</table></body></html>"""
jobs = alert.jobs_from_html(html_mail)
ids = {j["id"]: j for j in jobs}
check("email HTML: 2 loker terbaca", len(jobs) == 2, str([(j["id"], j["title"]) for j in jobs]))
check("email HTML: judul LinkedIn benar", ids.get("linkedin:4012345678", {}).get("title") == "Sales Supervisor")
check("email HTML: snippet berisi perusahaan", "PT Contoh Makmur" in ids.get("linkedin:4012345678", {}).get("snippet", ""))
check("email HTML: snippet tidak bocor ke loker berikutnya",
      "Salesman" not in ids.get("linkedin:4012345678", {}).get("snippet", ""),
      ids.get("linkedin:4012345678", {}).get("snippet", ""))
check("email HTML: link pelacak JobStreet dibuka", ids.get("jobstreet:81234567", {}).get("url") == "https://id.jobstreet.com/id/job/81234567")

# 3. Pembaca email teks biasa
text_mail = """Loker baru untuk kamu

Sales Taking Order
PT Contoh Abadi
Pekanbaru
Lihat: https://www.linkedin.com/comm/jobs/view/4099999999/?ref=x

Admin Gudang
PT Lain
Dumai
https://www.linkedin.com/comm/jobs/view/4088888888/
"""
tj = {j["id"]: j for j in alert.jobs_from_text(text_mail)}
check("email teks: 2 loker", len(tj) == 2)
check("email teks: judul benar", tj.get("linkedin:4099999999", {}).get("title") == "Sales Taking Order",
      str(tj.get("linkedin:4099999999")))

# 4. Pembaca halaman channel Telegram publik
tg_page = """
<div class="tgme_widget_message_wrap js-widget_message_wrap"><div class="tgme_widget_message" data-post="contohloker/101">
<div class="tgme_widget_message_text js-message_text" dir="auto">LOKER SALES CANVASSER<br/>Distributor FMCG Pekanbaru<br/>Syarat: SIM C, motor sendiri</div>
<a class="tgme_widget_message_date"><time datetime="2026-12-17T03:00:00+00:00">10:00</time></a></div></div>
<div class="tgme_widget_message_wrap js-widget_message_wrap"><div class="tgme_widget_message" data-post="contohloker/102">
<div class="tgme_widget_message_text js-message_text" dir="auto">Dibutuhkan Barista &amp; Kasir</div>
<a class="tgme_widget_message_date"><time datetime="2026-12-17T05:00:00+00:00">12:00</time></a></div></div>"""
posts = alert.parse_telegram_page(tg_page, "contohloker")
check("telegram: 2 post", len(posts) == 2)
check("telegram: judul baris pertama", posts and posts[0]["title"] == "LOKER SALES CANVASSER")
check("telegram: entity html dibuka", len(posts) > 1 and posts[1]["title"] == "Dibutuhkan Barista & Kasir")

# 5. Slot waktu (dalam WIB)
W = alert.WIB
for (h, m), want in [((7, 52), "pagi"), ((8, 25), "pagi"), ((12, 50), "siang"), ((13, 40), "siang"),
                     ((18, 50), "malam"), ((19, 30), "malam")]:
    s = alert.current_slot(datetime(2026, 12, 17, h, m, tzinfo=W))
    check(f"slot {h:02d}.{m:02d} -> {want}", s["name"] == want, s["name"])

# 6. Pesan Telegram
slot = alert.current_slot(datetime(2026, 12, 17, 8, 0, tzinfo=W))
sample = [{"title": "Sales <Supervisor>", "url": "https://x.test/?a=1&b=2", "score": 82, "category": "tinggi",
           "source": "LinkedIn", "matched": ["sales supervisor", "fmcg"]}]
msg = alert.build_message(slot, sample, [], {}, "https://contoh.github.io/job-alert/")
check("pesan: karakter HTML di-escape", "Sales &lt;Supervisor&gt;" in msg and "&amp;b=2" in msg)
check("pesan: kosong tetap dikirim", "Tidak ada loker baru" in alert.build_message(slot, [], [], {}, ""))

print("\nSEMUA LULUS" if not fails else f"\n{fails} uji GAGAL")
sys.exit(1 if fails else 0)
