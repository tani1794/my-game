# キー入力：ターミナルを「1文字ずつ・待たずに」読む状態にして、押されたキーを集める。
# ターミナルは「押しっぱなし」を直接知らせないので、同じキーが繰り返し届く間は押されているとみなす。
# 斜めは2つのキーを交互に受け取るので、それぞれの最後の時刻で判定する。
import os
import sys
import time

KEYS = {
    'a': 'left', 'd': 'right', 'w': 'up', 's': 'down',
    'j': 'attack', 'z': 'attack', 'k': 'dodge', 'x': 'dodge', ' ': 'dodge',
    'p': 'pause', 'q': 'quit', 'r': 'retry', '\r': 'enter', '\n': 'enter',
    '\t': 'skip',  # 記憶の場面を飛ばす
}
ARROWS = {'\x1b[D': 'left', '\x1b[C': 'right', '\x1b[A': 'up', '\x1b[B': 'down',
          '\x1bOD': 'left', '\x1bOC': 'right', '\x1bOA': 'up', '\x1bOB': 'down'}
# 押しっぱなしの判定：最初の1回だけのときは長めに（キーの繰り返しが始まるまでの間）、繰り返し中は短く
FIRST_HOLD = 0.5
REPEAT_HOLD = 0.12


def parse(data):
    """読み取った文字列 → キーの名前の並び"""
    keys = []
    i = 0
    while i < len(data):
        ch = data[i]
        if ch == '\x1b':
            seq = data[i:i + 3]
            if seq in ARROWS:
                keys.append(ARROWS[seq])
                i += 3
                continue
            keys.append('pause')  # Esc 単独
            i += 1
            continue
        if ch == '\x03':
            keys.append('quit')
        else:
            name = KEYS.get(ch.lower())
            if name:
                keys.append(name)
        i += 1
    return keys


class Held:
    """上下左右キーの「押しっぱなし」を、届いた時刻から推定する"""

    def __init__(self):
        self.last = {}
        self.repeating = {}
        self.latched = {}  # 斜め：後から押したキー → 押し続けているとみなす先のキー

    def press(self, name, now):
        previous = self.last.get(name)
        self.repeating[name] = previous is not None and now - previous < FIRST_HOLD + 0.1
        self.last[name] = now
        # 別の軸のキーを押している最中に押したら、そちらも押し続けているとみなす（端末は最後のキーしか繰り返さない）
        other_axis = ('up', 'down') if name in ('left', 'right') else ('left', 'right')
        for other in other_axis:
            if self._own(other, now):
                self.latched[name] = other

    def release_opposite(self, name):
        opposite = {'left': 'right', 'right': 'left', 'up': 'down', 'down': 'up'}[name]
        self.last.pop(opposite, None)
        self.latched = {k: v for k, v in self.latched.items() if v != opposite and k != opposite}

    def move(self, now):
        x = (1 if self.down('right', now) else 0) - (1 if self.down('left', now) else 0)
        y = (1 if self.down('down', now) else 0) - (1 if self.down('up', now) else 0)
        return x, y

    def _own(self, name, now):
        t = self.last.get(name)
        if t is None:
            return False
        hold = REPEAT_HOLD if self.repeating.get(name) else FIRST_HOLD
        return now - t < hold

    def down(self, name, now):
        if self._own(name, now):
            return True
        return any(target == name and self._own(key, now) for key, target in self.latched.items())


class Keyboard:
    def __init__(self):
        self.held = Held()
        self.fd = None
        self.saved = None

    def __enter__(self):
        if os.name == 'nt':
            os.system('')  # Windows の端末で色の指定を有効にする
            return self
        import termios
        import tty
        self.fd = sys.stdin.fileno()
        self.saved = termios.tcgetattr(self.fd)
        tty.setcbreak(self.fd)
        return self

    def __exit__(self, *exc):
        if self.saved is not None:
            import termios
            termios.tcsetattr(self.fd, termios.TCSADRAIN, self.saved)

    def _read(self):
        if os.name == 'nt':
            import msvcrt
            data = ''
            while msvcrt.kbhit():
                ch = msvcrt.getwch()
                if ch in ('\x00', '\xe0'):
                    code = msvcrt.getwch()
                    data += {'K': '\x1b[D', 'M': '\x1b[C', 'H': '\x1b[A', 'P': '\x1b[B'}.get(code, '')
                else:
                    data += ch
            return data
        import select
        data = ''
        while select.select([self.fd], [], [], 0)[0]:
            chunk = os.read(self.fd, 1024)
            if not chunk:
                break
            data += chunk.decode('utf-8', 'ignore')
        return data

    def poll(self, now=None):
        """押されたキー（このフレームで届いたもの）と、移動の向き (x, y)（それぞれ -1/0/1）を返す"""
        now = time.monotonic() if now is None else now
        keys = parse(self._read())
        for name in keys:
            if name in ('left', 'right', 'up', 'down'):
                self.held.press(name, now)
                self.held.release_opposite(name)
        return keys, self.held.move(now)
