"""
fetch_jobs.py  –  Career Finder
──────────────────────────────────────────────────────────────────────────────
Daily job fetcher for France — Product Owner, Product Manager,
Chef de Produit, Scrum Master roles.

Sources:
  • free-work.com   (FW)
  • welcometothejungle.com  (WTTJ)

Run manually : python fetch_jobs.py
Scheduled    : daily at 08:00 via Cowork scheduler
"""

import json, re, os, datetime, urllib.request, urllib.parse
from zoneinfo import ZoneInfo

PARIS_TZ = ZoneInfo("Europe/Paris")

BASE_DIR   = os.path.dirname(os.path.abspath(__file__))
DATA_FILE  = os.path.join(BASE_DIR, "jobs_data.json")
DASH_FILE  = os.path.join(BASE_DIR, "dashboard.html")

ACCENTS = ["#2b6cb0","#38a169","#805ad5","#dd6b20","#c53030",
           "#2f855a","#744210","#553c9a","#2c7a7b","#6b46c1","#c05621","#3182ce"]

# ── Search targets ────────────────────────────────────────────────────────────
FW_BASE = "https://www.free-work.com"
FW_SEARCHES = {
    "Product Owner":   FW_BASE + "/fr/tech-it/jobs/product-owner",
    "Product Manager": FW_BASE + "/fr/tech-it/jobs/product-manager",
    "Chef de Produit": FW_BASE + "/fr/tech-it/jobs/chef-de-produit",
    "Scrum Master":    FW_BASE + "/fr/tech-it/jobs/scrum-master",
}

WTTJ_BASE = "https://www.welcometothejungle.com"
WTTJ_SEARCHES = {
    "Product Owner":   WTTJ_BASE + "/fr/jobs?query=product+owner&page=1",
    "Product Manager": WTTJ_BASE + "/fr/jobs?query=product+manager&page=1",
    "Chef de Produit": WTTJ_BASE + "/fr/jobs?query=chef+de+produit&page=1",
    "Scrum Master":    WTTJ_BASE + "/fr/jobs?query=scrum+master&page=1",
}

# ── I/O helpers ───────────────────────────────────────────────────────────────
def load_data():
    with open(DATA_FILE, "r", encoding="utf-8") as f:
        return json.load(f)

def save_data(data):
    # Atomic write: write to temp file then rename to avoid corruption
    tmp = DATA_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, DATA_FILE)

def http_get(url, timeout=15):
    try:
        req = urllib.request.Request(url, headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Accept-Language": "fr-FR,fr;q=0.9",
        })
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read().decode("utf-8", errors="replace")
    except Exception as e:
        print(f"  [WARN] fetch failed: {e}")
        return None

def parse_date_dmy(s):
    try:
        return datetime.datetime.strptime(s.strip(), "%d/%m/%Y").date()
    except Exception:
        return None

# ── Free-Work scraper ─────────────────────────────────────────────────────────
def _fetch_fw_category(role_label, search_url, since, known_urls, accent_offset):
    new_jobs, seen = [], set()
    html = http_get(search_url)
    if not html:
        return new_jobs

    blocks = re.findall(
        r'href="(/fr/tech-it/[^"]+/job-mission/[^"]+)"[^>]*>\s*([^<]{5,120}?)\s*</a>'
        r'(?:.*?<[^>]+>\s*([^<]{2,80}?)\s*</[^>]+>)?'
        r'.*?Publi[eé]e le\s*\n?\s*(\d{2}/\d{2}/\d{4})',
        html, re.DOTALL)

    today = datetime.datetime.now(PARIS_TZ).date().strftime("%d/%m/%Y")
    for path, raw_title, raw_company, date_str in blocks:
        if path in seen: continue
        seen.add(path)
        pub_date = parse_date_dmy(date_str)
        if pub_date is None or pub_date <= since: continue
        full_url = FW_BASE + path
        if full_url in known_urls: continue
        idx = accent_offset + len(new_jobs)
        new_jobs.append({
            "url": full_url, "source": "fw", "role": role_label,
            "title": raw_title.strip() or role_label,
            "company": raw_company.strip() if raw_company else "—",
            "location": "France", "contracts": ["CDI"],
            "remote": "none", "salary": None, "tjm": None, "duration": None,
            "posted": date_str, "added": today,
            "accent": ACCENTS[idx % len(ACCENTS)],
        })
        known_urls.add(full_url)

    print(f"  [FW  {role_label:18s}] {len(new_jobs):3d} new")
    return new_jobs

