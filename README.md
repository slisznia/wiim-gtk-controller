# WiiM GTK Controller

<img src="ui-example.png" alt="WiiM GTK Controller interface" align="right">


A lightweight, always-on-top desktop controller for WiiM audio devices on Linux. Built with Python 3 and GTK 3, it communicates directly with the WiiM local HTTPS API over your LAN. It was developed and tested with a WiiM Amp and Xubuntu (XFCE).

Control your music without reaching for your phone or keeping the WiiM Home app open. The controller does not relay audio: the WiiM streams music itself.

## Features

- Compact, always-on-top window with volume slider and volume up/down buttons.
- Context-sensitive Play/Pause and Mute/Unmute buttons, plus Next Track.
- Current artist and track in the window title; detailed metadata in the slider tooltip when available.
- Internet radio picker in a separate, resizable window, with a curated list of Polish stations.
- Friendly station names in the title when the stream matches the station configuration.
- Power-off button (behavior depends on device firmware).
- Automatic status refresh every three seconds.
- Command-line actions for scripts and optional global keyboard shortcuts.
- Unified JSON configuration for the WiiM address, audio, interface and radio stations.

## Installation

On Xubuntu, Ubuntu or Debian-based distributions:

```bash
sudo apt install git python3 python3-gi gir1.2-gtk-3.0
```

Clone the repository:

```bash
git clone https://github.com/slisznia/wiim-gtk-controller.git
cd wiim-gtk-controller
chmod +x wiim-control.py
cp config.example.json config.json
```

No pip packages, virtual environment or web server are required.

## Usage

Make sure your WiiM is configured and reachable on your local network. Find its IP address in the WiiM Home app or your router's DHCP client list.

```bash
./wiim-control.py --ip 192.168.1.100
```

Replace the example address with your device's IP. Set `wiim.ip` in `config.json` to your device address, or override it with `--ip`. The built-in fallback is `192.168.8.193`. A DHCP reservation is recommended to keep the address stable.

```bash
./wiim-control.py --help
```

Start music using Spotify Connect, the WiiM Home app or the controller's internet radio picker. The controller automatically updates its playback controls and available metadata. It does not browse Spotify or YouTube Music catalogs.

### Internet radio

Click the wireless/antenna icon to open the radio station list. Select a station to start playback and close the picker. Press Escape to dismiss it without changing playback.

The `radio_stations` section in `config.json` contains a selection of Polish stations, including Polskie Radio, RMF FM, Radio ZET, Radio 357 and Radio Nowy Świat. Each station maps to a direct stream URL (HTTP or HTTPS), without a radio aggregator API.

```json
{
    "radio_stations": {
        "Polskie Radio – Jedynka": "https://stream11.polskieradio.pl/pr1/pr1.sdp/playlist.m3u8"
    }
}
```

Edit the JSON file to add or remove stations. The list is reloaded and sorted alphabetically whenever the picker is reopened. Keep the default file next to the Python script, or specify another file:

```bash
./wiim-control.py --ip 192.168.1.100 --config ~/my-config.json
```

Stream availability can change, and some stations may have regional restrictions. Not every included URL has been independently playback-tested.

### Command-line controls

Use `--action` to execute a command without opening the GUI. For example:

```bash
./wiim-control.py --ip 192.168.1.100 --action volume-up
./wiim-control.py --ip 192.168.1.100 --action play-pause
```

| Action | Description |
| --- | --- |
| `volume-up` | Increase volume |
| `volume-down` | Decrease volume |
| `mute` | Toggle mute |
| `play-pause` | Toggle playback |
| `pause` | Pause playback |
| `resume` | Resume playback |
| `next` | Next track |
| `previous` | Previous track |
| `poweroff` | Send the device shutdown command |

Track controls depend on the active music source. The shutdown command (`setShutdown:0`) may enter standby or shut the device down depending on firmware; it does not disconnect AC power.

### Optional XFCE keyboard shortcuts

Open **Settings → Keyboard → Application Shortcuts**, add a command such as:

```bash
/home/YOUR_USERNAME/wiim-gtk-controller/wiim-control.py --ip 192.168.1.100 --action volume-up
```

Assign a shortcut such as Ctrl + Volume Up. Use modified multimedia keys to avoid replacing your computer's existing volume and playback controls. The GUI does not need to be running for these commands to work.

### Optional desktop launcher

Create `WiiM.desktop` in your desktop directory with the following contents (adjust the absolute path and IP):

```ini
[Desktop Entry]
Type=Application
Name=WiiM Controller
Comment=Control WiiM audio over the local network
Exec=/home/YOUR_USERNAME/wiim-gtk-controller/wiim-control.py --ip 192.168.1.100
Icon=multimedia-volume-control
Terminal=false
Categories=AudioVideo;Audio;
```

Make the launcher executable and mark it trusted if your desktop requests it.

## Configuration

Copy `config.example.json` to `config.json` and edit it. The local file is ignored by Git. By default the application looks next to the script; `--config` selects another file. `--ip` overrides the JSON address. Missing general settings use built-in defaults; a missing default file permits basic controls but radio requires a configuration file.

| Setting | Default |
| --- | --- |
| `wiim.ip` | `192.168.8.193` |
| `wiim.timeout` | 2 seconds |
| `wiim.refresh_interval` | 3 seconds |
| `audio.volume_step` | 5 percentage points |
| `audio.max_volume` | 50% |
| `interface.always_on_top` | true |
| `interface.radio_window_width` | 340 pixels |
| `interface.radio_window_height` | 420 pixels |
| `radio_stations` | Station name to stream URL mapping |

General settings are loaded at startup. Station changes are read again when the picker opens and when matching metadata. The old `--radio-file` option has been replaced by `--config`.

The volume limit applies to controller operations; it is not a hardware protection limit or a system-wide cap on other WiiM control apps.

## Technical notes

The controller uses the WiiM local HTTPS API (`/httpapi.asp?command=...`) for playback, volume, status and metadata. Radio streams are passed directly to the device. No cloud account or API key is needed for the controller itself; streaming services may require their own accounts or subscriptions.

TLS certificate verification is disabled to accommodate the device's local HTTPS certificate. Use this controller only on a trusted local network. Do not expose the device API to the internet.

API reference: [WiiM HTTP API documentation](https://www.wiimhome.com/pdf/HTTP%20API%20for%20WiiM%20Products.pdf).

## Troubleshooting

- **WiiM unavailable:** Check the IP address, power and network connectivity. Test the API with `curl -sk 'https://192.168.1.100/httpapi.asp?command=getPlayerStatus'` (replace the IP).
- **No station list:** Check that `config.json` exists and its `radio_stations` section contains valid station names and URLs.
- **Station does not play:** Check whether the direct stream is still available and supported by your WiiM firmware.
- **Missing track metadata:** Some sources provide limited metadata; the title falls back to the device address or a generic radio label where applicable.
- **Window briefly freezes:** Network requests are synchronous and can block the interface briefly if the device is unreachable.

## Project files

| File | Purpose |
| --- | --- |
| `wiim-control.py` | GTK application and command-line controller |
| `config.example.json` | Version-controlled configuration template and station list |
| `config.json` | Local configuration (not tracked by Git) |

This is an independent project and is not affiliated with WiiM.
