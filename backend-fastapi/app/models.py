from sqlalchemy import Column, Integer, String, Text, DateTime, Boolean, ForeignKey
from sqlalchemy.sql import func
from .database import Base

class ExcelUpload(Base):
    __tablename__ = "excel_uploads"

    id = Column(Integer, primary_key=True, index=True)
    filename = Column(String(255), nullable=False)
    total_rows = Column(Integer, default=0)
    uploaded_at = Column(DateTime(timezone=True), server_default=func.now())

class Company(Base):
    __tablename__ = "companies"

    id = Column(Integer, primary_key=True, index=True)
    upload_id = Column(Integer, ForeignKey("excel_uploads.id"), nullable=True, index=True)
    ticaret_sicil_no = Column(String(100), nullable=True, index=True)
    unvan = Column(String(500), nullable=False)
    kisa_unvan = Column(String(255), nullable=True)
    adres = Column(Text, nullable=True)
    sektor_etiketi = Column(String(255), nullable=True)
    site_aciklama = Column(Text, nullable=True)
    durum_kodu = Column(Integer, nullable=True, index=True)
    is_duplicate = Column(Boolean, default=False)
    ham_durum_degeri = Column(String(100), nullable=True)
    web_sitesi = Column(String(255), nullable=True)
    email = Column(String(255), nullable=True)
    yetkili_kisi = Column(String(150), nullable=True)
    yetkili_unvan = Column(String(150), nullable=True)
    mail_durumu = Column(String(50), default="bekliyor", index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

class EmailTemplate(Base):
    __tablename__ = "email_templates"

    id = Column(Integer, primary_key=True, index=True)
    grup_kodu = Column(Integer, unique=True, nullable=False)
    konu_sablonu = Column(String(500), nullable=False)
    icerik_sablonu = Column(Text, nullable=False)

class CampaignLog(Base):
    __tablename__ = "email_campaigns"

    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(Integer, ForeignKey("companies.id"), nullable=False)
    grup_kodu = Column(Integer, nullable=False)
    hedef_email = Column(String(255), nullable=False)
    olusan_konu = Column(String(500), nullable=False)
    olusan_icerik = Column(Text, nullable=False)
    planlanan_tarih = Column(DateTime, nullable=True)
    gonderim_tarihi = Column(DateTime, nullable=True)
    durum = Column(String(50), default="planlandi")

# Geriye dönük uyumluluk alias'ları
UploadBatch = ExcelUpload
EmailCampaign = CampaignLog
