import ctypes
import re
import sys

from PyQt6.QtCore import QPoint, QPointF, QRectF, Qt, QTimer
from PyQt6.QtGui import (QBrush, QColor, QCursor, QFont, QFontMetrics,
                         QGuiApplication, QLinearGradient, QPainter,
                         QPainterPath, QPen)
from PyQt6.QtWidgets import QApplication, QWidget

# ==== PENGATURAN TAMPILAN (ubah sesuai selera) ====
CONFIG = {
    "font": "Segoe UI",
    "size_now": 24,            # ukuran huruf baris aktif
    "size_other": 16,          # ukuran huruf baris lain
    "size_title": 11,          # ukuran huruf judul lagu
    "width": 820,              # lebar jendela (piksel)
    "radius": 28,              # tingkat membulat sudut jendela (piksel)
    "padx": 36,
    "pady": 22,
    "gap": 8,                  # jarak antar baris
    "rows_before": 2,          # jumlah baris sebelum baris aktif
    "rows_after": 2,           # jumlah baris sesudah baris aktif
    "show_title": True,        # tampilkan judul lagu di atas
    "color_sung": "#ffd54f",   # kuning: kata yang sudah/sedang dinyanyikan
    "color_todo": "#ffffff",   # putih: kata yang belum dinyanyikan
    "todo_alpha": 90,          # 0-255, makin kecil makin redup
    "color_other": "#ffffff",  # baris di luar baris aktif
    "other_alpha": 130,        # 0-255
    "title_alpha": 120,        # 0-255, kecerahan teks judul dan tombol

    "pause_weight": 0.5,       # tambahan bobot untuk kata yang diikuti tanda baca
    "max_sec_per_syl": 0.9,    # batas detik per suku kata; sisa waktu dianggap jeda

    # --- Latar jendela ---
    "blur": False,             # blur latar bawaan Windows (Windows 10 1803+ / 11)
    "blur_tint_alpha": 25,     # 0-255, tint di atas blur (hanya jika blur True)
    "tint": "#000000",
    "tint_alpha": 0,           # 0 = tanpa lapisan gelap
    "sheen_alpha": 0,          # 0 = tanpa kilau kaca
    "border_alpha": 0,         # 0 = tanpa garis tepi
    
    "box_on": True,            # True = tampilkan kotak keseluruhan
    "box_color": "#002BA2",    # warna isi kotak
    "box_alpha": 50,           # 0-255, kepekatan isi kotak (80 sekitar 30%)
    "box_border_color": "#ffffff",
    "box_border_alpha": 90,    # 0-255, kecerahan garis tepi (0 = tanpa garis)
    "box_border_width": 1.2,   # tebal garis tepi (piksel)

    # --- Bayangan teks ---
    "text_shadow": True,
    "shadow_alpha": 200,       # 0-255
    "shadow_offset": 1,        # piksel

    # --- Kotak judul dan tombol kunci ---
    "title_box_color": "#000000",
    "title_box_alpha": 51,     # 20% dari 255
    "title_box_padx": 14,
    "title_box_pady": 4,
    "title_box_radius": 12,
    "lock_w": 64,              # lebar tombol KUNCI/BUKA (piksel)
    "lock_gap": 5,             # jarak tombol ke judul

    "pos_x": 300,
    "pos_y": 820,
    "refresh_ms": 33,          # sekitar 30 kali per detik
    "scale": 0.5,              # 1.0 = ukuran asli, 0.8 = lebih kecil, 1.3 = lebih besar
}
# ==================================================

# Terapkan faktor skala ke semua nilai ukuran
SIZE_KEYS = ["size_now", "size_other", "size_title", "width", "radius",
             "padx", "pady", "gap", "title_box_padx", "title_box_pady",
             "title_box_radius", "lock_w", "lock_gap"]
for _k in SIZE_KEYS:
    CONFIG[_k] = int(CONFIG[_k] * CONFIG["scale"])


