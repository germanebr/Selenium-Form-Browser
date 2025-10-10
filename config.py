# config.py
import os
import sys
from pathlib import Path

try:
    from dotenv import load_dotenv
except Exception:
    load_dotenv = None  # fallback if python-dotenv isn't installed

def _load_env():
    """
    Load environment variables from a .env file in this order:
      1) path pointed by BROWSER_ENV_FILE (if set)
      2) ./browser.env next to the running EXE (current working dir)
      3) bundled browser.env inside the app (sys._MEIPASS or this file's folder)
    """
    # Where bundled files live (works for both --onedir and --onefile)
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))

    candidates = []
    override = os.getenv("BROWSER_ENV_FILE")
    if override:
        candidates.append(Path(override))
    candidates.append(Path.cwd() / "browser.env")   # sidecar file next to the EXE
    candidates.append(base / "browser.env")         # bundled by PyInstaller

    for p in candidates:
        if p and p.exists():
            if load_dotenv:
                # override=False keeps OS env vars if already set
                load_dotenv(p, override=False)
            else:
                # minimal manual loader
                for line in p.read_text(encoding="utf-8").splitlines():
                    line = line.strip()
                    if not line or line.startswith("#") or "=" not in line:
                        continue
                    k, v = line.split("=", 1)
                    os.environ.setdefault(k.strip(), v.strip())
            # handy for debugging
            os.environ["BROWSER_ENV_PATH"] = str(p)
            break

# Load env before reading os.getenv
_load_env()

def _find_chromedriver_sidecar() -> str | None:
    """
    Only accept a chromedriver that sits next to the EXE (sidecar).
    Windows: chromedriver.exe
    macOS/Linux: chromedriver
    """
    exe_dir = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path.cwd()
    for name in ("chromedriver.exe", "chromedriver"):
        p = exe_dir / name
        if p.is_file():
            return str(p)
    return None

class Config:
    # Base for bundled assets (chromedriver, etc.)
    _BASE = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))

    # Paths
    SELENIUM_DRIVER_PATH = _find_chromedriver_sidecar()

    # GCP / app settings (now populated from the loaded env)
    GOOGLE_APPLICATION_CREDENTIALS = os.getenv("GOOGLE_APPLICATION_CREDENTIALS")
    GOOGLE_PROJECT_ID = os.getenv("GOOGLE_PROJECT_ID")

    SELENIUM_DRIVER_URL = os.getenv("SELENIUM_DRIVER_URL")
    SELENIUM_USERNAME = os.getenv("SELENIUM_USERNAME")
    SELENIUM_PASSWORD = os.getenv("SELENIUM_PASSWORD")
