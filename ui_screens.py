# ==========================================
# AURA - Eye Tracking Control Hub v3.1 PRO
# UI Screens — FINAL FIXED VERSION
# 9 Icons: Light, SOS, Water, Toilet, Pain, Sleep, Curtain, AC, TV
# No Arabic text on icons. Dwell = full frame color change.
# SMALLER icons to fit screen perfectly.
# ==========================================

import time
import customtkinter as ctk
import tkinter as tk

from config import COLORS, SCREEN_WIDTH, SCREEN_HEIGHT, DPI_SCALE
from utils import ZoneBuilderMixin
from logger_setup import logger
from locales import t

STATUS_BAR_HEIGHT = 48

# ─── Dynamic Font Size ───────────────────────────────────────────────────────
def get_font_size(base_size: int) -> int:
    min_dim = min(SCREEN_WIDTH, SCREEN_HEIGHT)
    scale = min_dim / 1080.0
    return max(16, int(base_size * scale * 0.92))   # خففت شوية عشان يدخل

# ─── Color helpers ────────────────────────────────────────────────────────────
def _hex_to_rgb(hex_color: str) -> tuple:
    h = hex_color.lstrip("#")
    if len(h) == 3:
        h = "".join(c + c for c in h)
    elif len(h) != 6:
        return (0, 255, 255)
    try:
        return tuple(int(h[i:i+2], 16) for i in (0, 2, 4))
    except ValueError:
        return (0, 255, 255)

def _rgb_to_hex(r, g, b):
    return f"#{r:02X}{g:02X}{b:02X}"

def _lerp_color(base: str, target: str, t: float) -> str:
    t = max(0.0, min(1.0, t))
    r0, g0, b0 = _hex_to_rgb(base)
    r1, g1, b1 = _hex_to_rgb(target)
    return _rgb_to_hex(int(r0 + (r1 - r0) * t), int(g0 + (g1 - g0) * t), int(b0 + (b1 - b0) * t))

def _brighten(hex_color: str, f: float = 1.5) -> str:
    r, g, b = _hex_to_rgb(hex_color)
    return _rgb_to_hex(min(255, int(r * f)), min(255, int(g * f)), min(255, int(b * f)))

# ─── 9 icons: NO Arabic text, AC & TV included ─────────────────────────────
ICON_DEFS = [
    ("light",   "💡", "#FCD34D"),   # Yellow
    ("sos",     "🚨", "#EF4444"),   # Red
    ("water",   "💧", "#22D3EE"),   # Cyan
    ("toilet",  "🚻", "#A855F7"),   # Purple
    ("pain",    "🛏️", "#D97706"),   # Amber
    ("sleep",   "🌙", "#6366F1"),   # Indigo
    ("curtain", "🪟", "#10B981"),   # Green
    ("ac",      "❄️", "#38BDF8"),   # Blue - AC
    ("tv",      "📺", "#FB923C"),   # Orange - TV
]

# ─── Glassmorphism Colors ───────────────────────────────────────────────────
GLASS_BG = "#0F172A"
GLASS_BORDER = "#1E3A5F"
GLASS_BORDER_GLOW = "#00D4FF"
GLASS_ACCENT = "#F0A500"

# ─── Base Screen ──────────────────────────────────────────────────────────────
class BaseScreen(ZoneBuilderMixin):
    def __init__(self, parent: ctk.CTk):
        self.parent = parent
        self.frame = None
        self._zone_refs: dict = {}

    def show(self):
        self.frame.place(relx=0, rely=0, relwidth=1.0, relheight=1.0)
        self.frame.update_idletasks()

    def hide(self):
        self.frame.place_forget()

    def reset_all_buttons(self):
        pass

