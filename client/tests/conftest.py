import sys
from pathlib import Path

# Appended, not prepended: client/app.py must not shadow the API's `app` package
# when api/tests and client/tests run in one pytest session.
sys.path.append(str(Path(__file__).resolve().parents[1]))
