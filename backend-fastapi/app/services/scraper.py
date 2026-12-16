import re
import asyncio
import httpx
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse
from duckduckgo_search import DDGS
from ..database import SessionLocal
from ..models import Company

EMAIL_REGEX = re.compile(r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}')
IGNORED_DOMAINS = {
    "facebook.com", "instagram.com", "linkedin.com", "twitter.com", "x.com",
    "youtube.com", "wikipedia.org", "sikayetvar.com", "kariyer.net",
    "bulurum.com", "yellowpages.com.tr", "firma.rehberi", "ticaretsicil.gov.tr",
    "tobb.org.tr", "findyello.com", "dnb.com", "kompass.com"
}
PRIORITY_PREFIXES = ("info@", "iletisim@", "contact@", "satis@", "kurumsal@", "merkez@", "destek@")

TITLES_LIST = [
    "Genel Müdür", "Yönetim Kurulu Başkanı", "Yönetim Kurulu Üyesi",
    "Kalite Müdürü", "Kalite Güvence Müdürü", "Kalite Yönetim Temsilcisi",
    "Fabrika Müdürü", "Üretim Müdürü", "İhracat Müdürü", "Ar-Ge Müdürü",
    "Satınalma Müdürü", "Şirket Sahibi", "Kurucu Ortak", "Kurucu",
    "İşletme Müdürü", "Proje Müdürü", "Teknik Müdür", "Makine Mühendisi"
]
TITLES_REGEX = re.compile(r'(' + '|'.join(re.escape(t) for t in TITLES_LIST) + r')', re.IGNORECASE)

# Hem "Ad Soyad" hem "AD SOYAD" hem de 3 kelimeli Türkçe isimleri yakalar
NAME_LINE_REGEX = re.compile(
    r'^[A-ZÇĞİÖŞÜ][a-zçğıöşüA-ZÇĞİÖŞÜ]{1,15}(?:\s+[A-ZÇĞİÖŞÜ][a-zçğıöşüA-ZÇĞİÖŞÜ]{1,15}){1,2}$'
)

STOP_WORDS = {
    "Hakkımızda", "İletişim", "Kurumsal", "Ana Sayfa", "Ürünler", "Hizmetler",
    "Projeler", "Referanslar", "Vizyonumuz", "Misyonumuz", "Kalite Politikası",
    "İnsan Kaynakları", "Kariyer", "Blog", "Haberler", "Gizlilik Politikası"
}

def simplify_company_name(unvan: str) -> str:
    """Uzun resmi ünvandan marka adını çıkarır (Örn: '3DP MAKİNA ARGE... LİMİTED ŞİRKETİ' -> '3DP MAKİNA')."""
    if not unvan:
        return ""
    cleaned = re.sub(
        r'\b(SANAYİ|SAN\.?|TİCARET|TİC\.?|LİMİTED|LTD\.?|ANONİM|A\.Ş\.?|ŞİRKETİ|ŞTİ\.?|MÜHENDİSLİK|İNŞAAT|DANİŞMANLIK|DANIŞMANLIK|İTHALAT|İHRACAT|PAZARLAMA|ÜRETİM|İMALAT|VE)\b',
        ' ',
        unvan.upper()
    )
    words = [w for w in cleaned.split() if len(w) >= 2]
    return " ".join(words[:3]) if words else unvan[:30]

def generate_candidate_domains(short_name: str) -> list[str]:
    """Marka adından olası .com / .com.tr domain adayları üretir (Örn: 3dpmakina.com)."""
    tr_map = str.maketrans("ÇĞİÖŞÜçğıöşü ", "cgiosucgiosu-")
    slug_hyphen = re.sub(r'[^a-z0-9-]', '', short_name.lower().translate(tr_map)).strip('-')
    slug_compact = slug_hyphen.replace('-', '')
    candidates = []
    for s in dict.fromkeys([slug_compact, slug_hyphen]):
        if len(s) >= 3:
            candidates.extend([f"https://{s}.com", f"https://{s}.com.tr"])
    return candidates

