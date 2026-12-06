#!/usr/bin/python3
import argparse
import json
import ssl
import urllib.request
from urllib.parse import quote, urlsplit, unquote
from pathlib import Path
import unicodedata
import sys

parser = argparse.ArgumentParser(description='WiiM desktop controller')
parser.add_argument('--ip', default='192.168.8.193', help='WiiM IP address (default: %(default)s)')
parser.add_argument('--radio-file', type=Path, default=Path(__file__).resolve().with_name('radio-stations.json'), help='Radio station JSON file (default: next to script)')
parser.add_argument('--action', choices=['volume-up', 'volume-down', 'mute', 'play-pause', 'next', 'previous', 'pause', 'resume', 'poweroff'], help='Execute an action and exit without opening the GUI')
args = parser.parse_args()
WIIM_IP = args.ip
VOLUME_STEP = 5
MAX_VOLUME = 50
ssl_context = ssl._create_unverified_context()


def api(command):
    # Encode the command as one query value, including any nested URL parameters.
    encoded = quote(command, safe=':/')
    url = f'https://{WIIM_IP}/httpapi.asp?command={encoded}'
    with urllib.request.urlopen(url, context=ssl_context, timeout=2) as response:
        return response.read().decode()


def run_action(action):
    if action == 'poweroff':
        result = api('setShutdown:0')
        if result.strip().upper() != 'OK':
            raise RuntimeError(f'Unexpected WiiM response: {result}')
        return
    if action in ('volume-up', 'volume-down', 'mute', 'play-pause'):
        state = json.loads(api('getPlayerStatus'))
        if action in ('volume-up', 'volume-down'):
            volume = int(state['vol'])
            delta = VOLUME_STEP if action == 'volume-up' else -VOLUME_STEP
            target = max(0, min(MAX_VOLUME, volume + delta))
            if action == 'volume-up' and volume >= MAX_VOLUME:
                return
            command = f'vol:{target}'
        elif action == 'mute':
            command = f"mute:{1 - int(state.get('mute', 0))}"
        else:
            command = 'pause' if state.get('status', '').lower() in ('play', 'playing') else 'resume'
    else:
        command = 'prev' if action == 'previous' else action
    result = api(f'setPlayerCmd:{command}')
    if result.strip().upper() != 'OK':
        raise RuntimeError(f'Unexpected WiiM response: {result}')


if args.action:
    try:
        run_action(args.action)
    except Exception as exc:
        print(f'WiiM: {exc}', file=sys.stderr)
        sys.exit(1)
    sys.exit(0)

import gi

gi.require_version('Gtk', '3.0')
from gi.repository import Gtk, GLib


