import os
from datetime import datetime
import httpx
from ..database import SessionLocal
from ..models import EmailCampaign, Company

N8N_WEBHOOK_URL = os.getenv("N8N_WEBHOOK_URL", "")
N8N_WEBHOOK_SECRET = os.getenv("N8N_WEBHOOK_SECRET", "")
BATCH_LIMIT = int(os.getenv("BATCH_SEND_LIMIT_PER_MIN", "5"))

async def dispatch_due_campaigns():
    if not N8N_WEBHOOK_URL:
        return

    db = SessionLocal()
    try:
        now = datetime.now()
        due_scheduled = (
            db.query(EmailCampaign)
            .filter(EmailCampaign.durum == "planlandi", EmailCampaign.planlanan_tarih <= now)
            .all()
        )
        for camp in due_scheduled:
            camp.durum = "kuyrukta"
        db.commit()

        queued = (
            db.query(EmailCampaign, Company)
            .join(Company, EmailCampaign.company_id == Company.id)
            .filter(EmailCampaign.durum == "kuyrukta")
            .limit(BATCH_LIMIT)
            .all()
        )

        async with httpx.AsyncClient(timeout=15.0) as client:
            for camp, comp in queued:
                payload = {
                    "campaign_id": camp.id,
                    "ticaret_sicil_no": comp.ticaret_sicil_no,
                    "firma_unvan": comp.unvan,
                    "grup_kodu": camp.grup_kodu,
                    "email": camp.hedef_email,
                    "konu": camp.olusan_konu,
                    "icerik": camp.olusan_icerik,
                }
                headers = {"X-Webhook-Secret": N8N_WEBHOOK_SECRET}
                try:
                    resp = await client.post(N8N_WEBHOOK_URL, json=payload, headers=headers)
                    if resp.status_code in (200, 201, 202):
                        camp.durum = "gonderildi"
                        camp.gonderim_tarihi = datetime.now()
                        camp.n8n_yaniti = resp.text[:500]
                    else:
                        camp.durum = "hata"
                        camp.n8n_yaniti = f"HTTP {resp.status_code}: {resp.text[:400]}"
                except Exception as exc:
                    camp.durum = "hata"
                    camp.n8n_yaniti = str(exc)[:500]
                db.commit()
    finally:
        db.close()
