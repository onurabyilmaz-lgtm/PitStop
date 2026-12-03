def test_seed_turkish_names_are_stored_as_utf8(reset_db, sql):
    """The seed must reach MySQL as UTF-8 (a latin1 client double-encodes İ, ş, ı)."""
    row = sql("SELECT first_name, last_name FROM Technician WHERE technician_id = 1")[0]
    assert row["last_name"] == "Sarıgül"
    assert sql("SELECT first_name FROM Technician WHERE technician_id = 6")[0]["first_name"] == "İsmail"
