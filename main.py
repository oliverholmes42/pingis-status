import os
import json
import threading
import webbrowser
import subprocess
import sys
import requests
from bs4 import BeautifulSoup
from urllib.parse import urlparse
from PIL import Image, ImageDraw
import pystray

APP_NAME = "Pingisstatus"

def get_config_path(app_name: str) -> str:
    appdata = os.environ.get("APPDATA") or os.path.expanduser("~")
    folder = os.path.join(appdata, app_name)
    os.makedirs(folder, exist_ok=True)
    return os.path.join(folder, f"{app_name}.json")


CONFIG_PATH = get_config_path(APP_NAME)

DEFAULT_CONFIG = {
    "POLL_URL": "http://192.168.8.9:3000/",
    "OCCUPIED_FILE": "one.jpg",
    "AVAILABLE_FILE": "two.jpg",
    "POLL_FREQ_SECONDS": 5,
    "REQUEST_TIMEOUT": 3
}

cfg_lock = threading.Lock()
cfg = DEFAULT_CONFIG.copy()


def load_config():
    global cfg

    if not os.path.exists(CONFIG_PATH):
        save_config(DEFAULT_CONFIG)
        cfg = DEFAULT_CONFIG.copy()
        return

    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)

    merged = DEFAULT_CONFIG.copy()
    merged.update({k: v for k, v in data.items() if k in DEFAULT_CONFIG})
    cfg = merged


def save_config(data):
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def open_config_in_editor():
    if sys.platform.startswith("win"):
        subprocess.Popen(["notepad.exe", CONFIG_PATH])
    elif sys.platform == "darwin":
        subprocess.Popen(["open", CONFIG_PATH])
    else:
        subprocess.Popen(["xdg-open", CONFIG_PATH])


def filename_from_src(src: str) -> str:
    path = urlparse(src).path
    return path.rstrip("/").split("/")[-1].lower()


def get_status(html: str, occupied_file: str, available_file: str) -> str:
    soup = BeautifulSoup(html, "html.parser")

    for img in soup.find_all("img"):
        src = img.get("src", "") or ""
        fn = filename_from_src(src)

        if fn == occupied_file.lower():
            return "UPPTAGET"

        if fn == available_file.lower():
            return "LEDIGT"

    return "UNKNOWN"


def make_racket_icon(status_text: str, color_rgb: tuple[int, int, int], size: int = 64) -> Image.Image:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    d.ellipse((4, 2, 52, 50), fill=color_rgb + (255,), outline=(30, 30, 30, 255), width=2)

    d.line([(40, 38), (62, 60)], fill=(70, 40, 20, 255), width=10)
    d.line([(40, 38), (62, 60)], fill=(40, 20, 10, 255), width=3)

    d.ellipse((48, 6, 60, 18), fill=(245, 245, 245, 255), outline=(80, 80, 80, 255), width=1)

    return img


def poll_loop(icon: pystray.Icon, stop_event: threading.Event, icons: dict[str, Image.Image]):
    while not stop_event.is_set():

        with cfg_lock:
            poll_url = cfg["POLL_URL"]
            occupied = cfg["OCCUPIED_FILE"]
            available = cfg["AVAILABLE_FILE"]
            freq = cfg["POLL_FREQ_SECONDS"]
            timeout = cfg["REQUEST_TIMEOUT"]

        try:
            r = requests.get(poll_url, timeout=timeout)
            r.raise_for_status()

            status = get_status(r.text, occupied, available)

            if status in icons:
                icon.icon = icons[status]

            icon.title = f"{APP_NAME}: {status}"

        except Exception:
            icon.title = f"{APP_NAME}: ERROR"

        stop_event.wait(freq)


def main():

    load_config()

    stop_event = threading.Event()

    icons = {
        "LEDIGT": make_racket_icon("LEDIGT", (0, 170, 0)),
        "UPPTAGET": make_racket_icon("UPPTAGET", (200, 0, 0)),
        "UNKNOWN": make_racket_icon("OKÄND", (120, 120, 120)),
    }

    def on_open_page(icon, item):
        with cfg_lock:
            webbrowser.open(cfg["POLL_URL"])

    def on_edit_settings(icon, item):
        if not os.path.exists(CONFIG_PATH):
            save_config(DEFAULT_CONFIG)

        open_config_in_editor()

    def on_reload_settings(icon, item):
        with cfg_lock:
            load_config()

        icon.title = f"{APP_NAME}: reloaded"

    def on_quit(icon, item):
        stop_event.set()
        icon.stop()

    menu = pystray.Menu(
        pystray.MenuItem("Open page", on_open_page),
        pystray.MenuItem("Settings…", on_edit_settings),
        pystray.MenuItem("Reload settings", on_reload_settings),
        pystray.MenuItem("Quit", on_quit),
    )

    icon = pystray.Icon(APP_NAME, icons["UNKNOWN"], f"{APP_NAME}: UNKNOWN", menu)

    t = threading.Thread(target=poll_loop, args=(icon, stop_event, icons), daemon=True)
    t.start()

    icon.run()


if __name__ == "__main__":
    main()