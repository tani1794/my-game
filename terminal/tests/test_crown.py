# ターミナル版のテスト：python3 -m unittest discover -s terminal/tests
import math
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))

from crown import combat  # noqa: E402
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


def step(battle, seconds, move=(0, 0), **controls):
    dt = 1 / 60
    events = []
    first = True
    for _ in range(max(1, int(round(seconds / dt)))):
        kwargs = dict(controls)
        if not first:
            kwargs.pop('attack', None)
            kwargs.pop('dodge', None)
        events += battle.update(dt, move=move, **kwargs)
        first = False
    return events


class CombatTest(unittest.TestCase):
    def calm(self, battle):
        battle.beast.state = 'stagger'  # 攻撃してこない
        battle.beast.timer = 99
        return battle

    def near(self):
        battle = self.calm(combat.Battle(300, 200, seed=1))
        b, p = battle.beast, battle.player
        p.x, p.y = b.x - combat.BODY_RX - 8, b.y
        p.facing = 0.0
        return battle

    def test_three_hit_combo_damage(self):
        battle = self.near()
        hurt = []
        for _ in range(3):
            hurt += [e for e in step(battle, 0.6, attack=True) if e[0] == 'beast_hurt']
        # よろめき中は1.5倍
        self.assertEqual([e[1] for e in hurt], [15.0, 18.0, 33.0])

    def test_one_hit_per_swing(self):
        battle = self.near()
        hurt = [e for e in step(battle, 0.42, attack=True) if e[0] == 'beast_hurt']
        self.assertEqual(len(hurt), 1)

    def test_swing_misses_when_facing_away(self):
        battle = self.near()
        battle.player.x -= 14
        battle.player.facing = math.pi
        hurt = [e for e in step(battle, 0.42, attack=True, move=(-1, 0)) if e[0] == 'beast_hurt']
        self.assertEqual(hurt, [])

    def test_attack_turns_toward_beast_when_no_input(self):
        battle = self.near()
        battle.player.facing = math.pi
        step(battle, 0.05, attack=True)
        self.assertAlmostEqual(battle.player.facing, 0.0, places=3)

    def test_walks_in_two_dimensions(self):
        battle = self.calm(combat.Battle(300, 200, seed=1))
        p = battle.player
        x0, y0 = p.x, p.y
        step(battle, 0.5, move=(0, -1))
        self.assertAlmostEqual(p.x, x0, places=3)
        self.assertLess(p.y, y0 - 15)
        self.assertAlmostEqual(p.facing, -math.pi / 2, places=3)
        x1, y1 = p.x, p.y
        step(battle, 0.5, move=(1, 1))
        speed = math.hypot(p.x - x1, p.y - y1) / 0.5
        self.assertAlmostEqual(speed, combat.WALK_SPEED, delta=2, msg='斜めでも速くならない')

    def test_dodge_costs_stamina_and_avoids_slam(self):
        battle = combat.Battle(300, 200, seed=1)
        b, p = battle.beast, battle.player
        b.side = -1
        cx, cy = b.slam_center()
        p.x, p.y = cx, cy
        b.state = 'slam_wind'
        b.timer = 0.05
        step(battle, 0.02, dodge=True, move=(0, 1))
        self.assertEqual(p.state, 'dodge')
        self.assertLess(p.stamina, combat.MAX_STAMINA)
        p.x, p.y = cx, cy  # 範囲の中にいても、回避の無敵中なら当たらない
        step(battle, 0.1)
        self.assertEqual(p.hp, combat.MAX_HP)

    def test_slam_hits_when_standing_in_circle(self):
        battle = combat.Battle(300, 200, seed=1)
        b, p = battle.beast, battle.player
        b.side = -1
        p.x, p.y = b.slam_center()
        b.state = 'slam_wind'
        b.timer = 0.01
        step(battle, 0.02)
        self.assertEqual(p.hp, combat.MAX_HP - combat.SLAM_DAMAGE)

    def test_rain_marker_hits_only_nearby(self):
        battle = self.calm(combat.Battle(300, 200, seed=1))
        p = battle.player
        battle.beast.markers = [[p.x + 3, p.y, 0.01], [p.x + 60, p.y, 0.01]]
        step(battle, 0.02)
        self.assertEqual(p.hp, combat.MAX_HP - combat.RAIN_DAMAGE)

    def test_charge_runs_toward_player_in_2d(self):
        battle = combat.Battle(300, 200, seed=1)
        b, p = battle.beast, battle.player
        p.x, p.y = b.x - 80, b.y + 40
        battle.rng.random = lambda: 0.1  # 遠いので突進を選ぶ
        b.timer = 0.0
        step(battle, 0.02)
        self.assertEqual(b.state, 'charge_wind')
        ux, uy = b.charge_dir
        self.assertLess(ux, 0)
        self.assertGreater(uy, 0)

    def test_outcomes(self):
        battle = self.near()
        battle.beast.hp = 5
        step(battle, 0.5, attack=True)
        self.assertEqual(battle.outcome, 'won')
        self.assertEqual(battle.beast.state, 'dead')

        battle = combat.Battle(300, 200, seed=1)
        battle.player.hp = 1
        battle._hurt_player(10, 0, 0)
        self.assertEqual(battle.outcome, 'lost')
        self.assertEqual(battle.player.state, 'dead')

    def test_player_cannot_walk_into_beast_or_pillar(self):
        battle = self.calm(combat.Battle(300, 200, seed=1, obstacles=[(100, 120, 5)]))
        step(battle, 4.0, move=(1, 0))
        self.assertFalse(combat.inside_body(battle.player.x, battle.player.y, battle.beast))
        p = battle.player
        p.x, p.y = 80, 120
        step(battle, 1.0, move=(1, 0))
        self.assertGreaterEqual(math.hypot(p.x - 100, p.y - 120), 5 + combat.PLAYER_RADIUS - 0.01)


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
