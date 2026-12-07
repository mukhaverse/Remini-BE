"""Print what the tablet needs to reach this laptop over Wi-Fi (BE-08).

Run it from the project folder, with the laptop on the same Wi-Fi as the tablet:
    python -m scripts.network_info

It finds the laptop's IP on that network and prints the exact lines to use: the .env line for
photo links, the command to start the server, the addresses to try on the tablet, and the
command to run the app. Steps for the whole demo: docs/DEMO.md.
"""

import socket
import sys

from app.config import get_settings
from scripts.seed import PATIENT_ID, PHOTOS

PORT = 8000


def laptop_ip() -> str | None:
    """The IP of the network card the laptop uses to go out, usually the Wi-Fi.

    `ipconfig` also lists Docker's and WSL's own cards (vEthernet, 172.x), which the tablet
    can't reach. Asking for a route to an outside address picks the right one. No packet is
    sent. None when the laptop is on no network.
    """
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        try:
            probe.connect(("192.0.2.1", 9))  # a documentation address: never answered
            ip = probe.getsockname()[0]
        except OSError:
            return None
    if ip.startswith("127.") or ip == "0.0.0.0":
        return None
    return ip


def instructions(ip: str, media_base_url: str) -> str:
    """The lines to use for this IP. media_base_url is the one the server uses now."""
    api_url = f"http://{ip}:{PORT}"
    wanted = f"{api_url}/media"
    if media_base_url.rstrip("/") == wanted:
        env_status = "Already set. Photo links will work on the tablet."
    else:
        env_status = (
            f"Now it is {media_base_url}, so photos would not load on the tablet.\n"
            "   Change it in .env, then restart the server."
        )
    first_photo = PHOTOS[0][0]
    return f"""Laptop IP on this network: {ip}

1. Photo links. In .env:
   MEDIA_BASE_URL={wanted}
   {env_status}

2. Start the server so other devices can reach it (Docker must be running):
   uvicorn app.main:app --host 0.0.0.0 --port {PORT}
   If Windows asks about the firewall, allow Private networks.

3. On the tablet's browser, both must open:
   {api_url}/health
   {wanted}/{first_photo}

4. Run the app on the tablet:
   flutter run --dart-define=API_URL={api_url} --dart-define=TEST_PATIENT_ID={PATIENT_ID}

The IP changes with the network. Run this again on the day of the demo."""


def main() -> int:
    ip = laptop_ip()
    if ip is None:
        print(
            "This laptop is on no network. Connect it to the tablet's Wi-Fi (or a phone "
            "hotspot), then run this again."
        )
        return 1
    print(instructions(ip, get_settings().media_base_url))
    return 0


if __name__ == "__main__":
    sys.exit(main())
