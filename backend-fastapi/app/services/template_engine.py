import re
from ..models import Company, EmailTemplate

def extract_district(adres: str | None) -> str:
    if not adres:
        return "Turkiye"
    match = re.search(r'([A-ZÇĞİÖŞÜa-zçğıöşü]+)\s*/\s*([A-ZÇĞİÖŞÜa-zçğıöşü]+)', adres)
    if match:
        return f"{match.group(1).title()}/{match.group(2).title()}"
    return "Ankara"

def render_email_for_company(company: Company, template: EmailTemplate) -> tuple[str, str]:
    replacements = {
        "{{firma_unvani}}": company.unvan or "",
        "{{kisa_unvan}}": company.kisa_unvan or company.unvan or "",
        "{{sektor}}": company.sektor_etiketi or "Sanayi ve Uretim",
        "{{sicil_no}}": company.ticaret_sicil_no or "",
        "{{ilce}}": extract_district(company.adres),
    }
    subject = template.konu_sablonu
    body = template.icerik_sablonu
    for key, val in replacements.items():
        subject = subject.replace(key, val)
        body = body.replace(key, val)
    return subject, body
