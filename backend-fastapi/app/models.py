from sqlalchemy import Column, Integer, String, Text, SmallInteger, Boolean, DateTime, Enum, ForeignKey
from sqlalchemy.sql import func
from .database import Base

class UploadBatch(Base):
    __tablename__ = "upload_batches"
    id = Column(Integer, primary_key=True, index=True)
    dosya_adi = Column(String(255), nullable=False)
    toplam_satir = Column(Integer, default=0)
    grup_0_sayisi = Column(Integer, default=0)
    grup_1_sayisi = Column(Integer, default=0)
    grup_eksi1_sayisi = Column(Integer, default=0)
    hatali_sayisi = Column(Integer, default=0)
    yuklenme_tarihi = Column(DateTime, server_default=func.now())

class Company(Base):
    __tablename__ = "companies"
    id = Column(Integer, primary_key=True, index=True)
    batch_id = Column(Integer, ForeignKey("upload_batches.id", ondelete="SET NULL"), nullable=True)
    ticaret_sicil_no = Column(String(100), unique=True, nullable=False, index=True)
    unvan = Column(Text, nullable=False)
    kisa_unvan = Column(String(255), nullable=True)
    sektor_etiketi = Column(String(150), nullable=True)
    site_aciklama = Column(Text, nullable=True)
    yetkili_kisi = Column(String(150), nullable=True)
    yetkili_unvan = Column(String(150), nullable=True)
    durum_kodu = Column(SmallInteger, nullable=True, index=True)
    ham_durum_degeri = Column(String(50), nullable=True)
    web_sitesi = Column(String(255), nullable=True)
    email = Column(String(255), nullable=True)
    mail_durumu = Column(Enum("bekliyor", "bulundu", "bulunamadi", "manuel_eklendi"), default="bekliyor", index=True)
    adres = Column(Text, nullable=True)
    telefon = Column(String(255), nullable=True)
    crm_durumu = Column(String(100), nullable=True)
    olusturma_tarihi = Column(DateTime, server_default=func.now())
    guncelleme_tarihi = Column(DateTime, server_default=func.now(), onupdate=func.now())

class EmailTemplate(Base):
    __tablename__ = "email_templates"
    id = Column(Integer, primary_key=True, index=True)
    grup_kodu = Column(SmallInteger, nullable=False)
    sablon_adi = Column(String(150), nullable=False)
    konu_sablonu = Column(String(255), nullable=False)
    icerik_sablonu = Column(Text, nullable=False)
    aktif_mi = Column(Boolean, default=True)
    olusturma_tarihi = Column(DateTime, server_default=func.now())

class EmailCampaign(Base):
    __tablename__ = "email_campaigns"
    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(Integer, ForeignKey("companies.id", ondelete="CASCADE"), nullable=False)
    template_id = Column(Integer, ForeignKey("email_templates.id", ondelete="SET NULL"), nullable=True)
    grup_kodu = Column(SmallInteger, nullable=False)
    hedef_email = Column(String(255), nullable=False)
    olusan_konu = Column(String(255), nullable=False)
    olusan_icerik = Column(Text, nullable=False)
    planlanan_tarih = Column(DateTime, nullable=True)
    durum = Column(Enum("taslak", "planlandi", "kuyrukta", "gonderildi", "hata"), default="taslak")
    n8n_yaniti = Column(Text, nullable=True)
    gonderim_tarihi = Column(DateTime, nullable=True)
    olusturma_tarihi = Column(DateTime, server_default=func.now())
