"""Runs as soon as インストール.exe starts. That is python.org's own pythonw.exe under another name, so its signature holds, and Smart App Control in Windows lets it run. It hands over to setup.py."""
import ctypes, os, subprocess, sys
HERE = os.path.dirname(sys.executable); S = os.path.join(HERE, "app", "viewer", ".venv", "Scripts", "pythonw.exe")
try: subprocess.Popen([S, "-X", "utf8", os.path.join(HERE, "app", "setup.py")], cwd=HERE)
except OSError as e: ctypes.windll.user32.MessageBoxW(None, f"インストーラーを開けませんでした。zipをすべて展開してから開いてください。\n{e.strerror}", "電脳余師", 0x10010)
os._exit(0)