def extract_person_from_email(email: str) -> str | None:
    if not email or "@" not in email:
        return None
    local = email.split("@")[0].lower()
    if any(local.startswith(p.replace("@", "")) for p in PRIORITY_PREFIXES):
        return None
    if "." in local:
        parts = [p for p in local.split(".") if len(p) > 1 and p.isalpha()]
        if len(parts) >= 2:
            return " ".join(p.capitalize() for p in parts[:2])
    return None

def extract_person_and_title_from_soup(soup: BeautifulSoup) -> tuple[str | None, str | None]:
    """HTML etiket bloklarını (kartlar, h2/h3/h4/p/span) satır satır tarayarak İsim + Ünvan eşleştirir."""
    lines = [line.strip() for line in soup.get_text("\n", strip=True).split("\n") if line.strip()]
    for i, line in enumerate(lines):
        if len(line) > 80:
            continue
        title_match = TITLES_REGEX.search(line)
        if title_match:
            found_title = title_match.group(1)
            # 1) Aynı satırda isim var mı? (Örn: "Ahmet Yılmaz - Genel Müdür")
            cleaned_line = TITLES_REGEX.sub("", line).strip(" -–|:,/•")
            if NAME_LINE_REGEX.match(cleaned_line) and cleaned_line not in STOP_WORDS:
                return cleaned_line.title(), found_title

            # 2) Bir önceki satırda isim var mı? (Kart yapısı: Üstte İsim, Altta Ünvan)
            if i > 0:
                prev_line = lines[i - 1].strip(" -–|:,/•")
                if NAME_LINE_REGEX.match(prev_line) and prev_line not in STOP_WORDS:
                    return prev_line.title(), found_title

            # 3) Bir sonraki satırda isim var mı? (Üstte Ünvan, Altta İsim)
            if i + 1 < len(lines):
                next_line = lines[i + 1].strip(" -–|:,/•")
                if NAME_LINE_REGEX.match(next_line) and next_line not in STOP_WORDS:
                    return next_line.title(), found_title

    return None, None

