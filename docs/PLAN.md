# PitStop — Uygulama Planı (AI için yol haritası)

Bu dosya, PitStop veritabanının hangi sırayla, hangi kurallarla ve hangi algoritmalarla kurulacağını tanımlar.
Kaynak gerçek: `docs/Squad_12_Assigment1.pdf` (özellikle Part 2).
Bu plan raporla çelişirse **bu plan geçerlidir**; çelişkiler bölüm 3'te tek tek gerekçelendirilmiştir.

---

## 0. AI için çalışma kuralları

1. **Fazları sırayla uygula** (bölüm 8). Bir fazı atlama, iki fazı birleştirme.
2. **Her fazın sonunda dur**: ne yaptığını 5–10 satırda özetle, test sonuçlarını göster, onay bekle.
3. **Önce dosya, sonra veritabanı.** Her SQL önce ilgili `.sql` dosyasına yazılır, sonra çalıştırılır. Veritabanı her zaman dosyalarla aynı olmalı.
4. **Bu planın dışına çıkma.** Tablo/kolon/kural ekleme, silme veya değiştirme gerekiyorsa önce sor; onaylanırsa `docs/DEVIATIONS.md`'ye yaz.
5. **Sadece `pitstop` veritabanında çalış.** `DROP DATABASE` kullanma. Başka veritabanına dokunma.
6. **Şifre, anahtar, bağlantı bilgisi** hiçbir dosyaya yazılmaz. Gerekirse `.env` (git'e gitmez).
7. SQL tanımlayıcıları ve SQL yorumları **İngilizce** (rapor İngilizce). Bana açıklamalar **Türkçe**.
8. Emin olmadığın bir MySQL davranışını tahmin etme: Context7 ile MySQL 8.0 dokümanına bak ya da küçük bir deneme sorgusuyla doğrula.

---

## 1. Ortam

| Öğe | Değer |
|---|---|
| DBMS | MySQL 8.0.46, InnoDB |
| Veritabanı | `pitstop` (her yerde küçük harf) |
| Kullanıcı | `claude_dev@localhost` (yalnızca `pitstop.*` üzerinde yetkili) |
| AI erişimi | DBHub MCP (`/mcp` → dbhub) |
| Uygulama katmanı (sonra) | Python FastAPI + Streamlit |

### Dosya düzeni
```
PitStop/
├─ CLAUDE.md
├─ .gitignore              (.env)
├─ docs/
│  ├─ Squad_12_Assigment1.pdf
│  ├─ PLAN.md              (bu dosya)
│  ├─ DEVIATIONS.md        (rapordan sapmalar — Faz 7)
│  └─ TEST_RESULTS.md      (kural testleri — Faz 4)
└─ sql/
   ├─ 01_schema_ddl.sql    (tablolar + trigger'lar + view'lar)
   ├─ 02_data_seed.sql
   ├─ 03_business_queries.sql
   └─ tests/test_business_rules.sql
```

### Bilinen ortam tuzakları
- **Hata 1419** (`You do not have the SUPER privilege and binary logging is enabled`): `claude_dev` trigger oluştururken alabilir. Çözüm AI'ın elinde değil — kullanıcıya şunu Workbench'te **root** ile çalıştırmasını söyle, sonra devam et:
  `SET PERSIST log_bin_trust_function_creators = 1;`
- **Trigger gövdeleri** `;` içerir. MCP üzerinden çalıştırırken her `CREATE TRIGGER`'ı **tek başına** gönder, `DELIMITER` kullanma. Dosyada ise Workbench'te çalışabilmesi için `DELIMITER $$ ... $$ DELIMITER ;` kullan.
- MySQL'de **cascade ile silinen/güncellenen satırlar trigger tetiklemez.**
- MySQL'de trigger, **kendisini tetikleyen tabloyu değiştiremez** (okuyabilir).
- MySQL'de CHECK içinde `NOW()`, `CURDATE()` gibi deterministik olmayan fonksiyon kullanılamaz.

---

## 2. Tablo oluşturma sırası (bağımlılık algoritması)

FK bağımlılığına göre topolojik sıra. Oluşturma yukarıdan aşağı, silme aşağıdan yukarı.

```mermaid
flowchart TD
    Customer --> Vehicle
    Vehicle --> ServiceOrder
    Technician --> ServiceOrder
    ServiceOrder --> OrderLabor
    Technician --> OrderLabor
    ServiceOrder --> OrderPartUsage
    SparePart --> OrderPartUsage
    ServiceOrder --> Invoice
```

| Sıra | Tablo | Bağlı olduğu |
|---|---|---|
| 1 | Customer | – |
| 2 | Technician | – |
| 3 | SparePart | – |
| 4 | Vehicle | Customer |
| 5 | ServiceOrder | Vehicle, Technician |
| 6 | OrderLabor | ServiceOrder, Technician |
| 7 | OrderPartUsage | ServiceOrder, SparePart |
| 8 | Invoice | ServiceOrder |

`01_schema_ddl.sql` **tekrar çalıştırılabilir** olmalı:
```sql
SET FOREIGN_KEY_CHECKS = 0;
DROP VIEW  IF EXISTS v_invoice_summary, v_technician_workload, v_vehicle_mileage, v_critical_stock;
DROP PROCEDURE IF EXISTS sp_assert_order_editable;
DROP TABLE IF EXISTS Invoice, OrderPartUsage, OrderLabor, ServiceOrder, Vehicle, SparePart, Technician, Customer;
SET FOREIGN_KEY_CHECKS = 1;
-- sonra CREATE TABLE'lar yukarıdaki sırayla
```
Tüm tablolar: `ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci`.
Kolonlar, tipler, NOT NULL/UNIQUE/DEFAULT ve CHECK'ler **raporun 2.3 ve 2.5 bölümlerindeki gibi**; FK ON DELETE/ON UPDATE kuralları **2.5'teki tablo gibi**. Her CHECK ve FK'ye isim ver: `chk_<tablo>_<amaç>`, `fk_<child>_<parent>`.

FK kolonlarına ayrıca index (InnoDB otomatik oluşturur, ek iş yok). Ek index: `ServiceOrder(status)`, `ServiceOrder(vehicle_id, status)`, `ServiceOrder(lead_technician_id, status)`.

---

## 3. Rapora göre düzeltmeler (kararlar)

| Kod | Karar | Neden |
|---|---|---|
| D1 | `ServiceOrder` satırı **hiçbir zaman silinemez** (BEFORE DELETE trigger → hata). Siparişten vazgeçmek = `Cancelled`. FK'ler raporda yazıldığı gibi kalır. | MySQL'de cascade silme trigger tetiklemez; silinen siparişin parçaları stoka dönmezdi. |
| D2 | `OrderPartUsage` için INSERT'e ek olarak **UPDATE ve DELETE** stok trigger'ları. | Miktar değişince veya satır silinince stok bozulmasın. |
| D3 | `v_invoice_summary` toplamları **ayrı alt sorgularda** gruplanıp birleştirilir. **Yuvarlama:** her satır tutarı önce 2 haneye yuvarlanır, ara toplam yuvarlanmış satırların toplamıdır, `tax_amount = ROUND(subtotal × tax_rate / 100, 2)`, `grand_total = subtotal + tax_amount`. | İki 1:N tabloyu aynı anda JOIN'lemek satırları çoğaltır (fan-out), toplamlar yanlış çıkar. Yuvarlanmamış ara toplamdan hesaplanan KDV/genel toplam, faturada görünen satırlarla kuruş farkı verebiliyordu (ör. 90.045 → 90.05 + 18.01 = 108.06 ama genel toplam 108.05). |
| D4 | **Faturası olan sipariş iptal edilemez.** | BR-03'teki "teslim edilmemiş her sipariş iptal edilebilir" ifadesi faturalı siparişi de kapsıyordu. |
| D5 | BR-04 ve `v_vehicle_mileage` **iptal edilmiş siparişleri hariç tutar.** | Yanlış girilip iptal edilen yüksek bir km, aracın sonraki tüm girişlerini kilitlemesin. |
| D6 | **Pasif teknisyen** (`is_active = FALSE`) sipariş lideri yapılamaz ve işçilik satırı alamaz. BR-02 anlamında aktif siparişlerin lideri olan teknisyen pasif yapılamaz (önce siparişler devredilir). Lider değişikliğinde D6 kontrolü kapanmamış **her** siparişte (Ready dahil) çalışır; BR-02 sayımı yalnızca aktif durumlarla sınırlıdır. | is_active anlamlı olsun; aktif ya da Ready siparişin lideri pasif olmasın. |
| D7 | `applied_hourly_rate` / `unit_sold_price` **gönderilmezse** trigger teknisyenin `hourly_rate`'ini / parçanın `unit_price`'ını kopyalar. | Tarihsel fiyat tutarlı ve otomatik olsun. |
| D8 | Satır kilidi genişletildi: işçilik/parça satırları yalnızca sipariş durumu `Pending`, `In Progress`, `Testing`, `Ready` **ve** fatura yokken değiştirilebilir. | BR-11'i tamamlar; iptal/teslim edilmiş siparişin satırları da donar (yoksa iptal sonrası satır silmek stoku iki kez iade ederdi). |
| D9 | `Vehicle.plate_number` kaydedilmeden önce **boşluksuz ve büyük harfe** çevrilir. | "34 ABC 123" ile "34abc123" aynı araç sayılsın; UNIQUE güvenilir olsun. |
| D10 | `Invoice` silinemez; `order_id`, `invoice_number`, `issued_at`, `tax_rate` sonradan değiştirilemez; `Paid` → `Pending` geri dönüşü yasak; `Paid` faturada `payment_method` boş olamaz (trigger, CHECK ikinci savunma). | Fatura yasal kayıttır (raporun 2.6 sonundaki "legally stable" iddiasını gerçek yapar). |
| D11 | `model_year` CHECK'i 1980–2027 olarak kalır. | MySQL CHECK'te `YEAR(NOW())` kullanılamaz; bilinen sınır olarak DEVIATIONS.md'ye yazılır. |

---

## 4. Sipariş yaşam döngüsü (BR-03 durum makinesi)

```mermaid
stateDiagram-v2
    [*] --> Pending
    Pending --> InProgress
    InProgress --> Testing
    Testing --> Ready
    Ready --> Delivered : fatura var ve Paid
    Pending --> Cancelled
    InProgress --> Cancelled
    Testing --> Cancelled
    Ready --> Cancelled : sadece fatura YOKSA (D4)
    Delivered --> [*]
    Cancelled --> [*]
```
(`InProgress` = `'In Progress'`.)

İzinli geçişler tablosu — bunun dışındaki her `status` değişikliği hata:

| Eski | Yeni | Ek şart |
|---|---|---|
| Pending | In Progress | – |
| In Progress | Testing | – |
| Testing | Ready | – |
| Ready | Delivered | Fatura var ve `payment_status = 'Paid'`; `delivered_at` boşsa `NOW()` |
| Pending / In Progress / Testing / Ready | Cancelled | Fatura yok (D4) |

"Aktif" tanımları (karıştırma):
- **BR-02 aktif** (teknisyen yükü): `status IN ('Pending','In Progress','Testing')`
- **BR-14 aktif** (araç başına tek açık sipariş): `status NOT IN ('Delivered','Cancelled')`

---

## 5. Trigger haritası ve algoritmaları

### 5.1 Ortak kurallar
- Hata: `SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'BR-xx: <kısa İngilizce açıklama>';` — mesaj **her zaman kural koduyla başlar** (testler buna göre kontrol eder; D kararları için `D4: ...` gibi).
- İsim: `trg_<tablo>_<bi|ai|bu|au|bd|ad>` (before/after insert/update/delete). Tablo+zaman+olay başına **tek trigger**; birden çok kural aynı trigger'ın içinde, aşağıdaki sırayla.
- Yardımcı kontrol **"sipariş düzenlenebilir mi"** (D8 + BR-11), birçok trigger'da kullanılır:
  ```
  editable(order_id) :=
      status(order_id) IN ('Pending','In Progress','Testing','Ready')
      AND NOT EXISTS (Invoice WHERE Invoice.order_id = order_id)
  değilse → 'BR-11: lines of an invoiced, delivered or cancelled order are locked'
  ```
  Bunu tekrar tekrar yazmak yerine bir stored procedure (`sp_assert_order_editable(order_id)`) olarak yazmak serbest.

### 5.2 Matris

| Tablo | BI | AI | BU | AU | BD | AD |
|---|---|---|---|---|---|---|
| Technician | | | D6 | | | |
| Vehicle | D9 | | D9 | | | |
| ServiceOrder | BR-03(ilk durum), D6, BR-02, BR-14, BR-04 | | BR-03, D4, D6, BR-02, BR-04 | BR-07 | D1 | |
| OrderLabor | BR-11/D8, D6, BR-09, D7 | | BR-11/D8, D6, BR-09 | | BR-11/D8 | |
| OrderPartUsage | BR-11/D8, D7, BR-01 | BR-05 | BR-11/D8, BR-01(fark) | BR-05(fark) | BR-11/D8 | D2(iade) |
| Invoice | BR-03, BR-06 | | D10 | | D10 | |

### 5.3 Algoritmalar

**Technician — BU (D6)**
```
OLD.is_active = TRUE AND NEW.is_active = FALSE AND
EXISTS(ServiceOrder WHERE lead_technician_id = OLD.technician_id
       AND status IN ('Pending','In Progress','Testing'))
                                       → D6: reassign the technician's active orders first
```

**Vehicle — BI, BU (D9)**
```
NEW.plate_number := UPPER(REPLACE(NEW.plate_number, ' ', ''))
```

**ServiceOrder — BI**
```
1. NEW.status <> 'Pending'            → BR-03: new orders must start as Pending
   NEW.delivered_at IS NOT NULL        → BR-03
2. lead teknisyen is_active = FALSE    → D6
3. COUNT(lead_technician_id = NEW.lead AND status IN BR-02 aktif) >= 2
                                       → BR-02: technician already leads 2 active orders
4. EXISTS(vehicle_id = NEW.vehicle_id AND status NOT IN ('Delivered','Cancelled'))
                                       → BR-14: vehicle already has an active order
5. m := MAX(intake_mileage) WHERE vehicle_id = NEW.vehicle_id AND status <> 'Cancelled'
   m IS NOT NULL AND NEW.intake_mileage < m
                                       → BR-04: mileage lower than last recorded
```

**ServiceOrder — BU**
```
1. NEW.vehicle_id <> OLD.vehicle_id OR NEW.check_in_at <> OLD.check_in_at
                                       → BR-03: vehicle and check-in time are immutable
2. OLD.status IN ('Delivered','Cancelled') AND (herhangi bir kolon değişti)
                                       → BR-03: closed orders cannot be changed
3. NEW.status <> OLD.status ise:
     (OLD,NEW) bölüm 4 tablosunda yoksa → BR-03: invalid status transition
     NEW = 'Delivered': fatura yok veya Paid değil → BR-03: order must be invoiced and paid
                         NEW.delivered_at IS NULL ise NEW.delivered_at := NOW()
     NEW = 'Cancelled': fatura varsa  → D4: invoiced order cannot be cancelled
4. NEW.lead_technician_id <> OLD.lead_technician_id ise (kapanmamış her sipariş, Ready dahil;
   kapalı siparişler 2. adımda zaten reddedildi):
     yeni teknisyen pasif              → D6
     NEW.status BR-02 aktif ise:
       COUNT(diğer aktif siparişleri, bu sipariş HARİÇ) >= 2 → BR-02
5. NEW.intake_mileage <> OLD.intake_mileage ise:
     m := MAX(...) bu sipariş HARİÇ, Cancelled hariç; NEW < m → BR-04
```

**ServiceOrder — AU (BR-07)**
```
OLD.status <> 'Cancelled' AND NEW.status = 'Cancelled' ise:
  UPDATE SparePart sp
  JOIN (SELECT part_id, SUM(quantity_used) q FROM OrderPartUsage
        WHERE order_id = NEW.order_id GROUP BY part_id) u ON u.part_id = sp.part_id
  SET sp.stock_quantity = sp.stock_quantity + u.q;
(Kullanım satırları geçmiş için SİLİNMEZ; D8 sayesinde artık değiştirilemezler.
 Raporlar iptal edilmiş siparişlerin satırlarını saymaz.)
```

**ServiceOrder — BD (D1)**
```
her zaman → D1: orders cannot be deleted, set status to Cancelled
```

**OrderLabor — BI**
```
1. editable(NEW.order_id)
2. teknisyen pasif                                 → D6
3. teknisyen.specialty <> NEW.operation_category   → BR-09: technician specialty does not match
4. NEW.applied_hourly_rate IS NULL → NEW.applied_hourly_rate := teknisyen.hourly_rate   (D7)
```
(Filo müşterisine %10 varsayılan indirim = **uygulama katmanı** (BR-08); veritabanı yalnızca 0–20 CHECK'ini uygular.)

**OrderLabor — BU**
```
1. NEW.order_id <> OLD.order_id → BR-11: line cannot be moved to another order
2. editable(OLD.order_id)
3. teknisyen veya kategori değiştiyse: D6 ve BR-09 tekrar
```

**OrderLabor — BD**: `editable(OLD.order_id)`

**OrderPartUsage — BI**
```
1. editable(NEW.order_id)
2. NEW.unit_sold_price IS NULL → NEW.unit_sold_price := parça.unit_price   (D7)
3. parça.stock_quantity < NEW.quantity_used → BR-01: insufficient stock
```
**OrderPartUsage — AI (BR-05)**
```
UPDATE SparePart SET stock_quantity = stock_quantity - NEW.quantity_used WHERE part_id = NEW.part_id;
(CHECK stock_quantity >= 0 ikinci savunma hattıdır.)
```
**OrderPartUsage — BU**
```
1. NEW.order_id <> OLD.order_id OR NEW.part_id <> OLD.part_id
     → BR-11: change the part by deleting and re-adding the line
2. editable(OLD.order_id)
3. d := NEW.quantity_used - OLD.quantity_used
   d > 0 AND parça.stock_quantity < d → BR-01: insufficient stock
```
**OrderPartUsage — AU**: `d <> 0 → stock_quantity := stock_quantity - d`
**OrderPartUsage — BD**: `editable(OLD.order_id)`
**OrderPartUsage — AD (D2)**: `stock_quantity := stock_quantity + OLD.quantity_used`

**Invoice — BI**
```
1. sipariş status <> 'Ready'                                       → BR-03: invoice only for Ready orders
2. NOT EXISTS OrderLabor AND NOT EXISTS OrderPartUsage (bu sipariş) → BR-06: order has no lines
3. NEW.payment_status = 'Paid' AND NEW.payment_method IS NULL
                                       → D10: a paid invoice must record the payment method
4. NEW.payment_status = 'Paid' AND NEW.paid_at IS NULL → NEW.paid_at := NOW()
```
**Invoice — BU (D10)**
```
1. order_id / invoice_number / issued_at / tax_rate değişti → D10: invoice header is immutable
2. OLD.payment_status = 'Paid' AND NEW.payment_status = 'Pending' → D10: paid invoice cannot revert
3. NEW.payment_status = 'Paid' AND NEW.payment_method IS NULL
                                       → D10: a paid invoice must record the payment method
4. NEW.payment_status = 'Paid' AND NEW.paid_at IS NULL → NEW.paid_at := NOW()
```
**Invoice — BD**: her zaman → `D10: invoices cannot be deleted`

BR-12 ve BR-13, BR-08 tavanı, BR-10: CHECK ile (rapor 2.5). BR-05'in "kritik stok uyarısı" kısmı: `v_critical_stock` + uygulama katmanı.

---

## 6. View'lar (türetilmiş veri — rapor 2.6)

**v_invoice_summary (D3 — fan-out yok, satır bazında yuvarlama)**
```sql
SELECT s.*,  -- invoice columns, parts_total, labor_total, subtotal
       ROUND(s.subtotal * s.tax_rate / 100, 2)              AS tax_amount,
       s.subtotal + ROUND(s.subtotal * s.tax_rate / 100, 2) AS grand_total
FROM (SELECT i.invoice_id, i.invoice_number, i.order_id, i.issued_at, i.tax_rate,
             i.payment_status, i.payment_method, i.paid_at,
             COALESCE(p.parts_total,0)                          AS parts_total,
             COALESCE(l.labor_total,0)                          AS labor_total,
             COALESCE(p.parts_total,0)+COALESCE(l.labor_total,0) AS subtotal
      FROM Invoice i
      LEFT JOIN (SELECT order_id, SUM(ROUND(quantity_used*unit_sold_price, 2)) parts_total
                 FROM OrderPartUsage GROUP BY order_id) p ON p.order_id = i.order_id
      LEFT JOIN (SELECT order_id, SUM(ROUND(duration_hours*applied_hourly_rate*(1-discount_rate/100), 2)) labor_total
                 FROM OrderLabor GROUP BY order_id) l ON l.order_id = i.order_id) s;
```
Uygulama katmanı fatura satırlarını aynı formülle gösterir: satır tutarı = `ROUND(..., 2)`. Böylece satırlar, ara toplam, KDV ve genel toplam kuruşu kuruşuna tutar.

**v_technician_workload**: her teknisyen (LEFT JOIN, 0 dahil) için BR-02 aktif lider sipariş sayısı ve `is_available = (sayı < 2 AND is_active)`.

**v_vehicle_mileage (D5)**: her araç için `MAX(intake_mileage)` — `status <> 'Cancelled'`.

**v_critical_stock**: `stock_quantity <= critical_stock_threshold` olan parçalar (BR-05 uyarısı için).

---

## 7. Test algoritması

Her kural için `sql/tests/test_business_rules.sql` dosyasında **bir geçerli + bir geçersiz** durum:

```
her kural R için:
  1. Gereken minimum veriyi hazırla (ayrı test kayıtları; seed verisine dokunma)
  2. Geçerli işlemi çalıştır       → hata OLMAMALI
  3. Geçersiz işlemi çalıştır      → hata mesajı 'R:' ile BAŞLAMALI
  4. Stok kuralı ise SparePart.stock_quantity'yi öncesi/sonrası karşılaştır
  5. Test verisini temizle: sipariş ve fatura DELETE ile silinemediği için test dosyası
     tabloları başta ve sonda TRUNCATE ile boşaltır (TRUNCATE DELETE trigger'larını
     tetiklemez). Mevcut veri de silinir; gerekirse 02_data_seed.sql yeniden çalıştırılır.
```
Sonuçları `docs/TEST_RESULTS.md`'ye tablo olarak yaz: `Kural | Senaryo | Beklenen | Sonuç (PASS/FAIL)`.
Kapsanması zorunlu: BR-01…BR-14, D1, D2 (UPDATE ve DELETE), D3 (3 işçilik + 2 parça satırlı fatura, toplam elle hesaplanandan farklı olmamalı; **yuvarlama:** 90.045'li tek satırlı fatura ve filo indirimli birkaç satır — satırlar + ara toplam + KDV + genel toplam kuruşu kuruşuna tutmalı), D4, D5, D6 (Technician BU dahil; **Ready siparişte pasif lider reddedilir, Ready siparişte BR-02 sayılmaz**), D7, D8, D9, D10 (payment_method kontrolü dahil).
**Tek bir FAIL varsa bir sonraki faza geçme.**

---

## 8. Fazlar

| Faz | İş | Çıktı | Bitti sayılır… |
|---|---|---|---|
| 0 | Raporu ve bu planı oku; `/mcp` bağlantısını doğrula; `pitstop`'taki mevcut tabloları listele | Kısa özet + varsa sorular | Ben onaylayınca |
| 1 | Tablolar, CHECK'ler, FK'ler, index'ler | `01_schema_ddl.sql` (1. bölüm) | Dosya hatasız çalışıyor; `SHOW CREATE TABLE` raporla uyumlu |
| 2 | Trigger'lar (bölüm 5) | `01_schema_ddl.sql` (2. bölüm) | Tümü oluştu; `SHOW TRIGGERS` listesi matrisle aynı |
| 3 | View'lar (bölüm 6) | `01_schema_ddl.sql` (3. bölüm) | 4 view sorgulanabiliyor |
| 4 | Kural testleri (bölüm 7) | `tests/test_business_rules.sql`, `docs/TEST_RESULTS.md` | Tümü PASS |
| 5 | Örnek veri | `02_data_seed.sql` | Aşağıdaki şartlar sağlandı, hiçbir trigger hata vermedi |
| 6 | İş sorguları | `03_business_queries.sql` | Her sorgu çalışıyor ve anlamlı sonuç veriyor |
| 7 | Rapor farkları | `docs/DEVIATIONS.md` | D1–D11 + sonradan onaylanan her sapma, gerekçesiyle |

### Faz 5 — seed verisi şartları
- **Tamamen uydurma** kişiler; gerçek TC kimlik no / telefon kullanma (TC: 11 haneli rastgele, telefon: `0555 000 xx xx` gibi).
- En az: 12 müşteri (3'ü Fleet, `company_name` dolu), 25 araç (filolara birden çok), 8 teknisyen (her uzmanlıktan 2, 1'i pasif), 30 parça (5 kategori, birkaçı kritik eşiğin altında), 40 sipariş.
- Siparişler **yaşam döngüsünü gerçekten izleyerek** eklenir: `Pending` ile INSERT → satırlar eklenir → durum adım adım ilerletilir → `Ready` → fatura → `Paid` → `Delivered`. Trigger'ları atlamak için `FOREIGN_KEY_CHECKS` veya doğrudan durum yazma **yasak**.
- Her durumdan sipariş olsun (Delivered çoğunlukta, birkaç Cancelled, birkaç açık). En az 4 `Damage Repair` (sigorta bilgisiyle), filo siparişlerinde %10 işçilik indirimi.
- Aynı aracın birden çok geçmiş siparişi olsun, km'ler artarak.
- `check_in_at` son 6 aya yayılsın (aylık rapor anlamlı olsun).
- `check_in_at`, `issued_at`, `paid_at`, `delivered_at` **açıkça geçmiş tarihle** verilir ve her siparişte `check_in_at ≤ issued_at ≤ paid_at ≤ delivered_at` olur. Aynı aracın siparişleri kronolojik sırayla eklenir (BR-04, BR-14).
- `02_data_seed.sql` **tamamen tekrar çalıştırılabilir**: tek başına çalıştırıldığında aynı sonucu verir (ör. önce şemayı sıfırlar ya da verileri güvenle temizler; sipariş/fatura silinemediği için şema sıfırlama tercih edilir).

### Faz 6 — en az şu sorular (rapor 1.3'teki sorular)
1. Teknisyen başına işçilik geliri (son ay / tüm zaman), sıralı
2. En hızlı tüketilen parçalar (iptaller hariç)
3. Her filo müşterisinin şu an atölyedeki araç sayısı
4. Aylık ciro (`v_invoice_summary` üzerinden, yalnızca Paid)
5. Kritik stoktaki parçalar
6. Açık siparişler ve gecikenler (`estimated_delivery_date < CURDATE()`)
7. Teknisyen doluluk durumu (`v_technician_workload`)
8. Bir aracın tam servis geçmişi (plaka ile)
9. Ödenmemiş faturalar ve bekleyen toplam tutar
10. Sigortalı (Damage Repair) işlerin sigorta şirketine göre toplamı
Her sorgunun üstüne hangi soruyu cevapladığını yazan bir İngilizce yorum ekle.
