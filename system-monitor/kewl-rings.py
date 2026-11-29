#!/usr/bin/env python3
"""Small always-on widget under the top bar: ring gauges for CPU, memory,
temperature and battery (styled after end4-pC's circular progress)."""
import importlib.util
import math
import os

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GtkLayerShell", "0.1")
from gi.repository import Gdk, GLib, Gtk, GtkLayerShell

HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location("kewl_sysmon", os.path.join(HERE, "kewl-sysmon.py"))
sysmon = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sysmon)

GLib.set_prgname("kewl-rings")
REFRESH_MS = 1000
BAR_OFFSET = 52  # keeps the widget just under the 38 px top bar
ACCENT = (0x8F / 255, 0xD3 / 255, 0xFF / 255)
TRACK = (0x13 / 255, 0x30 / 255, 0x5A / 255)
TEXT = (0xEA / 255, 0xF6 / 255, 0xFF / 255)


class Ring(Gtk.DrawingArea):
    def __init__(self, label):
        super().__init__()
        self.label = label
        self.value_text = "--"
        self.fraction = 0.0
        self.set_size_request(92, 110)
        self.connect("draw", self.on_draw)

    def set(self, value_text, fraction):
        self.value_text = value_text
        self.fraction = max(0.0, min(1.0, fraction))
        self.queue_draw()

    def on_draw(self, _widget, cr):
        w, h = self.get_allocated_width(), self.get_allocated_height()
        cx, cy = w / 2, 46
        radius, line = 36, 6
        cr.set_line_width(line)
        cr.set_line_cap(1)  # round caps
        cr.set_source_rgba(*TRACK, 0.9)
        cr.arc(cx, cy, radius, 0, 2 * math.pi)
        cr.stroke()
        if self.fraction > 0:
            cr.set_source_rgba(*ACCENT, 1.0)
            cr.arc(cx, cy, radius, -math.pi / 2, -math.pi / 2 + 2 * math.pi * self.fraction)
            cr.stroke()
        cr.set_source_rgba(*TEXT, 1.0)
        cr.select_font_face("sans-serif", 0, 1)
        cr.set_font_size(15)
        ext = cr.text_extents(self.value_text)
        cr.move_to(cx - ext.width / 2 - ext.x_bearing, cy + ext.height / 2 - 2)
        cr.show_text(self.value_text)
        cr.set_font_size(11)
        cr.select_font_face("sans-serif", 0, 0)
        ext = cr.text_extents(self.label)
        cr.set_source_rgba(*TEXT, 0.7)
        cr.move_to(cx - ext.width / 2 - ext.x_bearing, h - 6)
        cr.show_text(self.label)
        return False


class Rings(Gtk.Window):
    def __init__(self):
        super().__init__(title="Kewl rings")
        self.set_wmclass("kewl-rings", "kewl-rings")
        self.set_app_paintable(True)
        self.set_decorated(False)
        self.get_style_context().add_class("rings")
        provider = Gtk.CssProvider()
        provider.load_from_data(
            b"window.rings { background-color: rgba(11, 31, 58, 0.72); border-radius: 14px; }"
        )
        Gtk.StyleContext.add_provider_for_screen(
            Gdk.Screen.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )
        GtkLayerShell.init_for_window(self)
        GtkLayerShell.set_layer(self, GtkLayerShell.Layer.TOP)
        GtkLayerShell.set_anchor(self, GtkLayerShell.Edge.TOP, True)
        GtkLayerShell.set_anchor(self, GtkLayerShell.Edge.RIGHT, True)
        GtkLayerShell.set_margin(self, GtkLayerShell.Edge.TOP, BAR_OFFSET)
        GtkLayerShell.set_margin(self, GtkLayerShell.Edge.RIGHT, 14)
        GtkLayerShell.set_keyboard_mode(self, GtkLayerShell.KeyboardMode.NONE)
        GtkLayerShell.set_exclusive_zone(self, 0)

        self.box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.box.set_margin_top(6)
        self.box.set_margin_bottom(6)
        self.box.set_margin_start(10)
        self.box.set_margin_end(10)
        self.add(self.box)
        self.cpu = Ring("CPU")
        self.mem = Ring("RAM")
        self.temp = Ring("TEMP")
        self.bat = Ring("BAT")
        for ring in (self.cpu, self.mem, self.temp, self.bat):
            self.box.pack_start(ring, False, False, 0)

        self.prev_cpu = sysmon.read_cpu_totals()
        self.refresh()
        GLib.timeout_add(REFRESH_MS, self.refresh)

    def refresh(self):
        current = sysmon.read_cpu_totals()
        usage = sysmon.cpu_usage(self.prev_cpu, current)
        self.prev_cpu = current
        cpu = usage.get("cpu", 0.0)
        self.cpu.set(f"{cpu * 100:.0f}%", cpu)

        used, total = sysmon.memory()
        self.mem.set(f"{used / total * 100:.0f}%", used / total)

        temp = sysmon.temperature()
        if temp is None:
            self.temp.set("--", 0)
        else:
            self.temp.set(f"{temp:.0f}°", min(temp / 100, 1.0))

        bat = sysmon.battery()
        if bat is None:
            self.bat.set("--", 0)
        else:
            capacity, _status = bat
            self.bat.set(f"{capacity}%", capacity / 100)
        return True


def main():
    window = Rings()
    window.show_all()
    Gtk.main()


if __name__ == "__main__":
    main()
