import os
import shutil
import tempfile
from datetime import datetime
from typing import Optional, List
from fastapi import FastAPI, UploadFile, File, Depends, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy.orm import Session
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from .database import get_db
from .models import UploadBatch, Company, EmailTemplate, EmailCampaign
from .services.excel_parser import parse_excel_file
from .services.template_engine import render_email_for_company
from .services.scraper import run_scraper_batch
from .services.n8n_dispatcher import dispatch_due_campaigns

app = FastAPI(title="Kurumsal Mail Otomasyon API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

scheduler = AsyncIOScheduler()

@app.on_event("startup")
async def startup_event():
    scheduler.add_job(dispatch_due_campaigns, "interval", minutes=1, id="n8n_dispatcher")
    scheduler.add_job(run_scraper_batch, "interval", minutes=1, args=[15], id="auto_scraper", max_instances=1)
    scheduler.start()

@app.on_event("shutdown")
async def shutdown_event():
    scheduler.shutdown()

class FixCodeRequest(BaseModel):
    durum_kodu: int

class ManualEmailRequest(BaseModel):
    email: str
    web_sitesi: Optional[str] = None

class TemplateUpdateRequest(BaseModel):
    konu_sablonu: str
    icerik_sablonu: str

class LaunchCampaignRequest(BaseModel):
    grup_kodu: int
    template_id: int
    planlanan_tarih: Optional[datetime] = None
    company_ids: Optional[List[int]] = None

class N8nCallbackRequest(BaseModel):
    campaign_id: int
    status: str
    message: Optional[str] = None

# 2. Firma detaylarını (Yetkili Kişi, Ünvan, Sektör, Mail, Web) panelden düzenlemek için endpoint:
class EnrichCompanyRequest(BaseModel):
    yetkili_kisi: Optional[str] = None
    yetkili_unvan: Optional[str] = None
    sektor_etiketi: Optional[str] = None
    web_sitesi: Optional[str] = None
    email: Optional[str] = None

import re
from .models import Company, EmailTemplate, CampaignLog, ExcelUpload

def normalize_title(text: str) -> str:
    if not text:
        return ""
    t = text.upper().strip()
    t = re.sub(r'\s+', ' ', t)
    return t

@app.get("/api/uploads")
def list_excel_uploads(db: Session = Depends(get_db)):
    uploads = db.query(ExcelUpload).order_by(ExcelUpload.id.desc()).all()
    result = []
    for u in uploads:
        count = db.query(Company).filter(Company.upload_id == u.id).count()
        dup_count = db.query(Company).filter(Company.upload_id == u.id, Company.is_duplicate == True).count()
        result.append({
            "id": u.id,
            "filename": u.filename,
            "total_rows": count,
            "duplicate_count": dup_count,
            "uploaded_at": u.uploaded_at.isoformat() if u.uploaded_at else None
        })
    return result


@app.patch("/api/companies/{company_id}/enrich")
def enrich_company_details(company_id: int, req: EnrichCompanyRequest, db: Session = Depends(get_db)):
    comp = db.query(Company).filter(Company.id == company_id).first()
    if not comp:
        raise HTTPException(status_code=404, detail="Firma bulunamadi.")
    if req.yetkili_kisi is not None:
        comp.yetkili_kisi = req.yetkili_kisi.strip() or None
    if req.yetkili_unvan is not None:
        comp.yetkili_unvan = req.yetkili_unvan.strip() or None
    if req.sektor_etiketi is not None:
        comp.sektor_etiketi = req.sektor_etiketi.strip() or None
    if req.web_sitesi is not None:
        comp.web_sitesi = req.web_sitesi.strip() or None
    if req.email is not None:
        clean_mail = req.email.strip()
        comp.email = clean_mail or None
        if clean_mail:
            comp.mail_durumu = "manuel_eklendi"
    db.commit()
    return {"status": "ok", "id": company_id}

@app.get("/api/dashboard/stats")
def get_dashboard_stats(upload_id: Optional[int] = None, db: Session = Depends(get_db)):
    total = db.query(Company).count()
    grup_0 = db.query(Company).filter(Company.durum_kodu == 0).count()
    grup_1 = db.query(Company).filter(Company.durum_kodu == 1).count()
    grup_eksi1 = db.query(Company).filter(Company.durum_kodu == -1).count()
    hatali = db.query(Company).filter(Company.durum_kodu.is_(None)).count()
    mail_bulundu = db.query(Company).filter(Company.mail_durumu.in_(["bulundu", "manuel_eklendi"])).count()
    manuel_bekleyen = db.query(Company).filter(Company.durum_kodu.in_([0, 1]), Company.mail_durumu == "bulunamadi").count()
    tarama_bekleyen = db.query(Company).filter(Company.durum_kodu.in_([0, 1]), Company.mail_durumu == "bekliyor").count()
    gonderilen = db.query(EmailCampaign).filter(EmailCampaign.durum == "gonderildi").count()
    planlanan = db.query(EmailCampaign).filter(EmailCampaign.durum.in_(["planlandi", "kuyrukta"])).count()
    if upload_id is not None:
        query = query.filter(Company.upload_id == upload_id)

    return {
        "toplam_firma": total,
        "grup_0": grup_0,
        "grup_1": grup_1,
        "grup_eksi1": grup_eksi1,
        "hatali_kod": hatali,
        "mail_bulundu": mail_bulundu,
        "manuel_bekleyen": manuel_bekleyen,
        "tarama_bekleyen": tarama_bekleyen,
        "gonderilen_mail": gonderilen,
        "planlanan_mail": planlanan,
    }

@app.post("/api/excel/upload")
async def upload_excel(background_tasks: BackgroundTasks, file: UploadFile = File(...), db: Session = Depends(get_db)):
    norm_u = normalize_title(unvan)
    is_dup = False
    if (sicil_no and sicil_no in seen_sicil) or (norm_u and norm_u in seen_unvan):
        is_dup = True
    else:
        if sicil_no:
            seen_sicil.add(sicil_no)
        if norm_u:
            seen_unvan.add(norm_u)

    if not file.filename.endswith((".xlsx", ".xls")):
        raise HTTPException(status_code=400, detail="Lutfen gecerli bir Excel (.xlsx) dosyasi yukleyin.")

    with tempfile.NamedTemporaryFile(delete=False, suffix=".xlsx") as tmp:
        shutil.copyfileobj(file.file, tmp)
        tmp_path = tmp.name

    try:
        result = parse_excel_file(tmp_path)
    finally:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)

    stats = result["stats"]
    batch = UploadBatch(
        dosya_adi=file.filename,
        toplam_satir=stats["toplam"],
        grup_0_sayisi=stats["grup_0"],
        grup_1_sayisi=stats["grup_1"],
        grup_eksi1_sayisi=stats["grup_eksi1"],
        hatali_sayisi=stats["hatali"],
    )
    db.add(batch)
    db.commit()
    db.refresh(batch)

    eklenen = 0
    guncellenen = 0
    for rec in result["records"]:
        existing = db.query(Company).filter(Company.ticaret_sicil_no == rec["ticaret_sicil_no"]).first()
        if existing:
            existing.unvan = rec["unvan"]
            existing.kisa_unvan = rec["kisa_unvan"]
            existing.sektor_etiketi = rec["sektor_etiketi"]
            existing.durum_kodu = rec["durum_kodu"]
            existing.ham_durum_degeri = rec["ham_durum_degeri"]
            if rec["adres"]:
                existing.adres = rec["adres"]
            if rec["telefon"]:
                existing.telefon = rec["telefon"]
            guncellenen += 1
        else:
            comp = Company(batch_id=batch.id, **rec)
            db.add(comp)
            eklenen += 1
    db.commit()

    background_tasks.add_task(run_scraper_batch, 30)
    return {"batch_id": batch.id, "stats": stats, "eklenen": eklenen, "guncellenen": guncellenen}

