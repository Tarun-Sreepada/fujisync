# fujisync

A Linux, macOS and Windows companion app for the **Fujifilm X-T30 II**: pair over Bluetooth, browse and
download photos over Wi-Fi, shoot remotely with live view, and see your shooting
habits as interactive stats. Runs locally in your browser.

Tested on an X-T30 II with firmware 2.04. The protocol work builds on
[libfuji](https://github.com/petabyt/libfuji) and its notes.

## Features

- **Bluetooth pairing and Wi-Fi wake-up.** The app pairs once, then wakes the camera's
  Wi-Fi and joins it on demand. Your normal network keeps the default route.
- **Thumbnail-first library.** Sync fetches only thumbnails. Pick photos to download
  as full-resolution JPEGs. A local SQLite index tracks what's already on disk.
- **Live view and remote shooting.** The camera's live feed shows in the browser. The
  shutter uses the camera's autofocus, and a configurable review overlay shows each shot.
  Exposure compensation can be stepped from the app. In P/A/S modes aperture and shutter
  can be stepped too. Auto mode locks them.
- **Shooting stats.** Built with pandas, numpy and scipy, charted with plotly:
  - your most-used film-simulation "recipes" (grain, Color Chrome, DR, white balance)
  - lens, focal length, aperture, shutter, ISO and time-of-day distributions
  - a smoothed focal-length density
  - rank correlations showing how you trade ISO, shutter and aperture

  Export them as a seaborn PNG or a self-contained HTML page.
- **Read-only by design.** The app never deletes, uploads or changes camera settings.
  The only writes are the per-session handshake values Fuji's own app sends, plus the
  shutter and exposure steps you trigger. Over USB, each live-view frame is released after
  it's read (a DeleteObject on the camera's live-view buffer, never on a photo), as Fujifilm's
  own X Webcam does.

Wireless transfer only gives JPEGs. That's the camera's limit, and RAF files need USB.

## Quick start

Requires Python 3.14 and [uv](https://docs.astral.sh/uv/). The OS is detected at runtime
and the camera's Wi-Fi is joined with the OS's own tools:

| OS | Bluetooth | Wi-Fi join | Notes |
|---|---|---|---|
| Linux | BlueZ | NetworkManager (`nmcli`) | Keeps your normal network as the default route. |
| macOS | CoreBluetooth | `networksetup` | Allow Bluetooth for your terminal in System Settings > Privacy & Security. The Mac leaves its normal Wi-Fi while joined; the Wi-Fi service goes back to DHCP on exit. |
| Windows | WinRT | `netsh` + PowerShell | Turn on Location services and allow desktop apps to use them (Windows needs this for Wi-Fi commands). If the camera gives no address, run from an Administrator shell so a static IP can be set; the adapter goes back to DHCP on exit. |

Pairings are per-OS: macOS identifies the camera by a CoreBluetooth UUID, not its MAC
address, so run `fujisync pair` again on each machine.

```sh
uv sync
uv run fujisync pair    # camera: MENU > Network/USB Setting > Bluetooth Settings > Pairing Registration
uv run fujisync app     # opens http://127.0.0.1:8765
```

Other commands:

```sh
uv run fujisync sync                  # cache thumbnails of everything on the card
uv run fujisync download [KEYS...]    # download selected (or all new) photos
uv run fujisync stats --png --html    # print stats and export them
uv run fujisync webcam [--usb] [--mirror]  # live view as a virtual webcam (macOS: install OBS, start its virtual camera once)
uv run fujisync app --usb             # web app with live view over the cable instead of Wi-Fi
```

### USB live view (macOS)

Set the camera's Connection Mode to **X WEBCAM**, plug in the cable, then use `--usb` with
`webcam` or `app`. Live view runs at about 30 fps at up to 1024×768 (`--size 1024|640|320`,
`--quality fine|basic`; the web app has the same choices plus a battery readout). In this mode
the camera doesn't offer shutter, aperture, exposure compensation, ISO, film simulation or white
balance over USB, so those controls stay Wi-Fi only.

```sh
uv run fujisync --help
```

## Configuration

Every setting can be overridden with an environment variable. The equivalent CLI flags
win when both are given.

| Variable | Default |
|---|---|
| `FUJISYNC_HOST` / `--host` | `127.0.0.1` |
| `FUJISYNC_PORT` / `--port` | `8765` |
| `FUJISYNC_PHOTO_DIR` | `~/Pictures/X-T30II` |
| `FUJISYNC_DATA_DIR` | `~/.local/share/fujisync` (library, thumbnails, exports) |
| `FUJISYNC_CACHE_DIR` | `~/.cache/fujisync` (camera thumbnail cache) |
| `FUJISYNC_CONFIG_DIR` | `~/.config/fujisync` (saved pairing) |

The app has no login. If you bind it to anything other than localhost, anyone who can
reach the port can control the camera and read your photos. Put it behind a VPN or an
authenticating reverse proxy.

## Layout

| Path | Contents |
|---|---|
| `src/fujisync/config.py` | Paths, ports, defaults |
| `src/fujisync/cli.py` | `fujisync` subcommands |
| `src/fujisync/actions.py` | Wake → join → connect workflows shared by the CLI and the web app |
| `src/fujisync/camera/` | PTP/IP: `codes`, `protocol` (wire format), `session`, `liveview`, `exposure`, `catalog` (thumbnail cache), `transfer` |
| `src/fujisync/bluetooth/` | `uuids`, `scan`, `pairing`, `wifi` (wake + join), `store` (saved pairing) |
| `src/fujisync/metadata/` | EXIF and Fuji MakerNote reader: `tiff`, `tags`, `exif` |
| `src/fujisync/library/` | `db` (SQLite), `indexer`, `frame` (pandas DataFrame) |
| `src/fujisync/stats/` | `summary`, `analysis` (scipy), `charts` (plotly), `export` (seaborn / HTML) |
| `src/fujisync/web/` | `server`, `routes` (URL table), `views`, `jobs`, `live`, `static/` (one JS module per tab) |
| `tests/` | `mock_camera.py` (a fake camera on localhost) and a test file per layer |

## Tests

```sh
uv run pytest
```

The suite runs against a fake camera that speaks the same protocol, so no hardware is needed.

## Protocol notes (X-T30 II, firmware 2.04)

- **Pairing.** The camera saves a new pairing only once the client subscribes to the
  `GEOTAG_UPDATE` characteristic after writing the token. Once paired, it refuses the
  token on reconnect but lets the paired client in.
- **Wi-Fi join.** The camera's access point never answers DHCP, so the app joins with a
  static `192.168.0.100/24`.
- **Remote-mode quirk.** In remote mode, setting `DF22` (GetObjectVersion) never gets
  a reply.
- **Step commands.** `StepShutterSpeed`, `StepFNumber` and `StepExposureBias` take a
  direction flag: `1` is up and `0` is down, one 1/3-stop click each.
