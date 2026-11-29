# 文字の部品：会話の枠（画面の下、罫線）・目的・調べる・選ぶメニュー（タイトル・一時停止）。
# 状態（何を出しているか）と描き方を分け、状態は Web 版 src/ui/storyHud.js・pauseMenu.js と同じ働きにする。
from .palette import C, hexint
from .render import char_width, text_width

SPEAKER_COLORS = {'エリア': hexint('#9fe0ff'), '騎士': hexint('#d8b048')}
NARRATION_COLOR = hexint('#b8b0a0')


def wrap(text, width):
    """表示の幅（全角は2）で折り返す。句読点で行を始めない"""
    lines, line, used = [], '', 0
    for ch in text:
        w = char_width(ch)
        if used + w > width and line:
            if ch in '、。」』）！？…':
                line += ch
                lines.append(line)
                line, used = '', 0
                continue
            lines.append(line)
            line, used = '', 0
        line += ch
        used += w
    if line:
        lines.append(line)
    return lines


class Menu:
    """上下で選び、Enter で決める。items = [(action, label), ...]"""

    def __init__(self, items, selected=0):
        self.items = list(items)
        self.selected = selected

    def move(self, step):
        self.selected = (self.selected + step) % len(self.items)

    def handle(self, keys):
        """押されたキーを受け取り、決めた action を返す（決めていなければ None）"""
        for key in keys:
            if key == 'up':
                self.move(-1)
            elif key == 'down':
                self.move(1)
            elif key in ('enter', 'attack'):
                return self.items[self.selected][0]
        return None

    def labels(self):
        return [label for _, label in self.items]


class StoryHud:
    """物語の画面の文字の状態：字幕（と履歴）・目的・調べる・会話送り・スキップ"""

    def __init__(self):
        self.visible = False
        self.subtitle = None
        self.history = []
        self.objective = None
        self.interact = None
        self.advance = False
        self.skip = False

    def set_visible(self, visible):
        self.visible = bool(visible)

    def set_objective(self, text):
        self.objective = text or None

    def say(self, line):
        """line = {'speaker', 'text'}。同じ字幕を続けて受け取っても、履歴には1回だけ残す"""
        if self.subtitle == line:
            return
        self.subtitle = dict(line)
        self.history.append(dict(line))

    def clear_subtitle(self):
        self.subtitle = None

    def log(self):
        return [dict(x) for x in self.history]

    def show_interact(self, label):
        self.interact = label or None

    def set_advance(self, on):
        self.advance = bool(on)

    def set_skip(self, on):
        self.skip = bool(on)

    def sync(self, out, interact_label=None):
        """進行役（director）の出力を受け取って、表示を合わせる"""
        if out['subtitle']:
            self.say(out['subtitle'])
        else:
            self.clear_subtitle()
        self.set_objective(out['objective'])
        self.set_advance(out['waitingTap'] or out['inMemory'])
        self.set_skip(out['inMemory'])
        self.show_interact(interact_label)


def _box(cv, col, row, width, height, frame, bg):
    cv.put(col, row, '┌' + '─' * (width - 2) + '┐', frame, bg)
    for r in range(row + 1, row + height - 1):
        cv.put(col, r, '│', frame, bg)
        cv.fill_row(r, col + 1, col + width - 1, bg)
        cv.put(col + width - 1, r, '│', frame, bg)
    cv.put(col, row + height - 1, '└' + '─' * (width - 2) + '┘', frame, bg)


def draw_dialogue(cv, hud, t=0.0):
    """画面の下に会話の枠。名前は枠の上の線に色を変えて書き、タップ待ちは右下に ▼"""
    line = hud.subtitle
    if not line:
        return
    width = min(cv.w - 4, 76)
    col = (cv.w - width) // 2
    lines = wrap(line['text'], width - 6)[:3]
    height = 2 + max(2, len(lines))
    row = cv.rows - height - 1
    bg, frame = C['ui_bg'], C['ui_frame']
    _box(cv, col, row, width, height, frame, bg)
    speaker = line['speaker']
    if speaker:
        cv.put(col + 2, row, ' %s ' % speaker, SPEAKER_COLORS.get(speaker, C['ui_text']), bg)
    color = C['ui_text'] if speaker else NARRATION_COLOR
    for i, text in enumerate(lines):
        cv.put(col + 3, row + 1 + i, text, color, bg)
    if hud.advance and int(t * 3) % 2 == 0:
        cv.put(col + width - 4, row + height - 2, '▼', frame, bg)
    if hud.skip:
        label = ' Tab：スキップ '
        cv.put(col + width - 2 - text_width(label), row + height - 1, label, C['ui_dim'], bg)


def draw_objective(cv, hud, row=1):
    if hud.objective:
        cv.put(1, row, ' ◆ %s ' % hud.objective, C['gold'], C['ui_bg'])


def draw_interact(cv, hud, row):
    if hud.interact:
        cv.put_center(row, ' [Enter] %s ' % hud.interact, C['ui_text'], C['ui_bg'])


def draw_menu(cv, title, menu, row, t=0.0):
    """罫線の枠の中に選択肢。選んでいるものに ▶"""
    labels = menu.labels()
    width = max(text_width(title), *(text_width(x) for x in labels)) + 8
    col = (cv.w - width) // 2
    height = len(labels) + 4
    bg, frame = C['ui_bg'], C['ui_frame']
    _box(cv, col, row, width, height, frame, bg)
    cv.put(col + (width - text_width(title)) // 2, row + 1, title, C['gold'], bg)
    for i, label in enumerate(labels):
        chosen = i == menu.selected
        mark = '▶ ' if chosen else '  '
        cv.put(col + 3, row + 3 + i, mark + label, C['ui_text'] if chosen else C['ui_dim'], bg)
    return row + height
