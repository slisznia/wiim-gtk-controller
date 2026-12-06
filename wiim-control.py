#!/usr/bin/python3
import argparse
import json
import ssl
import urllib.request
import sys

parser = argparse.ArgumentParser(description='WiiM desktop controller')
parser.add_argument('--ip', default='192.168.8.193', help='WiiM IP address (default: %(default)s)')
parser.add_argument('--action', choices=['volume-up', 'volume-down', 'mute', 'play-pause', 'next', 'previous', 'pause', 'resume', 'poweroff'], help='Execute an action and exit without opening the GUI')
args = parser.parse_args()
WIIM_IP = args.ip
VOLUME_STEP = 5
MAX_VOLUME = 50
ssl_context = ssl._create_unverified_context()


def api(command):
    url = f'https://{WIIM_IP}/httpapi.asp?command={command}'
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
        power_button = Gtk.Button.new_from_icon_name('system-shutdown-symbolic', Gtk.IconSize.BUTTON)
        power_button.set_tooltip_text('Power off WiiM')
        power_button.connect('clicked', lambda _: self.poweroff())
        controls.pack_start(power_button, False, False, 0)
        layout.pack_start(controls, False, False, 0)
        self.connect('destroy', Gtk.main_quit)
        self.refresh()
        GLib.timeout_add_seconds(3, self.refresh)

    def refresh(self):
        try:
            state = json.loads(api('getPlayerStatus'))
            self.volume = int(state['vol'])
            self.muted = int(state.get('mute', 0))
            self.slider.set_value(self.volume)
            self.playback = state.get('status', 'unknown').lower()
            self.play_button.set_label('Pause' if self.playback in ('play', 'playing') else 'Play')
            self.mute_button.set_label('Unmute' if self.muted else 'Mute')
            self.refresh_metadata()
        except Exception:
            self.set_title('WiiM — unavailable')
        return True

    def refresh_metadata(self):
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
