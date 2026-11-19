# PitStop — Smart Workshop and Fleet Maintenance System

Haliç Üniversitesi, Veritabanı Sistemleri I (Güz 2026) dönem projesi — Squad 12.

PitStop, bağımsız bir oto servisin günlük işini tek bir MySQL veritabanında toplar: aracın servise girişinden teslimine kadar iş emri, hangi teknisyenin ne kadar çalıştığı, hangi parçanın raftan çıktığı, sigorta dosyası ve fatura. Atölyenin kuralları (stok eksiye düşmez, teknisyen en fazla 2 aktif işin lideridir, fatura kesilince satırlar kilitlenir, km geriye gidemez …) **veritabanının içinde** CHECK kısıtları ve trigger'larla uygulanır; hiçbir ekran ya da script bunları atlayamaz.

- Tasarım raporu: [`docs/Squad_12_Assigment1.pdf`](docs/Squad_12_Assigment1.pdf)
- Uygulama planı: [`docs/PLAN.md`](docs/PLAN.md)
- Rapordan sapmalar ve gerekçeleri: [`docs/DEVIATIONS.md`](docs/DEVIATIONS.md)
- Kural testleri sonucu (131/131 PASS): [`docs/TEST_RESULTS.md`](docs/TEST_RESULTS.md)

Sonraki aşama: FastAPI backend + Streamlit arayüz (3 katmanlı mimari, rapor 2.1).

## Klasör yapısı

```
PitStop/
├─ README.md
├─ CLAUDE.md                       AI asistanı için çalışma kuralları
├─ .gitignore                      .env git'e gitmez
├─ docs/
│  ├─ Squad_12_Assigment1.pdf      tasarım raporu (Assignment 1)
│  ├─ PLAN.md                      fazlar, kurallar, trigger algoritmaları
│  ├─ DEVIATIONS.md                rapordan sapmalar (D1–D11 + onaylı ekler)
│  └─ TEST_RESULTS.md              kural testlerinin sonuçları
└─ sql/
   ├─ 01_schema_ddl.sql            8 tablo, CHECK/FK/index, 19 trigger, 1 procedure, 4 view
   ├─ 02_data_seed.sql             örnek veri (12 müşteri, 25 araç, 40 sipariş, 33 fatura)
   ├─ 03_business_queries.sql      11 iş sorgusu (ciro, stok, geciken işler, filo …)
   └─ tests/
      ├─ test_business_rules.sql   BR-01…BR-14 ve D1…D10 için 131 otomatik test
      └─ concurrency_demo.sql      "son fren balatası" senaryosu, iki Workbench sekmesiyle
```

## Kendi bilgisayarında kurulum

### 1. Gerekenler

- **MySQL Server 8.0** (8.0.46 ile test edildi), InnoDB.
- **MySQL Workbench** (ya da `mysql` komut satırı istemcisi).

### 2. Veritabanı, kullanıcı ve sunucu ayarı (bir kez, **root** ile)

Workbench'te root bağlantısıyla aşağıdakini çalıştırın. Kullanıcı adını ve şifreyi kendiniz seçin; şifreyi hiçbir dosyaya yazmayın, repoya koymayın.

```sql
CREATE DATABASE IF NOT EXISTS pitstop
    CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;

CREATE USER '<kendi_kullanici_adiniz>'@'localhost' IDENTIFIED BY '<kendi_sifreniz>';
GRANT ALL PRIVILEGES ON pitstop.* TO '<kendi_kullanici_adiniz>'@'localhost';

-- Binary logging açıkken SUPER yetkisi olmayan bir kullanıcının trigger
-- oluşturabilmesi için gerekli (yoksa hata 1419 alırsınız).
SET PERSIST log_bin_trust_function_creators = 1;
```

Kontrol:

```sql
SELECT @@GLOBAL.log_bin_trust_function_creators;   -- 1 olmalı
```

Bundan sonra Workbench'te **kendi kullanıcınızla** `pitstop` veritabanına bağlanan yeni bir bağlantı oluşturun. Root ile çalışmak da olur, ama günlük işte gerekmez.

### 3. Şema ve örnek veri (bu sırayla)

