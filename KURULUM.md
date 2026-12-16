# Sunucu Kurulum ve Ayağa Kaldırma Rehberi

Bu paket 4 ana bileşenden oluşur:
1. `database/schema.sql` -> MariaDB veritabanı ve tabloları
2. `backend-fastapi/` -> Python FastAPI (Excel okuma, web/mail scraper, zamanlayıcı ve n8n dispatcher)
3. `frontend-panel/` -> Node.js Express yönetim paneli
4. `n8n-workflow/` -> n8n içerisine içe aktarılacak (Import) hazır Webhook akışı

---

## Adım 1: MariaDB Veritabanını Import Etme
Sunucunuzda MariaDB servisine bağlanarak şemayı içe aktarın:

```bash
mysql -u root -p < database/schema.sql
```
*(Bu komut `mail_otomasyon` veritabanını, 4 tabloyu ve başlangıç mail şablonlarını otomatik oluşturur.)*

---

## Adım 2: Python FastAPI Backend Kurulumu (Port: 8000)

```bash
cd backend-fastapi
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# Ortam değişkenlerini ayarlayın
cp .env.example .env
nano .env
```

`.env` dosyasında şu alanları kendi sunucu bilgilerinize göre düzenleyin:
- `DB_USER`, `DB_PASSWORD`, `DB_NAME=mail_otomasyon`
- `N8N_WEBHOOK_URL` (n8n üzerinde oluşturacağınız Webhook adresi)

Servisi başlatın (Canlı ortamda `systemd` veya `pm2` ile çalıştırmanız önerilir):
```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000
```
API dokümantasyonunu test etmek için: `http://SUNUCU_IP:8000/docs`

---

## Adım 3: Node.js Müşteri Paneli Kurulumu (Port: 3000)

```bash
cd ../frontend-panel
npm install

cp .env.example .env
nano .env
```

`.env` dosyasında `FASTAPI_BASE_URL` değerini FastAPI adresinize göre ayarlayın (`http://SUNUCU_IP:8000`).

Paneli başlatın:
```bash
npm start
# veya PM2 ile arka planda kalıcı çalıştırmak için:
pm2 start server.js --name mail-panel
```
Tarayıcıdan erişim: `http://SUNUCU_IP:3000`

---

## Adım 4: n8n Webhook Akışını İçe Aktarma
1. n8n arayüzünde **Workflows -> Import from File** seçeneğine tıklayın.
2. `n8n-workflow/n8n-mail-gonderim-workflow.json` dosyasını seçin.
3. **SMTP Mail Gonder** düğümüne kendi kurumsal SMTP bilgilerinizi girin.
4. **Backend Callback** düğümündeki `SUNUCU_IP_ADRESI` kısmını kendi sunucu IP/domain adresinizle güncelleyin.
5. Webhook düğümündeki **Production URL** adresini kopyalayıp `backend-fastapi/.env` içindeki `N8N_WEBHOOK_URL` alanına yapıştırın ve FastAPI servisini yeniden başlatın.
