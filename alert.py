#!/usr/bin/env python3
"""Job Alert: kumpulkan loker baru, beri skor, kirim ke Telegram, simpan untuk website.

Jalan 3x sehari (08.00, 13.00, 19.00 WIB). Setiap jalan hanya mengambil loker yang
belum pernah dilihat sejak jalan sebelumnya, jadi jendelanya otomatis:
  pagi  19.00 kemarin - 08.00
  siang 08.00 - 13.00
  malam 13.00 - 19.00

Pemakaian:
  python alert.py              jalan normal (dipakai GitHub Actions)
  python alert.py --dry-run    uji: tidak kirim Telegram, tidak menyimpan file
"""
import argparse
import email
import html
import imaplib
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from email.header import decode_header, make_header
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from pathlib import Path

from scoring import Scorer

ROOT = Path(__file__).resolve().parent
STATE_FILE = ROOT / "data" / "state.json"
JOBS_FILE = ROOT / "web" / "data" / "jobs.json"
WIB = timezone(timedelta(hours=7))
KEEP_DAYS = 30
SLOTS = [(8, "pagi", "19.00-08.00"), (13, "siang", "08.00-13.00"), (19, "malam", "13.00-19.00")]
MONTHS_EN = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
BULAN = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]
UA = "Mozilla/5.0 (compatible; personal-job-alert/1.0)"


def log(*a):
    print(*a, file=sys.stderr)


def load_json(path, default):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default


def save_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def clean(text):
    return re.sub(r"\s+", " ", text or "").strip()


def http_get(url, timeout=30):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", errors="replace")


# ---------------------------------------------------------------- slot waktu

def current_slot(now_wib):
    """Slot terdekat dari waktu jalan (GitHub kadang telat atau dijadwalkan sedikit lebih awal)."""
    best = None
    for day_off in (-1, 0, 1):
        base = now_wib + timedelta(days=day_off)
        for hour, name, label in SLOTS:
            t = base.replace(hour=hour, minute=0, second=0, microsecond=0)
            d = abs((now_wib - t).total_seconds())
            if best is None or d < best[0]:
                best = (d, t, name, label)
    _, t, name, label = best
    return {"name": name, "label": label, "date": t.strftime("%Y-%m-%d"), "time": t}


# ---------------------------------------------------------------- sumber: email job alert

JOB_URL_PATTERNS = [
    ("LinkedIn", re.compile(r"linkedin\.com/(?:comm/)?jobs/view/(?:[^/?#\s]*?-)?(\d{6,})"),
     "https://www.linkedin.com/jobs/view/{}/"),
    ("JobStreet", re.compile(r"jobstreet\.(?:co\.id|com)/(?:[a-z-]+/)*job/(\d{5,})"),
     "https://id.jobstreet.com/id/job/{}"),
    ("Glints", re.compile(r"glints\.com/(?:[a-z]{2}/)?opportunities/jobs/[^/?#\s]*/([0-9a-f-]{36})"), None),
    ("Kalibrr", re.compile(r"kalibrr\.(?:com|id)/(?:[a-z-]+/)*c/[^/\s]+/jobs/(\d+)"), None),
    ("Indeed", re.compile(r"indeed\.com/[^\s]*?[?&]jk=([0-9a-f]{16})"), "https://id.indeed.com/viewjob?jk={}"),
]
GENERIC_LINK = re.compile(
    r"^(lihat|view|apply|lamar|see|more|selengkapnya|detail|klik|click|buka|open|unsubscribe|berhenti|"
    r"manage|kelola|search|cari|similar|serupa|save|simpan)\b", re.I)


def match_job_url(href):
    """Cari URL loker di href, termasuk yang dibungkus link pelacak (URL di-encode)."""
    candidates = [href]
    for _ in range(2):
        candidates.append(urllib.parse.unquote(candidates[-1]))
    for c in candidates:
        for source, pat, canon in JOB_URL_PATTERNS:
            m = pat.search(c)
            if m:
                url = canon.format(m.group(1)) if canon else "https://" + c[c.find(m.group(0)):].split("?")[0].split("#")[0].split("&")[0]
                return source, f"{source.lower()}:{m.group(1)}", url
    return None


