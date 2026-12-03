#!/bin/bash
# Runs once on the first start of the container (docker-entrypoint.sh, initdb stage).
# Loads Onur's SQL files, mounted read-only at /pitstop-sql, as UTF-8.
# Without --default-character-set the container's client reads them as latin1
# and Turkish letters (ı, ş, İ) are stored double-encoded.
# Uses the plain mysql client over the init server's socket, so it works whether
# the entrypoint sources or executes this file.
set -euo pipefail
for f in 01_schema_ddl.sql 02_data_seed.sql; do
    echo "PitStop: loading $f"
    mysql --protocol=socket -uroot -p"${MYSQL_ROOT_PASSWORD}" \
          --default-character-set=utf8mb4 pitstop < "/pitstop-sql/$f"
done
echo "PitStop: data loaded"