@app.get("/api/companies")
def list_companies(
    durum_kodu: Optional[str] = None,
    mail_durumu: Optional[str] = None,
    search: Optional[str] = None,
    skip: int = 0,
    upload_id: Optional[int] = None,
    limit: int = 100,
    db: Session = Depends(get_db)
):
    q = db.query(Company)
    if durum_kodu == "null":
        q = q.filter(Company.durum_kodu.is_(None))
    elif durum_kodu is not None:
        q = q.filter(Company.durum_kodu == int(durum_kodu))

    if mail_durumu:
        q = q.filter(Company.mail_durumu == mail_durumu)
    if search:
        q = q.filter(Company.unvan.ilike(f"%{search}%"))

    if upload_id is not None:
        query = query.filter(Company.upload_id == upload_id)

    total = q.count()
    items = q.order_by(Company.id.desc()).offset(skip).limit(limit).all()
    return {"total": total, "items": items}

@app.patch("/api/companies/{company_id}/fix-code")
def fix_company_code(company_id: int, req: FixCodeRequest, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    if req.durum_kodu not in (0, 1, -1):
        raise HTTPException(status_code=400, detail="Durum kodu 0, 1 veya -1 olmalidir.")
    comp = db.query(Company).filter(Company.id == company_id).first()
    if not comp:
        raise HTTPException(status_code=404, detail="Firma bulunamadi.")
    comp.durum_kodu = req.durum_kodu
    comp.ham_durum_degeri = None
    db.commit()
    if req.durum_kodu in (0, 1) and comp.mail_durumu == "bekliyor":
        background_tasks.add_task(run_scraper_batch, 10)
    return {"status": "ok", "id": company_id, "durum_kodu": req.durum_kodu}

@app.patch("/api/companies/{company_id}/manual-email")
def set_manual_email(company_id: int, req: ManualEmailRequest, db: Session = Depends(get_db)):
    comp = db.query(Company).filter(Company.id == company_id).first()
    if not comp:
        raise HTTPException(status_code=404, detail="Firma bulunamadi.")
    comp.email = req.email.strip()
    if req.web_sitesi:
        comp.web_sitesi = req.web_sitesi.strip()
    comp.mail_durumu = "manuel_eklendi"
    db.commit()
    return {"status": "ok", "id": company_id, "email": comp.email}

@app.post("/api/scraper/trigger")
async def trigger_scraper(background_tasks: BackgroundTasks, limit: int = 50):
    background_tasks.add_task(run_scraper_batch, limit)
    return {"status": "started", "batch_limit": limit}

@app.get("/api/templates")
def get_templates(db: Session = Depends(get_db)):
    return db.query(EmailTemplate).all()

@app.put("/api/templates/{template_id}")
def update_template(template_id: int, req: TemplateUpdateRequest, db: Session = Depends(get_db)):
    tpl = db.query(EmailTemplate).filter(EmailTemplate.id == template_id).first()
    if not tpl:
        raise HTTPException(status_code=404, detail="Sablon bulunamadi.")
    tpl.konu_sablonu = req.konu_sablonu
    tpl.icerik_sablonu = req.icerik_sablonu
    db.commit()
    return tpl

@app.post("/api/campaigns/preview")
def preview_campaign(req: LaunchCampaignRequest, db: Session = Depends(get_db)):
    tpl = db.query(EmailTemplate).filter(EmailTemplate.id == req.template_id).first()
    if not tpl:
        raise HTTPException(status_code=404, detail="Sablon bulunamadi.")
    comp = (
        db.query(Company)
        .filter(Company.durum_kodu == req.grup_kodu, Company.mail_durumu.in_(["bulundu", "manuel_eklendi"]))
        .first()
    )
    if not comp:
        return {"ornek_firma": "Ornek Firma A.S.", "konu": tpl.konu_sablonu, "icerik": tpl.icerik_sablonu}
    konu, icerik = render_email_for_company(comp, tpl)
    return {"ornek_firma": comp.unvan, "hedef_email": comp.email, "konu": konu, "icerik": icerik}

@app.post("/api/campaigns/launch")
def launch_campaign(req: LaunchCampaignRequest, db: Session = Depends(get_db)):
    if req.grup_kodu == 1 and not req.planlanan_tarih:
        raise HTTPException(status_code=400, detail="Grup 1 (ISO Belgeli) kampanyasi icin tarih secimi zorunludur.")

    tpl = db.query(EmailTemplate).filter(EmailTemplate.id == req.template_id).first()
    if not tpl:
        raise HTTPException(status_code=404, detail="Sablon bulunamadi.")

    q = db.query(Company).filter(
        Company.durum_kodu == req.grup_kodu,
        Company.mail_durumu.in_(["bulundu", "manuel_eklendi"]),
        Company.email.isnot(None)
    )
    if req.company_ids:
        q = q.filter(Company.id.in_(req.company_ids))

    targets = q.all()
    if not targets:
        raise HTTPException(status_code=400, detail="Gonderime hazir mail adresi bulunan firma yok.")

    hedef_durum = "kuyrukta" if req.grup_kodu == 0 else "planlandi"
    created = 0
    for comp in targets:
        konu, icerik = render_email_for_company(comp, tpl)
        camp = EmailCampaign(
            company_id=comp.id,
            template_id=tpl.id,
            grup_kodu=req.grup_kodu,
            hedef_email=comp.email,
            olusan_konu=konu,
            olusan_icerik=icerik,
            planlanan_tarih=req.planlanan_tarih if req.grup_kodu == 1 else datetime.now(),
            durum=hedef_durum,
        )
        db.add(camp)
        created += 1
    db.commit()
    return {"status": "ok", "olusturulan_kampanya": created, "durum": hedef_durum}

@app.get("/api/campaigns/logs")
def get_campaign_logs(limit: int = 100, db: Session = Depends(get_db)):
    rows = (
        db.query(EmailCampaign, Company.unvan, Company.ticaret_sicil_no)
        .join(Company, EmailCampaign.company_id == Company.id)
        .order_by(EmailCampaign.id.desc())
        .limit(limit)
        .all()
    )
    return [
        {
            "id": c.id,
            "ticaret_sicil_no": sicil,
            "unvan": unvan,
            "grup_kodu": c.grup_kodu,
            "hedef_email": c.hedef_email,
            "olusan_konu": c.olusan_konu,
            "planlanan_tarih": c.planlanan_tarih,
            "durum": c.durum,
            "gonderim_tarihi": c.gonderim_tarihi,
            "n8n_yaniti": c.n8n_yaniti,
        }
        for c, unvan, sicil in rows
    ]

@app.post("/api/webhooks/n8n-status")
def n8n_status_callback(req: N8nCallbackRequest, db: Session = Depends(get_db)):
    camp = db.query(EmailCampaign).filter(EmailCampaign.id == req.campaign_id).first()
    if not camp:
        raise HTTPException(status_code=404, detail="Kampanya kaydi bulunamadi.")
    if req.status in ("gonderildi", "hata"):
        camp.durum = req.status
        camp.n8n_yaniti = req.message
        if req.status == "gonderildi":
            camp.gonderim_tarihi = datetime.now()
        db.commit()
    return {"status": "updated"}
