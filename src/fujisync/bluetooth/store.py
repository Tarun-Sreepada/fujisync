"""The saved pairing (address + token) in ~/.config/fujisync/camera.json."""
import json
from dataclasses import asdict, dataclass

from fujisync.config import PAIRING_FILE


@dataclass
class Pairing:
    address: str
    token: str
    name: str = ""
    firmware: str = ""


def load():
    try:
        return Pairing(**json.loads(PAIRING_FILE.read_text()))
    except (FileNotFoundError, json.JSONDecodeError, TypeError):
        return None


def save(pairing):
    PAIRING_FILE.parent.mkdir(parents=True, exist_ok=True)
    PAIRING_FILE.write_text(json.dumps(asdict(pairing), indent=2))


def require():
    p = load()
    if not p:
        raise SystemExit("Not paired yet. Run: fujisync pair")
    return p
