-- =============================================================================
-- PitStop: hacim (yük) testi  (MySQL 8.0)
-- Tüm trigger'lardan geçerek N tam servis döngüsü üretir:
-- müşteri + araç + sipariş + işçilik + parça + durum geçişleri + fatura + teslim.
-- Sonra view'ların süresini ve tutarlılık kontrollerini ölçer.
-- UYARI: çok veri ekler. Sonra temiz veri için 02_data_seed.sql'i tekrar çalıştırın.
-- =============================================================================
USE pitstop;
SET @N = 3000;

INSERT INTO Technician (technician_id, first_name, last_name, specialty, hourly_rate, hire_date)
VALUES (7001,'Hacim','Motor','Engine',500,'2020-01-01');
INSERT INTO SparePart (part_id, part_code, part_name, category, unit_price, stock_quantity, critical_stock_threshold)
VALUES (7001,'VOL-001','Hacim yag filtresi','Filter',120.00, 1000000, 10);

DROP PROCEDURE IF EXISTS zz_volume;
DELIMITER $$
CREATE PROCEDURE zz_volume(IN p_n INT)
BEGIN
  DECLARE i INT DEFAULT 1;
  DECLARE v_order INT;
  WHILE i <= p_n DO
    START TRANSACTION;
    INSERT INTO Customer (customer_id, first_name, last_name, phone_number, national_id_or_tax_no)
      VALUES (100000+i, CONCAT('Musteri',i), 'Hacim', CONCAT('0599 ', LPAD(i,7,'0')), LPAD(80000000000+i,11,'0'));
    INSERT INTO Vehicle (vehicle_id, customer_id, plate_number, vin_number, brand, model, model_year, fuel_type)
      VALUES (100000+i, 100000+i,
              -- valid plate format (D14): '34' + 1 letter + 4 digits, e.g. 34A0001 .. 34C1000
              CONCAT('34', CHAR(64 + CEIL(i / 1000) USING utf8mb4), LPAD(MOD(i - 1, 1000) + 1, 4, '0')),
              CONCAT('VOLVIN', LPAD(i,11,'0')), 'Fiat','Egea', 2015 + (i MOD 10), 'Diesel');
    INSERT INTO ServiceOrder (vehicle_id, lead_technician_id, order_type, estimated_delivery_date, intake_mileage)
      VALUES (100000+i, 7001, 'Periodic Maintenance', CURDATE() + INTERVAL 1 DAY, 10000 + i);
    SET v_order = LAST_INSERT_ID();
    INSERT INTO OrderLabor (order_id, technician_id, operation_name, operation_category, duration_hours)
      VALUES (v_order, 7001, 'Periyodik bakim', 'Engine', 1.5);
    INSERT INTO OrderPartUsage (order_id, part_id, quantity_used) VALUES (v_order, 7001, 1 + (i MOD 3));
    UPDATE ServiceOrder SET status='In Progress' WHERE order_id=v_order;
    UPDATE ServiceOrder SET status='Testing'     WHERE order_id=v_order;
    UPDATE ServiceOrder SET status='Ready'       WHERE order_id=v_order;
    -- invoice number assigned by trg_invoice_bi (D23)
    INSERT INTO Invoice (order_id, payment_status, payment_method)
      VALUES (v_order, 'Paid', 'Credit Card');
    UPDATE ServiceOrder SET status='Delivered'   WHERE order_id=v_order;
    COMMIT;
    SET i = i + 1;
  END WHILE;
END$$
DELIMITER ;

SET @t0 = NOW(6);
CALL zz_volume(@N);
SELECT @N AS dongu, TIMESTAMPDIFF(MICROSECOND, @t0, NOW(6))/1e6 AS sure_sn;

-- tutarlılık: stok tam olarak kullanılan kadar azaldı mı?
SELECT 1000000 - stock_quantity AS stoktan_dusen,
       (SELECT SUM(quantity_used) FROM OrderPartUsage WHERE part_id=7001) AS kullanilan,
       IF(1000000 - stock_quantity = (SELECT SUM(quantity_used) FROM OrderPartUsage WHERE part_id=7001),'TUTARLI','HATA') AS sonuc
FROM SparePart WHERE part_id=7001;

-- teknisyen 3000 is yapti ama hic biri aktif degil (hepsi Delivered)
SELECT * FROM v_technician_workload WHERE technician_id=7001;

-- D23 / D24: numbers are gap-free and in date order (0 rows expected)
SELECT COUNT(*) AS audit_rows FROM v_invoice_numbering_audit;
SELECT seq_year, last_no, (SELECT COUNT(*) FROM Invoice) AS invoices FROM InvoiceSequence;

-- view süreleri
SET @t0 = NOW(6);
SELECT COUNT(*), SUM(grand_total) FROM v_invoice_summary;
SELECT TIMESTAMPDIFF(MICROSECOND, @t0, NOW(6))/1000 AS v_invoice_summary_ms;
-- invoice of the 1500th volume cycle (vehicle 101500), looked up by its number
SET @inv_no = (SELECT i.invoice_number FROM Invoice i
               JOIN ServiceOrder o ON o.order_id = i.order_id
               WHERE o.vehicle_id = 101500);
SET @t0 = NOW(6);
SELECT * FROM v_invoice_summary WHERE invoice_number = @inv_no;
SELECT TIMESTAMPDIFF(MICROSECOND, @t0, NOW(6))/1000 AS tek_fatura_ms;
EXPLAIN SELECT * FROM v_invoice_summary WHERE invoice_number = @inv_no;
