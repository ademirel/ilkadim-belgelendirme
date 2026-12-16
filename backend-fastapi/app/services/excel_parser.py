import re
import pandas as pd

VALID_CODES = {0, 1, -1}

def extract_sector_from_unvan(unvan: str) -> str:
    keywords = [
        ("SAVUNMA", "Savunma Sanayi"),
        ("HAVACILIK", "Havacilik ve Savunma"),
        ("ASANSÖR", "Asansor Sistemleri"),
        ("ÇELİK KONSTRÜKSİYON", "Celik Konstruksiyon"),
        ("HİDROLİK", "Hidrolik ve Pnomatik"),
        ("KALIP", "Kalip ve Tasarim"),
        ("DÖKÜM", "Dokum ve Metal Isleme"),
        ("MAKİNA", "Makine Imalat"),
        ("METAL", "Metal ve Imalat"),
        ("İNŞAAT", "Insaat ve Taahhut"),
        ("OTOMOTİV", "Otomotiv Yan Sanayi"),
        ("ELEKTRİK", "Elektrik ve Otomasyon"),
    ]
    upper_unvan = unvan.upper()
    for key, label in keywords:
        if key in upper_unvan:
            return label
    return "Sanayi ve Uretim"

def clean_company_name(unvan: str) -> str:
    cleaned = re.sub(
        r'\b(SANAYİ|TİCARET|LİMİTED|ANONİM|ŞİRKETİ|VE|İTHALAT|İHRACAT|LTD|ŞTİ|A\.Ş\.?)\b',
        '',
        unvan.upper()
    )
    cleaned = re.sub(r'\s+', ' ', cleaned).strip()
    return cleaned.title() if len(cleaned) > 3 else unvan.title()

def parse_excel_file(file_path: str) -> dict:
    xls = pd.ExcelFile(file_path)
    parsed_records = []
    seen_sicil = set()
    stats = {"toplam": 0, "grup_0": 0, "grup_1": 0, "grup_eksi1": 0, "hatali": 0}

    for sheet_name in xls.sheet_names:
        df = pd.read_excel(file_path, sheet_name=sheet_name)
        for _, row in df.iterrows():
            if len(row) < 4:
                continue
            if str(row.iloc[0]).strip() == "Sıra":
                continue

            raw_code = row.iloc[1]
            sicil_no = str(row.iloc[2]).strip() if pd.notna(row.iloc[2]) else None
            unvan = str(row.iloc[3]).strip() if pd.notna(row.iloc[3]) else None

            if not sicil_no or not unvan or sicil_no in seen_sicil:
                continue
            seen_sicil.add(sicil_no)

            adres = str(row.iloc[4]).strip() if len(row) > 4 and pd.notna(row.iloc[4]) else None
            telefon = str(row.iloc[5]).strip() if len(row) > 5 and pd.notna(row.iloc[5]) else None

            durum_kodu = None
            ham_durum = None
            try:
                if pd.notna(raw_code):
                    code_int = int(float(raw_code))
                    if code_int in VALID_CODES:
                        durum_kodu = code_int
                    else:
                        ham_durum = str(raw_code)
            except (ValueError, TypeError):
                ham_durum = str(raw_code)

            stats["toplam"] += 1
            if durum_kodu == 0:
                stats["grup_0"] += 1
            elif durum_kodu == 1:
                stats["grup_1"] += 1
            elif durum_kodu == -1:
                stats["grup_eksi1"] += 1
            else:
                stats["hatali"] += 1

            parsed_records.append({
                "ticaret_sicil_no": sicil_no,
                "unvan": unvan,
                "kisa_unvan": clean_company_name(unvan),
                "sektor_etiketi": extract_sector_from_unvan(unvan),
                "durum_kodu": durum_kodu,
                "ham_durum_degeri": ham_durum,
                "adres": adres,
                "telefon": telefon
            })

    return {"stats": stats, "records": parsed_records}
