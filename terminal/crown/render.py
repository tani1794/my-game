# 画面：ピクセルの絵を、ターミナルの文字「▀」で描く。
# 1文字の上半分を文字の色、下半分を背景の色にすると、1文字で縦2ピクセルになる。
# 絵の上には、ターミナルの文字（日本語・記号・罫線）をそのまま重ねられる。
import math
import os
import sys
import unicodedata

from .palette import split, xterm

UPPER = '▀'  # ▀


def truecolor_supported(env=None):
    """24ビットの色を出せる端末か（iTerm2・VS Code・多くの Linux 端末は COLORTERM で知らせる）"""
    env = os.environ if env is None else env
    return env.get('COLORTERM', '').lower() in ('truecolor', '24bit')


def _sgr_true(fg, value):
    r, g, b = split(value)
    return '\x1b[%d;2;%d;%d;%dm' % (38 if fg else 48, r, g, b)


def _sgr_256(fg, value):
    return '\x1b[%d;5;%dm' % (38 if fg else 48, xterm(value))


def char_width(ch):
    return 2 if unicodedata.east_asian_width(ch) in ('W', 'F') else 1


def text_width(text):
    return sum(char_width(ch) for ch in text)


class Canvas:
    """ピクセルの画用紙。色は 0xRRGGBB の整数、None は透明（重ねるときに下が見える）"""

    def __init__(self, w, h, fill=None):
        self.w = w
        self.h = h
        self.px = [fill] * (w * h)
        self.text = {}  # (列, 行) → (文字, 文字色, 背景色 or None)
        self.tint = None  # 色を一色に置き換えて描く（残像・被弾の光）

    # ── ピクセル ──
    def clear(self, color=None):
        self.px = [color] * (self.w * self.h)
        self.text = {}

    def set(self, x, y, color):
        x = int(x)
        y = int(y)
        if 0 <= x < self.w and 0 <= y < self.h and color is not None:
            self.px[y * self.w + x] = self.tint if self.tint is not None else color

    def get(self, x, y):
        if 0 <= x < self.w and 0 <= y < self.h:
            return self.px[y * self.w + x]
        return None

    def span(self, y, x0, x1, color):
        """横一列を塗る（速い）"""
        if not 0 <= y < self.h or color is None:
            return
        x0 = max(0, int(x0))
        x1 = min(self.w, int(x1))
        if x1 > x0:
            row = y * self.w
            self.px[row + x0:row + x1] = [self.tint if self.tint is not None else color] * (x1 - x0)

    def rect(self, x, y, w, h, color):
        for yy in range(int(y), int(y + h)):
            self.span(yy, x, x + w, color)

    def line(self, x0, y0, x1, y1, color, thick=1):
        """太さのある線（端を丸めずに、点を並べる）"""
        steps = int(max(abs(x1 - x0), abs(y1 - y0))) + 1
        for i in range(steps + 1):
            t = i / steps if steps else 0
            x = x0 + (x1 - x0) * t
            y = y0 + (y1 - y0) * t
            if thick <= 1:
                self.set(round(x), round(y), color)
            else:
                r = (thick - 1) / 2
                for dy in range(-int(math.floor(r)), int(math.ceil(r)) + 1):
                    for dx in range(-int(math.floor(r)), int(math.ceil(r)) + 1):
                        self.set(round(x + dx), round(y + dy), color)

    def disc(self, cx, cy, r, color):
        for y in range(int(cy - r), int(cy + r) + 1):
            dx = math.sqrt(max(0.0, r * r - (y - cy) ** 2))
            self.span(y, round(cx - dx), round(cx + dx) + 1, color)

    def blit(self, src, x, y, scale=1, flip=False):
        """別の画用紙（透明あり）を重ねる。scale で n 倍に拡大"""
        x = int(round(x))
        y = int(round(y))
        for sy in range(src.h):
            row = sy * src.w
            for sx in range(src.w):
                color = src.px[row + sx]
                if color is None:
                    continue
                fx = (src.w - 1 - sx) if flip else sx
                if scale == 1:
                    self.set(x + fx, y + sy, color)
                else:
                    self.rect(x + fx * scale, y + sy * scale, scale, scale, color)

    def sprite(self, rows, palette, x, y, flip=False):
        """文字で描いた絵（'.' は透明）を置く"""
        width = max(len(r) for r in rows)
        for sy, line in enumerate(rows):
            for sx, key in enumerate(line):
                if key == '.' or key == ' ':
                    continue
                fx = (width - 1 - sx) if flip else sx
                self.set(x + fx, y + sy, palette[key])

    # ── 文字（ターミナルのフォントそのまま） ──
    @property
    def cols(self):
        return self.w

    @property
    def rows(self):
        return self.h // 2

    def put(self, col, row, text, fg, bg=None):
        """列 col・行 row から文字を書く。全角は2列ぶん使う。bg が None なら絵の色の上に書く"""
        if not 0 <= row < self.rows:
            return
        c = col
        for ch in text:
            wdt = char_width(ch)
            if c + wdt > self.w:
                break
            if c >= 0:
                self.text[(c, row)] = (ch, fg, bg)
                if wdt == 2:
                    self.text[(c + 1, row)] = None  # 全角の右半分
            c += wdt
        return c

    def put_center(self, row, text, fg, bg=None):
        return self.put((self.w - text_width(text)) // 2, row, text, fg, bg)

    def fill_row(self, row, col0, col1, bg):
        for c in range(max(0, col0), min(self.w, col1)):
            self.text[(c, row)] = (' ', bg, bg)

    # ── ターミナルへ ──
    def cells(self, row):
        """1行ぶんの文字：(文字, 文字色, 背景色) の並び。全角の右半分は None"""
        w = self.w
        px = self.px
        top_base = 2 * row * w
        bot_base = top_base + w
        text = self.text
        out = []
        for col in range(w):
            cell = text.get((col, row), False)
            if cell is None:
                out.append(None)
                continue
            top = px[top_base + col]
            bot = px[bot_base + col]
            top = 0 if top is None else top
            bot = 0 if bot is None else bot
            if cell:
                ch, fg, bg = cell
                out.append((ch, fg, bot if bg is None else bg))
            elif top == bot:
                out.append((' ', None, top))
            else:
                out.append((UPPER, top, bot))
        return out

    def to_rows(self, truecolor=True):
        """1行ずつ、色の指定つきの文字列にする（24ビット：ESC[38;2;r;g;b、256色：ESC[38;5;n）"""
        return [encode(self.cells(row), 0, self.w, truecolor) for row in range(self.rows)]


def encode(cells, start, end, truecolor=True):
    """cells[start:end] を、色の指定つきの文字列にする（色は区間の頭から指定し直す）"""
    sgr = _sgr_true if truecolor else _sgr_256
    parts = []
    cur_fg = cur_bg = -1
    for col in range(start, end):
        cell = cells[col]
        if cell is None:
            continue
        ch, fg, bg = cell
        if fg is not None and fg != cur_fg:
            parts.append(sgr(True, fg))
            cur_fg = fg
        if bg != cur_bg:
            parts.append(sgr(False, bg))
            cur_bg = bg
        parts.append(ch)
    parts.append('\x1b[0m')
    return ''.join(parts)


def changed_spans(old, new, gap=6):
    """前の行と比べて変わった区間（近い区間はまとめる）。全角の途中では切らない"""
    spans = []
    start = last = None
    for col, (a, b) in enumerate(zip(old, new)):
        if a == b:
            continue
        if start is not None and col - last <= gap:
            last = col
            continue
        if start is not None:
            spans.append((start, last + 1))
        start = last = col
    if start is not None:
        spans.append((start, last + 1))
    fixed = []
    for a, b in spans:
        while a > 0 and new[a] is None:  # 全角の右半分から始めない
            a -= 1
        if b < len(new) and new[b] is None:
            b += 1
        fixed.append((a, b))
    return fixed


class Screen:
    """ターミナルの画面を借りる：別画面に切り替え、カーソルを隠し、変わった文字の区間だけ書き直す"""

    def __init__(self, stream=None, truecolor=None):
        self.stream = stream or sys.stdout
        self.truecolor = truecolor_supported() if truecolor is None else truecolor
        self.previous = []

    def __enter__(self):
        self.stream.write('\x1b[?1049h\x1b[?25l\x1b[2J')
        self.stream.flush()
        return self

    def __exit__(self, *exc):
        self.stream.write('\x1b[0m\x1b[?25h\x1b[?1049l')
        self.stream.flush()

    def invalidate(self):
        self.previous = []

    def draw(self, canvas):
        parts = []
        rows = [canvas.cells(row) for row in range(canvas.rows)]
        for i, cells in enumerate(rows):
            old = self.previous[i] if i < len(self.previous) else None
            spans = [(0, len(cells))] if old is None or len(old) != len(cells) else changed_spans(old, cells)
            for a, b in spans:
                parts.append('\x1b[%d;%dH' % (i + 1, a + 1))
                parts.append(encode(cells, a, b, self.truecolor))
        self.previous = rows
        if parts:
            self.stream.write(''.join(parts))
            self.stream.flush()
        return sum(len(p) for p in parts)
