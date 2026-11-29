# ターミナル版のテスト：python3 -m unittest discover -s terminal/tests
import math
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))

from crown.arena import ARENA_RADIUS, Arena  # noqa: E402
from crown.field import Field  # noqa: E402
from crown.font import measure  # noqa: E402
from crown.game import Game  # noqa: E402
from crown.keyboard import Held, parse  # noqa: E402
from crown.palette import hexint, xterm  # noqa: E402
from crown.render import Canvas, changed_spans, text_width, truecolor_supported  # noqa: E402
from crown.story.progress import MemoryStorage  # noqa: E402


class PaletteTest(unittest.TestCase):
    def test_xterm_exact_colors(self):
        self.assertEqual(xterm(hexint('#000000')), 16)
        self.assertEqual(xterm(hexint('#ffffff')), 231)
        self.assertEqual(xterm(hexint('#5f87af')), 16 + 36 * 1 + 6 * 2 + 3)

    def test_dark_green_stays_green_in_256_colors(self):
        index = xterm(hexint('#3c5532'))
        self.assertLess(index, 232, '灰色の段に寄せず、色の箱から選ぶ')
        i = index - 16
        self.assertGreater((i // 6) % 6, max(i // 36, i % 6), '緑がいちばん強い')


class RenderTest(unittest.TestCase):
    def test_two_pixels_per_cell_with_upper_half_block(self):
        cv = Canvas(2, 2)
        cv.set(0, 0, hexint('#ff0000'))
        cv.set(0, 1, hexint('#0000ff'))
        cv.set(1, 0, hexint('#00ff00'))
        cv.set(1, 1, hexint('#00ff00'))
        row = cv.to_rows(truecolor=True)[0]
        self.assertIn('\x1b[38;2;255;0;0m', row)
        self.assertIn('\x1b[48;2;0;0;255m', row)
        self.assertIn('▀', row)
        self.assertTrue(row.endswith(' \x1b[0m'), '上下が同じ色なら空白＋背景色だけ')

    def test_256_color_mode(self):
        cv = Canvas(1, 2, hexint('#000000'))
        self.assertIn('\x1b[48;5;16m', cv.to_rows(truecolor=False)[0])

    def test_wide_text_takes_two_columns(self):
        cv = Canvas(6, 2, hexint('#000000'))
        end = cv.put(0, 0, '騎士', hexint('#ffffff'))
        self.assertEqual(end, 4)
        self.assertEqual(text_width('王冠 HP'), 7)
        row = cv.to_rows()[0]
        self.assertIn('騎士', row)
        self.assertEqual(row.count(' '), 2, '残りの2列だけが空白')

    def test_only_changed_spans_are_rewritten(self):
        old = [('a', 1, 0)] * 30
        new = list(old)
        new[3] = ('b', 1, 0)
        new[6] = ('c', 1, 0)  # 近い変更はまとめる
        new[25] = ('d', 1, 0)
        self.assertEqual(changed_spans(old, new), [(3, 7), (25, 26)])
        new[10] = ('騎', 1, 0)
        new[11] = None  # 全角の右半分から書き始めない
        old2 = list(new)
        old2[11] = ('x', 1, 0)
        self.assertEqual(changed_spans(old2, new), [(10, 12)])

    def test_truecolor_detection(self):
        self.assertTrue(truecolor_supported({'COLORTERM': 'truecolor'}))
        self.assertFalse(truecolor_supported({'TERM': 'xterm-256color'}))

    def test_font_measure(self):
        self.assertEqual(measure('AB', 1), 11)
        self.assertEqual(measure('AB', 2), 22)


class KeyboardTest(unittest.TestCase):
    def test_parse_letters_and_arrows(self):
        self.assertEqual(parse('j\x1b[Ck '), ['attack', 'right', 'dodge', 'dodge'])
        self.assertEqual(parse('\x1b'), ['pause'])
        self.assertEqual(parse('Q\x03'), ['quit', 'quit'])

    def test_hold_is_long_after_first_press_and_short_while_repeating(self):
        held = Held()
        held.press('right', 0.0)
        self.assertTrue(held.down('right', 0.4), '最初の1回は、繰り返しが始まるまで押されているとみなす')
        self.assertFalse(held.down('right', 0.6))
        held.press('right', 1.0)
        held.press('right', 1.03)
        self.assertTrue(held.down('right', 1.1))
        self.assertFalse(held.down('right', 1.2), '繰り返しが止まれば、すぐ離したとみなす')

    def test_diagonal_keeps_first_key_while_second_repeats(self):
        held = Held()
        for t in (0.0, 0.5, 0.53, 0.56):
            held.press('right', t)
        for t in (0.6, 1.1, 1.13, 1.16):  # 上を押すと、端末は上だけを繰り返す
            held.press('up', t)
        self.assertEqual(held.move(1.2), (1, -1))
        self.assertEqual(held.move(1.5), (0, 0), '上を離せば両方とも止まる')


def drive(arena, seconds, move=(0, 0), keys=()):
    """押したキーは最初の1フレームだけ"""
    dt = 1 / 60
    first = True
    for _ in range(int(round(seconds / dt))):
        arena.update(dt, list(keys) if first else [], move)
        first = False
    return arena.result


class ArenaTest(unittest.TestCase):
    """「結晶獣と戦う」の場：決まりは Web 版（tests/test_battle.py）。ここでは画面の側の動きを確かめる"""

    def make(self):
        return Arena(Field(120, 72, seed=1), seed=1)

    def test_starts_like_web(self):
        arena = self.make()
        self.assertEqual(arena.pos, {'x': 0.0, 'z': 6.0})
        self.assertEqual(arena.result['beast']['position'], {'x': 0, 'z': -6})
        self.assertEqual(arena.result['player']['hp'], 100)

    def test_walks_three_meters_per_second(self):
        arena = self.make()
        x0 = arena.pos['x']
        drive(arena, 1.0, move=(1, 0))
        self.assertAlmostEqual(arena.pos['x'] - x0, 3.0, delta=0.1)
        z0 = arena.pos['z']
        x1 = arena.pos['x']
        drive(arena, 1.0, move=(1, 1))
        self.assertAlmostEqual(math.hypot(arena.pos['x'] - x1, arena.pos['z'] - z0), 3.0, delta=0.1, msg='斜めでも速くならない')

    def test_cannot_leave_the_ring(self):
        arena = self.make()
        drive(arena, 8.0, move=(1, 0))
        self.assertLessEqual(math.hypot(arena.pos['x'], arena.pos['z']), ARENA_RADIUS + 1e-9)

    def test_combo_damage_matches_web(self):
        arena = self.make()
        arena.pos = {'x': 0.0, 'z': 0.5}
        damages = []
        for _ in range(3):
            for _ in range(36):
                r = arena.update(1 / 60, ['attack'] if not damages or len(damages) < 3 else [], (0, 0))
                damages += [e['damage'] for e in r['events'] if e['type'] == 'beastHit']
            arena.pos = {'x': 0.0, 'z': 0.5}
        self.assertEqual(damages[:3], [10, 12, 22])

    def test_player_is_pushed_out_of_the_beast(self):
        arena = self.make()
        arena.pos = {'x': 0.0, 'z': -6.0}
        drive(arena, 0.05)
        for c in arena.colliders():
            self.assertGreaterEqual(math.hypot(arena.pos['x'] - c['x'], arena.pos['z'] - c['z']), c['radius'] + 0.4 - 1e-6)

    def test_pillars_block(self):
        arena = self.make()
        pillar = arena.pillars[0]
        arena.pos = {'x': pillar['x'] - pillar['radius'] - 1.0, 'z': pillar['z']}
        drive(arena, 2.0, move=(1, 0))
        self.assertGreaterEqual(math.hypot(arena.pos['x'] - pillar['x'], arena.pos['z'] - pillar['z']), pillar['radius'] + 0.4 - 1e-6)


class GameTest(unittest.TestCase):
    def test_title_to_play_and_render_many_frames(self):
        for cols, rows in ((80, 24), (120, 36), (200, 50)):
            game = Game(cols, rows, seed=5, storage=MemoryStorage())
            game.render()
            game.update(1 / 30, ['down', 'enter'], (0, 0))  # タイトルの「結晶獣と戦う」
            self.assertEqual(game.state, 'play')
            for i in range(150):
                keys = ['attack'] if i % 10 == 0 else (['dodge'] if i % 37 == 0 else [])
                game.update(1 / 30, keys, (1 if i < 60 else -1, -1 if i % 50 < 20 else 1))
                game.render()
            rows_out = game.canvas.to_rows()
            self.assertEqual(len(rows_out), rows)

    def test_too_small_terminal_shows_message(self):
        game = Game(60, 20, seed=1, storage=MemoryStorage())
        cv = game.render()
        text = ''.join(cell[0] for cell in cv.text.values() if cell)
        self.assertIn('広げてください', text)

    def test_pause_and_quit_to_title(self):
        game = Game(100, 30, seed=1, storage=MemoryStorage())
        game.update(1 / 30, ['down', 'enter'], (0, 0))
        game.update(1 / 30, ['quit'], (0, 0))
        self.assertEqual(game.state, 'pause', '戦いの中の Q は一時停止')
        game.render()
        game.update(1 / 30, ['quit'], (0, 0))
        self.assertEqual(game.state, 'title')
        game.render()
        self.assertFalse(game.update(1 / 30, ['quit'], (0, 0)), 'タイトルで Q を押すと終わる')


if __name__ == '__main__':
    unittest.main()