# ─── System Status Bar ────────────────────────────────────────────────────────
class SystemStatusBar:
    HEIGHT = STATUS_BAR_HEIGHT

    def __init__(self, parent: ctk.CTk):
        self.parent = parent
        self.bar = ctk.CTkFrame(
            parent, height=self.HEIGHT, corner_radius=0,
            fg_color="#0F172A",
            border_width=1, border_color="#1E3A5F",
        )
        self.bar.place(relx=0, rely=1.0, y=-self.HEIGHT, relwidth=1.0, anchor="sw")
        self.bar.lift()

        common = dict(font=("Consolas", get_font_size(18)), text_color="#94A3B8")
        self._cam_lbl = ctk.CTkLabel(self.bar, text="📷 ●", **common)
        self._mqtt_lbl = ctk.CTkLabel(self.bar, text="🔌 ●", **common)
        self._scr_lbl = ctk.CTkLabel(self.bar, text="📍 main", **common)

        self._cam_lbl.place(relx=0.05, rely=0.5, anchor="w")
        self._mqtt_lbl.place(relx=0.25, rely=0.5, anchor="w")
        self._scr_lbl.place(relx=0.50, rely=0.5, anchor="w")
        ctk.CTkLabel(self.bar, text="AURA v3.1 PRO", font=("Consolas", get_font_size(16)), text_color="#1E3A5F").place(relx=0.97, rely=0.5, anchor="e")

    def update(self, face_detected, gaze_source, mqtt_connected, screen_name):
        self._cam_lbl.configure(text="📷 ●", text_color="#00FF00" if face_detected else "#FF0000")
        self._mqtt_lbl.configure(text="🔌 MQTT ●" if mqtt_connected else "🔌 MQTT ✗", text_color="#00FF00" if mqtt_connected else "#FF0000")
        self._scr_lbl.configure(text=f"📍 {screen_name}", text_color="#00D4FF")

    def lift(self):
        self.bar.lift()

# ─── Main Screen — 9 ICONS, FITS ABOVE STATUS BAR ────────────────────────────
class MainScreen(BaseScreen):
    def __init__(self, parent: ctk.CTk, commands: dict, canvas: tk.Canvas):
        super().__init__(parent)
        self.commands = commands
        self.canvas = canvas
        self.buttons: dict[str, ctk.CTkButton] = {}
        self._base_colors: dict[str, str] = {}
        self._cooling: dict[str, bool] = {}

        self.frame = tk.Frame(parent, bg="#050914")

        # Grid داخل frame
        self._grid = tk.Frame(self.frame, bg="#050914")
        self._grid.pack(fill="both", expand=True, padx=8, pady=8)

        icon_font = ("Arial", get_font_size(38), "bold")

        for i, (zone_id, emoji, color) in enumerate(ICON_DEFS):
            row = i // 3
            col = i % 3

            btn = ctk.CTkButton(
                self._grid,
                text=emoji,
                corner_radius=18,
                fg_color="#0B1320",
                hover_color="#0B1320",
                border_color=color,
                border_width=4,
                font=icon_font,
                text_color="#FFFFFF",
                command=commands.get(zone_id),
            )
            btn.grid(row=row, column=col, sticky="nsew", padx=10, pady=10)
            self.buttons[zone_id] = btn
            self._base_colors[zone_id] = color
            self._cooling[zone_id] = False

        for i in range(3):
            self._grid.grid_rowconfigure(i, weight=1, minsize=140)
            self._grid.grid_columnconfigure(i, weight=1, minsize=140)

        self._zone_refs = self.buttons

    def show(self):
        status_ratio = STATUS_BAR_HEIGHT / SCREEN_HEIGHT
        available_height = 1.0 - (status_ratio + 0.01)
        self.frame.place(relx=0, rely=0, relwidth=1.0, relheight=available_height)
        self.frame.lower()
        self.frame.update_idletasks()

    def hide(self):
        self.frame.place_forget()

    # 👇 الدوال التي كانت مفقودة وتسببت في توقف الواجهة 👇
    
    def tick_dwell_visuals(self, dwell_zone: str | None, progress: float):
        for zone_id, btn in self.buttons.items():
            if self._cooling.get(zone_id):
                continue
            
            if zone_id == dwell_zone and progress > 0:
                col = _lerp_color(self._base_colors[zone_id], "#FFFFFF", progress * 0.7)
                btn.configure(border_color=col, border_width=6)
            else:
                btn.configure(border_color=self._base_colors[zone_id], border_width=4)

    def set_cooldown_visual(self, zone_id: str, cooling: bool):
        if zone_id not in self.buttons: return
        btn = self.buttons[zone_id]
        self._cooling[zone_id] = cooling
        if cooling:
            btn.configure(fg_color="#1A2332", border_color="#050914", text_color="#333333")
        else:
            btn.configure(fg_color="#0B1320", border_color=self._base_colors[zone_id], text_color="#FFFFFF")

    def reset_all_buttons(self):
        for zone_id, btn in self.buttons.items():
            btn.configure(fg_color="#0B1320", border_color=self._base_colors[zone_id], border_width=4, text_color="#FFFFFF")
            self._cooling[zone_id] = False

            