def pick_best_email(emails: set[str], domain: str) -> str | None:
    clean = []
    for e in emails:
        e_low = e.lower().strip()
        if any(e_low.endswith(ext) for ext in (".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".js", ".css")):
            continue
        if any(bad in e_low for bad in ("example.com", "sentry", "wixpress", "domain.com", "email.com")):
            continue
        clean.append(e_low)
    if not clean:
        return None
    for prefix in PRIORITY_PREFIXES:
        for e in clean:
            if e.startswith(prefix) and domain in e:
                return e
    for prefix in PRIORITY_PREFIXES:
        for e in clean:
            if e.startswith(prefix):
                return e
    for e in clean:
        if domain in e:
            return e
    return clean[0]

def search_web_ddg(full_name: str, short_name: str) -> tuple[str | None, str | None, str | None]:
    """Önce kısa marka adı ile arar; tırnak içi katı aramaya takılmaz."""
    site_url = None
    person_name = None
    person_title = None
    queries = [f"{short_name} iletişim", f"{full_name}"]
    try:
        with DDGS() as ddgs:
            for q in queries:
                if site_url:
                    break
                results = list(ddgs.text(q, region="tr-tr", max_results=6))
                for r in results:
                    href = r.get("href", "")
                    parsed = urlparse(href)
                    host = parsed.netloc.lower().replace("www.", "")
                    if host and not any(ig in host for ig in IGNORED_DOMAINS):
                        site_url = f"{parsed.scheme}://{parsed.netloc}"
                        break
    except Exception:
        pass
    return site_url, person_name, person_title

async def find_working_site(client: httpx.AsyncClient, full_name: str, short_name: str) -> str | None:
    """Önce doğrudan domain adaylarını (.com / .com.tr) dener, yoksa DuckDuckGo'ya sorar."""
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
    for candidate in generate_candidate_domains(short_name):
        try:
            r = await client.get(candidate, headers=headers, timeout=6.0)
            if r.status_code < 400 and len(r.text) > 500:
                return str(r.url).rstrip("/")
        except Exception:
            continue

    ddg_site, _, _ = await asyncio.to_thread(search_web_ddg, full_name, short_name)
    return ddg_site

async def scrape_site_details(client: httpx.AsyncClient, base_url: str) -> dict:
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
    found_emails = set()
    domain = urlparse(base_url).netloc.lower().replace("www.", "")
    person_name = None
    person_title = None
    meta_desc = None

    # Ana sayfa + standart Türkçe/İngilizce hakkımızda & iletişim yolları
    target_urls = [
        base_url,
        urljoin(base_url + "/", "hakkimizda"),
        urljoin(base_url + "/", "iletisim"),
        urljoin(base_url + "/", "kurumsal"),
        urljoin(base_url + "/", "about"),
        urljoin(base_url + "/", "contact"),
    ]

    try:
        resp = await client.get(base_url, headers=headers, timeout=10.0)
        html = resp.text
        found_emails.update(EMAIL_REGEX.findall(html))
        soup = BeautifulSoup(html, "html.parser")

        meta_tag = soup.find("meta", attrs={"name": re.compile("^description$", re.I)})
        if meta_tag and meta_tag.get("content"):
            meta_desc = meta_tag["content"].strip()[:250]
        elif soup.title and soup.title.string:
            meta_desc = soup.title.string.strip()[:200]

        person_name, person_title = extract_person_and_title_from_soup(soup)

        for a in soup.find_all("a", href=True):
            href = a["href"]
            if href.startswith("mailto:"):
                found_emails.add(href.replace("mailto:", "").split("?")[0])
            elif any(k in href.lower() for k in ("iletisim", "contact", "hakkimizda", "about", "ekibimiz", "yonetim", "kalite", "kurumsal")):
                full_link = urljoin(base_url, href)
                if domain in full_link and full_link not in target_urls:
                    target_urls.append(full_link)
    except Exception:
        return {"url": base_url, "email": None, "person": None, "title": None, "desc": None}

    for link in target_urls[1:8]:
        try:
            c_resp = await client.get(link, headers=headers, timeout=8.0)
            if c_resp.status_code >= 400:
                continue
            found_emails.update(EMAIL_REGEX.findall(c_resp.text))
            c_soup = BeautifulSoup(c_resp.text, "html.parser")
            for a in c_soup.find_all("a", href=True):
                if a["href"].startswith("mailto:"):
                    found_emails.add(a["href"].replace("mailto:", "").split("?")[0])

            if not person_name:
                p_n, p_t = extract_person_and_title_from_soup(c_soup)
                if p_n:
                    person_name, person_title = p_n, p_t
        except Exception:
            continue

    best_email = pick_best_email(found_emails, domain)
    if not person_name and best_email:
        person_name = extract_person_from_email(best_email)

    return {
        "url": base_url,
        "email": best_email,
        "person": person_name,
        "title": person_title,
        "desc": meta_desc
    }

async def run_scraper_batch(limit: int = 15):
    db = SessionLocal()
    try:
        companies = (
            db.query(Company)
            .filter(Company.durum_kodu.in_([0, 1]), Company.mail_durumu == "bekliyor")
            .limit(limit)
            .all()
        )
        print(f"[SCRAPER] Tarama basladi, hedef: {len(companies)} firma", flush=True)
        async with httpx.AsyncClient(follow_redirects=True, verify=False) as client:
            for comp in companies:
                short_name = simplify_company_name(comp.unvan)
                site = comp.web_sitesi or await find_working_site(client, comp.unvan, short_name)

                if not site:
                    comp.mail_durumu = "bulunamadi"
                    db.commit()
                    await asyncio.sleep(1.0)
                    continue

                details = await scrape_site_details(client, site)
                comp.web_sitesi = details["url"]
                if details["person"]:
                    comp.yetkili_kisi = details["person"]
                if details["title"]:
                    comp.yetkili_unvan = details["title"]
                if details["desc"]:
                    comp.site_aciklama = details["desc"]
                    if comp.sektor_etiketi == "Sanayi ve Uretim" and len(details["desc"]) > 5:
                        comp.sektor_etiketi = details["desc"][:100]

                if details["email"]:
                    comp.email = details["email"]
                    comp.mail_durumu = "bulundu"
                    print(f"[SCRAPER] BULUNDU: {short_name} -> {details['email']} | {details['person']} ({details['title']})", flush=True)
                else:
                    comp.mail_durumu = "bulunamadi"
                    print(f"[SCRAPER] MAIL YOK: {short_name} ({site}) | Kisi: {details['person']}", flush=True)

                db.commit()
                await asyncio.sleep(1.0)
    finally:
        db.close()

