# fujisync

A free companion app for the **Fujifilm X-T30 II**. It runs on your computer and opens in
your web browser.

With it you can:

- **Copy photos to your computer**, wirelessly or with a USB cable (the cable also gets RAW files).
- **See what the camera sees** live in your browser, and take pictures from there.
- **Use the camera as a webcam** in FaceTime, Zoom, Meet and other video apps (Mac).
- **See your shooting habits**: favourite film simulations, lenses, settings and times of day.

It works on Mac, Windows and Linux. It never deletes your photos or changes your camera's
settings.

Tested with an X-T30 II on firmware 2.04.

---

## 1. Install

You need two free tools, installed once:

1. **Python 3.14**: get it from [python.org](https://www.python.org/downloads/).
2. **uv**: follow the one-line install at [docs.astral.sh/uv](https://docs.astral.sh/uv/getting-started/installation/).

Then download fujisync, open a terminal in its folder, and run:

```sh
uv sync
```

## 2. Open the app

```sh
uv run fujisync app
```

Your browser opens the app. Leave the terminal window open while you use it; close it (or
press **Ctrl+C**) to quit.

## 3. Pair your camera (once)

1. On the camera: **MENU > Network/USB Setting > Bluetooth Settings > Pairing Registration**.
2. In the app's **Camera** tab, click **Pair** and leave the camera on that screen until it
   finishes.

(Or, from the terminal: `uv run fujisync pair`.) Using more than one computer? Pair each one
separately.

**Mac:** if it can't find the camera, allow Bluetooth for your terminal app in
**System Settings > Privacy & Security > Bluetooth**.
**Windows:** turn on **Location services** and allow desktop apps to use them. Windows
needs this for Wi-Fi.

## Using the app

The app has four tabs:

| Tab | What it does |
|---|---|
| **Camera** | Pair the camera, connect, and pull in thumbnails of everything on the card. |
| **Live** | Watch the camera's view live, take pictures, and change film simulation, shutter speed, aperture, ISO, exposure compensation and white balance (over Wi-Fi). What you change stays set on the camera. |
| **Library** | Pick the photos you want and download them at full size. |
| **Stats** | Charts of how you shoot. |

Before connecting, turn the camera on and leave it on its normal shooting screen. The app
wakes the camera over Bluetooth and joins its Wi-Fi by itself (about 20 seconds). While
connected, your computer may leave your normal Wi-Fi network. It goes back when you're done.

**A setting won't change?** The camera ignores the app for anything it is choosing itself (shown
as "Auto" in the menu). Move the mode lever off **AUTO**, then:

- **Shutter speed:** turn the shutter dial from A to **T**, or to a speed.
- **Aperture:** turn the lens's aperture ring off A. For a lens without a ring, set **APERTURE
  SETTING** to **MANUAL** in the camera's BUTTON/DIAL SETTING menu.
- **Exposure compensation:** turn that dial to **C**.

---

## Using a USB cable (Mac)

A cable is faster than Wi-Fi, needs no Bluetooth, and is the only way to copy **RAW (.RAF)**
files. What you can do depends on the camera's **Connection Mode** (the USB setting in the
camera's **Network/USB Setting** menu):

| To... | Set Connection Mode to | Then run |
|---|---|---|
| Copy photos (JPEG and RAW) | plain **USB** (card reader) mode | `uv run fujisync app` and use the Camera and Library tabs |
| Use the camera as a webcam | **X WEBCAM** | `uv run fujisync webcam` |
| Watch live view in the browser | **X WEBCAM** | `uv run fujisync app` and use the Live tab |

fujisync uses the cable whenever it finds the camera on it, and Wi-Fi otherwise. To force one,
add `--usb` or `--wifi`.

Always **turn the camera off and on again after changing Connection Mode**, with the
cable plugged in.

### Webcam setup (once)

fujisync sends the picture to a "virtual camera" that video apps can pick. It uses the free
[OBS Studio](https://obsproject.com/) for that:

1. Install OBS, open it, click **Start Virtual Camera**, then quit OBS.
2. Approve it in **System Settings > General > Login Items & Extensions > Camera Extensions**.
3. Run `uv run fujisync webcam`, then pick **OBS Virtual Camera** in your video app.

The webcam runs at about 30 frames per second at up to 1024×768. Optional extras:
`--mirror` flips the picture, and `--size 640` or `--size 320` with `--quality basic`
use less bandwidth.

**Over USB, live view has no shutter button or shooting settings.** In X WEBCAM mode the camera
doesn't let a computer change those settings. Use the dials on the camera, or use Wi-Fi
instead. The Live tab shows the picture size, quality and battery level instead.

---

## Troubleshooting

| Problem | Try this |
|---|---|
| The camera only shows a **charging** symbol when plugged in | Unplug it, turn the camera on, *then* plug it in. In the camera menu, turn **USB Power Supply / Charging** off. On a Mac, check **System Settings > Privacy & Security > Allow accessories to connect**. |
| The webcam doesn't show up in video apps | Approve **OBS Virtual Camera** under Camera Extensions (see Webcam setup). Restart the Mac if it still doesn't appear. |
| "Camera is busy" or nothing works over USB | Quit other camera apps (Image Capture, Photos, Fujifilm X Webcam), then turn the camera off and on. |
| "The camera is in X WEBCAM mode" when copying photos | Switch Connection Mode to plain USB mode and restart the camera. |
| Can't connect over Wi-Fi | Make sure the camera is on and paired, and on its normal shooting screen, not in a menu. |

---

## Command line (optional)

Everything in the app can also be done from the terminal:

```sh
uv run fujisync sync                  # fetch thumbnails of everything on the card
uv run fujisync download              # download every photo you don't have yet
uv run fujisync list                  # list what's on the card
uv run fujisync stats --png --html    # print your stats and save them as an image and a web page
uv run fujisync --help                # all commands and options
```

Photos are saved to `~/Pictures/X-T30II`.

## Settings

You can change these with environment variables. The matching command-line options, where
there is one, take priority.

| Setting | Default |
|---|---|
| `FUJISYNC_PHOTO_DIR`: where photos are saved | `~/Pictures/X-T30II` |
| `FUJISYNC_PORT` / `--port`: the app's port | `8765` |
| `FUJISYNC_HOST` / `--host`: who can reach the app | `127.0.0.1` (only this computer) |
| `FUJISYNC_DATA_DIR`: library, thumbnails and exports | `~/.local/share/fujisync` |
| `FUJISYNC_CACHE_DIR`: camera thumbnail cache | `~/.cache/fujisync` |
| `FUJISYNC_CONFIG_DIR`: saved pairing | `~/.config/fujisync` |

The app has no password. Keep `--host` at its default unless you know what you're doing:
anyone who can reach it could control your camera and see your photos.

---

## For developers

```sh
uv run pytest   # runs against a fake camera, no hardware needed
```

| Path | Contents |
|---|---|
| `src/fujisync/cli.py` | The `fujisync` commands |
| `src/fujisync/actions.py` | Connect workflows shared by the CLI and the web app (Wi-Fi or USB) |
| `src/fujisync/camera/` | PTP/IP over Wi-Fi (`session`, `protocol`, `liveview`, `exposure`, `transfer`), PTP over USB (`usb`) |
| `src/fujisync/bluetooth/` | Pairing, Wi-Fi wake-up, and joining the camera's network on each OS (`join/`) |
| `src/fujisync/metadata/` | EXIF and Fuji MakerNote reader |
| `src/fujisync/library/` | SQLite index of downloaded photos, as a pandas DataFrame |
| `src/fujisync/stats/` | Analysis (scipy) and charts (plotly, seaborn) |
| `src/fujisync/web/` | HTTP server, routes, live view sessions (`live`, `usblive`), `static/` front end (built on the design system in `static/style/`) |
| `src/fujisync/webcam.py` | Virtual webcam (pyvirtualcam) |

The protocol work builds on [libfuji](https://github.com/petabyt/libfuji).

### Protocol notes (X-T30 II, firmware 2.04)

- **Pairing.** The camera saves a pairing only after the client subscribes to
  `GEOTAG_UPDATE` once it has written the token.
- **Wi-Fi join.** The camera's access point often doesn't answer DHCP. macOS and Windows try
  DHCP first, then fall back to a random static address; Linux always uses one, checked for
  conflicts.
- **Remote mode.** Setting `DF22` (GetObjectVersion) never gets a reply.
- **Settings menus (remote mode).** `0x902B` lists the settings and the values each one takes.
  Film simulation `D001`, white balance `5005`, ISO `D02A` (top bit = Auto, up to that value) and
  exposure compensation `5010` are written with SetDevicePropValue. Shutter speed is read from
  `D240` (top bit = 1/x s, low bits x 1000; all ones = the camera is choosing).
- **Photo preview (remote mode).** After InitiateCapture, poll `0x9022`: it's empty, or still the
  previous photo, until the new 640x480 JPEG is ready (about 1.7 s).
- **Step commands.** `StepShutterSpeed`, `StepFNumber` and `StepExposureBias` take a direction
  flag (`1` up, `0` down), one 1/3-stop click each.
- **USB live view (X WEBCAM mode).** Set PriorityMode `D207` = 2, then InitiateOpenCapture.
  After that, GetObject on `0x80000001` returns each frame; DeleteObject on that same handle
  releases it so the camera makes the next one (that handle is the live-view buffer, never a
  photo). Frame size is `D174` (1 = 1024, 2 = 640, 3 = 320) and quality is `D173`
  (1 = fine, 3 = basic). Battery is `D36B`. In this mode the camera refuses all exposure,
  film simulation and white balance properties.
- **USB photos (plain USB mode).** GetObjectHandles lists the card; folders are skipped.
  The file mode reports real sizes, so the Wi-Fi `D227` switch isn't needed.
- **macOS USB.** ImageCaptureCore delivers replies only on the main thread, so the web app
  runs its server in the background and queues camera calls to the main thread.