# ---- Blur latar Windows (acrylic) ----
class _Accent(ctypes.Structure):
    _fields_ = [("AccentState", ctypes.c_int), ("AccentFlags", ctypes.c_int),
                ("GradientColor", ctypes.c_uint), ("AnimationId", ctypes.c_int)]

class _WCAData(ctypes.Structure):
    _fields_ = [("Attribute", ctypes.c_int), ("Data", ctypes.c_void_p),
                ("SizeOfData", ctypes.c_size_t)]

def enable_acrylic(hwnd, alpha):
    if sys.platform != "win32":
        return
    try:
        accent = _Accent(4, 2, (alpha << 24), 0)   # 4 = acrylic blur behind
        data = _WCAData(19, ctypes.cast(ctypes.pointer(accent), ctypes.c_void_p),
                        ctypes.sizeof(accent))
        ctypes.windll.user32.SetWindowCompositionAttribute(hwnd, ctypes.byref(data))
    except Exception as e:
        print("Blur tidak didukung:", e)


def _lerp(c1, c2, t):
    t = max(0.0, min(1.0, t))
    a = (c1.red(), c1.green(), c1.blue(), c1.alpha())
    b = (c2.red(), c2.green(), c2.blue(), c2.alpha())
    return QColor(*(int(x + (y - x) * t) for x, y in zip(a, b)))


VOWEL_RE = re.compile(r"[aeiouyAEIOUY]+")

def syllables(word):
    """Perkiraan jumlah suku kata: jumlah kelompok huruf vokal (minimal 1)."""
    return max(len(VOWEL_RE.findall(word)), 1)

def word_spans(text, start, end):
    """Membagi waktu baris ke setiap kata berdasarkan suku kata (perkiraan)."""
    words = text.split()
    if not words:
        return []

    weights = []
    for w in words:
        wt = syllables(w)
        if w[-1:] in ",.!?;:…":
            wt += CONFIG["pause_weight"]
        weights.append(wt)

    total_syl = sum(syllables(w) for w in words)
    sung_len = min(end - start, total_syl * CONFIG["max_sec_per_syl"] + 0.5)
    sung_len = max(sung_len, 0.2)

    total = sum(weights)
    spans, acc = [], 0.0
    for w, wt in zip(words, weights):
        ws = start + sung_len * acc / total
        acc += wt
        we = start + sung_len * acc / total
        spans.append((w, ws, we))
    return spans


