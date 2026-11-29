#!/usr/bin/env python3
"""Kewl system monitor: a small Stacer-style window for CPU, memory, temperature,
battery, disk, network and the busiest processes. Opened from the Waybar stats."""
import glob
import json
import os
import shutil
import subprocess

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk

GLib.set_prgname("kewl-sysmon")
REFRESH_MS = 1000
PROCESS_EVERY = 2  # refresh the process list every N ticks

CSS = b"""
window { background-color: #0b1f3a; color: #eaf6ff; }
.card { background-color: #13305a; border-radius: 12px; padding: 12px; }
.title { color: #8fd3ff; font-weight: bold; font-size: 13px; }
.value { color: #eaf6ff; font-size: 26px; font-weight: bold; }
.detail { color: #9fbcd6; font-size: 12px; }
.header { color: #8fd3ff; font-size: 18px; font-weight: bold; }
progressbar trough { background-color: #0b1f3a; border-radius: 6px; min-height: 8px; }
progressbar progress { background-color: #8fd3ff; border-radius: 6px; min-height: 8px; }
treeview { background-color: #13305a; color: #eaf6ff; }
treeview:selected { background-color: #2a6fd1; }
treeview header button { background-color: #0b1f3a; color: #8fd3ff; }
"""


def read_cpu_totals():
    totals = {}
    with open("/proc/stat") as f:
        for line in f:
            if not line.startswith("cpu"):
                continue
            parts = line.split()
            values = [int(v) for v in parts[1:9]]
            idle = values[3] + values[4]
            totals[parts[0]] = (idle, sum(values))
    return totals


def cpu_usage(previous, current):
    usage = {}
    for name, (idle, total) in current.items():
        if name not in previous:
            continue
        p_idle, p_total = previous[name]
        d_total = total - p_total
        usage[name] = 0.0 if d_total <= 0 else max(0.0, min(1.0, 1 - (idle - p_idle) / d_total))
    return usage


def memory():
    info = {}
    with open("/proc/meminfo") as f:
        for line in f:
            key, value = line.split(":", 1)
            info[key] = int(value.split()[0]) * 1024
    total = info["MemTotal"]
    used = total - info.get("MemAvailable", info["MemFree"])
    return used, total


def temperature():
    try:
        data = json.loads(subprocess.run(["sensors", "-j"], capture_output=True, text=True, timeout=5).stdout)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None
    readings = []
    for chip, features in data.items():
        if not any(name in chip for name in ("coretemp", "k10temp", "zenpower", "acpitz")):
            continue
        for feature in features.values():
            if isinstance(feature, dict):
                for key, value in feature.items():
                    if key.endswith("_input") and isinstance(value, (int, float)):
                        readings.append(value)
    return max(readings) if readings else None


def battery():
    for path in sorted(glob.glob("/sys/class/power_supply/BAT*")):
        try:
            with open(os.path.join(path, "capacity")) as f:
                capacity = int(f.read())
            with open(os.path.join(path, "status")) as f:
                status = f.read().strip()
            return capacity, status
        except OSError:
            continue
    return None


def network_bytes():
    rx = tx = 0
    with open("/proc/net/dev") as f:
        for line in f.readlines()[2:]:
            name, data = line.split(":", 1)
            if name.strip() == "lo":
                continue
            fields = data.split()
            rx += int(fields[0])
            tx += int(fields[8])
    return rx, tx


def human(bytes_value):
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if bytes_value < 1024 or unit == "TB":
            return f"{bytes_value:.1f} {unit}"
        bytes_value /= 1024


def top_processes(limit=15):
    out = subprocess.run(
        ["ps", "-eo", "comm,pcpu,pmem,rss", "--sort=-pcpu", "--no-headers"],
        capture_output=True, text=True,
    ).stdout.splitlines()
    rows = []
    for line in out[:limit]:
        parts = line.rsplit(None, 3)
        if len(parts) < 4:
            continue
        name, cpu, mem, rss = parts
        rows.append((name, float(cpu), float(mem), int(rss) * 1024))
    return rows


class Card(Gtk.Box):
    def __init__(self, title):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.get_style_context().add_class("card")
        self.title = Gtk.Label(label=title, xalign=0)
        self.title.get_style_context().add_class("title")
        self.value = Gtk.Label(label="--", xalign=0)
        self.value.get_style_context().add_class("value")
        self.bar = Gtk.ProgressBar()
        self.detail = Gtk.Label(label="", xalign=0)
        self.detail.get_style_context().add_class("detail")
        for widget in (self.title, self.value, self.bar, self.detail):
            self.pack_start(widget, False, False, 0)

    def update(self, value_text, fraction, detail_text):
        self.value.set_text(value_text)
        self.bar.set_fraction(max(0.0, min(1.0, fraction)))
        self.detail.set_text(detail_text)