class MailHTML(HTMLParser):
    BLOCK = {"p", "div", "br", "tr", "td", "li", "h1", "h2", "h3", "h4", "table", "section"}
    SKIP = {"style", "script", "head", "title"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links, self.parts = [], []
        self._href, self._buf, self._start, self._skip = None, [], 0, 0
        self._len = 0

    def _add(self, s):
        self.parts.append(s)
        self._len += len(s)

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self._skip += 1
        if tag in self.BLOCK:
            self._add("\n")
        if tag == "a":
            self._href, self._buf, self._start = dict(attrs).get("href") or "", [], self._len

    def handle_endtag(self, tag):
        if tag in self.SKIP and self._skip:
            self._skip -= 1
        if tag == "a" and self._href is not None:
            self.links.append((self._href, clean("".join(self._buf)), self._start))
            self._href = None
        if tag in self.BLOCK:
            self._add("\n")

    def handle_data(self, data):
        if self._skip:
            return
        self._add(data)
        if self._href is not None:
            self._buf.append(data)

    def text(self):
        return "".join(self.parts)


def jobs_from_html(body_html):
    p = MailHTML()
    p.feed(body_html)
    text = p.text()
    found = {}
    for href, anchor, start in p.links:
        hit = match_job_url(href)
        if not hit:
            continue
        source, jid, url = hit
        job = found.setdefault(jid, {"id": jid, "source": source, "url": url, "title": "", "start": start})
        if not job["title"] and len(anchor) >= 4 and not GENERIC_LINK.match(anchor):
            job["title"] = anchor
            job["start"] = start
    out = []
    starts = sorted(j["start"] for j in found.values() if j["title"])
    for job in found.values():
        if not job["title"]:
            continue
        start = job.pop("start")
        end = next((s for s in starts if s > start), len(text))
        ctx = clean(text[start:min(end, start + 400)])
        job["snippet"] = clean(ctx[len(job["title"]):])[:250] if ctx.startswith(job["title"]) else ctx[:250]
        out.append(job)
    return out


URL_RE = re.compile(r"https?://\S+")


def jobs_from_text(body_text):
    lines = [l.strip() for l in body_text.splitlines()]
    found = {}
    for i, line in enumerate(lines):
        for u in URL_RE.findall(line):
            hit = match_job_url(u)
            if not hit or hit[1] in found:
                continue
            source, jid, url = hit
            prev = [l for l in lines[max(0, i - 4):i] if l and not URL_RE.search(l)]
            if not prev:
                continue
            # Biasanya: judul, perusahaan, lokasi, lalu baris link.
            t_idx = max(0, len(prev) - 3)
            found[jid] = {"id": jid, "source": source, "url": url, "title": prev[t_idx],
                          "snippet": clean(" ".join(prev[t_idx + 1:]))[:250]}
    return list(found.values())


def decode(s):
    try:
        return str(make_header(decode_header(s or "")))
    except Exception:
        return s or ""


def all_mail_folder(M):
    typ, data = M.list()
    for raw in data or []:
        line = raw.decode(errors="replace")
        if "\\All" in line:
            m = re.search(r'"([^"]+)"\s*$', line) or re.search(r"(\S+)\s*$", line)
            if m:
                return f'"{m.group(1)}"'
    return "INBOX"


def fetch_email_jobs(cfg, since_utc):
    user, pw = os.environ.get("GMAIL_USER"), os.environ.get("GMAIL_APP_PASSWORD")
    if not user or not pw:
        log("Email: dilewati (GMAIL_USER / GMAIL_APP_PASSWORD belum diisi)")
        return []
    M = imaplib.IMAP4_SSL(cfg.get("imap_host", "imap.gmail.com"))
    try:
        M.login(user, pw.replace(" ", ""))
        M.select(all_mail_folder(M), readonly=True)
        d = since_utc - timedelta(days=1)
        since_str = f"{d.day:02d}-{MONTHS_EN[d.month - 1]}-{d.year}"
        ids = set()
        for dom in cfg.get("sender_domains", []):
            typ, data = M.search(None, "FROM", f'"{dom}"', "SINCE", since_str)
            if typ == "OK" and data and data[0]:
                ids.update(data[0].split())
        jobs = []
        for mid in sorted(ids, key=int):
            typ, data = M.fetch(mid, "(BODY.PEEK[])")
            if typ != "OK" or not data or not data[0]:
                continue
            msg = email.message_from_bytes(data[0][1])
            try:
                sent = parsedate_to_datetime(msg["Date"]).astimezone(timezone.utc)
            except Exception:
                sent = None
            if sent and sent <= since_utc:
                continue
            html_body = text_body = None
            for part in msg.walk():
                ctype = part.get_content_type()
                if ctype not in ("text/html", "text/plain") or part.get_filename():
                    continue
                payload = part.get_payload(decode=True) or b""
                body = payload.decode(part.get_content_charset() or "utf-8", errors="replace")
                if ctype == "text/html" and html_body is None:
                    html_body = body
                elif ctype == "text/plain" and text_body is None:
                    text_body = body
            found = jobs_from_html(html_body) if html_body else []
            if not found and text_body:
                found = jobs_from_text(text_body)
            subject = decode(msg["Subject"])
            log(f"Email '{subject[:60]}': {len(found)} loker")
            for j in found:
                j["posted_at"] = sent.isoformat() if sent else None
                j["via"] = "email"
            jobs.extend(found)
        return jobs
    finally:
        try:
            M.logout()
        except Exception:
            pass


# ---------------------------------------------------------------- sumber: channel Telegram publik

def parse_telegram_page(page, channel):
    posts = []
    for block in page.split("tgme_widget_message_wrap")[1:]:
        m_post = re.search(r'data-post="([^"]+)"', block)
        m_time = re.search(r'<time[^>]*datetime="([^"]+)"', block)
        m_text = re.search(r'<div class="tgme_widget_message_text[^"]*"[^>]*>(.*?)</div>', block, re.S)
        if not (m_post and m_text):
            continue
        raw = re.sub(r"<br\s*/?>", "\n", m_text.group(1))
        text = html.unescape(re.sub(r"<[^>]+>", "", raw))
        lines = [clean(l) for l in text.splitlines() if clean(l)]
        if not lines:
            continue
        try:
            when = datetime.fromisoformat(m_time.group(1)).astimezone(timezone.utc) if m_time else None
        except ValueError:
            when = None
        posts.append({
            "id": f"tg:{m_post.group(1)}",
            "source": f"Telegram @{channel}",
            "url": f"https://t.me/{m_post.group(1)}",
            "title": lines[0][:120],
            "snippet": clean(" ".join(lines[1:]))[:250],
            "body": "\n".join(lines),
            "posted_at": when.isoformat() if when else None,
            "via": "telegram",
        })
    return posts


def fetch_telegram_jobs(channels, since_utc):
    jobs = []
    for ch in channels:
        ch = ch.strip().lstrip("@")
        if not ch:
            continue
        posts = parse_telegram_page(http_get(f"https://t.me/s/{ch}"), ch)
        fresh = [p for p in posts if not p["posted_at"] or datetime.fromisoformat(p["posted_at"]) > since_utc]
        log(f"Telegram @{ch}: {len(posts)} post terbaca, {len(fresh)} baru")
        jobs.extend(fresh)
    return jobs


# ---------------------------------------------------------------- notifikasi Telegram

ICON = {"tinggi": "\U0001F7E2", "sedang": "\U0001F7E1", "rendah": "\U0001F534"}
LABEL = {"tinggi": "TINGGI", "sedang": "SEDANG", "rendah": "RENDAH"}


def build_message(slot, new_jobs, errors, cfg, site_url):
    t = slot["time"]
    head = (f"\U0001F514 <b>Job Alert {slot['name'].capitalize()}</b> ({slot['label']} WIB)\n"
            f"{t.day} {BULAN[t.month - 1]} {t.year}\n")
    if not new_jobs:
        lines = [head, "Tidak ada loker baru yang cocok (skor 30% ke atas) di jendela ini."]
    else:
        lines = [head, f"Total <b>{len(new_jobs)}</b> loker baru\n"]
        for cat in ("tinggi", "sedang", "rendah"):
            items = [j for j in new_jobs if j["category"] == cat]
            if not items:
                continue
            lines.append(f"{ICON[cat]} <b>{LABEL[cat]}</b> ({len(items)})")
            limit = cfg.get("rendah_max_in_message", 10) if cat == "rendah" else len(items)
            for i, j in enumerate(items[:limit], 1):
                cocok = ", ".join(j["matched"][:4])
                lines.append(f"{i}. <a href=\"{html.escape(j['url'], quote=True)}\">{html.escape(j['title'])}</a>"
                             f" <b>{j['score']}%</b>\n    {html.escape(j['source'])}"
                             + (f" | cocok: {html.escape(cocok)}" if cocok else ""))
            if len(items) > limit:
                lines.append(f"    +{len(items) - limit} lainnya di website")
            lines.append("")
    for e in errors:
        lines.append(f"\u26A0\uFE0F {html.escape(e)}")
    if site_url:
        lines.append(f"\nLihat semua: {html.escape(site_url)}")
    return "\n".join(lines)


def split_message(text, limit=4000):
    chunks, cur = [], ""
    for line in text.split("\n"):
        if len(cur) + len(line) + 1 > limit:
            chunks.append(cur)
            cur = ""
        cur += line + "\n"
    if cur.strip():
        chunks.append(cur)
    return chunks


def send_telegram(text):
    token, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not token or not chat:
        log("Telegram: dilewati (TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID belum diisi)")
        return
    for chunk in split_message(text):
        data = urllib.parse.urlencode({"chat_id": chat, "text": chunk, "parse_mode": "HTML",
                                       "disable_web_page_preview": "true"}).encode()
        req = urllib.request.Request(f"https://api.telegram.org/bot{token}/sendMessage", data=data)
        with urllib.request.urlopen(req, timeout=30) as r:
            r.read()


# ---------------------------------------------------------------- utama

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="tidak kirim Telegram dan tidak menyimpan file")
    args = ap.parse_args()
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:
            pass

    if os.environ.get("GITHUB_ACTIONS") and not args.dry_run:
        # Di GitHub, secret yang kosong harus terlihat sebagai gagal, bukan dilewati diam-diam.
        need = ["TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID", "GMAIL_USER", "GMAIL_APP_PASSWORD"]
        missing = [k for k in need if not os.environ.get(k)]
        if missing:
            print(f"::error::Secret belum terisi atau namanya salah: {', '.join(missing)}")
            sys.exit(1)

    cfg = load_json(ROOT / "config.json", {})
    scorer = Scorer(load_json(ROOT / "profile.json", None))
    state = load_json(STATE_FILE, {"last_run": None, "seen": {}})
    store = load_json(JOBS_FILE, {"updated": None, "jobs": []})

    now = datetime.now(timezone.utc)
    max_back = now - timedelta(hours=cfg.get("max_lookback_hours", 72))
    since = datetime.fromisoformat(state["last_run"]) if state.get("last_run") else now - timedelta(hours=24)
    since = max(since, max_back)
    slot = current_slot(now.astimezone(WIB))
    log(f"Slot {slot['name']} {slot['date']}, ambil loker sejak {since.astimezone(WIB):%Y-%m-%d %H:%M} WIB")

    items, errors = [], []
    if cfg.get("email", {}).get("enabled", True):
        try:
            items += fetch_email_jobs(cfg.get("email", {}), since)
        except Exception as e:
            errors.append(f"Sumber email gagal: {type(e).__name__}: {e}")
    try:
        items += fetch_telegram_jobs(cfg.get("telegram_channels", []), since)
    except Exception as e:
        errors.append(f"Sumber Telegram gagal: {type(e).__name__}: {e}")
    for e in errors:
        log(e)

    seen = state.setdefault("seen", {})
    new_jobs = []
    for it in items:
        if it["id"] in seen:
            continue
        seen[it["id"]] = now.isoformat()
        res = scorer.score(it["title"], it.get("body") or it.get("snippet", ""))
        if res["category"] is None:
            continue
        new_jobs.append({
            "id": it["id"], "title": it["title"], "snippet": it.get("snippet", ""), "source": it["source"],
            "url": it["url"], "score": res["score"], "category": res["category"], "matched": res["matched"],
            "found_at": now.isoformat(), "posted_at": it.get("posted_at"),
            "slot": slot["name"], "slot_label": slot["label"], "slot_date": slot["date"],
        })
    new_jobs.sort(key=lambda j: -j["score"])
    log(f"{len(items)} item terbaca, {len(new_jobs)} loker baru lolos (skor >= 30)")

    cutoff = now - timedelta(days=KEEP_DAYS)
    state["seen"] = {k: v for k, v in seen.items() if datetime.fromisoformat(v) > cutoff}
    store["jobs"] = new_jobs + [j for j in store.get("jobs", []) if datetime.fromisoformat(j["found_at"]) > cutoff]
    store["updated"] = now.isoformat()
    store["last_slot"] = {"name": slot["name"], "label": slot["label"], "date": slot["date"], "count": len(new_jobs)}

    message = build_message(slot, new_jobs, errors, cfg, os.environ.get("SITE_URL", ""))
    if args.dry_run:
        print(message)
        return
    save_json(JOBS_FILE, store)
    state["last_run"] = now.isoformat()
    save_json(STATE_FILE, state)
    send_telegram(message)


if __name__ == "__main__":
    main()
