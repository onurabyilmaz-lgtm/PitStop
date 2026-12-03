"""Start the Streamlit client from any working directory (Streamlit reads .streamlit/ from the CWD)."""
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
os.chdir(HERE)
sys.exit(subprocess.call([sys.executable, "-m", "streamlit", "run", "app.py",
                          "--server.port", os.environ.get("PORT", "8501"), "--server.headless", "true", *sys.argv[1:]]))