class ACScreen(BaseScreen):
    def __init__(self, parent: ctk.CTk, commands: dict, initial_temp: int = 23):
        super().__init__(parent)
        self.commands = commands
        self.temp = initial_temp

        self.frame = tk.Frame(parent, bg="#050914")

        # Back button — TOP LEFT, bigger
        self.back_btn = ctk.CTkButton(
            self.frame, text="⮌", width=100, height=100, corner_radius=20,
            font=("Arial", get_font_size(40), "bold"),
            fg_color="#1A2540", hover_color="#1A2540",
            border_color=GLASS_BORDER, border_width=3,
            text_color="#FFFFFF", command=commands.get("back"),
        )
        self.back_btn.place(relx=0.06, rely=0.06, anchor="center")

        card = ctk.CTkFrame(
            self.frame, corner_radius=40, fg_color="#0F172A",
            border_width=3, border_color="#38BDF8",
        )
        card.place(relx=0.5, rely=0.52, anchor="center", relwidth=0.75, relheight=0.78)

        ctk.CTkLabel(card, text=t("ac"), font=("Arial", get_font_size(48), "bold"), text_color="#00D4FF").place(relx=0.5, rely=0.08, anchor="center")
        ctk.CTkLabel(card, text="❄️", font=("Arial", get_font_size(72))).place(relx=0.18, rely=0.28, anchor="center")

        self.temp_label = ctk.CTkLabel(
            card, text=f"{self.temp}°C",
            font=("Arial", get_font_size(140), "bold"),
            text_color="#FFFFFF"
        )
        self.temp_label.place(relx=0.5, rely=0.38, anchor="center")

        ctk.CTkLabel(card, text="🌀", font=("Arial", get_font_size(72))).place(relx=0.82, rely=0.28, anchor="center")

        # BIGGER buttons — 3x size
        btn_width = 220
        btn_height = 120
        btn_font = ("Arial", get_font_size(48), "bold")

        # DOWN button — ▼
        self.down_btn = ctk.CTkButton(
            card, text="▼", width=btn_width, height=btn_height, corner_radius=20,
            font=btn_font, fg_color="#1A2540", hover_color="#1A2540",
            border_color="#38BDF8", border_width=3,
            text_color="#FFFFFF", command=commands.get("down"),
        )
        self.down_btn.place(relx=0.28, rely=0.75, anchor="center")

        # UP button — ▲
        self.up_btn = ctk.CTkButton(
            card, text="▲", width=btn_width, height=btn_height, corner_radius=20,
            font=btn_font, fg_color="#1A2540", hover_color="#1A2540",
            border_color="#38BDF8", border_width=3,
            text_color="#FFFFFF", command=commands.get("up"),
        )
        self.up_btn.place(relx=0.72, rely=0.75, anchor="center")

        self._zone_refs = {"back": self.back_btn, "down": self.down_btn, "up": self.up_btn}

    def show(self):
        self.frame.place(relx=0, rely=0, relwidth=1.0, relheight=1.0)
        self.frame.update_idletasks()

    def hide(self):
        self.frame.place_forget()

    def update_temp(self, temp):
        self.temp = temp
        self.temp_label.configure(text=f"{self.temp}°C")

    def tick_dwell_visuals(self, dwell_zone, progress):
        for zone_id, btn in self._zone_refs.items():
            if zone_id == dwell_zone and progress > 0:
                # 🔴 GLOW EFFECT: Full button background changes color during dwell
                glow_col = _lerp_color("#1A2540", GLASS_BORDER_GLOW, progress * 0.7)
                btn.configure(
                    fg_color=glow_col,
                    border_color=_lerp_color(GLASS_BORDER, GLASS_BORDER_GLOW, progress),
                    border_width=6
                )
            else:
                btn.configure(
                    fg_color="#1A2540",
                    border_color=GLASS_BORDER,
                    border_width=3
                )

    def reset_all_buttons(self):
        for btn in self._zone_refs.values():
            btn.configure(border_color=GLASS_BORDER, border_width=3, state="normal")