class WiiMControl(Gtk.Window):
    def __init__(self):
        super().__init__(title=f'WiiM — {WIIM_IP}')
        self.set_default_size(320, -1)
        self.set_border_width(6)
        self.set_keep_above(True)
        self.set_resizable(False)
        layout = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.add(layout)
        self.slider = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, MAX_VOLUME, 1)
        self.slider.set_digits(0)
        self.slider.connect('button-release-event', self.set_volume)
        layout.pack_start(self.slider, True, True, 0)
        self.slider.set_value_pos(Gtk.PositionType.RIGHT)
        self.playback = 'unknown'
        controls = Gtk.Box(spacing=5)
        buttons = [
            ('Vol −', lambda: self.change_volume(-VOLUME_STEP)),
            ('Vol +', lambda: self.change_volume(VOLUME_STEP)),
            ('Mute', self.toggle_mute),
            ('Play', self.toggle_playback),
            ('Next', lambda: self.command('next')),
        ]
        for label, action in buttons:
            button = Gtk.Button(label=label)
            button.connect('clicked', lambda _, fn=action: fn())
            if label == 'Play':
                self.play_button = button
                button.set_size_request(72, -1)
            if label == 'Mute':
                self.mute_button = button
            controls.pack_start(button, True, True, 0)
        radio_button = Gtk.Button.new_from_icon_name('network-wireless-symbolic', Gtk.IconSize.BUTTON)
        if not Gtk.IconTheme.get_default().has_icon('network-wireless-symbolic'):
            radio_button.set_label('📡')
        radio_button.set_tooltip_text('Internet radio')
        radio_button.connect('clicked', self.show_radio)
        controls.pack_start(radio_button, False, False, 0)
        self.radio_window = None
        power_button = Gtk.Button.new_from_icon_name('system-shutdown-symbolic', Gtk.IconSize.BUTTON)
        power_button.set_tooltip_text('Power off WiiM')
        power_button.connect('clicked', lambda _: self.poweroff())
        controls.pack_start(power_button, False, False, 0)
        layout.pack_start(controls, False, False, 0)
        self.connect('destroy', Gtk.main_quit)
        self.refresh()
        GLib.timeout_add_seconds(3, self.refresh)

    def show_radio(self, _button):
        # Reload on every opening, so editing the JSON never requires a restart.
        if self.radio_window is not None:
            self.radio_window.present()
            return
        window = Gtk.Window(title='Internet radio')
        self.radio_window = window
        window.set_transient_for(self)
        window.set_destroy_with_parent(True)
        window.set_keep_above(True)
        window.set_default_size(340, 420)
        window.set_position(Gtk.WindowPosition.CENTER_ON_PARENT)
        window.connect('destroy', self.radio_window_closed)
        window.connect('key-press-event', self.radio_key_press)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        box.set_border_width(5)
        window.add(box)
        try:
            stations = json.loads(args.radio_file.read_text(encoding='utf-8'))
            if not isinstance(stations, dict) or not stations:
                raise ValueError('Expected a nonempty JSON object of station names and URLs')
            for name, url in stations.items():
                if not name.strip() or not isinstance(url, str):
                    raise ValueError('Invalid station: ' + name)
                parsed = urlsplit(url)
                if parsed.scheme not in ('http', 'https') or not parsed.hostname:
                    raise ValueError('Invalid stream URL: ' + name)
        except (OSError, ValueError) as exc:
            label = Gtk.Label(label=f'Cannot load radio stations:\n{exc}')
            label.set_line_wrap(True)
            label.set_max_width_chars(40)
            box.pack_start(label, False, False, 0)
            window.show_all()
            return
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.set_min_content_height(180)
        box.pack_start(scroll, True, True, 0)
        rows = Gtk.ListBox()
        rows.set_selection_mode(Gtk.SelectionMode.NONE)
        rows.set_activate_on_single_click(True)
        scroll.add(rows)

        def sort_key(name):
            normalized = unicodedata.normalize('NFKD', name.casefold().replace('ł', 'l'))
            return ''.join(c for c in normalized if not unicodedata.combining(c))

        for name in sorted(stations, key=sort_key):
            row = Gtk.ListBoxRow()
            label = Gtk.Label(label=name, xalign=0)
            label.set_margin_start(8)
            label.set_margin_end(8)
            label.set_margin_top(7)
            label.set_margin_bottom(7)
            row.add(label)
            row.station_name = name
            row.stream_url = stations[name]
            rows.add(row)
        rows.connect('row-activated', self.play_radio)
        window.show_all()

    def radio_window_closed(self, _window):
        self.radio_window = None

    def radio_key_press(self, window, event):
        if event.keyval == 0xff1b:  # Escape
            window.destroy()
            return True
        return False

    def play_radio(self, _rows, row):
        if self.radio_window is not None:
            self.radio_window.destroy()
        try:
            result = api(f'setPlayerCmd:play:{row.stream_url}')
            if result.strip().upper() != 'OK':
                raise RuntimeError(f'Unexpected WiiM response: {result}')
            self.set_title(f'WiiM — {row.station_name}')
            self.refresh()
        except Exception as exc:
            dialog = Gtk.MessageDialog(transient_for=self, modal=True,
                                       message_type=Gtk.MessageType.ERROR,
                                       buttons=Gtk.ButtonsType.CLOSE,
                                       text=f'Cannot start {row.station_name}')
            dialog.format_secondary_text(str(exc))
            dialog.run()
            dialog.destroy()

    def refresh(self):
        try:
            state = json.loads(api('getPlayerStatus'))
            self.volume = int(state['vol'])
            self.muted = int(state.get('mute', 0))
            self.slider.set_value(self.volume)
            self.playback = state.get('status', 'unknown').lower()
            self.play_button.set_label('Pause' if self.playback in ('play', 'playing') else 'Play')
            self.mute_button.set_label('Unmute' if self.muted else 'Mute')
            self.refresh_metadata(state)
        except Exception:
            self.set_title('WiiM — unavailable')
        return True

    def refresh_metadata(self, state):
        # Metadata is optional: failure must not affect playback controls.
        fallback = f'WiiM — {WIIM_IP}'
        try:
            if self.playback not in ('play', 'playing', 'pause', 'paused'):
                self.set_title(fallback)
                self.slider.set_tooltip_text(None)
                return
            meta = json.loads(api('getMetaInfo')).get('metaData', {})

            def field(key):
                value = str(meta.get(key) or '').strip()
                return '' if value.lower() in ('unknown', 'unknow', 'null') else value

            artist, title, album = (field(k) for k in ('artist', 'title', 'album'))
            caption = ' — '.join(x for x in (artist, title) if x)
            # Radio metadata often reports the stream URL instead of a title.
            # Match against the external configuration, not a hard-coded name.
            candidates = [title, field('uri'), field('url'), field('streamUrl'),
                          field('trackId'), state.get('uri', ''),
                          state.get('Title', '')]
            station = self.radio_station_name(candidates)
            if station:
                caption = station
            elif title.lower().startswith(('http://', 'https://')):
                caption = 'Internet radio'
            self.set_title(caption or fallback)
            lines = [x for x in (title, artist, album) if x]
            quality = []
            try:
                rate = float(field('sampleRate'))
                if rate > 0:
                    quality.append(f'{rate / 1000:g} kHz')
            except ValueError:
                pass
            if field('bitDepth') not in ('', '0'):
                quality.append(f"{field('bitDepth')}-bit")
            if field('bitRate') not in ('', '0'):
                quality.append(f"{field('bitRate')} kbps")
            if quality:
                lines.append(' · '.join(quality))
            lines.append(f'WiiM: {WIIM_IP}')
            self.slider.set_tooltip_text('\n'.join(lines))
        except Exception:
            self.set_title(fallback)
            self.slider.set_tooltip_text(None)

    def radio_station_name(self, candidates):
        try:
            stations = json.loads(args.radio_file.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            return None
        def normalize(value):
            value = str(value or '').strip()
            try:
                decoded = bytes.fromhex(value).decode('utf-8')
                if decoded.startswith(('http://', 'https://')):
                    value = decoded
            except (ValueError, UnicodeError):
                pass
            return unquote(value).rstrip('/')
        urls = {normalize(value) for value in candidates if value}
        for name, url in stations.items():
            if normalize(url) in urls:
                return name
        return None

    def command(self, cmd):
        try:
            api(f'setPlayerCmd:{cmd}')
            self.refresh()
        except Exception:
            self.set_title('WiiM — command failed')

    def poweroff(self):
        try:
            run_action('poweroff')
            self.set_title('WiiM — power off requested')
            self.playback = 'unknown'
            self.play_button.set_label('Play')
            self.slider.set_tooltip_text(None)
        except Exception:
            self.set_title('WiiM — power off failed')

    def toggle_playback(self):
        if self.playback in ('play', 'playing'):
            self.command('pause')
        else:
            self.command('resume')

    def change_volume(self, delta):
        if hasattr(self, 'volume'):
            volume = max(0, min(MAX_VOLUME, self.volume + delta))
            self.command(f'vol:{volume}')

    def set_volume(self, widget, event):
        self.command(f'vol:{int(widget.get_value())}')
        return False

    def toggle_mute(self):
        if hasattr(self, 'muted'):
            self.command(f'mute:{1 - self.muted}')


if __name__ == '__main__':
    window = WiiMControl()
    window.show_all()
    Gtk.main()