1. `sql/01_schema_ddl.sql` dosyasını açın ve **tamamını** çalıştırın (şimşek simgesi, *Execute all*).
   Tabloları, trigger'ları ve view'ları sıfırdan kurar. Tekrar çalıştırılabilir; her çalıştırmada her şeyi silip yeniden oluşturur. "Unknown table" türünden `DROP … IF EXISTS` uyarıları normaldir.
2. `sql/02_data_seed.sql` dosyasını açın ve tamamını çalıştırın.
   Tabloları boşaltıp örnek veriyi baştan yükler; tekrar çalıştırılabilir.

Kontrol (12 / 40 / 33 görmelisiniz):

```sql
SELECT (SELECT COUNT(*) FROM Customer)     AS customers,
       (SELECT COUNT(*) FROM ServiceOrder) AS orders,
       (SELECT COUNT(*) FROM Invoice)      AS invoices;
```

Komut satırını tercih ederseniz (şifre sorulur):

```
mysql -u <kendi_kullanici_adiniz> -p pitstop < sql/01_schema_ddl.sql
mysql -u <kendi_kullanici_adiniz> -p pitstop < sql/02_data_seed.sql
```

### 4. İş sorguları

`sql/03_business_queries.sql` dosyasını çalıştırın; her sorgu ayrı bir sonuç sekmesinde açılır. Her sorgunun üstündeki yorum hangi soruyu cevapladığını söyler. Q1, Q6 ve Q9 `CURDATE()` kullanır; örnek veri "bugün = 2026-11-19" varsayımıyla hazırlandı, bu yüzden başka bir günde bu sütunlar farklı görünür.

### 5. Kural testleri

> **Dikkat:** test dosyası başta ve sonda bütün tabloları **boşaltır** (TRUNCATE). Testten sonra `02_data_seed.sql`'i yeniden çalıştırın.

1. `sql/tests/test_business_rules.sql` dosyasını tamamen çalıştırın.
2. Sonuç sekmelerinden ilki özettir: `tests = 131, passed = 131, failed = 0` görmelisiniz. İkincisi tüm testlerin listesidir.
3. Veriyi geri yüklemek için `sql/02_data_seed.sql`'i çalıştırın.

Beklenen hatalar (ör. `BR-01: insufficient stock`) test aracı tarafından yakalanır, bu yüzden script durmadan sonuna kadar gider.

### 6. Eşzamanlılık demosu (sunum için)

`sql/tests/concurrency_demo.sql` **tek seferde çalıştırılmaz.** Aynı sunucuya iki Workbench sorgu sekmesi açın (TAB A ve TAB B) ve dosyadaki adımları, başlıkta yazan sekmede tek tek `Ctrl+Enter` ile çalıştırın. Bekleyen sorgu kilit beklemesidir; sonraki adımı ~50 saniye içinde diğer sekmede çalıştırın. Demodan sonra `02_data_seed.sql` ile veriyi temizleyin.

## Bilinmesi gerekenler

- **Hata mesajları kural koduyla başlar:** `BR-03: invalid status transition`, `D10: invoices cannot be deleted` gibi. Kodların anlamı raporun 1.4 bölümünde (BR-xx) ve `docs/DEVIATIONS.md`'de (Dx).
- **Sipariş ve fatura silinmez.** Vazgeçilen sipariş `Cancelled` yapılır (parçalar stoka döner); fatura yasal kayıttır. Veriyi sıfırlamanın yolu `02_data_seed.sql`'dir.
- **Tablo adlarının büyük/küçük harfi:** Windows'ta MySQL tablo adlarını küçük harfle saklar (`serviceorder`), Linux'ta harfe duyarlıdır. Script'ler adları her yerde aynı yazdığı için (`ServiceOrder`) her iki ortamda da çalışır. Test #72 yalnızca Windows/büyük-küçük harf duyarsız kurulumlarda anlamlıdır.
- **Saat dilimi:** BR-13 (`estimated_delivery_date ≥ DATE(check_in_at)`) oturumun saat dilimine göre hesaplanır. Sunucu ve uygulama Türkiye saatinde çalışmalıdır.
- **Gizli bilgiler:** bağlantı bilgisi ya da şifre gerekiyorsa kökte bir `.env` dosyasına yazın; `.env` git'e gönderilmez.