# ─── TV Screen — FULLSCREEN, BIGGER BUTTONS (3x), BACK ON TOP ───────────────
class TVScreen(BaseScreen):
    def __init__(self, parent: ctk.CTk, commands: dict, initial_ch: int = 1, initial_vol: int = 15):
        super().__init__(parent)
        self.commands = commands
        self.channel = initial_ch
        self.volume = initial_vol

        self.frame = tk.Frame(parent, bg="#050914")

        # Back button — TOP LEFT, bigger
        self.back_btn = ctk.CTkButton(
            self.frame, text="⮌", width=100, height=100, corner_radius=20,
            font=("Arial", get_font_size(40), "bold"),
            fg_color="#1A2540", hover_color="#1A2540",
            border_color=GLASS_BORDER, border_width=3,
            text_color="#FFFFFF", command=commands.get("back"),
        )
        self.back_btn.place(relx=0.06, rely=0.06, anchor="center")

        card = ctk.CTkFrame(
            self.frame, corner_radius=40, fg_color="#0F172A",
            border_width=3, border_color="#FB923C",
        )
        card.place(relx=0.5, rely=0.52, anchor="center", relwidth=0.75, relheight=0.78)

        ctk.CTkLabel(card, text=t("tv"), font=("Arial", get_font_size(48), "bold"), text_color="#00D4FF").place(relx=0.5, rely=0.08, anchor="center")

        # BIGGER buttons
        btn_w, btn_h = 200, 100
        btn_font = ("Arial", get_font_size(44), "bold")

        self.up_btn = ctk.CTkButton(
            card, text="▲", width=btn_w, height=btn_h, corner_radius=20,
            font=btn_font, fg_color="#1A2540", hover_color="#1A2540",
            border_color="#FB923C", border_width=3,
            text_color="#FFFFFF", command=commands.get("ch_up"),
        )
        self.up_btn.place(relx=0.5, rely=0.22, anchor="center")

        self.info_label = ctk.CTkLabel(
            card, text=f"CH: {self.channel} | VOL: {self.volume}",
            font=("Arial", get_font_size(52), "bold"),
            text_color="#FFFFFF"
        )
        self.info_label.place(relx=0.5, rely=0.45, anchor="center")

        ctk.CTkLabel(card, text="📺", font=("Arial", get_font_size(80))).place(relx=0.5, rely=0.62, anchor="center")

        self.down_btn = ctk.CTkButton(
            card, text="▼", width=btn_w, height=btn_h, corner_radius=20,
            font=btn_font, fg_color="#1A2540", hover_color="#1A2540",
            border_color="#FB923C", border_width=3,
            text_color="#FFFFFF", command=commands.get("ch_down"),
        )
        self.down_btn.place(relx=0.5, rely=0.82, anchor="center")

        # Volume buttons — bigger
        vol_w, vol_h = 120, 160
        vol_font = ("Arial", get_font_size(40), "bold")

        self.left_btn = ctk.CTkButton(
            card, text="◀", width=vol_w, height=vol_h, corner_radius=20,
            font=vol_font, fg_color="#1A2540", hover_color="#1A2540",
            border_color="#FB923C", border_width=3,
            text_color="#FFFFFF", command=commands.get("vol_down"),
        )
        self.left_btn.place(relx=0.12, rely=0.52, anchor="center")

        self.right_btn = ctk.CTkButton(
            card, text="▶", width=vol_w, height=vol_h, corner_radius=20,
            font=vol_font, fg_color="#1A2540", hover_color="#1A2540",
            border_color="#FB923C", border_width=3,
            text_color="#FFFFFF", command=commands.get("vol_up"),
        )
        self.right_btn.place(relx=0.88, rely=0.52, anchor="center")

        self._zone_refs = {
            "back": self.back_btn, "up": self.up_btn, "down": self.down_btn,
            "left": self.left_btn, "right": self.right_btn,
        }

    def show(self):
        self.frame.place(relx=0, rely=0, relwidth=1.0, relheight=1.0)
        self.frame.update_idletasks()

    def hide(self):
        self.frame.place_forget()

    def update_info(self, channel, volume):
        self.channel = channel
        self.volume = volume
        self.info_label.configure(text=f"CH: {self.channel} | VOL: {self.volume}")

    def tick_dwell_visuals(self, dwell_zone, progress):
        for zone_id, btn in self._zone_refs.items():
            if zone_id == dwell_zone and progress > 0:
                # 🔴 GLOW EFFECT: Full button background changes color during dwell
                glow_col = _lerp_color("#1A2540", GLASS_BORDER_GLOW, progress * 0.7)
                btn.configure(
                    fg_color=glow_col,
                    border_color=_lerp_color(GLASS_BORDER, GLASS_BORDER_GLOW, progress),
                    border_width=6
                )
            else:
                btn.configure(
                    fg_color="#1A2540",
                    border_color=GLASS_BORDER,
                    border_width=3
                )

    def reset_all_buttons(self):
        for btn in self._zone_refs.values():
            btn.configure(border_color=GLASS_BORDER, border_width=3, state="normal")

