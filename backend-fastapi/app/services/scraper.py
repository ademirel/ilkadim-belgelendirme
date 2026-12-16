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
    "bulurum.com", "yellowpages.com.tr", "firma.rehberi"
}
PRIORITY_PREFIXES = ("info@", "iletisim@", "contact@", "satis@", "kurumsal@", "merkez@")

TITLES_LIST = [
    "Genel Müdür", "Yönetim Kurulu Başkanı", "Kalite Müdürü", "Kalite Güvence Müdürü",
    "Kalite Yönetim Temsilcisi", "Fabrika Müdürü", "Üretim Müdürü", "İhracat Müdürü",
    "Satınalma Müdürü", "Şirket Sahibi", "Kurucu", "İşletme Müdürü"
]

# Türkçe İsim + Ünvan kalıbı (Örn: "Ahmet Yılmaz - Genel Müdür" veya "Genel Müdür: Ahmet Yılmaz")
PERSON_TITLE_PATTERN = re.compile(
    r'([A-ZÇĞİÖŞÜ][a-zçğıöşü]{2,15}\s+[A-ZÇĞİÖŞÜ][a-zçğıöşüA-ZÇĞİÖŞÜ]{2,20})\s*[-–|:,/]\s*(' + '|'.join(TITLES_LIST) + r')|'
    r'(' + '|'.join(TITLES_LIST) + r')\s*[-–|:,/]\s*([A-ZÇĞİÖŞÜ][a-zçğıöşü]{2,15}\s+[A-ZÇĞİÖŞÜ][a-zçğıöşüA-ZÇĞİÖŞÜ]{2,20})'
)

def extract_person_from_email(email: str) -> str | None:
    """Eğer mail adresi ahmet.yilmaz@firma.com gibi kişisel ise isim çıkarır."""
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

def extract_person_and_title(text: str) -> tuple[str | None, str | None]:
    match = PERSON_TITLE_PATTERN.search(text)
    if match:
        if match.group(1) and match.group(2):
            return match.group(1).strip(), match.group(2).strip()
        if match.group(3) and match.group(4):
            return match.group(4).strip(), match.group(3).strip()
    return None, None

def pick_best_email(emails: set[str], domain: str) -> str | None:
    clean = []
    for e in emails:
        e_low = e.lower().strip()
        if any(e_low.endswith(ext) for ext in (".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp")):
            continue
        if "example.com" in e_low or "sentry" in e_low or "wixpress" in e_low:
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

def search_web_and_person_ddg(company_name: str) -> tuple[str | None, str | None, str | None]:
    """Arama motorundan hem resmi siteyi hem de yönetici/yetkili bilgisini arar."""
    site_url = None
    person_name = None
    person_title = None
    try:
        with DDGS() as ddgs:
            results = list(ddgs.text(f'"{company_name}"', region="tr-tr", max_results=6))
            for r in results:
                href = r.get("href", "")
                snippet = f"{r.get('title', '')} - {r.get('body', '')}"
                if not person_name:
                    p_name, p_title = extract_person_and_title(snippet)
                    if p_name:
                        person_name, person_title = p_name, p_title

                if not site_url:
                    parsed = urlparse(href)
                    host = parsed.netloc.lower().replace("www.", "")
                    if host and not any(ig in host for ig in IGNORED_DOMAINS):
                        site_url = f"{parsed.scheme}://{parsed.netloc}"
    except Exception:
        pass
    return site_url, person_name, person_title

async def scrape_site_details(base_url: str) -> dict:
    headers = {"User-Agent": "Mozilla/5.0 (compatible; KurumsalBot/1.0)"}
    found_emails = set()
    domain = urlparse(base_url).netloc.lower().replace("www.", "")
    person_name = None
    person_title = None
    meta_desc = None

    async with httpx.AsyncClient(timeout=12.0, follow_redirects=True, verify=False) as client:
        try:
            resp = await client.get(base_url, headers=headers)
            html = resp.text
            found_emails.update(EMAIL_REGEX.findall(html))
            soup = BeautifulSoup(html, "html.parser")

            # Meta description veya title'dan sektör/faaliyet özeti al
            meta_tag = soup.find("meta", attrs={"name": re.compile("^description$", re.I)})
            if meta_tag and meta_tag.get("content"):
                meta_desc = meta_tag["content"].strip()[:250]
            elif soup.title and soup.title.string:
                meta_desc = soup.title.string.strip()[:200]

            page_text = soup.get_text(" ", strip=True)
            person_name, person_title = extract_person_and_title(page_text)

            contact_links = set()
            for a in soup.find_all("a", href=True):
                href = a["href"]
                if href.startswith("mailto:"):
                    found_emails.add(href.replace("mailto:", "").split("?")[0])
                elif any(k in href.lower() for k in ("iletisim", "contact", "hakkimizda", "about", "ekibimiz", "yonetim", "kalite")):
                    contact_links.add(urljoin(base_url, href))

            for link in list(contact_links)[:4]:
                try:
                    c_resp = await client.get(link, headers=headers)
                    found_emails.update(EMAIL_REGEX.findall(c_resp.text))
                    if not person_name:
                        c_soup = BeautifulSoup(c_resp.text, "html.parser")
                        p_n, p_t = extract_person_and_title(c_soup.get_text(" ", strip=True))
                        if p_n:
                            person_name, person_title = p_n, p_t
                except Exception:
                    continue
        except Exception:
            return {"url": base_url, "email": None, "person": None, "title": None, "desc": None}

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

async def run_scraper_batch(limit: int = 25):
    db = SessionLocal()
    try:
        companies = (
            db.query(Company)
            .filter(Company.durum_kodu.in_([0, 1]), Company.mail_durumu == "bekliyor")
            .limit(limit)
            .all()
        )
        for comp in companies:
            ddg_site, ddg_person, ddg_title = await asyncio.to_thread(search_web_and_person_ddg, comp.unvan)
            site = comp.web_sitesi or ddg_site

            if not site:
                if ddg_person:
                    comp.yetkili_kisi = ddg_person
                    comp.yetkili_unvan = ddg_title
                comp.mail_durumu = "bulunamadi"
                db.commit()
                await asyncio.sleep(1.5)
                continue

            details = await scrape_site_details(site)
            comp.web_sitesi = details["url"]
            comp.yetkili_kisi = details["person"] or ddg_person
            comp.yetkili_unvan = details["title"] or ddg_title
            if details["desc"]:
                comp.site_aciklama = details["desc"]
                # Excel'den gelen sektör genel ise site açıklamasından zenginleştir
                if comp.sektor_etiketi == "Sanayi ve Uretim" and len(details["desc"]) > 5:
                    comp.sektor_etiketi = details["desc"][:100]

            if details["email"]:
                comp.email = details["email"]
                comp.mail_durumu = "bulundu"
            else:
                comp.mail_durumu = "bulunamadi"
            db.commit()
            await asyncio.sleep(1.5)
    finally:
        db.close()

