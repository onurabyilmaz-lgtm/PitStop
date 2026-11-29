-- =============================================================================
-- PitStop: saldırı / stres testleri  (sql/tests/attack_tests.sql, MySQL 8.0)
--
-- test_business_rules.sql kuralların mantığını test eder. Bu dosya ise
-- sistemi "kötü niyetli ya da dikkatsiz kullanıcı" gibi zorlar: biçim hileleri,
-- mantıksız tarihler, sınır değerler, boş metinler.
--
-- Her saldırı için beklenti: veritabanı bu veriyi REDDETMELİ.
--   SAVUNDU = veritabanı reddetti (iyi)
--   ACIK    = kötü veri kabul edildi (zayıflık)
-- Seed verisinin üzerine 900+ id'lerle çalışır. Her saldırı kendi
-- transaction'ında yapılır ve ROLLBACK ile geri alınır.
-- =============================================================================

USE pitstop;

DROP TABLE IF EXISTS zz_attack_result;
CREATE TABLE zz_attack_result (
    no        INT AUTO_INCREMENT PRIMARY KEY,
    area      VARCHAR(20)  NOT NULL,
    attack    VARCHAR(200) NOT NULL,
    outcome   ENUM('SAVUNDU','ACIK') NOT NULL,
    db_said   TEXT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

DROP PROCEDURE IF EXISTS zz_attack;
DELIMITER $$
-- p_setup ve p_sql ';' ile ayrılmış birden çok ifade olamaz; setup ayrı verilir.
CREATE PROCEDURE zz_attack(IN p_area VARCHAR(20), IN p_attack VARCHAR(200),
                           IN p_setup TEXT, IN p_sql TEXT)
BEGIN
    DECLARE v_msg TEXT DEFAULT NULL;
    DECLARE v_err TEXT;
    DECLARE CONTINUE HANDLER FOR SQLEXCEPTION
    BEGIN
        GET STACKED DIAGNOSTICS CONDITION 1 v_err = MESSAGE_TEXT;
        IF v_msg IS NULL THEN SET v_msg = v_err; END IF;
    END;
    START TRANSACTION;
    IF p_setup IS NOT NULL THEN
        SET @zz = p_setup; PREPARE s FROM @zz; EXECUTE s; DEALLOCATE PREPARE s;
    END IF;
    IF v_msg IS NULL THEN
        SET @zz = p_sql; PREPARE s FROM @zz; EXECUTE s; DEALLOCATE PREPARE s;
    ELSE
        SET v_msg = CONCAT('HAZIRLIK HATASI: ', v_msg);
    END IF;
    -- sonuç satırını koru, saldırının yaptığı değişikliği geri al
    SET @keep_area = p_area, @keep_attack = p_attack,
        @keep_outcome = IF(v_msg IS NULL, 'ACIK', 'SAVUNDU'), @keep_msg = v_msg;
    ROLLBACK;
    INSERT INTO zz_attack_result (area, attack, outcome, db_said)
    VALUES (@keep_area, @keep_attack, @keep_outcome, @keep_msg);
END$$
DELIMITER ;

-- -----------------------------------------------------------------------------
-- Ortak test verisi (kalıcı; en sonda silinir)
-- -----------------------------------------------------------------------------
INSERT INTO Customer (customer_id, customer_type, first_name, last_name, company_name, phone_number, email, national_id_or_tax_no) VALUES
  (901, 'Individual', 'Saldiri', 'Bir', NULL, '0555 900 00 01', 'a901@test.local', '90000000001');
INSERT INTO Technician (technician_id, first_name, last_name, specialty, hourly_rate, hire_date, is_active) VALUES
  (901, 'Saldiri', 'Motor', 'Engine', 500.00, '2020-01-01', TRUE);
INSERT INTO SparePart (part_id, part_code, part_name, category, unit_price, stock_quantity, critical_stock_threshold) VALUES
  (901, 'ATK-001', 'Test balata', 'Brake', 850.00, 10, 2);
INSERT INTO Vehicle (vehicle_id, customer_id, plate_number, vin_number, brand, model, model_year, fuel_type) VALUES
  (901, 901, '34 ATK 901', 'ATKVIN00000000901', 'Fiat', 'Egea', 2020, 'Diesel');
-- teslim edilmiş bir geçmiş ziyaret (kilometre 50.000)
INSERT INTO ServiceOrder (order_id, vehicle_id, lead_technician_id, order_type, estimated_delivery_date, intake_mileage)
  VALUES (901, 901, 901, 'Repair', CURDATE() + INTERVAL 3 DAY, 50000);
INSERT INTO OrderLabor (order_id, technician_id, operation_name, operation_category, duration_hours, applied_hourly_rate)
  VALUES (901, 901, 'Test isçilik', 'Engine', 1.00, 500.00);
UPDATE ServiceOrder SET status = 'In Progress' WHERE order_id = 901;
UPDATE ServiceOrder SET status = 'Testing'     WHERE order_id = 901;
UPDATE ServiceOrder SET status = 'Ready'       WHERE order_id = 901;

-- =============================================================================
-- A. Kimlik ve biçim hileleri
-- =============================================================================
CALL zz_attack('Plaka', 'Aynı plaka tireli yazılırsa (34-ATK-901) ikinci araç açılır mı?', NULL,
 "INSERT INTO Vehicle (vehicle_id, customer_id, plate_number, vin_number, brand, model, model_year, fuel_type) VALUES (902, 901, '34-ATK-901', 'ATKVIN00000000902', 'Fiat', 'Egea', 2020, 'Diesel')");
CALL zz_attack('Plaka', 'Plakada sekme (TAB) karakteri ile tekrar', NULL,
 "INSERT INTO Vehicle (vehicle_id, customer_id, plate_number, vin_number, brand, model, model_year, fuel_type) VALUES (902, 901, CONCAT('34', CHAR(9), 'ATK901'), 'ATKVIN00000000902', 'Fiat', 'Egea', 2020, 'Diesel')");
CALL zz_attack('Plaka', 'Anlamsız plaka: tek harf X', NULL,
 "INSERT INTO Vehicle (vehicle_id, customer_id, plate_number, vin_number, brand, model, model_year, fuel_type) VALUES (902, 901, 'X', 'ATKVIN00000000902', 'Fiat', 'Egea', 2020, 'Diesel')");
CALL zz_attack('Plaka', 'Boş plaka (sadece boşluk)', NULL,
 "INSERT INTO Vehicle (vehicle_id, customer_id, plate_number, vin_number, brand, model, model_year, fuel_type) VALUES (902, 901, '   ', 'ATKVIN00000000902', 'Fiat', 'Egea', 2020, 'Diesel')");
CALL zz_attack('VIN', 'Aynı şasi no küçük harfle tekrar', NULL,
 "INSERT INTO Vehicle (vehicle_id, customer_id, plate_number, vin_number, brand, model, model_year, fuel_type) VALUES (902, 901, '34ATK902', 'atkvin00000000901', 'Fiat', 'Egea', 2020, 'Diesel')");
CALL zz_attack('VIN', 'Şasi no içinde boşluk ve sembol (17 karakter)', NULL,
 "INSERT INTO Vehicle (vehicle_id, customer_id, plate_number, vin_number, brand, model, model_year, fuel_type) VALUES (902, 901, '34ATK902', '!!!! ?? ##### ...', 'Fiat', 'Egea', 2020, 'Diesel')");
CALL zz_attack('Telefon', 'Aynı telefon boşluksuz yazılırsa ikinci müşteri açılır mı?', NULL,
 "INSERT INTO Customer (customer_id, first_name, last_name, phone_number, national_id_or_tax_no) VALUES (902, 'Kopya', 'Musteri', '05559000001', '90000000002')");
CALL zz_attack('Telefon', 'Aynı telefon +90 ile', NULL,
 "INSERT INTO Customer (customer_id, first_name, last_name, phone_number, national_id_or_tax_no) VALUES (902, 'Kopya', 'Musteri', '+90 555 900 0001', '90000000002')");
CALL zz_attack('Telefon', 'Telefon yerine harf: abc', NULL,
 "INSERT INTO Customer (customer_id, first_name, last_name, phone_number, national_id_or_tax_no) VALUES (902, 'Kopya', 'Musteri', 'abc', '90000000002')");
CALL zz_attack('TCKN', 'TC kimlik no yerine harf: abc', NULL,
 "INSERT INTO Customer (customer_id, first_name, last_name, phone_number, national_id_or_tax_no) VALUES (902, 'Kopya', 'Musteri', '0555 900 00 02', 'abc')");
CALL zz_attack('TCKN', 'TC kimlik no 3 hane: 123', NULL,
 "INSERT INTO Customer (customer_id, first_name, last_name, phone_number, national_id_or_tax_no) VALUES (902, 'Kopya', 'Musteri', '0555 900 00 02', '123')");
CALL zz_attack('E-posta', 'Geçersiz e-posta: merhaba', NULL,
 "INSERT INTO Customer (customer_id, first_name, last_name, phone_number, email, national_id_or_tax_no) VALUES (902, 'Kopya', 'Musteri', '0555 900 00 02', 'merhaba', '90000000002')");
CALL zz_attack('Ad', 'Boş ad ve soyad', NULL,
 "INSERT INTO Customer (customer_id, first_name, last_name, phone_number, national_id_or_tax_no) VALUES (902, '', '', '0555 900 00 02', '90000000002')");
CALL zz_attack('Ad', 'Sadece boşluklardan oluşan ad', NULL,
 "INSERT INTO Customer (customer_id, first_name, last_name, phone_number, national_id_or_tax_no) VALUES (902, '   ', '   ', '0555 900 00 02', '90000000002')");
CALL zz_attack('Filo', 'Filo müşterisi, şirket adı boş metin', NULL,
 "INSERT INTO Customer (customer_id, customer_type, first_name, last_name, company_name, phone_number, national_id_or_tax_no) VALUES (902, 'Fleet', 'Filo', 'Sahibi', '', '0555 900 00 02', '9000000002')");
CALL zz_attack('Ad', '51 karakterlik ad (sınırın 1 fazlası)', NULL,
 "INSERT INTO Customer (customer_id, first_name, last_name, phone_number, national_id_or_tax_no) VALUES (902, REPEAT('a', 51), 'X', '0555 900 00 02', '90000000002')");

-- =============================================================================
-- B. Sigorta (BR-10) — boş metin hilesi
-- =============================================================================
CALL zz_attack('Sigorta', 'Hasar onarımı, sigorta dosya no boş metin',
 "UPDATE ServiceOrder SET status='Cancelled' WHERE order_id=901",
 "INSERT INTO ServiceOrder (order_id, vehicle_id, lead_technician_id, order_type, estimated_delivery_date, intake_mileage, insurance_company, insurance_claim_no) VALUES (902, 901, 901, 'Damage Repair', CURDATE() + INTERVAL 3 DAY, 60000, '', '')");
CALL zz_attack('Sigorta', 'Hasar onarımı, sigorta dosya no sadece boşluk',
 "UPDATE ServiceOrder SET status='Cancelled' WHERE order_id=901",
 "INSERT INTO ServiceOrder (order_id, vehicle_id, lead_technician_id, order_type, estimated_delivery_date, intake_mileage, insurance_company, insurance_claim_no) VALUES (902, 901, 901, 'Damage Repair', CURDATE() + INTERVAL 3 DAY, 60000, ' ', ' ')");

-- =============================================================================
-- C. Zaman mantığı
-- =============================================================================
CALL zz_attack('Tarih', 'Kabul zamanı gelecekte (2030)',
 "UPDATE ServiceOrder SET status='Cancelled' WHERE order_id=901",
 "INSERT INTO ServiceOrder (order_id, vehicle_id, lead_technician_id, order_type, check_in_at, estimated_delivery_date, intake_mileage) VALUES (902, 901, 901, 'Repair', '2030-01-01 10:00:00', '2030-01-05', 60000)");
CALL zz_attack('Tarih', 'Tahmini teslim 2099',
 "UPDATE ServiceOrder SET status='Cancelled' WHERE order_id=901",
 "INSERT INTO ServiceOrder (order_id, vehicle_id, lead_technician_id, order_type, estimated_delivery_date, intake_mileage) VALUES (902, 901, 901, 'Repair', '2099-12-31', 60000)");
CALL zz_attack('Tarih', 'Teslim zamanı kabulden ÖNCE (2000 yılı)',
 "INSERT INTO Invoice (order_id, invoice_number, payment_status, payment_method) VALUES (901, 'ATK-INV-901', 'Paid', 'Cash')",
 "UPDATE ServiceOrder SET status='Delivered', delivered_at='2000-01-01 00:00:00' WHERE order_id=901");
CALL zz_attack('Tarih', 'Ödeme zamanı fatura tarihinden ÖNCE (1999)', NULL,
 "INSERT INTO Invoice (order_id, invoice_number, payment_status, payment_method, paid_at) VALUES (901, 'ATK-INV-901', 'Paid', 'Cash', '1999-01-01 00:00:00')");
CALL zz_attack('Tarih', 'Fatura tarihi 1990 (geriye tarihli fatura)', NULL,
 "INSERT INTO Invoice (order_id, invoice_number, issued_at) VALUES (901, 'ATK-INV-901', '1990-06-01 00:00:00')");
CALL zz_attack('Tarih', 'Fatura tarihi 2038-02-01 (TIMESTAMP sınırı)', NULL,
 "INSERT INTO Invoice (order_id, invoice_number, issued_at) VALUES (901, 'ATK-INV-901', '2038-02-01 00:00:00')");
CALL zz_attack('Tarih', 'Geçmişe ödeme: Pending faturayı Paid yapıp paid_at = 2001',
 "INSERT INTO Invoice (order_id, invoice_number) VALUES (901, 'ATK-INV-901')",
 "UPDATE Invoice SET payment_status='Paid', payment_method='Cash', paid_at='2001-01-01' WHERE order_id=901");

-- =============================================================================
-- D. Kilometre (BR-04) ve sınır değerler
-- =============================================================================
CALL zz_attack('Kilometre', 'Kabul km 99.999.999 (sonraki tüm ziyaretleri kilitler)',
 "UPDATE ServiceOrder SET status='Cancelled' WHERE order_id=901",
 "INSERT INTO ServiceOrder (order_id, vehicle_id, lead_technician_id, order_type, estimated_delivery_date, intake_mileage) VALUES (902, 901, 901, 'Repair', CURDATE() + INTERVAL 3 DAY, 99999999)");
CALL zz_attack('Kilometre', 'Açık siparişte km 50.000 -> 9.000.000 düzeltme', NULL,
 "UPDATE ServiceOrder SET intake_mileage = 9000000 WHERE order_id = 901");
CALL zz_attack('Model yılı', 'Model yılı 2027 (gelecek yıl+1)', NULL,
 "INSERT INTO Vehicle (vehicle_id, customer_id, plate_number, vin_number, brand, model, model_year, fuel_type) VALUES (902, 901, '34ATK902', 'ATKVIN00000000902', 'Fiat', 'Egea', 2027, 'Diesel')");

-- =============================================================================
-- E. Para
-- =============================================================================
CALL zz_attack('Fiyat', 'Parçayı 0,00 TL satmak (onaysız bedava parça)', NULL,
 "INSERT INTO OrderPartUsage (order_id, part_id, quantity_used, unit_sold_price) VALUES (901, 901, 1, 0.00)");
CALL zz_attack('Fiyat', 'Parçayı liste fiyatının 100 katına satmak (85.000 TL)', NULL,
 "INSERT INTO OrderPartUsage (order_id, part_id, quantity_used, unit_sold_price) VALUES (901, 901, 1, 85000.00)");
CALL zz_attack('Fiyat', 'İşçilik saat ücreti 0,01 TL', NULL,
 "INSERT INTO OrderLabor (order_id, technician_id, operation_name, operation_category, duration_hours, applied_hourly_rate) VALUES (901, 901, 'Ucuz', 'Engine', 1.00, 0.01)");
CALL zz_attack('Fiyat', 'Teknisyen saat ücreti 999.999,99 TL', NULL,
 "UPDATE Technician SET hourly_rate = 999999.99 WHERE technician_id = 901");
CALL zz_attack('KDV', 'KDV oranı %0', NULL,
 "INSERT INTO Invoice (order_id, invoice_number, tax_rate) VALUES (901, 'ATK-INV-901', 0)");
CALL zz_attack('KDV', 'KDV oranı %37,5 (Türkiye''de olmayan oran)', NULL,
 "INSERT INTO Invoice (order_id, invoice_number, tax_rate) VALUES (901, 'ATK-INV-901', 37.5)");
CALL zz_attack('Fatura no', 'Fatura numarası anlamsız: X', NULL,
 "INSERT INTO Invoice (order_id, invoice_number) VALUES (901, 'X')");
CALL zz_attack('Fatura no', 'Mevcut fatura no küçük harfle tekrar', NULL,
 "INSERT INTO Invoice (order_id, invoice_number) VALUES (901, LOWER((SELECT invoice_number FROM (SELECT invoice_number FROM Invoice LIMIT 1) t)))");
CALL zz_attack('İşçilik', 'Bir teknisyene aynı siparişte 3 x 24 = 72 saat işçilik',
 "INSERT INTO OrderLabor (order_id, technician_id, operation_name, operation_category, duration_hours) VALUES (901, 901, 'Gun 1', 'Engine', 24), (901, 901, 'Gun 2', 'Engine', 24)",
 "INSERT INTO OrderLabor (order_id, technician_id, operation_name, operation_category, duration_hours) VALUES (901, 901, 'Gun 3', 'Engine', 24)");

-- =============================================================================
-- F. Doğrudan tabloya müdahale (uygulamayı atlayan kullanıcı)
-- =============================================================================
CALL zz_attack('Stok', 'Stoğu elle -5 yapmak', NULL,
 "UPDATE SparePart SET stock_quantity = -5 WHERE part_id = 901");
CALL zz_attack('Stok', 'Stoğu elle 1.000.000 yapmak (kayıtsız stok girişi)', NULL,
 "UPDATE SparePart SET stock_quantity = 1000000 WHERE part_id = 901");
CALL zz_attack('Silme', 'Faturalı siparişin müşterisini silmek', NULL,
 "DELETE FROM Customer WHERE customer_id = (SELECT customer_id FROM (SELECT v.customer_id FROM Invoice i JOIN ServiceOrder s ON s.order_id=i.order_id JOIN Vehicle v ON v.vehicle_id=s.vehicle_id LIMIT 1) t)");
CALL zz_attack('Silme', 'Kullanılmış parçayı katalogdan silmek', NULL,
 "DELETE FROM SparePart WHERE part_id = (SELECT part_id FROM (SELECT part_id FROM OrderPartUsage LIMIT 1) t)");

-- -----------------------------------------------------------------------------
-- Sonuç
-- -----------------------------------------------------------------------------
SELECT no, area, attack, outcome, LEFT(COALESCE(db_said,'-'), 90) AS db_said
FROM zz_attack_result ORDER BY no;
SELECT outcome, COUNT(*) FROM zz_attack_result GROUP BY outcome;

-- Not: ortak test verisi (900+ id'ler) tabloda kalır. Siparişler ve
-- faturalar silinemediği için (D1, D10) temiz veri için 02_data_seed.sql'i
-- tekrar çalıştırın.