class Monitor(Gtk.Window):
    def __init__(self):
        super().__init__(title="System Monitor")
        self.set_default_size(820, 640)
        self.set_wmclass("kewl-sysmon", "kewl-sysmon")
        self.connect("destroy", Gtk.main_quit)

        self.prev_cpu = read_cpu_totals()
        self.prev_net = network_bytes()
        self.prev_time = GLib.get_monotonic_time()
        self.tick = 0

        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        outer.set_margin_top(14)
        outer.set_margin_bottom(14)
        outer.set_margin_start(14)
        outer.set_margin_end(14)
        self.add(outer)

        header = Gtk.Label(label="System Monitor", xalign=0)
        header.get_style_context().add_class("header")
        outer.pack_start(header, False, False, 0)

        grid = Gtk.Grid(column_homogeneous=True, column_spacing=12, row_spacing=12)
        outer.pack_start(grid, False, False, 0)
        self.cpu = Card("CPU")
        self.mem = Card("MEMORY")
        self.temp = Card("TEMPERATURE")
        self.bat = Card("BATTERY")
        self.disk = Card("DISK  /")
        self.net = Card("NETWORK")
        for index, card in enumerate((self.cpu, self.mem, self.temp, self.bat, self.disk, self.net)):
            grid.attach(card, index % 3, index // 3, 1, 1)

        scroll = Gtk.ScrolledWindow()
        scroll.set_vexpand(True)
        outer.pack_start(scroll, True, True, 0)
        self.store = Gtk.ListStore(str, str, str, str)
        view = Gtk.TreeView(model=self.store)
        for col, label in enumerate(("Process", "CPU %", "Memory %", "Resident")):
            renderer = Gtk.CellRendererText()
            column = Gtk.TreeViewColumn(label, renderer, text=col)
            column.set_expand(col == 0)
            view.append_column(column)
        scroll.add(view)

        self.refresh()
        GLib.timeout_add(REFRESH_MS, self.on_tick)

    def on_tick(self):
        self.refresh()
        self.tick += 1
        if self.tick % PROCESS_EVERY == 0:
            self.refresh_processes()
        return True

    def refresh(self):
        now = GLib.get_monotonic_time()
        elapsed = max((now - self.prev_time) / 1_000_000, 0.001)
        self.prev_time = now

        current_cpu = read_cpu_totals()
        usage = cpu_usage(self.prev_cpu, current_cpu)
        self.prev_cpu = current_cpu
        total_usage = usage.get("cpu", 0.0)
        cores = sorted(k for k in usage if k != "cpu")
        load1, load5, load15 = os.getloadavg()
        self.cpu.update(
            f"{total_usage * 100:.0f}%",
            total_usage,
            f"load {load1:.2f} {load5:.2f} {load15:.2f} · {len(cores)} threads",
        )

        used, total = memory()
        self.mem.update(
            f"{used / total * 100:.0f}%",
            used / total,
            f"{human(used)} of {human(total)} used",
        )

        temp = temperature()
        if temp is None:
            self.temp.update("--", 0, "no sensor found")
        else:
            self.temp.update(f"{temp:.0f}°C", temp / 100, "highest CPU sensor")

        bat = battery()
        if bat is None:
            self.bat.update("--", 0, "no battery")
        else:
            capacity, status = bat
            self.bat.update(f"{capacity}%", capacity / 100, status.lower())

        disk = shutil.disk_usage("/")
        self.disk.update(
            f"{disk.used / disk.total * 100:.0f}%",
            disk.used / disk.total,
            f"{human(disk.used)} of {human(disk.total)} used · {human(disk.free)} free",
        )

        rx, tx = network_bytes()
        prx, ptx = self.prev_net
        self.prev_net = (rx, tx)
        down = (rx - prx) / elapsed
        up = (tx - ptx) / elapsed
        self.net.update(
            f"↓ {human(down)}/s",
            min(down / (10 * 1024 * 1024), 1.0),
            f"↑ {human(up)}/s",
        )

    def refresh_processes(self):
        self.store.clear()
        for name, cpu, mem, rss in top_processes():
            self.store.append([name, f"{cpu:.1f}", f"{mem:.1f}", human(rss)])


def main():
    provider = Gtk.CssProvider()
    provider.load_from_data(CSS)
    Gtk.StyleContext.add_provider_for_screen(
        __import__("gi.repository.Gdk", fromlist=["Screen"]).Screen.get_default(),
        provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
    )
    window = Monitor()
    window.show_all()
    window.refresh_processes()
    Gtk.main()


if __name__ == "__main__":
    main()
