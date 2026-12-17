"""Penilaian kecocokan loker berdasarkan kata kunci di profile.json.

Skor 0-100 dari empat bagian:
  judul    50  seberapa cocok judul loker dengan posisi incaran
  kata     20  kata kunci pengalaman/skill yang muncul di teks loker
  lokasi   20  Pekanbaru > Riau > tidak disebut > kota lain
  level    10  syarat pengalaman dan jenjang jabatan
Judul yang jelas di luar bidang (programmer, perawat, dst.) dibatasi maksimal 20.
"""
import re

def norm(text):
    text = (text or "").lower().replace("&", " & ")
    text = re.sub(r"[^0-9a-z&]+", " ", text)
    return f" {text.strip()} "


def has(phrase_norm, text_norm):
    return phrase_norm in text_norm


def category_for(score):
    if score > 70:
        return "tinggi"
    if score >= 50:
        return "sedang"
    if score >= 30:
        return "rendah"
    return None


EXP_RE = re.compile(r"(\d{1,2})\s*(?:\+|-\s*\d{1,2})?\s*(?:tahun|thn|th|years?|yrs?)\b")
FRESH_RE = re.compile(r"fresh\s*grad|lulusan baru|tanpa pengalaman|no experience")


class Scorer:
    def __init__(self, profile):
        self.exp = profile.get("experience_years", 0)
        self.titles = []
        for weight, phrases in profile["titles"].items():
            for p in phrases:
                self.titles.append((norm(p), float(weight), p))
        self.keywords = [(norm(k), float(w), k) for k, w in profile["keywords"].items()]
        self.too_high = [norm(p) for p in profile.get("level_too_high", [])]
        self.negative = [(norm(p), p) for p in profile.get("negative_titles", [])]
        loc = profile.get("location", {})
        self.loc_primary = [(norm(p), p) for p in loc.get("primary", [])]
        self.loc_region = [(norm(p), p) for p in loc.get("region", [])]
        self.loc_other = [norm(p) for p in loc.get("other_cities", [])]
        self.accept_remote = loc.get("accept_remote", False)

    def score(self, title, body=""):
        t = norm(title)
        full = norm(f"{title} {body}")
        matched = []

        # Judul (50)
        best, best_p = 0.0, None
        for p, w, raw in self.titles:
            if has(p, t) and w > best:
                best, best_p = w, raw
        if best == 0:
            for p, w, raw in self.titles:
                if has(p, full) and w * 0.5 > best:
                    best, best_p = w * 0.5, raw
        if best_p:
            matched.append(best_p)
        s_title = best * 50

        # Kata kunci (20)
        kw_sum = 0.0
        for p, w, raw in self.keywords:
            if has(p, full):
                kw_sum += w
                if raw not in matched:
                    matched.append(raw)
        s_kw = min(1.0, kw_sum / 4.0) * 20

        # Lokasi (20)
        loc_hit = next((raw for p, raw in self.loc_primary if has(p, full)), None)
        if loc_hit:
            s_loc = 20
            matched.append(loc_hit)
        else:
            loc_hit = next((raw for p, raw in self.loc_region if has(p, full)), None)
            if loc_hit:
                s_loc = 15
                matched.append(loc_hit)
            elif self.accept_remote and re.search(r"\b(remote|wfh|work from home)\b", full):
                s_loc = 10
            elif any(has(p, full) for p in self.loc_other):
                s_loc = 0
            else:
                s_loc = 8

        # Level (10). Jabatan terlalu tinggi atau syarat pengalaman jauh di atas: paling tinggi "rendah".
        too_high = any(has(p, t) for p in self.too_high)
        if too_high:
            s_level = 0
        elif FRESH_RE.search(full):
            s_level = 10
        else:
            m = EXP_RE.search(full)
            if not m:
                s_level = 7
            else:
                req = int(m.group(1))
                s_level = 10 if req <= self.exp + 1 else 5 if req <= self.exp + 2 else 0
                too_high = req > self.exp + 2

        total = s_title + s_kw + s_loc + s_level
        if too_high:
            total = min(total, 45)
        neg = next((raw for p, raw in self.negative if has(p, t)), None)
        if neg:
            total = min(total, 20)
        total = int(round(total))
        return {
            "score": total,
            "category": category_for(total),
            "matched": matched[:8],
            "parts": {"judul": round(s_title), "kata": round(s_kw), "lokasi": s_loc, "level": s_level},
            "negative": neg,
        }