# ─── Sleep Screen ─────────────────────────────────────────────────────────────
class SleepScreen:
    def __init__(self, parent: ctk.CTk):
        self.parent = parent
        self.frame = tk.Frame(parent, bg="#050914")
        ctk.CTkLabel(
            self.frame,
            text=f"🌙   {t('sleep_mode')} {t('sleep_wake_hint')}",
            font=("Arial", get_font_size(48), "bold"), text_color="#2A3050",
        ).place(relx=0.5, rely=0.5, anchor="center")

    def show(self):
        self.frame.place(relx=0, rely=0, relwidth=1, relheight=1)

    def hide(self):
        self.frame.place_forget()

    def get_zones(self):
        return {}

    def reset_all_buttons(self):
        pass

# ─── Settings Screen ─────────────────────────────────────────────────────────
class SettingsScreen(BaseScreen):
    def __init__(self, parent: ctk.CTk, commands: dict, current_settings: dict = None):
        super().__init__(parent)
        self.commands = commands
        self.settings = current_settings or {}

        self.frame = tk.Frame(parent, bg="#050914")

        card = ctk.CTkFrame(
            self.frame, corner_radius=32, fg_color="#0F172A",
            border_width=2, border_color="#00D4FF",
        )
        card.place(relx=0.5, rely=0.5, anchor="center", relwidth=0.6, relheight=0.8)

        ctk.CTkLabel(card, text=t("settings"), font=("Arial", get_font_size(36), "bold"), text_color="#00D4FF").place(relx=0.5, rely=0.08, anchor="center")

        ctk.CTkLabel(card, text=t("dwell_time"), font=("Arial", get_font_size(20)), text_color="#FFFFFF").place(relx=0.2, rely=0.25, anchor="w")
        self.dwell_slider = ctk.CTkSlider(card, from_=0.5, to=5.0, number_of_steps=45, command=self._on_dwell_change)
        self.dwell_slider.set(self.settings.get("dwell_time", 3.0))
        self.dwell_slider.place(relx=0.5, rely=0.30, anchor="center", relwidth=0.8)
        self.dwell_value = ctk.CTkLabel(card, text=f"{self.dwell_slider.get():.1f}s", font=("Arial", get_font_size(16)), text_color="#94A3B8")
        self.dwell_value.place(relx=0.5, rely=0.35, anchor="center")

        ctk.CTkLabel(card, text=t("yaw_sens"), font=("Arial", get_font_size(20)), text_color="#FFFFFF").place(relx=0.2, rely=0.45, anchor="w")
        self.yaw_slider = ctk.CTkSlider(card, from_=500, to=3000, number_of_steps=250, command=self._on_yaw_change)
        self.yaw_slider.set(self.settings.get("yaw_sensitivity", 1800))
        self.yaw_slider.place(relx=0.5, rely=0.50, anchor="center", relwidth=0.8)
        self.yaw_value = ctk.CTkLabel(card, text=f"{int(self.yaw_slider.get())}", font=("Arial", get_font_size(16)), text_color="#94A3B8")
        self.yaw_value.place(relx=0.5, rely=0.55, anchor="center")

        ctk.CTkLabel(card, text=t("pitch_sens"), font=("Arial", get_font_size(20)), text_color="#FFFFFF").place(relx=0.2, rely=0.65, anchor="w")
        self.pitch_slider = ctk.CTkSlider(card, from_=500, to=4000, number_of_steps=350, command=self._on_pitch_change)
        self.pitch_slider.set(self.settings.get("pitch_sensitivity", 2500))
        self.pitch_slider.place(relx=0.5, rely=0.70, anchor="center", relwidth=0.8)
        self.pitch_value = ctk.CTkLabel(card, text=f"{int(self.pitch_slider.get())}", font=("Arial", get_font_size(16)), text_color="#94A3B8")
        self.pitch_value.place(relx=0.5, rely=0.75, anchor="center")

        self.save_btn = ctk.CTkButton(
            card, text=t("save"), width=120, height=45, corner_radius=12,
            font=("Arial", get_font_size(18), "bold"), fg_color="#10B981", hover_color="#059669",
            text_color="#FFFFFF", command=commands.get("save_settings"),
        )
        self.save_btn.place(relx=0.35, rely=0.90, anchor="center")

        self.cancel_btn = ctk.CTkButton(
            card, text=t("cancel"), width=120, height=45, corner_radius=12,
            font=("Arial", get_font_size(18), "bold"), fg_color="#EF4444", hover_color="#DC2626",
            text_color="#FFFFFF", command=commands.get("back"),
        )
        self.cancel_btn.place(relx=0.65, rely=0.90, anchor="center")

        self._zone_refs = {"save_settings": self.save_btn, "back": self.cancel_btn}

    def _on_dwell_change(self, value):
        self.dwell_value.configure(text=f"{value:.1f}s")

    def _on_yaw_change(self, value):
        self.yaw_value.configure(text=f"{int(value)}")

    def _on_pitch_change(self, value):
        self.pitch_value.configure(text=f"{int(value)}")

    def get_settings(self) -> dict:
        return {
            "dwell_time": self.dwell_slider.get(),
            "yaw_sensitivity": int(self.yaw_slider.get()),
            "pitch_sensitivity": int(self.pitch_slider.get()),
        }

    def show(self):
        self.frame.place(relx=0, rely=0, relwidth=1.0, relheight=1.0)
        self.frame.update_idletasks()

    def hide(self):
        self.frame.place_forget()

    def tick_dwell_visuals(self, dwell_zone, progress):
        for zone_id, btn in self._zone_refs.items():
            if zone_id == dwell_zone and progress > 0:
                col = _lerp_color(GLASS_BORDER, GLASS_BORDER_GLOW, progress)
                btn.configure(border_color=col, border_width=5)
            else:
                btn.configure(border_color=GLASS_BORDER, border_width=3)

    def reset_all_buttons(self):
        for btn in self._zone_refs.values():
            btn.configure(border_color=GLASS_BORDER, border_width=3, state="normal")

