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

def find_website_ddg(company_name: str) -> str | None:
    try:
        with DDGS() as ddgs:
            results = list(ddgs.text(f'"{company_name}" resmi web sitesi', region="tr-tr", max_results=5))
            for r in results:
                href = r.get("href", "")
                parsed = urlparse(href)
                host = parsed.netloc.lower().replace("www.", "")
                if host and not any(ig in host for ig in IGNORED_DOMAINS):
                    return f"{parsed.scheme}://{parsed.netloc}"
    except Exception:
        pass
    return None

async def scrape_emails_from_site(base_url: str) -> tuple[str | None, str | None]:
    headers = {"User-Agent": "Mozilla/5.0 (compatible; KurumsalBot/1.0)"}
    found_emails = set()
    domain = urlparse(base_url).netloc.lower().replace("www.", "")

    async with httpx.AsyncClient(timeout=12.0, follow_redirects=True, verify=False) as client:
        try:
            resp = await client.get(base_url, headers=headers)
            html = resp.text
            found_emails.update(EMAIL_REGEX.findall(html))
            soup = BeautifulSoup(html, "html.parser")

            contact_links = set()
            for a in soup.find_all("a", href=True):
                href = a["href"]
                if href.startswith("mailto:"):
                    found_emails.add(href.replace("mailto:", "").split("?")[0])
                elif any(k in href.lower() for k in ("iletisim", "contact", "hakkimizda", "about")):
                    contact_links.add(urljoin(base_url, href))

            for link in list(contact_links)[:3]:
                try:
                    c_resp = await client.get(link, headers=headers)
                    found_emails.update(EMAIL_REGEX.findall(c_resp.text))
                except Exception:
                    continue
        except Exception:
            return base_url, None

    best = pick_best_email(found_emails, domain)
    return base_url, best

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
            site = comp.web_sitesi or await asyncio.to_thread(find_website_ddg, comp.unvan)
            if not site:
                comp.mail_durumu = "bulunamadi"
                db.commit()
                await asyncio.sleep(1.5)
                continue

            final_site, email = await scrape_emails_from_site(site)
            comp.web_sitesi = final_site
            if email:
                comp.email = email
                comp.mail_durumu = "bulundu"
            else:
                comp.mail_durumu = "bulunamadi"
            db.commit()
            await asyncio.sleep(1.5)
    finally:
        db.close()
