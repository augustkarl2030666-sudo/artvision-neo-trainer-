"""Trainer-GUI (Tkinter): Kalibrierung, Simulation, Training, Datensätze, Cache.

Läuft offline; keine Netzwerkfunktionen.
"""
from __future__ import annotations

import io
import json
import random
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from PIL import Image, ImageTk

from .board import BoardModel, Calibration
from .cache import OfflineCache
from .dataset import export_zip, generate_dataset, verify_zip
from .detector import detect_board
from .background import make_background_transparent
from .replay import evaluate_zip
from .render import draw_hit, render_board
from .scoring import GAME_MODES, Throw, create_game
from .simulation import PlayerProfile, heatmap, simulate_match

APP_TITLE = "DartVision NEO Trainer"
CACHE_DIR_NAME = ".dartvision-trainer-cache"


class TrainerApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(APP_TITLE)
        self.geometry("1180x780")
        self.board = BoardModel()
        self.board_image: Image.Image | None = None
        self.calib: Calibration | None = None
        self.photo_ref = None
        self.cache = OfflineCache(Path.home() / CACHE_DIR_NAME)
        self.match_darts: list = []
        self.last_result = None

        self.notebook = ttk.Notebook(self)
        self.notebook.pack(fill="both", expand=True)
        self.tab_calib = ttk.Frame(self.notebook)
        self.tab_sim = ttk.Frame(self.notebook)
        self.tab_train = ttk.Frame(self.notebook)
        self.tab_data = ttk.Frame(self.notebook)
        self.tab_cache = ttk.Frame(self.notebook)
        for tab, title in ((self.tab_calib, "Scheibe & Kalibrierung"),
                           (self.tab_sim, "Match-Simulation"),
                           (self.tab_train, "Ziel-Training"),
                           (self.tab_data, "Trainingsdatensätze"),
                           (self.tab_cache, "Offline-Cache")):
            self.notebook.add(tab, text=title)
        self._build_calib()
        self._build_sim()
        self._build_train()
        self._build_data()
        self._build_cache()

    # ---------- Kalibrierung ----------
    def _build_calib(self):
        bar = ttk.Frame(self.tab_calib)
        bar.pack(fill="x", padx=6, pady=4)
        ttk.Button(bar, text="Foto laden…", command=self.load_image).pack(side="left")
        ttk.Button(bar, text="Automatisch erkennen", command=self.auto_detect).pack(side="left", padx=4)
        ttk.Button(bar, text="Hintergrund transparent", command=self.make_transparent).pack(side="left", padx=4)
        ttk.Button(bar, text="Kalibrierung im Cache sichern", command=self.save_calibration).pack(side="left", padx=4)
        ttk.Label(bar, text="Linksklick=Mitte · Rechtsklick=Doppelring").pack(side="right")

        self.calib_canvas = tk.Canvas(self.tab_calib, bg="#101014", highlightthickness=0)
        self.calib_canvas.pack(fill="both", expand=True, padx=6, pady=4)
        self.calib_canvas.bind("<Button-1>", self._click_center)
        self.calib_canvas.bind("<Button-3>", self._click_radius)
        self.calib_status = ttk.Label(self.tab_calib, text="Kein Bild geladen.")
        self.calib_status.pack(fill="x", padx=6, pady=2)

    def load_image(self):
        path = filedialog.askopenfilename(filetypes=[
            ("Bilder", "*.png *.jpg *.jpeg *.webp *.bmp"), ("Alle Dateien", "*.*")])
        if not path:
            return
        self.board_image = Image.open(path).convert("RGBA")
        self.cache.put_file("board-image", Path(path))
        self._redraw_calib()
        self.calib_status.config(text=f"Geladen: {path} (SHA im Offline-Cache gesichert)")

    def auto_detect(self):
        if self.board_image is None:
            messagebox.showinfo(APP_TITLE, "Zuerst ein Foto laden.")
            return
        det = detect_board(self.board_image.convert("RGB"))
        if det is None:
            messagebox.showwarning(APP_TITLE, "Keine Scheibe erkannt. Bitte Mitte und Doppelring von Hand setzen.")
            return
        self.calib = det.to_calibration()
        self._redraw_calib()
        self.calib_status.config(
            text=f"Erkannt: Mitte={tuple(round(v, 1) for v in det.center)} r={det.radius_px:.0f}px "
                 f"Konfidenz={det.confidence:.2f} [{det.source}] — bitte visuell prüfen!")

    def make_transparent(self):
        if self.board_image is None:
            messagebox.showinfo(APP_TITLE, "Zuerst ein Foto laden.")
            return
        self.board_image = make_background_transparent(self.board_image)
        buf = io.BytesIO()
        self.board_image.save(buf, "PNG")
        self.cache.put_bytes("board-alpha", buf.getvalue(), "board-alpha.png")
        self._redraw_calib()

    def save_calibration(self):
        if self.calib is None:
            messagebox.showinfo(APP_TITLE, "Keine Kalibrierung vorhanden.")
            return
        payload = json.dumps({
            "format": "dartvision-trainer-calibration/1",
            "center_x": self.calib.center_x, "center_y": self.calib.center_y,
            "scale": self.calib.scale,
        }, indent=2, sort_keys=True).encode("utf-8")
        self.cache.put_bytes("calibration", payload, "calibration.json")
        self.calib_status.config(text=f"Kalibrierung gesichert (SHA {payload[:0]}{len(payload)} Bytes im Cache).")

    def _click_center(self, event):
        if self.board_image is None:
            return
        if self.calib is None:
            self.calib = Calibration(event.x, event.y, 1.0)
        else:
            self.calib = Calibration(event.x, event.y, self.calib.scale)
        self._redraw_calib()

    def _click_radius(self, event):
        if self.board_image is None or self.calib is None:
            messagebox.showinfo(APP_TITLE, "Erst die Mitte setzen (Linksklick).")
            return
        r = ((event.x - self.calib.center_x) ** 2 + (event.y - self.calib.center_y) ** 2) ** 0.5
        if r < 5:
            return
        self.calib = Calibration(self.calib.center_x, self.calib.center_y, r / self.board.r_double_out)
        self._redraw_calib()

    def _display_image(self, img: Image.Image, canvas: tk.Canvas):
        cw = max(canvas.winfo_width(), 400)
        ch = max(canvas.winfo_height(), 300)
        copy = img.copy()
        copy.thumbnail((cw, ch))
        return copy

    def _redraw_calib(self):
        canvas = self.calib_canvas
        canvas.delete("all")
        if self.board_image is None:
            return
        disp = self._display_image(self.board_image, canvas)
        self.photo_ref = ImageTk.PhotoImage(disp)
        canvas.create_image(0, 0, image=self.photo_ref, anchor="nw")
        if self.calib:
            s = disp.width / self.board_image.width
            cx, cy = self.calib.center_x * s, self.calib.center_y * s
            for r_mm, color in ((self.board.r_double_out, "#40c0ff"),
                                (self.board.r_triple_out, "#40ffb0"),
                                (self.board.r_bull_outer, "#ffcf40")):
                r = r_mm * self.calib.scale * s
                canvas.create_oval(cx - r, cy - r, cx + r, cy + r, outline=color)
            canvas.create_line(cx - 8, cy, cx + 8, cy, fill="white")
            canvas.create_line(cx, cy - 8, cx, cy + 8, fill="white")

    # ---------- Simulation ----------
    def _build_sim(self):
        bar = ttk.Frame(self.tab_sim)
        bar.pack(fill="x", padx=6, pady=4)
        ttk.Label(bar, text="Modus:").pack(side="left")
        self.sim_mode = tk.StringVar(value=GAME_MODES[0])
        ttk.Combobox(bar, textvariable=self.sim_mode, values=list(GAME_MODES),
                     state="readonly", width=16).pack(side="left", padx=4)
        ttk.Label(bar, text="Spieler (Name:Streuungmm, Komma):").pack(side="left", padx=4)
        self.sim_players = tk.StringVar(value="Alice:16,Bob:24")
        ttk.Entry(bar, textvariable=self.sim_players, width=26).pack(side="left")
        ttk.Button(bar, text="Partie simulieren", command=self.run_match).pack(side="left", padx=6)
        ttk.Button(bar, text="Heatmap", command=self.show_heatmap).pack(side="left")
        ttk.Button(bar, text="PNG exportieren…", command=self.export_match_png).pack(side="left", padx=4)

        body = ttk.Frame(self.tab_sim)
        body.pack(fill="both", expand=True)
        self.sim_canvas = tk.Canvas(body, bg="#101014", highlightthickness=0)
        self.sim_canvas.pack(side="left", fill="both", expand=True, padx=6, pady=4)
        self.sim_log = tk.Text(body, width=46, state="disabled")
        self.sim_log.pack(side="right", fill="both", expand=True, padx=6, pady=4)

    def _profiles(self) -> list[PlayerProfile]:
        profiles = []
        for part in self.sim_players.get().split(","):
            part = part.strip()
            if not part:
                continue
            name, _, sig = part.partition(":")
            try:
                sigma = float(sig) if sig else 18.0
            except ValueError:
                sigma = 18.0
            profiles.append(PlayerProfile(name.strip() or "Spieler", sigma_mm=max(1.0, sigma)))
        return profiles or [PlayerProfile("Spieler")]

    def run_match(self):
        profiles = self._profiles()
        seed = random.randrange(1 << 30)
        self.last_result = simulate_match(self.sim_mode.get(), profiles, self.board, seed=seed)
        self.match_darts = self.last_result.darts
        self._redraw_match()
        log = self.sim_log
        log.configure(state="normal")
        log.delete("1.0", "end")
        log.insert("end", f"Modus: {self.last_result.mode}  Züge: {self.last_result.turns}\n")
        log.insert("end", f"Sieger: {self.last_result.winner or '— (Abbruch)'}\n\n")
        for name, st in self.last_result.stats.items():
            log.insert("end", f"{name}: {st['punkte']} Punkte, 3-Dart-Ø {st['three_dart_avg']}, "
                              f"First-9 {st['first9_avg']}, Darts {st['darts']}\n")
        log.insert("end", "\nLetzte 12 Treffer:\n")
        for d in self.match_darts[-12:]:
            ring, value = d.throw.ring, d.throw.value
            label = self.board.ring_label(ring, value)
            log.insert("end", f"  {d.player}: {label} ({value} Punkte)\n")
        log.configure(state="disabled")

    def _redraw_match(self):
        canvas = self.sim_canvas
        canvas.delete("all")
        img = self._match_image()
        if img is None:
            return
        disp = self._display_image(img, canvas)
        self.photo_ref = ImageTk.PhotoImage(disp)
        canvas.create_image(0, 0, image=self.photo_ref, anchor="nw")

    def _match_image(self):
        if self.board_image is not None and self.calib is not None:
            img = self.board_image.copy()
            calib = self.calib
        else:
            img = render_board(self.board, size=760)
            calib = Calibration(img.width / 2, img.height / 2,
                                (img.width / 2 * 0.92) / self.board.r_board_edge)
        if not self.match_darts:
            return img
        for i, d in enumerate(self.match_darts):
            label = self.board.ring_label(d.throw.ring, d.throw.value)
            img = draw_hit(img, calib, *d.mm, label=label if i >= len(self.match_darts) - 3 else None)
        return img

    def show_heatmap(self):
        if not self.match_darts:
            messagebox.showinfo(APP_TITLE, "Erst eine Partie simulieren.")
            return
        calib = self.calib or Calibration(240, 240, (240 * 0.92) / self.board.r_board_edge)
        hm = heatmap(self.match_darts, self.board, calib, size=480)
        top = tk.Toplevel(self)
        top.title("Treffer-Heatmap")
        self._hm_ref = ImageTk.PhotoImage(hm)
        tk.Label(top, image=self._hm_ref, bg="#101014").pack()

    def export_match_png(self):
        img = self._match_image()
        if img is None:
            return
        path = filedialog.asksaveasfilename(defaultextension=".png",
                                            filetypes=[("PNG", "*.png")])
        if path:
            img.convert("RGB").save(path)
            self.cache.put_file("board-image", Path(path), name=Path(path).name)

    # ---------- Ziel-Training ----------
    def _build_train(self):
        bar = ttk.Frame(self.tab_train)
        bar.pack(fill="x", padx=6, pady=4)
        ttk.Button(bar, text="Neues Ziel", command=self.new_target).pack(side="left")
        ttk.Label(bar, text="Streuung (mm):").pack(side="left", padx=4)
        self.train_sigma = tk.DoubleVar(value=20.0)
        ttk.Spinbox(bar, from_=1, to=80, textvariable=self.train_sigma, width=5).pack(side="left")
        self.train_status = ttk.Label(bar, text="Ziel: —  Treffer: 0/0")
        self.train_status.pack(side="left", padx=12)

        self.train_canvas = tk.Canvas(self.tab_train, bg="#101014", highlightthickness=0)
        self.train_canvas.pack(fill="both", expand=True, padx=6, pady=4)
        self.train_canvas.bind("<Button-1>", self.train_click)
        self.train_target = None
        self.train_hits: list[float] = []
        self.new_target()

    def new_target(self):
        rng = random.Random()
        sector = rng.choice(self.board.sectors)
        ring = rng.choice(("T", "D", "1", "B"))
        if ring == "B":
            self.train_target = ("B", 50 if rng.random() < 0.4 else 25)
        else:
            mult = {"T": 3, "D": 2, "1": 1}[ring]
            self.train_target = (ring, sector * mult)
        self._draw_train()

    def train_click(self, event):
        if self.train_target is None:
            return
        img_calib = self._train_calib()
        mm = img_calib.to_board_mm(event.x, event.y)
        ring, value = self.board.score_at(*mm)
        label = self.board.ring_label(ring, value)
        wanted = "BULL" if self.train_target == ("B", 50) else \
                 "25" if self.train_target == ("B", 25) else f"{self.train_target[0]}{self.train_target[1] // {'T': 3, 'D': 2, '1': 1}[self.train_target[0]]}"
        hit = (ring, value) == self.train_target
        dist = 0.0 if hit else abs(value - self.train_target[1])
        self.train_hits.append(dist)
        self.train_status.config(
            text=f"Ziel: {wanted} → {label} {'✔' if hit else '✘'}  "
                 f"Ø Abweichung {sum(self.train_hits)/len(self.train_hits):.1f}  Treffer: "
                 f"{sum(1 for d in self.train_hits if d == 0)}/{len(self.train_hits)}")
        self.new_target()

    def _train_calib(self):
        w = max(self.train_canvas.winfo_width(), 400)
        return Calibration(w / 2, w / 2, (w / 2 * 0.92) / self.board.r_board_edge)

    def _draw_train(self):
        canvas = self.train_canvas
        canvas.delete("all")
        img = render_board(self.board, size=720)
        calib = Calibration(img.width / 2, img.height / 2,
                            (img.width / 2 * 0.92) / self.board.r_board_edge)
        ring, value = self.train_target
        if ring == "B":
            mm = (0.0, 0.0)
        else:
            sector = value // {"T": 3, "D": 2, "1": 1}[ring]
            idx = self.board.sectors.index(sector)
            import math
            angle = math.radians(idx * 18)
            r = {"T": (self.board.r_triple_in + self.board.r_triple_out) / 2,
                 "D": (self.board.r_double_in + self.board.r_double_out) / 2,
                 "1": (self.board.r_bull_outer + self.board.r_triple_in) / 2}[ring]
            mm = (r * math.sin(angle), -r * math.cos(angle))
        img = draw_hit(img, calib, *mm, color=(80, 160, 255, 220), radius_mm=11, label="ZIEL")
        disp = self._display_image(img, canvas)
        self.photo_ref = ImageTk.PhotoImage(disp)
        canvas.create_image(0, 0, image=self.photo_ref, anchor="nw")

    # ---------- Datensätze ----------
    def _build_data(self):
        bar = ttk.Frame(self.tab_data)
        bar.pack(fill="x", padx=6, pady=4)
        ttk.Label(bar, text="Frames:").pack(side="left")
        self.data_frames = tk.IntVar(value=20)
        ttk.Spinbox(bar, from_=1, to=500, textvariable=self.data_frames, width=6).pack(side="left", padx=2)
        ttk.Label(bar, text="Darts/Frame:").pack(side="left")
        self.data_darts = tk.IntVar(value=3)
        ttk.Spinbox(bar, from_=1, to=9, textvariable=self.data_darts, width=4).pack(side="left", padx=2)
        ttk.Button(bar, text="Datensatz erzeugen & exportieren…", command=self.generate_data).pack(side="left", padx=6)
        ttk.Button(bar, text="Detector auf ZIP auswerten…", command=self.evaluate_data).pack(side="left")

        self.data_log = tk.Text(self.tab_data, state="disabled")
        self.data_log.pack(fill="both", expand=True, padx=6, pady=4)

    def _source_board(self):
        if self.board_image is not None and self.calib is not None:
            return self.board_image, self.calib
        img = render_board(self.board, size=800)
        return img, Calibration(img.width / 2, img.height / 2,
                                (img.width / 2 * 0.92) / self.board.r_board_edge)

    def generate_data(self):
        img, calib = self._source_board()
        entries = generate_dataset(img, calib, self.board,
                                   n_frames=int(self.data_frames.get()),
                                   darts_per_frame=int(self.data_darts.get()))
        path = filedialog.asksaveasfilename(defaultextension=".zip",
                                            initialfile="trainingsdaten.zip",
                                            filetypes=[("ZIP", "*.zip")])
        if not path:
            return
        export_zip(entries, path)
        check = verify_zip(path)
        self.cache.put_file("dataset", Path(path))
        self._log(f"Datensatz exportiert: {path}\nVerifiziert: {check['ok']}/{check['total']} Frames OK, "
                  f"{check['bad']} Fehler — im Offline-Cache gesichert (SHA-gebunden).\n")

    def evaluate_data(self):
        path = filedialog.askopenfilename(filetypes=[("ZIP", "*.zip")])
        if not path:
            return

        def predictor(png_bytes, label):
            from PIL import Image as _Image
            img = _Image.open(io.BytesIO(png_bytes)).convert("RGB")
            det = detect_board(img)
            if det is None:
                return None
            calib = det.to_calibration()
            px, py = label["point"]["x_px"], label["point"]["y_px"]
            mx = (px - calib.center_x) / calib.scale
            my = (py - calib.center_y) / calib.scale
            ring, value = self.board.score_at(mx, my)
            return {"ring": ring, "value": value}

        report = evaluate_zip(path, predictor)
        self._log(f"Auswertung von {path}\n{report.summary()}\nJe Ring: "
                  + json.dumps(report.per_ring, ensure_ascii=False) + "\n\n")

    def _log(self, text: str):
        box = self.data_log
        box.configure(state="normal")
        box.insert("end", text)
        box.see("end")
        box.configure(state="disabled")

    # ---------- Cache ----------
    def _build_cache(self):
        bar = ttk.Frame(self.tab_cache)
        bar.pack(fill="x", padx=6, pady=4)
        ttk.Button(bar, text="Aktualisieren", command=self.refresh_cache).pack(side="left")
        ttk.Button(bar, text="Integrität prüfen", command=self.verify_cache).pack(side="left", padx=4)
        ttk.Button(bar, text="Alles leeren", command=self.clear_cache).pack(side="left")

        cols = ("kind", "name", "sha256", "created")
        self.cache_tree = ttk.Treeview(self.tab_cache, columns=cols, show="headings", height=18)
        for col, title, width in (("kind", "Art", 110), ("name", "Name", 260),
                                  ("sha256", "SHA-256", 320), ("created", "Zeitpunkt", 200)):
            self.cache_tree.heading(col, text=title)
            self.cache_tree.column(col, width=width, anchor="w")
        self.cache_tree.pack(fill="both", expand=True, padx=6, pady=4)
        self.refresh_cache()

    def refresh_cache(self):
        self.cache_tree.delete(*self.cache_tree.get_children())
        for e in self.cache.entries():
            self.cache_tree.insert("", "end", values=(e["kind"], e["name"],
                                                      e["sha256"][:32] + "…", e["created_at"]))

    def verify_cache(self):
        result = self.cache.verify()
        messagebox.showinfo(APP_TITLE, f"Integrität: {result['ok']} OK, {result['bad']} fehlerhaft, "
                                       f"{result['missing']} fehlt.")

    def clear_cache(self):
        if messagebox.askyesno(APP_TITLE, "Wirklich alle Cache-Einträge löschen?"):
            removed = self.cache.clear()
            self.refresh_cache()
            messagebox.showinfo(APP_TITLE, f"{removed} Einträge entfernt.")


def main():
    app = TrainerApp()
    app.mainloop()