# ── WTTJ scraper ──────────────────────────────────────────────────────────────
def _fetch_wttj_category(role_label, search_url, since, known_urls, accent_offset):
    new_jobs, seen = [], set()
    html = http_get(search_url)
    if not html:
        return new_jobs

    # WTTJ job cards: href="/fr/companies/{co}/jobs/{slug}"
    # Title usually in data-testid or h4/h3; company in nearby span
    job_paths = re.findall(
        r'href="(/fr/companies/[^"]+/jobs/[^"?#]+)"', html)

    today     = datetime.datetime.now(PARIS_TZ).date()
    today_str = today.strftime("%d/%m/%Y")

    for path in dict.fromkeys(job_paths):   # preserve order, dedupe
        full_url = WTTJ_BASE + path
        if full_url in known_urls: continue
        if path in seen: continue
        seen.add(path)

        # fetch individual job page for title, company, date
        jhtml = http_get(full_url)
        if not jhtml:
            continue

        # title: <title>Job Title | Company | WTTJ</title>  or og:title
        title_m = re.search(r'<title>([^|<]+)', jhtml)
        title = title_m.group(1).strip() if title_m else role_label

        # company: from URL slug (second segment)
        co_slug = path.split("/")[3] if len(path.split("/")) > 3 else "—"
        # try to get real company name from og:site_name or structured data
        co_m = re.search(r'"name"\s*:\s*"([^"]{2,60})"', jhtml)
        company = co_m.group(1).strip() if co_m else co_slug.replace("-", " ").title()

        # date: look for ISO date or dd/mm/yyyy near "publi"
        date_m = re.search(r'(\d{4}-\d{2}-\d{2})', jhtml)
        if date_m:
            try:
                pub_date = datetime.datetime.strptime(date_m.group(1), "%Y-%m-%d").date()
                posted_str = pub_date.strftime("%d/%m/%Y")
            except Exception:
                pub_date, posted_str = today, today_str
        else:
            pub_date, posted_str = today, today_str

        if pub_date <= since:
            continue

        idx = accent_offset + len(new_jobs)
        new_jobs.append({
            "url": full_url, "source": "wttj", "role": role_label,
            "title": title, "company": company,
            "location": "France", "contracts": ["CDI"],
            "remote": "none", "salary": None, "tjm": None, "duration": None,
            "posted": posted_str, "added": today_str,
            "accent": ACCENTS[idx % len(ACCENTS)],
        })
        known_urls.add(full_url)

    print(f"  [WTTJ {role_label:17s}] {len(new_jobs):3d} new")
    return new_jobs

# ── Combined fetch ────────────────────────────────────────────────────────────
def fetch_all_jobs(since: datetime.date, known_urls: set) -> list:
    all_new = []
    for role, url in FW_SEARCHES.items():
        all_new += _fetch_fw_category(role, url, since, known_urls, len(all_new))
    for role, url in WTTJ_SEARCHES.items():
        all_new += _fetch_wttj_category(role, url, since, known_urls, len(all_new))
    return all_new

# ── HTML generator ────────────────────────────────────────────────────────────
def jobs_to_js(jobs):
    lines = []
    for j in jobs:
        def q(v): return "null" if v is None else json.dumps(str(v))
        lines.append(
            "  {" +
            f'source:{q(j["source"])},role:{q(j.get("role","Product Owner"))},'
            f'title:{q(j["title"])},company:{q(j["company"])},'
            f'location:{q(j["location"])},contracts:{json.dumps(j.get("contracts",["CDI"]))},'
            f'remote:{q(j["remote"])},salary:{q(j["salary"])},tjm:{q(j["tjm"])},'
            f'duration:{q(j["duration"])},posted:{q(j["posted"])},added:{q(j["added"])},'
            f'url:{q(j["url"])},accent:{q(j["accent"])}'
            + "}")
    return "[\n" + ",\n".join(lines) + "\n]"


