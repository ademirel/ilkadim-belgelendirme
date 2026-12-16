CREATE DATABASE IF NOT EXISTS ilkadim_belgelendirme
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_turkish_ci;

USE ilkadim_belgelendirme;

CREATE TABLE IF NOT EXISTS upload_batches (
    id INT AUTO_INCREMENT PRIMARY KEY,
    dosya_adi VARCHAR(255) NOT NULL,
    toplam_satir INT DEFAULT 0,
    grup_0_sayisi INT DEFAULT 0,
    grup_1_sayisi INT DEFAULT 0,
    grup_eksi1_sayisi INT DEFAULT 0,
    hatali_sayisi INT DEFAULT 0,
    yuklenme_tarihi DATETIME DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_turkish_ci;

CREATE TABLE IF NOT EXISTS companies (
    id INT AUTO_INCREMENT PRIMARY KEY,
    batch_id INT NULL,
    ticaret_sicil_no VARCHAR(100) NOT NULL,
    unvan TEXT NOT NULL,
    kisa_unvan VARCHAR(255) NULL,
    sektor_etiketi VARCHAR(150) NULL,
    durum_kodu TINYINT NULL COMMENT '0: Hemen Mail, 1: Tarihli/ISO, -1: Yok, NULL: Hatali/Belirsiz',
    ham_durum_degeri VARCHAR(50) NULL COMMENT 'Excelden gelen orijinal hatali deger (-13 vb.)',
    web_sitesi VARCHAR(255) NULL,
    email VARCHAR(255) NULL,
    mail_durumu ENUM('bekliyor', 'bulundu', 'bulunamadi', 'manuel_eklendi') DEFAULT 'bekliyor',
    adres TEXT NULL,
    telefon VARCHAR(50) NULL,
    crm_durumu VARCHAR(100) NULL COMMENT 'Faz 2 CRM Excel entegrasyonu icin rezerve',
    olusturma_tarihi DATETIME DEFAULT CURRENT_TIMESTAMP,
    guncelleme_tarihi DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY uq_ticaret_sicil (ticaret_sicil_no),
    INDEX idx_durum_kodu (durum_kodu),
    INDEX idx_mail_durumu (mail_durumu),
    CONSTRAINT fk_company_batch FOREIGN KEY (batch_id) REFERENCES upload_batches(id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_turkish_ci;

CREATE TABLE IF NOT EXISTS email_templates (
    id INT AUTO_INCREMENT PRIMARY KEY,
    grup_kodu TINYINT NOT NULL COMMENT '0 veya 1',
    sablon_adi VARCHAR(150) NOT NULL,
    konu_sablonu VARCHAR(255) NOT NULL,
    icerik_sablonu TEXT NOT NULL,
    aktif_mi BOOLEAN DEFAULT TRUE,
    olusturma_tarihi DATETIME DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_turkish_ci;

CREATE TABLE IF NOT EXISTS email_campaigns (
    id INT AUTO_INCREMENT PRIMARY KEY,
    company_id INT NOT NULL,
    template_id INT NULL,
    grup_kodu TINYINT NOT NULL,
    hedef_email VARCHAR(255) NOT NULL,
    olusan_konu VARCHAR(255) NOT NULL,
    olusan_icerik TEXT NOT NULL,
    planlanan_tarih DATETIME NULL COMMENT 'Grup 1 icin secilen gonderim tarihi',
    durum ENUM('taslak', 'planlandi', 'kuyrukta', 'gonderildi', 'hata') DEFAULT 'taslak',
    n8n_yaniti TEXT NULL,
    gonderim_tarihi DATETIME NULL,
    olusturma_tarihi DATETIME DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_kampanya_durum (durum, planlanan_tarih),
    CONSTRAINT fk_campaign_company FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    CONSTRAINT fk_campaign_template FOREIGN KEY (template_id) REFERENCES email_templates(id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_turkish_ci;

INSERT INTO email_templates (grup_kodu, sablon_adi, konu_sablonu, icerik_sablonu) VALUES
(0, 'Standart Tanitim Sablonu (Grup 0)', '{{kisa_unvan}} - Is Birligi ve Kalite Cozumleri', 'Sayin {{kisa_unvan}} Yetkilisi,\n\n{{sektor}} alanindaki calismalarinizi yakindan takip ediyoruz. Kurumsal sureclerinize deger katacak cozumlerimizi ve is birligi firsatlarimizi paylasmak isteriz.\n\nSaygilarimizla.'),
(1, 'ISO Belgeli Firmalar Sablonu (Grup 1)', '{{kisa_unvan}} ISO Kalite Surecleri Hakkinda', 'Sayin {{kisa_unvan}} Yetkilisi,\n\nSahip oldugunuz ISO kalite standartlarini destekleyecek ve surec verimliliginizi artiracak yeni donem hizmetlerimiz hakkinda bilgilendirme yapmak isteriz.\n\nSaygilarimizla.');