class Overlay(QWidget):
    def __init__(self, get_display):
        self.app = QApplication.instance() or QApplication(sys.argv)
        super().__init__()
        self.get_display = get_display
        c = CONFIG

        self.locked = False
        self._drag = None

        self.setWindowFlags(Qt.WindowType.FramelessWindowHint
                            | Qt.WindowType.WindowStaysOnTopHint
                            | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

        self.f_now = QFont(c["font"], c["size_now"])
        self.f_now.setBold(True)
        self.f_other = QFont(c["font"], c["size_other"])
        self.f_title = QFont(c["font"], c["size_title"])
        self.f_btn = QFont(c["font"], max(c["size_title"] - 2, 7))
        self.m_now = QFontMetrics(self.f_now)
        self.m_other = QFontMetrics(self.f_other)
        self.m_title = QFontMetrics(self.f_title)

        self.title = ""
        self.message = None
        self.rows = []
        self.pos = 0.0

        self._layout()
        x, y = self._clamp(c["pos_x"], c["pos_y"])
        self.move(x, y)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(c["refresh_ms"])

    def _layout(self):
        c = CONFIG
        y = c["pady"]
        self.title_top = y
        if c["show_title"]:
            y += self.m_title.height() + c["gap"]
        self.row_tops = []
        for off in range(-c["rows_before"], c["rows_after"] + 1):
            h = self.m_now.height() if off == 0 else self.m_other.height()
            self.row_tops.append((off, y, h))
            y += h + c["gap"]
        total_h = y - c["gap"] + c["pady"]
        self.setFixedSize(c["width"], total_h)

        # Area tombol KUNCI/BUKA di pojok kanan atas, sejajar dengan judul
        lock_h = self.m_title.height() + 2 * c["title_box_pady"]
        self.lock_rect = QRectF(c["width"] - c["padx"] - c["lock_w"],
                                self.title_top - c["title_box_pady"],
                                c["lock_w"], lock_h)

    def _clamp(self, x, y):
        """Membatasi posisi jendela agar tidak keluar dari area layar yang terlihat."""
        scr = QGuiApplication.screenAt(QPoint(x, y)) or QGuiApplication.primaryScreen()
        g = scr.availableGeometry()
        x = max(g.left(), min(x, g.right() - self.width() + 1))
        y = max(g.top(), min(y, g.bottom() - self.height() + 1))
        return x, y

    def tick(self):
        d = self.get_display()
        self.title = d.get("label", "")
        self.message = d.get("message")
        self.rows = d.get("rows", [])
        self.pos = d.get("pos", 0.0)

        # Jaga agar jendela tetap di dalam layar, misalnya saat resolusi berubah
        x, y = self._clamp(self.x(), self.y())
        if (x, y) != (self.x(), self.y()):
            self.move(x, y)
        self.update()

    # ---- Menggambar ----
    def paintEvent(self, _):
        c = CONFIG
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        W = self.width()
        rect = QRectF(0.5, 0.5, W - 1, self.height() - 1)
        path = QPainterPath()
        path.addRoundedRect(rect, c["radius"], c["radius"])

        if c["tint_alpha"] > 0:
            tint = QColor(c["tint"])
            tint.setAlpha(c["tint_alpha"])
            p.fillPath(path, QBrush(tint))

        if c["box_on"]:
            fill = QColor(c["box_color"])
            fill.setAlpha(c["box_alpha"])
            p.fillPath(path, QBrush(fill))

            if c["box_border_alpha"] > 0:
                border = QColor(c["box_border_color"])
                border.setAlpha(c["box_border_alpha"])
                pen = QPen(border)
                pen.setWidthF(c["box_border_width"])
                p.setPen(pen)
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawPath(path)

        # Judul lagu dengan kotak latar
        if c["show_title"] and self.title:
            p.setFont(self.f_title)
            max_w = W - 2 * (c["padx"] + c["lock_w"] + c["lock_gap"])
            text = self.m_title.elidedText(self.title, Qt.TextElideMode.ElideRight, max_w)
            tw = self.m_title.horizontalAdvance(text)
            th = self.m_title.height()
            px, py = c["title_box_padx"], c["title_box_pady"]

            box = QRectF((W - tw) / 2 - px, self.title_top - py,
                         tw + 2 * px, th + 2 * py)
            box_path = QPainterPath()
            box_path.addRoundedRect(box, c["title_box_radius"], c["title_box_radius"])
            box_col = QColor(c["title_box_color"])
            box_col.setAlpha(c["title_box_alpha"])
            p.fillPath(box_path, QBrush(box_col))

            text_col = QColor(c["color_other"])
            text_col.setAlpha(c["title_alpha"])
            self._draw_words(p, [(text, text_col)],
                             self.title_top + self.m_title.ascent(),
                             self.m_title, center_only=True)

        self._draw_lock(p)

        # Pesan status (mencari lirik, tidak ditemukan, dst.)
        if self.message:
            _, top, _ = self.row_tops[c["rows_before"]]
            col = QColor(c["color_other"])
            col.setAlpha(c["other_alpha"])
            p.setFont(self.f_other)
            self._draw_words(p, [(self.message, col)], top + self.m_other.ascent(),
                             self.m_other, center_only=True)
        else:
            for (off, top, _), row in zip(self.row_tops, self.rows):
                if not row or not row.get("text"):
                    continue
                if off == 0:
                    p.setFont(self.f_now)
                    self._draw_karaoke(p, row, top + self.m_now.ascent())
                else:
                    p.setFont(self.f_other)
                    col = QColor(c["color_other"])
                    col.setAlpha(c["other_alpha"])
                    items = [(w, col) for w in row["text"].split()]
                    self._draw_words(p, items, top + self.m_other.ascent(), self.m_other)
        p.end()

    def _draw_lock(self, p):
        c = CONFIG
        box_col = QColor(c["title_box_color"])
        box_col.setAlpha(c["title_box_alpha"])
        path = QPainterPath()
        path.addRoundedRect(self.lock_rect, c["title_box_radius"], c["title_box_radius"])
        p.fillPath(path, QBrush(box_col))

        text_col = QColor(c["color_other"])
        text_col.setAlpha(c["title_alpha"])
        p.setFont(self.f_btn)
        p.setPen(text_col)
        label = "BUKA" if self.locked else "KUNCI"
        p.drawText(self.lock_rect, Qt.AlignmentFlag.AlignCenter, label)

    def _draw_karaoke(self, p, row, baseline):
        c = CONFIG
        todo = QColor(c["color_todo"])
        todo.setAlpha(c["todo_alpha"])
        sung = QColor(c["color_sung"])
        sung.setAlpha(255)

        spans = word_spans(row["text"], row["start"], row["end"])
        words = [w for w, _, _ in spans]
        widths = [self.m_now.horizontalAdvance(w) for w in words]
        space = self.m_now.horizontalAdvance(" ")
        total = sum(widths) + space * max(len(words) - 1, 0)

        x = (self.width() - total) / 2
        top = baseline - self.m_now.ascent()
        h = self.m_now.height()

        for (word, ws, we), wd in zip(spans, widths):
            # Lapisan dasar: seluruh kata dengan warna belum dinyanyikan
            self._draw_text(p, x, baseline, word, todo)

            if self.pos >= we:
                frac = 1.0
            elif self.pos > ws:
                frac = (self.pos - ws) / max(we - ws, 0.01)
            else:
                frac = 0.0

            # Lapisan atas: bagian kiri kata diisi warna menyanyi sesuai progres
            if frac > 0:
                p.save()
                p.setClipRect(QRectF(x, top, wd * frac, h))
                self._draw_text(p, x, baseline, word, sung)
                p.restore()

            x += wd + space

    def _draw_text(self, p, x, baseline, text, col):
        c = CONFIG
        if c["text_shadow"]:
            shadow = QColor(0, 0, 0, c["shadow_alpha"])
            p.setPen(shadow)
            d = c["shadow_offset"]
            p.drawText(QPointF(x + d, baseline + d), text)
        p.setPen(col)
        p.drawText(QPointF(x, baseline), text)

    def _draw_words(self, p, items, baseline, metrics, center_only=False):
        if center_only and len(items) == 1:
            text, col = items[0]
            w = metrics.horizontalAdvance(text)
            self._draw_text(p, (self.width() - w) / 2, baseline, text, col)
            return
        space = metrics.horizontalAdvance(" ")
        widths = [metrics.horizontalAdvance(w) for w, _ in items]
        total = sum(widths) + space * max(len(items) - 1, 0)
        x = (self.width() - total) / 2
        for (word, col), wd in zip(items, widths):
            self._draw_text(p, x, baseline, word, col)
            x += wd + space

    # ---- Interaksi ----
    def showEvent(self, e):
        super().showEvent(e)
        if CONFIG["blur"]:
            enable_acrylic(int(self.winId()), CONFIG["blur_tint_alpha"])

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and self.lock_rect.contains(e.position()):
            self.locked = not self.locked
            self.update()
            return
        if e.button() == Qt.MouseButton.RightButton:
            self.close()
        elif e.button() == Qt.MouseButton.LeftButton and not self.locked:
            self._drag = e.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, e):
        if self._drag is not None and not self.locked and e.buttons() & Qt.MouseButton.LeftButton:
            target = e.globalPosition().toPoint() - self._drag
            x, y = self._clamp(target.x(), target.y())
            self.move(x, y)

    def mouseReleaseEvent(self, e):
        self._drag = None

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Escape:
            self.close()

    def run(self):
        self.show()
        self.app.exec()