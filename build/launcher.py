import os
import socket
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

BASE_URL = "http://192.168.100.2:8501"
HEALTH_URL = "http://127.0.0.1:8501/_stcore/health"
PORT = 8501


def health_ok() -> bool:
    try:
        with urllib.request.urlopen(HEALTH_URL, timeout=1) as response:
            return response.status == 200
    except OSError:
        return False


def port_open() -> bool:
    try:
        with socket.create_connection(("127.0.0.1", PORT), timeout=1):
            return True
    except OSError:
        return False


def open_when_ready() -> None:
    for _ in range(120):
        if health_ok():
            webbrowser.open(BASE_URL)
            return
        time.sleep(1)


if getattr(sys, "frozen", False):
    base_dir = Path(sys.executable).resolve().parent
else:
    base_dir = Path(__file__).resolve().parent.parent

os.environ["VYNOX_BASE_DIR"] = str(base_dir)
os.chdir(base_dir)

if port_open():
    for _ in range(6):
        if health_ok():
            webbrowser.open(BASE_URL)
            print(f"Já existe uma instância em execução em {BASE_URL}")
            sys.exit(0)
        time.sleep(0.5)
    print(f"A porta {PORT} está em uso por outro programa. Feche-o e tente novamente.")
    sys.exit(1)

if getattr(sys, "frozen", False):
    app_path = Path(sys._MEIPASS) / "app.py"
else:
    app_path = base_dir / "app.py"

threading.Thread(target=open_when_ready, daemon=True).start()

sys.argv = [
    "streamlit",
    "run",
    str(app_path),
    "--server.address=0.0.0.0",
    f"--server.port={PORT}",
    "--server.headless=true",
    "--global.developmentMode=false",
    "--browser.gatherUsageStats=false",
    "--server.maxUploadSize=200",
]

from streamlit.web import cli as stcli

sys.exit(stcli.main())