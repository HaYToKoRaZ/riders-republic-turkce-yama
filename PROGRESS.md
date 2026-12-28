# Riders Republic (v1.34.0) Türkçe Yama — Çalışma Notları

## Kritik Düzeltme: 64 KB Blok Taşması (Çözüldü!)
- İlk sürümde Türkçe karakterler tekil 3-baytlık token'larla yazıldığı için 8 bloğun bazıları 65,535 baytı (16-bit `stringEndPos`) aşıp ekranda kesik/karışık yazı oluşturuyordu (`evrimiçi...`, `ASHROLL {3}LANDMARKSeyahat...`).
- **Çözüm (`tools/rr_anvil_loc/rr_bpe_builder.py`):** **`PIVOT=230`** (230 tek-baytlık + **6,400 iki-baytlık** token) ile **sıfırdan Türkçe + İngilizce BPE sıkıştırma sözlüğü** oluşturuldu!
  - `patch_01 [37987]`: `522,926 B` → **`481,594 B`** (max blok `59,587 / 65,535`, **`wraps=7`**, **19,448 / 19,448** exact!)
  - `Subtitles [139428]`: `575,551 B` → **`508,512 B`** (max blok `59,043 / 65,535`, **`wraps=7`**, **25,615 / 25,615** exact!)
  - `DataPC [139435]`: `516,740 B` → **`476,203 B`** (max blok `59,634 / 65,535`, **`wraps=7`**, **19,278 / 19,278** exact!)
- **Üç paketin üçü de** orijinal İngilizce boyutundan **daha küçük**, **sıfır 64 KB taşmasıyla** yeniden uygulanıp doğrulandı!

## Durum: ALTIN SÜRÜM TAMAMLANDI & OYUNA UYGULANDI ✅

### 1. Ana Oyun Metinleri (`DataPC_patch_01.forge` → `[37987] LocalizationPackage_English`)
- **Doğrulama:** **19,448 / 19,448** birebir round-trip OK (**4 Zstd chunk**, `Adler32(seed=0)` OK).
- **Çevrilen:** **10,097** giriş (6,813 benzersiz cümle/UI/açıklama + **1,432** ALL-CAPS UI/etkinlik/bonus ifadesi + 180+ kısa UI terimi + Faz 1/2 menü & sistem).
- **Kalan çevrilebilir küçük harfli cümle:** **0**!
- **Tag/Placeholder uyuşmazlığı:** **0**.
- **Dağıtım dosyası:** `translations/riders_republic_tr.json` (**765.3 KB**).

### 2. Ara Sahne / Seslendirme Altyazıları (`DataPC.forge` → `[139428] LocalizationPackage_English_Subtitles`)
- **Doğrulama:** **25,615 / 25,615** birebir round-trip OK (**5 Zstd chunk**, `Adler32(seed=0)` OK).
- **Çevrilen:** **13,664** giriş (**12,939** benzersiz konuşulan altyazı).
- **Sözlük genişletmesi:** 14 eksik karakter (`ğüşıöçĞÜŞİÖÇ` dahil) otomatik eklendi (`num_dict`: `599 → 613`).
- **Tag/Placeholder uyuşmazlığı:** **0**.
- **Dağıtım dosyası:** `translations/riders_republic_subtitles_tr.json` (**968.0 KB**).

### 3. Açılış Uyarı Ekranı (`videos/en/disclaimer.webm`)
- Orijinal dosya yedeği: `build/disclaimer_orig.webm`
- **Türkçeleştirildi & Türkçe Yama tanıtım kartı eklendi** (`tools/rr_anvil_loc/build_disclaimer_tr.py`)
- Önizleme görseli: `build/disclaimer_tr.png`
- Format birebir korundu: `1920x1080`, `30 fps`, `VP9 yuv420p bt709`, `10.05 sn`, orijinal `Opus 5.1` ses (`2.15 MB`).

### 4. Toplam
- **23,761** oyun içi metin ve altyazı girişi Türkçeleştirildi ve oyuna uygulandı!
- **GitHub dağıtım boyutu:** **~1.69 MB** (50 GB indirme YOK, sıfır telifli oyun dosyası).
- **Tek tıkla geri alma:** `kaldir.bat` (hem `DataPC_patch_01.forge` hem `DataPC.forge` orijinaline döner).
