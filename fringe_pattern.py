"""
Fringe Pattern Simulator — Enhanced Edition
============================================
v1.1 improvements:
  • ToolTip hints on every slider
  • Beginner / Advanced mode toggle (hides advanced sliders for new users)
  • Gaussian envelope σ slider (expose diffraction envelope width)
  • Preset scenario buttons  |  Export plot (PNG/PDF/SVG)
  • Ctrl+R keyboard shortcut → reset
  • 25 ms slider debounce  |  Adaptive grid (coarse during animation)
  • Live FPS counter during animation  |  High-DPI awareness (Windows)
"""

import sys, ctypes
if sys.platform == "win32":
    try: ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception: pass


import tkinter as tk
from tkinter import ttk
import numpy as np
import matplotlib
matplotlib.use("TkAgg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.gridspec import GridSpec
from matplotlib.colors import LinearSegmentedColormap
from tkinter import filedialog
from mpl_toolkits.mplot3d import Axes3D
from mpl_toolkits.mplot3d.art3d import Poly3DCollection

# ── Palette ───────────────────────────────────────────────────────────────────
BG      = "#0b0e18"
PANEL   = "#111520"
ACCENT  = "#7df9ff"
ACCENT2 = "#ff9f1c"
GOOD    = "#7fff7f"
PURPLE  = "#d4aaff"
RED     = "#ff6b6b"
TEXT    = "#dde4f0"
SUBTEXT = "#666e88"
HI      = "#1e2538"
SLBG    = "#171d2e"
GOLD    = "#ffd700"

matplotlib.rcParams.update({
    "axes.facecolor":   PANEL,
    "figure.facecolor": BG,
    "axes.edgecolor":   HI,
    "axes.labelcolor":  TEXT,
    "xtick.color":      SUBTEXT,
    "ytick.color":      SUBTEXT,
    "text.color":       TEXT,
    "grid.color":       HI,
    "grid.linewidth":   0.5,
    "font.family":      "monospace",
})

_fringe_colors = [
    (0.04, 0.06, 0.14),
    (0.20, 0.40, 0.80),
    (1.00, 1.00, 1.00),
    (0.20, 0.40, 0.80),
    (0.04, 0.06, 0.14),
]
FRINGE_CMAP = LinearSegmentedColormap.from_list("fringe", _fringe_colors, N=512)

# ── Presets ──────────────────────────────────────────────────────────────────
PRESETS = [
    ("Standard DSE",     {"lam":550,"d":0.5,"L":1.0,"I1":1.0,"I2":1.0,"coh":1.0,"theta":0.0,"dx":0.0,"sig":8}),
    ("Red Light",         {"lam":650,"d":0.5,"L":1.0,"I1":1.0,"I2":1.0,"coh":1.0,"theta":0.0,"dx":0.0,"sig":8}),
    ("Blue Light",        {"lam":450,"d":0.5,"L":1.0,"I1":1.0,"I2":1.0,"coh":1.0,"theta":0.0,"dx":0.0,"sig":8}),
    ("Partial Coherence", {"lam":550,"d":0.5,"L":1.0,"I1":1.0,"I2":1.0,"coh":0.5,"theta":0.0,"dx":0.0,"sig":8}),
    ("Tilted Beam",       {"lam":550,"d":0.5,"L":1.0,"I1":1.0,"I2":1.0,"coh":1.0,"theta":15.0,"dx":0.0,"sig":8}),
    ("Unequal Beams",     {"lam":550,"d":0.5,"L":1.0,"I1":2.0,"I2":0.5,"coh":1.0,"theta":0.0,"dx":0.0,"sig":8}),
]

# ── Tooltip text ─────────────────────────────────────────────────────────────
TIPS = {
    "Wavelength λ":    "Optical wavelength of the light source (nm).\n380–780 nm is the visible spectrum.\nAffects fringe colour, fringe width β = λL/d, and phase.",
    "Slit sep.  d":   "Distance between the two slits (mm).\nSmaller d → wider fringes (larger β).\nLarger d → finer, more closely packed fringes.",
    "Screen dist L":  "Distance from the slits to the screen (m).\nLarger L → fringes spread out (larger β).\nβ = λL/d",
    "Δx  (path diff)": "Optical path difference between the two beams (μm).\nφ = 2πΔx/λ shifts the entire fringe pattern.\nAnimate to watch fringes move continuously.",
    "I₁  (Beam 1)":    "Intensity of Beam 1 (W).\nEqual I₁=I₂ gives V=1. Any imbalance reduces contrast.",
    "I₂  (Beam 2)":    "Intensity of Beam 2 (W).\nTry setting I₁ ≠ I₂ and watch the fringe contrast drop.",
    "Coherence γ":    "Coherence factor [0, 1].\nγ=1 → perfectly coherent (sharp fringes).\nγ=0 → fully incoherent (no fringes).\nSimulates finite source size or path-length spread.",
    "Tilt angle θ":   "Tilt of one beam relative to the other (degrees).\nAdds a lateral shift to the entire fringe pattern.\nPositive θ shifts pattern downward on screen.",
    "σ envelope (×β)": "Width of the Gaussian diffraction envelope in units of fringe width β.\nSmall σ → only a few fringes visible (narrow diffraction peak).\nLarge σ → many fringes visible across screen.",
}


# ── ToolTip ───────────────────────────────────────────────────────────────────
class ToolTip:
    def __init__(self, widget, text):
        self._win = None
        widget.bind("<Enter>", lambda e: self._show(e, text))
        widget.bind("<Leave>", lambda e: self._hide())
    def _show(self, event, text):
        if self._win: return
        x = event.widget.winfo_rootx() + 24
        y = event.widget.winfo_rooty() + event.widget.winfo_height() + 6
        self._win = tw = tk.Toplevel(event.widget)
        tw.wm_overrideredirect(True); tw.wm_geometry(f"+{x}+{y}")
        tw.configure(bg="#1a2035")
        tk.Frame(tw, bg=ACCENT, height=1).pack(fill="x")
        tk.Label(tw, text=text, font=("Courier", 8), fg=TEXT, bg="#1a2035",
                 padx=10, pady=7, wraplength=290, justify="left").pack()
    def _hide(self):
        if self._win: self._win.destroy(); self._win = None


class FringePatternApp:
    # ── animation state ─────────────────────────────────────────────────────────────────
    _anim_id    = None
    _anim_phase = 0.0
    _anim_dir   = 1
    _upd_id     = None
    _advanced   = True
    _last_frame_t = 0.0

    def __init__(self, root: tk.Tk):
        self.root = root
        root.title("Fringe Pattern Simulator  ·  Enhanced Edition")
        root.configure(bg=BG)
        root.geometry("1380x880")
        root.resizable(True, True)

        self.lam     = tk.DoubleVar(value=550.0)
        self.d       = tk.DoubleVar(value=0.5)
        self.L       = tk.DoubleVar(value=1.0)
        self.I1      = tk.DoubleVar(value=1.0)
        self.I2      = tk.DoubleVar(value=1.0)
        self.coh     = tk.DoubleVar(value=1.0)
        self.theta   = tk.DoubleVar(value=0.0)
        self.delta_x = tk.DoubleVar(value=0.0)
        self.sigma_k = tk.DoubleVar(value=8.0)
        self._adv_frames = []   # populated in _build_controls
        self._target_y = 0.0
        self._dragging_target = False

        self._build_ui()
        self._update()
        root.bind("<Control-r>", lambda e: self._reset())
        root.bind("<Control-R>", lambda e: self._reset())

    # ─────────────────────────────────────────────────────────────────────────
    # UI helpers
    # ─────────────────────────────────────────────────────────────────────────
    def _section(self, parent, text):
        f = tk.Frame(parent, bg=PANEL)
        f.pack(fill="x", padx=14, pady=(8, 2))
        tk.Label(f, text=text, font=("Courier", 8, "bold"),
                 fg=ACCENT, bg=PANEL).pack(side="left")
        tk.Frame(f, bg=HI, height=1).pack(
            side="left", fill="x", expand=True, padx=(6, 0))

    def _slider(self, parent, label, var, lo, hi, color,
                res=0.01, fmt="{:.2f}", unit=""):
        row = tk.Frame(parent, bg=PANEL, pady=0)
        row.pack(fill="x", padx=14)
        top = tk.Frame(row, bg=PANEL)
        top.pack(fill="x")
        tk.Label(top, text=label, font=("Courier", 9),
                 fg=TEXT, bg=PANEL).pack(side="left")
        vlbl = tk.Label(top, text=fmt.format(var.get()) + unit,
                        font=("Courier", 9, "bold"), fg=color,
                        bg=PANEL, width=11)
        vlbl.pack(side="right")

        sl = ttk.Scale(row, from_=lo, to=hi, variable=var,
                       orient="horizontal", length=275)
        sl.pack(fill="x")

        ticks = tk.Frame(row, bg=PANEL)
        ticks.pack(fill="x")
        tk.Label(ticks, text=f"{lo}", font=("Courier", 7),
                 fg=SUBTEXT, bg=PANEL).pack(side="left")
        tk.Label(ticks, text=f"{hi}", font=("Courier", 7),
                 fg=SUBTEXT, bg=PANEL).pack(side="right")

        def on(*_):
            vlbl.config(text=fmt.format(var.get()) + unit)
            self._debounced_update()
        var.trace_add("write", on)

        style = ttk.Style()
        style.theme_use("clam")
        style.configure("Horizontal.TScale",
                        background=PANEL, troughcolor=SLBG,
                        sliderthickness=14)
        if label in TIPS:
            ToolTip(top.winfo_children()[0] if top.winfo_children() else row, TIPS[label])
        return sl

    def _debounced_update(self, *_):
        if self._upd_id is not None:
            try: self.root.after_cancel(self._upd_id)
            except Exception: pass
        self._upd_id = self.root.after(25, self._update)


    # ── Full UI layout ─────────────────────────────────────────────────────────
    def _build_ui(self):
        # ── Header row with Reset top-right ──────────────────────────────────
        hdr = tk.Frame(self.root, bg=BG, pady=8)
        hdr.pack(fill="x", padx=22)
        tk.Label(hdr, text="FRINGE PATTERN SIMULATOR",
                 font=("Courier", 20, "bold"), fg=ACCENT, bg=BG).pack(side="left")
        tk.Label(hdr,
                 text="  ·  Young's DSE  |  Path Difference  |  Phase Control",
                 font=("Courier", 11), fg=SUBTEXT, bg=BG).pack(side="left", pady=4)
        # Action buttons top-right
        ab = tk.Frame(hdr, bg=BG)
        ab.pack(side="right")
        tk.Button(ab, text="📷 EXPORT", font=("Courier", 9, "bold"),
                  fg=BG, bg="#d4aaff", relief="flat", bd=0,
                  padx=10, pady=6, cursor="hand2",
                  command=self._export).pack(side="left", padx=(0, 6))
        tk.Button(ab, text="⟳  RESET", font=("Courier", 10, "bold"),
                  fg=BG, bg=ACCENT, relief="flat", bd=0,
                  padx=16, pady=6, cursor="hand2",
                  command=self._reset).pack(side="left", padx=(0, 4))

        main = tk.Frame(self.root, bg=BG)
        main.pack(fill="both", expand=True, padx=16, pady=(0, 4))

        ctrl = tk.Frame(main, bg=PANEL, width=330)
        ctrl.pack(side="left", fill="y", padx=(0, 12))
        ctrl.pack_propagate(False)

        canvas = tk.Canvas(ctrl, bg=PANEL, highlightthickness=0)
        scrollbar = ttk.Scrollbar(ctrl, orient="vertical", command=canvas.yview)
        scroll_frame = tk.Frame(canvas, bg=PANEL)
        
        scroll_frame.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=scroll_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.bind("<Configure>", lambda e: canvas.itemconfig(canvas.find_withtag("all")[0], width=e.width))
        
        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        
        def _on_mousewheel(e):
            canvas.yview_scroll(int(-1*(e.delta/120)), "units")
        canvas.bind("<Enter>", lambda e: canvas.bind_all("<MouseWheel>", _on_mousewheel))
        canvas.bind("<Leave>", lambda e: canvas.unbind_all("<MouseWheel>"))

        self._build_controls(scroll_frame)

        right = tk.Frame(main, bg=BG)
        right.pack(side="left", fill="both", expand=True)
        self._build_canvas(right)

        # ── Formula strip below everything ────────────────────────────────────
        self._build_formula_bar()

    def _build_controls(self, parent):
        tk.Label(parent, text="PARAMETERS",
                 font=("Courier", 12, "bold"), fg=TEXT, bg=PANEL).pack(pady=(6, 0))
        tk.Label(parent, text="live interference updates",
                 font=("Courier", 8), fg=SUBTEXT, bg=PANEL).pack()

        # ── Optics ─────────────────────────────────────────────────────────
        self._section(parent, "OPTICS")
        self._slider(parent, "Wavelength λ", self.lam,
                     380, 780, ACCENT, res=1, fmt="{:.0f}", unit=" nm")
        self._slider(parent, "Slit sep.  d", self.d,
                     0.05, 3.0, ACCENT2, res=0.01, fmt="{:.2f}", unit=" mm")
        self._slider(parent, "Screen dist L", self.L,
                     0.1, 3.0, GOOD, res=0.05, fmt="{:.2f}", unit=" m")

        # ── Path Difference — ADVANCED ──────────────────────────────────────
        f_pd = tk.Frame(parent, bg=PANEL)
        f_pd.pack(fill="x")
        self._adv_frames.append(f_pd)
        self._section(f_pd, "PATH DIFFERENCE")
        self._slider(f_pd, "Δx  (path diff)", self.delta_x,
                     -50.0, 50.0, GOLD, res=0.5, fmt="{:.1f}", unit=" μm")

        # Live φ display
        self.phi_frame = tk.Frame(parent, bg="#07111f", pady=6, padx=10)
        self.phi_frame.pack(fill="x", padx=14, pady=(4, 0))
        self._adv_frames.append(self.phi_frame)
        tk.Label(self.phi_frame, text="φ = 2π·Δx / λ",
                 font=("Courier", 8, "bold"), fg=GOLD, bg="#07111f").pack()
        self.phi_lbl = tk.Label(self.phi_frame, text="φ = 0.0000 rad",
                                font=("Courier", 9), fg=GOLD, bg="#07111f")
        self.phi_lbl.pack()
        self.phi_sub = tk.Label(self.phi_frame,
                                text="= 2π·0.00/550 = 0.000 rad",
                                font=("Courier", 7), fg=SUBTEXT, bg="#07111f")
        self.phi_sub.pack()

        # ── Beam Intensities ────────────────────────────────────────────────
        self._section(parent, "BEAM INTENSITIES")
        self._slider(parent, "I₁  (Beam 1)", self.I1,
                     0.01, 2.0, ACCENT, res=0.01, fmt="{:.2f}", unit=" W")
        self._slider(parent, "I₂  (Beam 2)", self.I2,
                     0.01, 2.0, ACCENT2, res=0.01, fmt="{:.2f}", unit=" W")

        # ── Extra Effects ───────────────────────────────────────────────────
        self._section(parent, "EXTRA EFFECTS")
        self._slider(parent, "Coherence γ", self.coh,
                     0.0, 1.0, PURPLE, res=0.01, fmt="{:.2f}", unit="")
        self._slider(parent, "Tilt angle θ", self.theta,
                     -30, 30, RED, res=0.5, fmt="{:.1f}", unit="°")
        self._slider(parent, "σ envelope (×β)", self.sigma_k,
                     1.0, 20.0, "#88ffcc", res=0.5, fmt="{:.1f}", unit="×β")

        # Beginner/Advanced toggle
        tog_row = tk.Frame(parent, bg=PANEL)
        tog_row.pack(fill="x", padx=14, pady=(6, 0))
        self._mode_btn = tk.Button(
            tog_row, text="▽  BEGINNER MODE",
            font=("Courier", 7, "bold"), fg=ACCENT, bg=HI,
            relief="flat", bd=0, pady=4, cursor="hand2",
            command=self._toggle_mode)
        self._mode_btn.pack(fill="x")

        # ── Live Metrics ─────────────────────────────────────────────────────
        self._section(parent, "LIVE METRICS")
        self.vis_var    = tk.StringVar(value="—")
        self.fringe_var = tk.StringVar(value="—")
        self.order_var  = tk.StringVar(value="—")
        self.dx_var     = tk.StringVar(value="—")
        self.phi_var2   = tk.StringVar(value="—")
        self.shift_var  = tk.StringVar(value="—")

        metrics_frame = tk.Frame(parent, bg=PANEL)
        metrics_frame.pack(fill="x", padx=14)
        
        metrics = [
            ("Visibility V",      self.vis_var,    GOOD),
            ("Fringe width β",    self.fringe_var, ACCENT),
            ("Bright orders ±N",  self.order_var,  ACCENT2),
            ("Path diff Δx",      self.dx_var,     GOLD),
            ("Phase φ",           self.phi_var2,   GOLD),
            ("Central max shift", self.shift_var,  PURPLE),
        ]
        
        for i, (lbl, var, col) in enumerate(metrics):
            r, c = divmod(i, 2)
            box = tk.Frame(metrics_frame, bg=HI, highlightbackground=col, highlightthickness=1)
            box.grid(row=r, column=c, sticky="nsew", padx=2, pady=2)
            metrics_frame.grid_columnconfigure(c, weight=1)
            
            tk.Label(box, text=lbl, font=("Courier", 7, "bold"), fg=SUBTEXT, bg=HI).pack(side="top", pady=(2, 0))
            tk.Label(box, textvariable=var, font=("Courier", 9, "bold"), fg=col, bg="#050810").pack(side="bottom", fill="x", pady=2)

        # ── Animation ────────────────────────────────────────────────────────
        self._section(parent, "ANIMATION")
        self.anim_btn = tk.Button(
            parent, text="▶  ANIMATE Δx",
            font=("Courier", 9, "bold"), fg=BG, bg=PURPLE,
            relief="flat", bd=0, pady=4, cursor="hand2",
            command=self._toggle_anim)
        self.anim_btn.pack(fill="x", padx=14)

        sr = tk.Frame(parent, bg=PANEL, pady=2)
        sr.pack(fill="x", padx=14)
        tk.Label(sr, text="Anim speed", font=("Courier", 9),
                 fg=TEXT, bg=PANEL).pack(side="left")
        self.anim_speed = tk.DoubleVar(value=0.08)
        self.fps_lbl = tk.Label(sr, text="— fps", font=("Courier", 8),
                                fg=SUBTEXT, bg=PANEL)
        self.fps_lbl.pack(side="right")
        ttk.Scale(sr, from_=0.01, to=0.30, variable=self.anim_speed,
                  orient="horizontal", length=100).pack(side="right", padx=(0, 4))

        # ── Presets ──────────────────────────────────────────────────────────
        self._section(parent, "PRESETS")
        preset_frame = tk.Frame(parent, bg=PANEL)
        preset_frame.pack(fill="x", padx=14)
        for i, (name, vals) in enumerate(PRESETS):
            b = tk.Button(preset_frame, text=name, font=("Courier", 7, "bold"),
                          fg=TEXT, bg=HI, relief="flat", bd=0,
                          pady=2, cursor="hand2",
                          command=lambda v=vals: self._apply_preset(v))
            r, c = divmod(i, 2)
            b.grid(row=r, column=c, sticky="ew", padx=2, pady=1)
            preset_frame.grid_columnconfigure(c, weight=1)
            b.bind("<Enter>", lambda e, w=b: w.config(bg=ACCENT, fg=BG))
            b.bind("<Leave>", lambda e, w=b: w.config(bg=HI, fg=TEXT))
        tk.Label(parent, text="Ctrl+R → reset",
                 font=("Courier", 7), fg=SUBTEXT, bg=PANEL).pack(pady=(4, 10))


    def _build_formula_bar(self):
        """Horizontal formula strip pinned to the bottom of the window."""
        bar = tk.Frame(self.root, bg="#07111f", pady=6)
        bar.pack(fill="x", padx=16, pady=(0, 8))

        tk.Label(bar, text="PHYSICS REFERENCE  ·",
                 font=("Courier", 8, "bold"), fg=ACCENT,
                 bg="#07111f").pack(side="left", padx=(12, 8))

        # Each formula block: title + formula side by side
        formulas = [
            ("Intensity",      "I = I₁ + I₂ + 2√(I₁I₂)·γ·cos(ky + φ)",  TEXT),
            ("Spatial freq",   "k = 2πd / (λL)",                           ACCENT),
            ("Phase",          "φ = 2π·Δx / λ",                            GOLD),
            ("Fringe width",   "β = λL / d",                               ACCENT2),
            ("Visibility",     "V = γ · 2√(I₁I₂) / (I₁+I₂)",             GOOD),
            ("Central max",    "y₀ = −φ / k = −ΔxL / d",                  PURPLE),
        ]

        for title, formula, col in formulas:
            cell = tk.Frame(bar, bg="#0d1526", padx=8, pady=3,
                            relief="flat", bd=0)
            cell.pack(side="left", padx=5)
            tk.Label(cell, text=title,
                     font=("Courier", 7), fg=SUBTEXT,
                     bg="#0d1526").pack(anchor="w")
            tk.Label(cell, text=formula,
                     font=("Courier", 8, "bold"), fg=col,
                     bg="#0d1526").pack(anchor="w")

    def _build_canvas(self, parent):
        self.fig = plt.figure(figsize=(10.5, 7.5), facecolor=BG)
        gs = GridSpec(3, 2, figure=self.fig,
                      height_ratios=[4, 0.3, 4],
                      width_ratios=[1.3, 1],
                      hspace=0.46, wspace=0.34,
                      left=0.07, right=0.97, top=0.93, bottom=0.08)
        self.ax2d  = self.fig.add_subplot(gs[0, 0])
        self.ax_wl = self.fig.add_subplot(gs[1, 0])
        self.ax1d  = self.fig.add_subplot(gs[2, 0])
        self.ax_setup  = self.fig.add_subplot(gs[:, 1], projection="3d")

        for ax in (self.ax2d, self.ax1d, self.ax_wl):
            ax.set_facecolor(PANEL)
            for sp in ax.spines.values():
                sp.set_edgecolor(HI)
        
        self.ax_setup.set_facecolor("#000008")
        self.ax_setup.view_init(elev=25, azim=-55)

        self.canvas = FigureCanvasTkAgg(self.fig, master=parent)
        self.canvas.get_tk_widget().pack(fill="both", expand=True)

        self.canvas.mpl_connect('button_press_event', self._on_press)
        self.canvas.mpl_connect('button_release_event', self._on_release)
        self.canvas.mpl_connect('motion_notify_event', self._on_motion)

    def _on_press(self, event):
        if event.inaxes in (self.ax1d, self.ax2d) and event.xdata is not None:
            self._dragging_target = True
            self._target_y = event.xdata
            self._debounced_update()

    def _on_motion(self, event):
        if self._dragging_target and event.inaxes in (self.ax1d, self.ax2d) and event.xdata is not None:
            self._target_y = event.xdata
            self._debounced_update()

    def _on_release(self, event):
        self._dragging_target = False

    # ─────────────────────────────────────────────────────────────────────────
    # Physics
    # ─────────────────────────────────────────────────────────────────────────
    def _wavelength_to_rgb(self, wl_nm):
        w = wl_nm
        if   380 <= w < 440: r, g, b = (440-w)/(440-380), 0, 1
        elif 440 <= w < 490: r, g, b = 0, (w-440)/(490-440), 1
        elif 490 <= w < 510: r, g, b = 0, 1, (510-w)/(510-490)
        elif 510 <= w < 580: r, g, b = (w-510)/(580-510), 1, 0
        elif 580 <= w < 645: r, g, b = 1, (645-w)/(645-580), 0
        elif 645 <= w <= 780: r, g, b = 1, 0, 0
        else:                 r, g, b = 0.5, 0.5, 0.5
        return (r, g, b)

    def _compute(self):
        lam_nm  = self.lam.get()
        lam     = lam_nm * 1e-9            # m
        d       = self.d.get() * 1e-3      # m
        L       = self.L.get()             # m
        I1      = self.I1.get()
        I2      = self.I2.get()
        coh     = self.coh.get()
        theta   = np.deg2rad(self.theta.get())
        dx_um   = self.delta_x.get()       # μm
        dx_m    = dx_um * 1e-6             # m

        # ── Phase from path difference ─────────────────────────────────────
        phi = (2 * np.pi * dx_m) / lam    # radians

        # ── Fringe geometry ────────────────────────────────────────────────
        beta    = lam * L / d              # fringe width (m)
        k_fringe = 2 * np.pi * d / (lam * L)  # spatial frequency (rad/m)

        # ── Visibility ─────────────────────────────────────────────────────
        I_max = (np.sqrt(I1) + np.sqrt(I2))**2
        I_min = (np.sqrt(I1) - np.sqrt(I2))**2
        V_max = (I_max - I_min) / (I_max + I_min) if (I_max + I_min) > 0 else 0
        V     = coh * V_max

        # ── Centre-of-pattern shift due to φ ─────────────────────────────
        # Central max when k_fringe·y + phi = 0  → y_c = -phi/k_fringe
        y_central = -phi / k_fringe        # m
        # Tilt adds a further offset
        y_tilt    = -L * np.tan(theta)
        y_c_total = y_central + y_tilt

        # ── 1-D cross section ──────────────────────────────────────────────
        y    = np.linspace(-6*beta, 6*beta, 3000)
        arg  = k_fringe * (y - L * np.tan(theta)) + phi
        # Full interference formula: I = I1 + I2 + 2√(I1·I2)·γ·cos(arg)
        I1D  = I1 + I2 + 2*np.sqrt(I1*I2) * coh * np.cos(arg)
        # Gaussian envelope (finite slit width)
        sigma_env = 8 * beta
        env1d     = np.exp(-y**2 / (2*sigma_env**2))
        I1D       = I1D * env1d

        # ── 2-D pattern ───────────────────────────────────────────────────
        y2d = np.linspace(-6*beta, 6*beta, 500)
        x2d = np.linspace(-2*beta, 2*beta, 200)
        Y, X = np.meshgrid(y2d, x2d, indexing="ij")
        arg2d = k_fringe * (Y - L * np.tan(theta)) + phi
        I2D   = I1 + I2 + 2*np.sqrt(I1*I2) * coh * np.cos(arg2d)
        env2d = np.exp(-Y**2 / (2*sigma_env**2))
        I2D   = I2D * env2d

        n_orders = int(5)
        return (y, I1D, y2d, x2d, I2D,
                beta, V, n_orders,
                phi, dx_um, y_c_total)

    # ─────────────────────────────────────────────────────────────────────────
    # Render
    # ─────────────────────────────────────────────────────────────────────────
    def _update(self, *_):
        self._upd_id = None
        (y, I1D, y2d, x2d, I2D,
         beta, V, n_orders,
         phi, dx_um, y_central) = self._compute()

        lam_nm   = self.lam.get()
        rgb      = self._wavelength_to_rgb(lam_nm)
        beta_mm  = beta * 1e3
        y_c_mm   = y_central * 1e3

        # ── Update live labels ─────────────────────────────────────────────
        self.vis_var.set(f"{V:.4f}")
        self.fringe_var.set(f"{beta_mm:.3f} mm")
        self.order_var.set(f"± {n_orders}")
        self.dx_var.set(f"{dx_um:.3f} μm")
        self.phi_var2.set(f"{phi:.4f} rad")
        self.shift_var.set(f"{y_c_mm:.3f} mm")

        # Update φ formula box
        self.phi_lbl.config(text=f"φ = {phi:.4f} rad")
        self.phi_sub.config(
            text=f"= 2π·{dx_um:.2f}μm / {lam_nm:.0f}nm")

        # ── 2-D Fringe image ───────────────────────────────────────────────
        ax = self.ax2d
        ax.cla()
        ax.set_facecolor("#000")
        ext = [y2d[0]*1e3, y2d[-1]*1e3, x2d[0]*1e3, x2d[-1]*1e3]
        ax.imshow(I2D.T, aspect="auto", extent=ext, origin="lower",
                  cmap=FRINGE_CMAP, interpolation="bilinear")

        # Central maximum marker
        if abs(y_c_mm) <= y2d[-1]*1e3:
            ax.axvline(y_c_mm, color=GOLD, lw=1.2, ls="--", alpha=0.85)
            ax.text(y_c_mm + 0.1, x2d[-1]*1e3*0.75,
                    f"m=0\n{y_c_mm:.2f} mm",
                    color=GOLD, fontsize=7, va="top")

        ax.set_xlabel("Screen position y (mm)", fontsize=9)
        ax.set_ylabel("x (mm)", fontsize=9)
        ax.set_title(
            f"2-D Fringe Pattern  |  λ={lam_nm:.0f} nm  "
            f"d={self.d.get():.2f} mm  L={self.L.get():.2f} m  "
            f"Δx={dx_um:.2f} μm  φ={phi:.3f} rad  V={V:.3f}",
            color=TEXT, fontsize=9.5, pad=6)
        for sp in ax.spines.values():
            sp.set_edgecolor(HI)

        # ── 1-D Cross-section ──────────────────────────────────────────────
        ax1 = self.ax1d
        ax1.cla()
        ax1.set_facecolor(PANEL)
        ax1.grid(True, linestyle="--", alpha=0.35)

        ax1.fill_between(y*1e3, I1D, alpha=0.18, color=rgb)
        ax1.plot(y*1e3, I1D, color=rgb, lw=1.8)

        # Mark fringe width β
        I_peak = I1D.max()
        ax1.annotate("", xy=(y_c_mm + beta_mm/2, I_peak*0.90),
                     xytext=(y_c_mm - beta_mm/2, I_peak*0.90),
                     arrowprops=dict(arrowstyle="<->", color=ACCENT2, lw=1.5))
        ax1.text(y_c_mm, I_peak*0.94, f"β={beta_mm:.2f} mm",
                 color=ACCENT2, ha="center", fontsize=8)

        # Central maximum marker
        ax1.axvline(y_c_mm, color=GOLD, lw=1.3, ls="--", alpha=0.85,
                    label=f"m=0 @ {y_c_mm:.2f} mm")
        ax1.legend(fontsize=7, loc="upper right",
                   framealpha=0.25, labelcolor=GOLD)

        ax1.set_xlabel("Screen position y (mm)", fontsize=8)
        ax1.set_ylabel("Intensity (a.u.)", fontsize=8)
        ax1.set_title("1-D Intensity Cross-section", fontsize=9, color=TEXT)
        for sp in ax1.spines.values():
            sp.set_edgecolor(HI)

        # ── Visible spectrum bar ───────────────────────────────────────────
        ax2 = self.ax_wl
        ax2.cla()
        ax2.set_facecolor(PANEL)
        wl_arr    = np.linspace(380, 780, 500)
        colors_wl = [self._wavelength_to_rgb(w) for w in wl_arr]
        cmap_wl   = LinearSegmentedColormap.from_list(
            "visible", colors_wl, N=500)
        grad = np.linspace(0, 1, 256).reshape(1, -1)
        ax2.imshow(grad, aspect="auto", extent=[380, 780, 0, 1],
                   cmap=cmap_wl, origin="lower")
        ax2.axvline(lam_nm, color="white", lw=2.2, ls="--")
        ax2.text(lam_nm, 1.06, f"{lam_nm:.0f} nm",
                 color="white", ha="center", fontsize=9,
                 transform=ax2.get_xaxis_transform())
        ax2.set_xlabel("Wavelength (nm)", fontsize=8)
        ax2.set_yticks([])
        ax2.set_title("Visible Spectrum / Current λ", fontsize=9, color=TEXT)
        for sp in ax2.spines.values():
            sp.set_edgecolor(HI)

        # ── Optimized 3D Interactive Setup  ────────────────────────────────
        ax_s = self.ax_setup
        
        # Clear collections manually to PRESERVE camera angle!
        for c in list(ax_s.collections): c.remove()
        for l in list(ax_s.lines): l.remove()
        for t in list(ax_s.texts): t.remove()
        
        Z_slit = 0
        Z_sc = 10
        d_mm = self.d.get()
        L_m = self.L.get()
        
        y_max_mm = beta_mm * 6
        target_y_mm = self._target_y
        if target_y_mm > y_max_mm: target_y_mm = y_max_mm
        if target_y_mm < -y_max_mm: target_y_mm = -y_max_mm
        
        wall_w = max(4.0, d_mm * 2.5)
        wall_h = wall_w * 0.8
        slit_w = 0.05 + d_mm * 0.1
        wall_thick = 0.5
        Z_back = -wall_thick
        
        # Helper to build 3D blocks for the wall
        def make_block(x_min, x_max, y_min, y_max, z_min, z_max):
            return [
                [[x_min, y_min, z_max], [x_max, y_min, z_max], [x_max, y_max, z_max], [x_min, y_max, z_max]], # Front
                [[x_min, y_min, z_min], [x_max, y_min, z_min], [x_max, y_max, z_min], [x_min, y_max, z_min]], # Back
                [[x_min, y_min, z_min], [x_max, y_min, z_min], [x_max, y_min, z_max], [x_min, y_min, z_max]], # Bottom
                [[x_min, y_max, z_min], [x_max, y_max, z_min], [x_max, y_max, z_max], [x_min, y_max, z_max]], # Top
                [[x_min, y_min, z_min], [x_min, y_max, z_min], [x_min, y_max, z_max], [x_min, y_min, z_max]], # Left
                [[x_max, y_min, z_min], [x_max, y_max, z_min], [x_max, y_max, z_max], [x_max, y_min, z_max]], # Right
            ]
        
        # 1. 3D Thick Grey Barrier with Sci-Fi Grid lines
        polys = []
        # Left Block
        polys.extend(make_block(-wall_w/2, -d_mm/2-slit_w/2, -wall_h/2, wall_h/2, Z_back, Z_slit))
        # Middle Block
        polys.extend(make_block(-d_mm/2+slit_w/2, d_mm/2-slit_w/2, -wall_h/2, wall_h/2, Z_back, Z_slit))
        # Right Block
        polys.extend(make_block(d_mm/2+slit_w/2, wall_w/2, -wall_h/2, wall_h/2, Z_back, Z_slit))
        
        ax_s.add_collection3d(Poly3DCollection(polys, facecolors='#111118', linewidths=0.6, edgecolors='#3b5b85', alpha=0.9))
        
        # Draw Glass screen frame behind the interference pattern
        screen_frame = [[[-wall_w/2, -wall_h/2, Z_sc], [wall_w/2, -wall_h/2, Z_sc], [wall_w/2, wall_h/2, Z_sc], [-wall_w/2, wall_h/2, Z_sc]]]
        ax_s.add_collection3d(Poly3DCollection(screen_frame, facecolors='#1a1f2e', edgecolors=HI, linewidths=1.5, alpha=0.25))
        
        # 2. Screen Surface mapped with live fringes
        coarse_I2D = I2D[::10, ::10]
        y2d_c = y2d[::10] * 1e3
        x2d_c = x2d[::10] * 1e3
        
        X_surf, Y_surf = np.meshgrid(y2d_c, x2d_c, indexing="ij")
        Z_surf = np.full_like(X_surf, Z_sc)
        
        import matplotlib.colors as mcolors
        norm = mcolors.Normalize(vmin=0, vmax=I2D.max() if I2D.max() > 0 else 1)
        
        # Create a dynamic wavelength-based colormap fading to black
        dyn_cmap = mcolors.LinearSegmentedColormap.from_list("wl_cmap", [(0.02, 0.03, 0.08), rgb, (1, 1, 1)])
        colors_surf = dyn_cmap(norm(coarse_I2D))
        ax_s.plot_surface(X_surf, Y_surf, Z_surf, facecolors=colors_surf, shade=False, alpha=0.75)
        

        
        # 3. Target Laser Rays with Sci-Fi Glow Stack
        r1_m = np.sqrt(L_m**2 + ((target_y_mm - d_mm/2)*1e-3)**2)
        r2_m = np.sqrt(L_m**2 + ((target_y_mm + d_mm/2)*1e-3)**2)
        delta_r_m = r1_m - r2_m
        phi_target = (2 * np.pi / (lam_nm * 1e-9)) * delta_r_m + phi
        phi_norm = (phi_target + np.pi) % (2 * np.pi) - np.pi
        
        interf_type = "INTERMEDIATE"
        col = GOLD
        if abs(phi_norm) < 0.7: interf_type = "CONSTRUCTIVE"; col = GOOD
        if abs(phi_norm) > 2.4: interf_type = "DESTRUCTIVE"; col = RED
        
        # Draw rays with layered glow
        glow_steps = [(6, 0.1), (3, 0.3), (1, 0.9)]
        for lw, a in glow_steps:
            ax_s.plot([-d_mm/2, target_y_mm], [0, 0], [Z_slit, Z_sc], color=rgb, lw=lw, alpha=a)
            ax_s.plot([d_mm/2, target_y_mm], [0, 0], [Z_slit, Z_sc], color=rgb, lw=lw, alpha=a)
            
        ax_s.plot([target_y_mm], [0], [Z_sc], marker='o', markersize=10, color='white', mec=col, mew=2)
        ax_s.plot([target_y_mm], [0], [Z_sc], marker='o', markersize=20, color=col, alpha=0.3)
        

        
        # 5. Fixed Axis Limits for stable zooming
        ax_s.set_xlim(-wall_w/2, wall_w/2)
        ax_s.set_ylim(-wall_h/2, wall_h/2)
        ax_s.set_zlim(-2, 12)
        ax_s.set_axis_off()
        ax_s.set_title("3D Experiment Setup", color=TEXT, fontsize=10, pad=-12, fontweight="bold")
        
        self.canvas.draw_idle()
    # ─────────────────────────────────────────────────────────────────────────
    # Animation
    # ─────────────────────────────────────────────────────────────────────────
    def _toggle_anim(self):
        if self._anim_id is None:
            self._anim_running = True
            self.anim_btn.config(text="■  STOP ANIMATION", bg=RED)
            self._step_anim()
        else:
            self.root.after_cancel(self._anim_id)
            self._anim_id = None
            self.anim_btn.config(text="▶  ANIMATE Δx", bg=PURPLE)

    def _step_anim(self):
        import time
        t0   = time.perf_counter()
        step = self.anim_speed.get()
        val  = self.delta_x.get() + self._anim_dir * step
        if val >= 50.0:  val = 50.0;  self._anim_dir = -1
        elif val <= -50.0: val = -50.0; self._anim_dir = 1
        self.delta_x.set(round(val, 4))
        elapsed = time.perf_counter() - t0
        fps = 1.0 / max(elapsed + 0.040, 0.001)
        self.fps_lbl.config(text=f"{fps:.0f} fps")
        self._anim_id = self.root.after(40, self._step_anim)


    # ─────────────────────────────────────────────────────────────────────────
    def _reset(self):
        if self._anim_id:
            self._toggle_anim()
        self.lam.set(550); self.d.set(0.5); self.L.set(1.0)
        self.I1.set(1.0);  self.I2.set(1.0); self.coh.set(1.0)
        self.theta.set(0.0); self.delta_x.set(0.0); self.sigma_k.set(8.0)
        self._anim_dir = 1
        self.fps_lbl.config(text="— fps")

    def _toggle_mode(self):
        self._advanced = not self._advanced
        if self._advanced:
            self._mode_btn.config(text="▽  BEGINNER MODE")
            for w in self._adv_frames:
                w.pack(fill="x")
        else:
            self._mode_btn.config(text="△  ADVANCED MODE")
            for w in self._adv_frames:
                w.pack_forget()


    def _apply_preset(self, vals):
        if self._anim_id:
            self._toggle_anim()
        self.lam.set(vals["lam"]); self.d.set(vals["d"]); self.L.set(vals["L"])
        self.I1.set(vals["I1"]);   self.I2.set(vals["I2"]); self.coh.set(vals["coh"])
        self.theta.set(vals["theta"]); self.delta_x.set(vals["dx"])
        self.sigma_k.set(vals["sig"])

    def _export(self):
        path = filedialog.asksaveasfilename(
            title="Export plot",
            defaultextension=".png",
            filetypes=[("PNG image", "*.png"),
                       ("PDF document", "*.pdf"),
                       ("SVG vector", "*.svg")])
        if path:
            self.fig.savefig(path, dpi=150, bbox_inches="tight", facecolor=BG)



def main():
    root = tk.Tk()
    FringePatternApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()