def regenerate_html(jobs, last_scan_label):
    total     = len(jobs)
    today_lbl = datetime.datetime.now(PARIS_TZ).date().strftime("%d/%m/%Y")
    jobs_js   = jobs_to_js(jobs)

    html = (
"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Career Finder</title>
<style>
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:'Segoe UI',Arial,sans-serif;background:#f0f4f8;color:#1a202c;min-height:100vh}
.lang-btn{background:rgba(255,255,255,.18);border:1px solid rgba(255,255,255,.35);border-radius:20px;padding:5px 14px;font-size:.82rem;font-weight:700;color:#fff;cursor:pointer;transition:background .2s;letter-spacing:.04em}
.lang-btn:hover{background:rgba(255,255,255,.3)}
.run-btn{display:inline-flex;align-items:center;gap:8px;background:#38a169;border:none;border-radius:10px;padding:11px 22px;font-size:1rem;font-weight:700;color:#fff;cursor:pointer;transition:background .2s,transform .1s;box-shadow:0 3px 12px rgba(0,0,0,.25);letter-spacing:.02em}
.run-btn:hover{background:#2f855a;transform:translateY(-1px)}
.run-btn:active{transform:translateY(0)}
.run-btn:disabled{background:#68d391;cursor:not-allowed;transform:none}
.run-btn svg{width:18px;height:18px;transition:transform .6s}
.run-btn.spinning svg{animation:spin .8s linear infinite}
@keyframes spin{to{transform:rotate(360deg)}}
.scan-meta{font-size:.76rem;opacity:.8;margin-top:5px;text-align:right;color:#fff}
.scan-toast{position:fixed;bottom:28px;right:28px;background:#1a202c;color:#fff;border-radius:10px;padding:14px 20px;font-size:.88rem;box-shadow:0 8px 32px rgba(0,0,0,.3);z-index:999;display:none;max-width:340px;line-height:1.5}
.scan-toast.ok{border-left:4px solid #38a169}
.scan-toast.err{border-left:4px solid #e53e3e}
header{background:linear-gradient(135deg,#1a365d,#2b6cb0);color:#fff;padding:28px 40px 24px;display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:16px}
header h1{font-size:1.55rem;font-weight:700}
header p{font-size:.88rem;opacity:.8;margin-top:4px}
/* ── Source toggle bar ── */
.src-bar{background:#fff;border-bottom:1px solid #e2e8f0;padding:14px 40px;display:flex;gap:12px;align-items:center}
.src-btn{display:inline-flex;align-items:center;gap:10px;padding:10px 20px;border-radius:12px;border:2px solid #e2e8f0;background:#f7fafc;cursor:pointer;transition:all .18s;user-select:none}
.src-btn:hover{border-color:#a0aec0;background:#edf2f7}
.src-btn.active-fw{border-color:#c05621;background:#fff5f0}
.src-btn.active-wttj{border-color:#6b46c1;background:#faf5ff}
.src-icon{font-size:1.4rem;line-height:1}
.src-info{display:flex;flex-direction:column;gap:1px}
.src-name{font-size:.88rem;font-weight:700;color:#2d3748}
.src-count{font-size:.72rem;color:#718096;font-weight:500}
.src-btn.active-fw .src-name{color:#c05621}
.src-btn.active-fw .src-count{color:#dd6b20}
.src-btn.active-wttj .src-name{color:#6b46c1}
.src-btn.active-wttj .src-count{color:#805ad5}
.src-hint{margin-left:auto;font-size:.75rem;color:#a0aec0;font-style:italic}
/* ── Stats ── */
.stats{background:#fff;border-bottom:1px solid #e2e8f0;padding:14px 40px;display:flex;gap:28px;flex-wrap:wrap;align-items:center}
.stat{display:flex;flex-direction:column;gap:2px}
.stat-v{font-size:1.45rem;font-weight:700;color:#2b6cb0;line-height:1}
.stat-l{font-size:.72rem;color:#718096;text-transform:uppercase;letter-spacing:.05em}
.sdiv{width:1px;background:#e2e8f0;height:32px;flex-shrink:0}
/* ── Toolbar ── */
.toolbar{padding:16px 40px;display:flex;gap:10px;flex-wrap:wrap;align-items:center;background:#f7fafc;border-bottom:1px solid #e2e8f0}
.sw{position:relative;flex:1;min-width:200px;max-width:300px}
.sw svg{position:absolute;left:11px;top:50%;transform:translateY(-50%);color:#a0aec0;width:15px;height:15px}
input[type=search]{width:100%;padding:8px 12px 8px 34px;border:1.5px solid #e2e8f0;border-radius:8px;font-size:.88rem;background:#fff;outline:none;transition:border-color .2s}
input[type=search]:focus{border-color:#2b6cb0}
select{padding:8px 30px 8px 11px;border:1.5px solid #e2e8f0;border-radius:8px;font-size:.85rem;background:#fff url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='10' height='6'%3E%3Cpath d='M0 0l5 6 5-6z' fill='%23718096'/%3E%3C/svg%3E") no-repeat right 10px center;outline:none;cursor:pointer;appearance:none;transition:border-color .2s}
select:focus{border-color:#2b6cb0}
.cpill{margin-left:auto;background:#ebf4ff;color:#2b6cb0;border-radius:20px;padding:6px 14px;font-size:.82rem;font-weight:600;white-space:nowrap}
.cbtn{padding:8px 14px;border:1.5px solid #e2e8f0;border-radius:8px;font-size:.82rem;background:#fff;cursor:pointer;color:#718096;transition:all .2s}
.cbtn:hover{border-color:#2b6cb0;color:#2b6cb0}
/* ── Cards ── */
.grid{padding:20px 40px 40px;display:grid;grid-template-columns:repeat(auto-fill,minmax(320px,1fr));gap:16px}
.card{background:#fff;border-radius:12px;border:1px solid #e2e8f0;padding:18px;display:flex;flex-direction:column;gap:12px;transition:box-shadow .2s,transform .15s;position:relative;overflow:hidden}
.card:hover{box-shadow:0 8px 24px rgba(0,0,0,.1);transform:translateY(-2px)}
.card::before{content:'';position:absolute;left:0;top:0;bottom:0;width:4px;background:var(--accent,#2b6cb0);border-radius:12px 0 0 12px}
.ch{display:flex;justify-content:space-between;align-items:flex-start;gap:8px}
.jt{font-size:.97rem;font-weight:700;color:#1a202c;line-height:1.3}
.cn{font-size:.84rem;color:#4a5568;margin-top:3px}
.bgs{display:flex;flex-wrap:wrap;gap:5px;flex-shrink:0;align-items:flex-start}
.badge{border-radius:5px;padding:2px 8px;font-size:.7rem;font-weight:700;text-transform:uppercase;letter-spacing:.04em;white-space:nowrap}
.bc{background:#c6f6d5;color:#276749}
.bf{background:#bee3f8;color:#2c5282}
.bs{background:#feebc8;color:#c05621}
.bd{background:#e9d8fd;color:#553c9a}
.mi{display:flex;align-items:center;gap:4px;font-size:.8rem;color:#4a5568}
.mi svg{width:12px;height:12px;color:#a0aec0;flex-shrink:0}
.cr{display:flex;gap:6px;flex-wrap:wrap;align-items:center}
.chip{display:inline-flex;align-items:center;gap:4px;border-radius:6px;padding:3px 9px;font-size:.78rem;font-weight:600}
.chip svg{width:11px;height:11px}
.csal{background:#ebf4ff;color:#2b6cb0}
.ctjm{background:#e6fffa;color:#276749}
.cna{background:#f7fafc;color:#a0aec0;font-weight:400}
.crf{background:#c6f6d5;color:#276749}
.cro{background:#fef3c7;color:#92400e}
.cdur{background:#faf5ff;color:#6b46c1}
.cf{display:flex;align-items:flex-end;justify-content:space-between;margin-top:auto;padding-top:10px;border-top:1px solid #f0f4f8;gap:10px}
.db{display:flex;flex-direction:column;gap:3px}
.dr{display:flex;align-items:center;gap:5px;font-size:.74rem}
.dl{font-weight:700;text-transform:uppercase;letter-spacing:.04em;font-size:.65rem;min-width:62px}
.dlp{color:#718096}.dla{color:#2b6cb0}
.dv{color:#4a5568}.dva{color:#2b6cb0;font-weight:600}
.dr svg{width:11px;height:11px;flex-shrink:0}
.ab{display:inline-flex;align-items:center;gap:5px;flex-shrink:0;background:#2b6cb0;color:#fff;text-decoration:none;border-radius:7px;padding:6px 13px;font-size:.8rem;font-weight:600;transition:background .2s}
.ab:hover{background:#2c5282}
.ab svg{width:11px;height:11px}
.empty{grid-column:1/-1;text-align:center;padding:60px 20px;color:#a0aec0}
.empty svg{width:48px;height:48px;margin:0 auto 12px;display:block;opacity:.35}
@media(max-width:600px){header,.src-bar,.stats,.toolbar,.grid{padding-left:16px;padding-right:16px}}
</style>
</head>
<body>
<header>
  <div>
    <h1>\U0001f1eb\U0001f1f7 Career Finder</h1>
    <p>Free-Work &amp; Welcome to the Jungle &bull; <span id="hc">__TOTAL__</span> <span data-i18n="offers">offres</span></p>
  </div>
  <div style="display:flex;flex-direction:column;align-items:flex-end;gap:10px">
    <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap;justify-content:flex-end">
      <button class="lang-btn" id="langBtn" onclick="toggleLang()">\U0001f1ec\U0001f1e7 EN</button>
      <button class="run-btn" id="runBtn" onclick="runScan()">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><path d="M21 2v6h-6"/><path d="M3 12a9 9 0 0 1 15-6.7L21 8"/><path d="M3 22v-6h6"/><path d="M21 12a9 9 0 0 1-15 6.7L3 16"/></svg>
        <span id="runLabel" data-i18n="runScan">Lancer le scan</span>
      </button>
    </div>
    <div class="scan-meta" id="scanMeta">
      \U0001f4e1 <span data-i18n="lastScan">Dernier scan</span> : <strong>__LAST_SCAN__</strong>
      &nbsp;&middot;&nbsp; \U0001f5d3 <span data-i18n="generated">Généré le</span> : __TODAY__
    </div>
  </div>
</header>
<div class="scan-toast" id="scanToast"></div>

<!-- ── Source toggle icons ── -->
<div class="src-bar">
  <div class="src-btn" id="btnFW" onclick="toggleSrc('fw')">
    <span class="src-icon">\U0001f527</span>
    <div class="src-info">
      <span class="src-name">Free-Work</span>
      <span class="src-count" id="cntFW">— offres</span>
    </div>
  </div>
  <div class="src-btn" id="btnWTTJ" onclick="toggleSrc('wttj')">
    <span class="src-icon">\U0001f33f</span>
    <div class="src-info">
      <span class="src-name">Welcome to the Jungle</span>
      <span class="src-count" id="cntWTTJ">— offres</span>
    </div>
  </div>
  <span class="src-hint" id="srcHint" data-i18n="srcHint">Cliquez pour filtrer par source</span>
</div>

<div class="stats">
  <div class="stat"><span class="stat-v" id="sT">__TOTAL__</span><span class="stat-l" data-i18n="total">Total</span></div>
  <div class="sdiv"></div>
  <div class="stat"><span class="stat-v" id="sC">—</span><span class="stat-l">CDI</span></div>
  <div class="sdiv"></div>
  <div class="stat"><span class="stat-v" id="sF">—</span><span class="stat-l">Freelance</span></div>
  <div class="sdiv"></div>
  <div class="stat"><span class="stat-v" id="sR">—</span><span class="stat-l" data-i18n="remote">Télétravail</span></div>
</div>
<div class="toolbar">
  <div class="sw">
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="11" cy="11" r="8"/><path d="m21 21-4.35-4.35"/></svg>
    <input type="search" id="q" data-i18n-ph="searchPh" placeholder="Titre, entreprise, ville…" oninput="go()">
  </div>
  <select id="rl" onchange="go()">
    <option value="" data-i18n="allRoles">Tous les rôles</option>
    <option value="Product Owner">Product Owner</option>
    <option value="Product Manager">Product Manager</option>
    <option value="Chef de Produit">Chef de Produit</option>
    <option value="Scrum Master">Scrum Master</option>
  </select>
  <select id="ct" onchange="go()">
    <option value="" data-i18n="allContracts">Tous contrats</option>
    <option value="CDI">CDI</option>
    <option value="Freelance">Freelance</option>
    <option value="Stage" data-i18n-val="internship">Stage</option>
    <option value="CDD">CDD</option>
  </select>
  <select id="rem" onchange="go()">
    <option value="" data-i18n="allRemote">Télétravail (tous)</option>
    <option value="frequent" data-i18n="remoteFreq">Fréquent</option>
    <option value="occasional" data-i18n="remoteOcc">Occasionnel</option>
  </select>
  <select id="af" onchange="go()">
    <option value="" data-i18n="allAdded">Ajouté (tous)</option>
    <option value="today" data-i18n="addedToday">Ajouté aujourd'hui</option>
    <option value="week" data-i18n="addedWeek">Cette semaine</option>
  </select>
  <button class="cbtn" onclick="clr()" data-i18n="reset">✕ Réinitialiser</button>
  <span class="cpill" id="rc">__TOTAL__ résultats</span>
</div>
<div class="grid" id="grid"></div>
<script>
const T = {
  fr: {
    offers:'offres', lastScan:'Dernier scan', generated:'Généré le',
    total:'Total', remote:'Télétravail',
    searchPh:'Titre, entreprise, ville…',
    allRoles:'Tous les rôles', allContracts:'Tous contrats',
    allRemote:'Télétravail (tous)', remoteFreq:'Fréquent', remoteOcc:'Occasionnel',
    allAdded:'Ajouté (tous)', addedToday:"Ajouté aujourd'hui", addedWeek:'Cette semaine',
    reset:'✕ Réinitialiser', results:'résultat', results_p:'résultats',
    posted:'Publié', added:'Ajouté', viewOffer:"Voir l'offre",
    noResults:'Aucune offre ne correspond.',
    naComp:'Non communiqué', remFreqLabel:'Télétravail fréquent', remOccLabel:'Occasionnel',
    internship:'Stage',
    runScan:'Lancer le scan', scanning:'Scan en cours…',
    scanOk:'✅ Scan terminé', scanErr:'❌ Échec du scan',
    newJobs:'nouvelle(s) offre(s) ajoutée(s)', noNewJobs:'Aucune nouvelle offre.',
    serverOff:'Serveur hors ligne. Lancez : python server.py',
    srcHint:'Cliquez pour filtrer par source', listings:'offres',
  },
  en: {
    offers:'listings', lastScan:'Last scan', generated:'Generated on',
    total:'Total', remote:'Remote',
    searchPh:'Title, company, city…',
    allRoles:'All roles', allContracts:'All contracts',
    allRemote:'Remote (all)', remoteFreq:'Frequent', remoteOcc:'Occasional',
    allAdded:'Added (all)', addedToday:'Added today', addedWeek:'This week',
    reset:'✕ Reset', results:'result', results_p:'results',
    posted:'Posted', added:'Added', viewOffer:'View listing',
    noResults:'No listings match your filters.',
    naComp:'Not disclosed', remFreqLabel:'Frequent remote', remOccLabel:'Occasional remote',
    internship:'Internship',
    runScan:'Run scan', scanning:'Scanning…',
    scanOk:'✅ Scan complete', scanErr:'❌ Scan failed',
    newJobs:'new listing(s) added', noNewJobs:'No new listings.',
    serverOff:'Server offline. Run: python server.py',
    srcHint:'Click to filter by source', listings:'listings',
  }
};
let lang = 'fr';
function t(k){ return T[lang][k] || k; }

function applyLang() {
  document.querySelectorAll('[data-i18n]').forEach(el => { el.textContent = t(el.dataset.i18n); });
  document.querySelectorAll('[data-i18n-val]').forEach(el => { el.textContent = t(el.dataset.i18nVal); });
  const q = document.getElementById('q');
  if(q) q.placeholder = t('searchPh');
  document.getElementById('langBtn').textContent = lang==='fr' ? '\U0001f1ec\U0001f1e7 EN' : '\U0001f1eb\U0001f1f7 FR';
  const rl = document.getElementById('runLabel');
  if(rl && !document.getElementById('runBtn').disabled) rl.textContent = t('runScan');
  go();
}
function toggleLang() { lang = lang==='fr' ? 'en' : 'fr'; applyLang(); }

// ── Source toggle ─────────────────────────────────────────────────────────
let activeSrc = '';
function toggleSrc(src) {
  activeSrc = activeSrc === src ? '' : src;
  const fw   = document.getElementById('btnFW');
  const wttj = document.getElementById('btnWTTJ');
  fw.className   = 'src-btn' + (activeSrc==='fw'   ? ' active-fw'   : '');
  wttj.className = 'src-btn' + (activeSrc==='wttj' ? ' active-wttj' : '');
  go();
}

// ── Run Scan ──────────────────────────────────────────────────────────────
const SERVER = 'http://localhost:5757';
function showToast(msg, ok) {
  const el = document.getElementById('scanToast');
  el.textContent = msg;
  el.className = 'scan-toast ' + (ok ? 'ok' : 'err');
  el.style.display = 'block';
  clearTimeout(el._t);
  el._t = setTimeout(() => { el.style.display = 'none'; }, ok ? 5000 : 9000);
}
async function runScan() {
  const btn  = document.getElementById('runBtn');
  const lbl  = document.getElementById('runLabel');
  const meta = document.getElementById('scanMeta');
  btn.disabled = true; btn.classList.add('spinning');
  lbl.textContent = t('scanning');
  try {
    const res  = await fetch(SERVER + '/run', { method:'POST', signal: AbortSignal.timeout(130000) });
    const data = await res.json();
    btn.disabled = false; btn.classList.remove('spinning');
    lbl.textContent = t('runScan');
    if(data.ok) {
      const msg = data.new_jobs > 0
        ? `${t('scanOk')} — ${data.new_jobs} ${t('newJobs')}`
        : `${t('scanOk')} — ${t('noNewJobs')}`;
      showToast(msg, true);
      if(data.new_jobs > 0) { setTimeout(() => location.reload(), 1500); }
      else { meta.innerHTML = '\U0001f4e1 <span>' + t('lastScan') + '</span> : <strong>' + data.last_scan + '</strong>'; }
    } else { showToast(t('scanErr') + (data.error ? ': ' + data.error : ''), false); }
  } catch(e) {
    btn.disabled = false; btn.classList.remove('spinning');
    lbl.textContent = t('runScan');
    showToast(e.name==='TimeoutError'||e.name==='AbortError' ? t('scanErr')+': timeout' : t('serverOff'), false);
  }
}

// ── Icons ─────────────────────────────────────────────────────────────────
const ic=p=>`<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">${p}</svg>`;
const PIN='<path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z"/><circle cx="9" cy="10" r="3"/>';
const EUR='<circle cx="12" cy="12" r="10"/><path d="M8 12h8M8 9c1-2 6-2 7 0M8 15c1 2 6 2 7 0"/>';
const WIF='<path d="M5 12.55a11 11 0 0 1 14.08 0"/><path d="M1.42 9a16 16 0 0 1 21.16 0"/><path d="M8.53 16.11a6 6 0 0 1 6.95 0"/><line x1="12" y1="20" x2="12.01" y2="20"/>';
const CAL='<rect x="3" y="4" width="18" height="18" rx="2"/><line x1="16" y1="2" x2="16" y2="6"/><line x1="8" y1="2" x2="8" y2="6"/><line x1="3" y1="10" x2="21" y2="10"/>';
const STR='<path d="M12 2l3.09 6.26L22 9.27l-5 4.87 1.18 6.88L12 17.77l-6.18 3.25L7 14.14 2 9.27l6.91-1.01L12 2z"/>';
const ARR='<line x1="5" y1="12" x2="19" y2="12"/><polyline points="12 5 19 12 12 19"/>';
const BRF='<rect x="2" y="7" width="20" height="14" rx="2"/><path d="M16 7V5a2 2 0 0 0-4 0v2"/>';

const JOBS=__JOBS_JS__;

const pd=s=>{if(!s||s==='Récent')return null;const[d,m,y]=s.split('/');return new Date(+y,+m-1,+d);};
const bmap={CDI:'bc',Freelance:'bf',Stage:'bs',CDD:'bd'};
function badges(cs){
  return cs.map(c=>{ const label=c==='Stage'?t('internship'):c; return `<span class="badge ${bmap[c]||'bd'}">${label}</span>`; }).join('');
}
function money(j){
  const p=[];
  if(j.salary)p.push(`<span class="chip csal">${ic(EUR)} ${j.salary}</span>`);
  if(j.tjm)p.push(`<span class="chip ctjm">${ic(EUR)} ${j.tjm}</span>`);
  if(!j.salary&&!j.tjm)p.push(`<span class="chip cna">${ic(EUR)} ${t('naComp')}</span>`);
  return p.join('');
}
function remoteChip(r){
  if(r==='frequent')  return `<span class="chip crf">${ic(WIF)} ${t('remFreqLabel')}</span>`;
  if(r==='occasional')return `<span class="chip cro">${ic(WIF)} ${t('remOccLabel')}</span>`;
  return '';
}
const card=j=>`
<div class="card" style="--accent:${j.accent}">
  <div class="ch">
    <div><div class="jt">${j.title}</div><div class="cn">\U0001f3e2 ${j.company}</div></div>
    <div class="bgs">${badges(j.contracts)}</div>
  </div>
  <div class="mi">${ic(PIN)} ${j.location}</div>
  <div class="cr">${money(j)}${remoteChip(j.remote)}${j.duration?`<span class="chip cdur">${ic(BRF)} ${j.duration}</span>`:''}</div>
  <div class="cf">
    <div class="db">
      <div class="dr">${ic(CAL).replace('currentColor','#718096')}<span class="dl dlp">${t('posted')}</span><span class="dv">${j.posted}</span></div>
      <div class="dr">${ic(STR).replace('currentColor','#2b6cb0')}<span class="dl dla">${t('added')}</span><span class="dv dva">${j.added}</span></div>
    </div>
    <a href="${j.url}" target="_blank" class="ab">${t('viewOffer')} ${ic(ARR)}</a>
  </div>
</div>`;

const sw=()=>{const d=new Date();d.setHours(0,0,0,0);d.setDate(d.getDate()-d.getDay());return d;};
function go(){
  const q=document.getElementById('q').value.toLowerCase();
  const rl=document.getElementById('rl').value;
  const ct=document.getElementById('ct').value;
  const rem=document.getElementById('rem').value;
  const af=document.getElementById('af').value;
  const tod=new Date();tod.setHours(0,0,0,0);
  const vis=JOBS.filter(j=>{
    if(activeSrc && j.source!==activeSrc) return false;
    if(q&&!j.title.toLowerCase().includes(q)&&!j.company.toLowerCase().includes(q)&&!j.location.toLowerCase().includes(q))return false;
    if(rl&&j.role!==rl)return false;
    if(ct&&!j.contracts.includes(ct))return false;
    if(rem&&j.remote!==rem)return false;
    if(af){const a=pd(j.added);if(af==='today'&&(!a||a<tod))return false;if(af==='week'&&(!a||a<sw()))return false;}
    return true;
  });
  const n=vis.length;
  document.getElementById('grid').innerHTML=n
    ?vis.map(card).join('')
    :`<div class="empty"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><circle cx="11" cy="11" r="8"/><path d="m21 21-4.35-4.35"/></svg><p>${t('noResults')}</p></div>`;
  document.getElementById('rc').textContent=n+' '+(n!==1?t('results_p'):t('results'));
  document.getElementById('hc').textContent=n;
  document.getElementById('sT').textContent=n;
  document.getElementById('sC').textContent=vis.filter(j=>j.contracts.includes('CDI')).length;
  document.getElementById('sF').textContent=vis.filter(j=>j.contracts.includes('Freelance')).length;
  document.getElementById('sR').textContent=vis.filter(j=>j.remote!=='none').length;
  // update source button counts (always from full JOBS, not filtered vis)
  const allFW   = JOBS.filter(j=>j.source==='fw').length;
  const allWTTJ = JOBS.filter(j=>j.source==='wttj').length;
  const lbl = t('listings');
  document.getElementById('cntFW').textContent   = allFW   + ' ' + lbl;
  document.getElementById('cntWTTJ').textContent = allWTTJ + ' ' + lbl;
}
function clr(){
  ['q','rl','ct','rem','af'].forEach(id=>document.getElementById(id).value='');
  activeSrc='';
  document.getElementById('btnFW').className='src-btn';
  document.getElementById('btnWTTJ').className='src-btn';
  go();
}
applyLang();
</script>
</body>
</html>"""
    )
    html = (html
        .replace("__JOBS_JS__",   jobs_js)
        .replace("__TOTAL__",     str(total))
        .replace("__LAST_SCAN__", last_scan_label)
        .replace("__TODAY__",     today_lbl)
    )
    with open(DASH_FILE, "w", encoding="utf-8") as f:
        f.write(html)
    print(f"  Dashboard regenerated -> {DASH_FILE}")


# ── Main ──────────────────────────────────────────────────────────────────────
def main():
    now_paris = datetime.datetime.now(PARIS_TZ)
    print(f"\n{'='*60}")
    print(f"  PO-Jobs scan: {now_paris.strftime('%Y-%m-%d %H:%M')} (Paris)")
    print(f"{'='*60}")

    data           = load_data()
    last_scan_str  = data.get("last_scan", "2026-01-01T00:00:00")
    last_scan_dt   = datetime.datetime.fromisoformat(last_scan_str)
    last_scan_date = last_scan_dt.date()

    print(f"  Last scan      : {last_scan_str}")
    print(f"  Cutoff date    : after {last_scan_date}")
    known_urls = {j["url"] for j in data["jobs"]}
    print(f"  Already tracked: {len(known_urls)} jobs\n")

    new_jobs = fetch_all_jobs(last_scan_date, known_urls)

    if new_jobs:
        print(f"\n  + {len(new_jobs)} new job(s) added")
        data["jobs"].extend(new_jobs)
    else:
        print("\n  OK  No new jobs since last scan.")

    data["last_scan"] = datetime.datetime.now(PARIS_TZ).strftime("%Y-%m-%dT%H:%M:%S")
    save_data(data)
    regenerate_html(data["jobs"], datetime.datetime.now(PARIS_TZ).strftime("%d/%m/%Y %H:%M"))
    print(f"\n  Total tracked: {len(data['jobs'])} jobs")
    print('=' * 60 + '\n')

if __name__ == "__main__":
    main()
