"""User choices saved from the web app, in ~/.config/fujisync/settings.json."""
import json

from fujisync import config


def load():
    try:
        return json.loads(config.SETTINGS_FILE.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def save(values):
    config.SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
    config.SETTINGS_FILE.write_text(json.dumps({**load(), **values}, indent=2))


def client_name():
    """The name the camera shows for this device."""
    return load().get("client_name") or config.CLIENT_NAME


def set_client_name(name):
    name = (name or "").strip()
    if not name or len(name) > config.CLIENT_NAME_MAX or not name.isprintable():
        raise ValueError(f"Name must be 1-{config.CLIENT_NAME_MAX} printable characters")
    save({"client_name": name})
    return name