# ─── Profile Selector Screen ─────────────────────────────────────────────────
class ProfileSelectorScreen:
    def __init__(self, parent: ctk.CTk, on_select, on_new):
        self.parent = parent
        self.on_select = on_select
        self.on_new = on_new

        self.frame = tk.Frame(parent, bg="#050914")

        card = ctk.CTkFrame(
            self.frame, corner_radius=32, fg_color="#0F172A",
            border_width=2, border_color="#00D4FF",
        )
        card.place(relx=0.5, rely=0.5, anchor="center", relwidth=0.5, relheight=0.6)

        ctk.CTkLabel(card, text=t("select_profile"), font=("Arial", get_font_size(32), "bold"), text_color="#00D4FF").place(relx=0.5, rely=0.15, anchor="center")

        self.profile_buttons = []

        new_btn = ctk.CTkButton(
            card, text=f"➕ {t('new_profile')}", width=250, height=50, corner_radius=12,
            font=("Arial", get_font_size(20), "bold"), fg_color="#10B981", hover_color="#059669",
            text_color="#FFFFFF", command=self._on_new_profile,
        )
        new_btn.place(relx=0.5, rely=0.85, anchor="center")

    def set_profiles(self, profiles: list):
        for btn in self.profile_buttons:
            btn.destroy()
        self.profile_buttons.clear()

        y_pos = 0.30
        for profile in profiles:
            btn = ctk.CTkButton(
                self.frame, text=f"👤 {profile}", width=250, height=50, corner_radius=12,
                font=("Arial", get_font_size(20)), fg_color="#1E293B", hover_color="#2A3550",
                border_color="#38BDF8", border_width=2, text_color="#FFFFFF",
                command=lambda p=profile: self._on_select(p),
            )
            btn.place(relx=0.5, rely=y_pos, anchor="center")
            self.profile_buttons.append(btn)
            y_pos += 0.12

    def _on_select(self, profile_name: str):
        if self.on_select:
            self.on_select(profile_name)

    def _on_new_profile(self):
        if self.on_new:
            self.on_new()

    def show(self):
        self.frame.place(relx=0, rely=0, relwidth=1, relheight=1)

    def hide(self):
        self.frame.place_forget()

    def get_zones(self):
        return {}

    def reset_all_buttons(self):
        pass

# ─── Toast Notification ──────────────────────────────────────────────────────
class ToastNotification:
    def __init__(self, parent: ctk.CTk):
        self.parent = parent
        self._active_toasts = []

    def show(self, message: str, duration_ms: int = 3000, color: str = "#10B981"):
        toast = ctk.CTkFrame(
            self.parent, corner_radius=16, fg_color=color,
            border_width=2, border_color="#FFFFFF",
        )
        toast.place(relx=0.5, rely=0.15, anchor="center")

        label = ctk.CTkLabel(toast, text=message, font=("Arial", get_font_size(20), "bold"), text_color="#FFFFFF")
        label.pack(padx=30, pady=15)

        self._active_toasts.append(toast)

        def remove():
            toast.place_forget()
            toast.destroy()
            if toast in self._active_toasts:
                self._active_toasts.remove(toast)

        self.parent.after(duration_ms, remove)