# 段階1：主人公の行動。Web 版の tests/playerActions.test.js と同じ内容
import math
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))

from crown.story.player_actions import PlayerActions  # noqa: E402


def step(a, dt, **over):
    return a.update(dt, over)


def run(a, seconds, dt=0.01, **over):
    frames = []
    t = 0.0
    while t < seconds - 1e-9:
        frames.append(step(a, dt, **over))
        t += dt
    return frames


class PlayerActionsTest(unittest.TestCase):
    def test_first_swing(self):
        a = PlayerActions()
        frames = [step(a, 0.01, attack=True)] + run(a, 0.5)
        swings = [f for f in frames if f['swing']]
        self.assertEqual(len({f['swing']['id'] for f in swings}), 1)
        self.assertEqual(swings[0]['swing']['damage'], 10)
        self.assertTrue(13 <= len(swings) <= 17)
        self.assertEqual(frames[0]['animation']['name'], '1H_Melee_Attack_Slice_Diagonal')

    def test_combo_window(self):
        a = PlayerActions()
        step(a, 0.01, attack=True)
        run(a, 0.55)
        second = next(f for f in [step(a, 0.01, attack=True)] + run(a, 0.3) if f['swing'])
        self.assertEqual(second['swing']['damage'], 12)
        b = PlayerActions()
        step(b, 0.01, attack=True)
        run(b, 1.2)
        again = next(f for f in [step(b, 0.01, attack=True)] + run(b, 0.3) if f['swing'])
        self.assertEqual(again['swing']['damage'], 10)

    def test_reserved_chain(self):
        a = PlayerActions()
        step(a, 0.01, attack=True)
        step(a, 0.01, attack=True)
        frames = run(a, 0.6)
        step(a, 0.01, attack=True)
        later = run(a, 1.0)
        self.assertEqual({f['swing']['damage'] for f in frames + later if f['swing']}, {10, 12, 22})
        self.assertTrue(any(f['animation']['name'] == '1H_Melee_Attack_Chop' for f in later))

    def test_attack_faces_target(self):
        f = step(PlayerActions(), 0.01, attack=True, move=(1, 0), target=(3, 0))
        self.assertEqual(f['move']['speed'], 0)
        self.assertAlmostEqual(f['face'], math.pi / 2)
        self.assertAlmostEqual(step(PlayerActions(), 0.01, attack=True, target=(30, 0), facing=0.3)['face'], 0.3)
        self.assertAlmostEqual(step(PlayerActions(), 0.01, attack=True, target=(30, 0), lockOn=True)['face'], math.pi / 2)

    def test_dodge_cancels_attack_and_is_invulnerable(self):
        a = PlayerActions()
        step(a, 0.01, attack=True)
        run(a, 0.1)
        f = step(a, 0.01, dodge=True, move=(1, 0))
        self.assertEqual(f['mode'], 'dodge')
        self.assertTrue(f['invulnerable'])
        self.assertEqual(f['move']['speed'], 7)
        self.assertFalse(a.take_hit(30))
        run(a, 0.35)
        self.assertTrue(a.take_hit(30))
        self.assertEqual(step(a, 0.01)['hp'], 70)

    def test_dodge_direction(self):
        f = step(PlayerActions(), 0.01, dodge=True, facing=0)
        self.assertAlmostEqual(f['move']['z'], -1)
        self.assertEqual(f['animation']['name'], 'Dodge_Backward')
        self.assertAlmostEqual(f['face'], 0)
        for move, name in (((1, 0), 'Dodge_Left'), ((-1, 0), 'Dodge_Right'), ((0, 1), 'Dodge_Forward')):
            self.assertEqual(step(PlayerActions(), 0.01, dodge=True, facing=0, move=move)['animation']['name'], name)

    def test_dodge_mash_costs_once(self):
        a = PlayerActions()
        step(a, 0.01, dodge=True)
        step(a, 0.01, dodge=True)
        self.assertEqual(step(a, 0.01, dodge=True)['stamina'], 80)

    def test_no_dodge_under_20(self):
        a = PlayerActions()
        for _ in range(5):
            step(a, 0.01, dodge=True)
            run(a, 0.6)
        self.assertLess(step(a, 0.001)['stamina'], 20)
        self.assertEqual(step(a, 0.01, dodge=True)['mode'], 'free')
        self.assertTrue(all(g['mode'] == 'free' for g in run(a, 2)))

    def test_stamina_regen_and_run_cost(self):
        a = PlayerActions()
        step(a, 0.01, dodge=True)
        run(a, 0.55)
        s0 = step(a, 0.001)['stamina']
        run(a, 0.4)
        self.assertAlmostEqual(step(a, 0.001)['stamina'], s0, delta=0.5)
        run(a, 0.5)
        self.assertGreater(step(a, 0.001)['stamina'], s0 + 10)
        b = PlayerActions()
        run(b, 1, run=True)
        self.assertEqual(step(b, 0.001)['stamina'], 100)
        run(b, 1, run=True, move=(0, 1))
        self.assertAlmostEqual(step(b, 0.001)['stamina'], 85, delta=0.5)

    def test_speeds(self):
        a = PlayerActions()
        self.assertEqual(step(a, 0.01, run=True, move=(0, 1))['move']['speed'], 6)
        self.assertAlmostEqual(step(a, 0.01, move=(0, 0.5))['move']['speed'], 1.5)
        run(a, 8, run=True, move=(0, 1))
        self.assertEqual(step(a, 0.01, run=True, move=(0, 1))['move']['speed'], 3)

    def test_hit_stun(self):
        a = PlayerActions()
        self.assertTrue(a.take_hit(10))
        f = step(a, 0.01, attack=True, move=(1, 0))
        self.assertEqual((f['mode'], f['move']['speed'], f['swing']), ('hit', 0, None))
        self.assertEqual(step(a, 0.01, dodge=True)['mode'], 'dodge')

    def test_death(self):
        a = PlayerActions()
        a.take_hit(60)
        run(a, 0.5)
        a.take_hit(60)
        f = step(a, 0.01, attack=True, dodge=True, move=(1, 0))
        self.assertEqual((f['mode'], f['hp']), ('dead', 0))
        self.assertEqual((f['animation']['name'], f['animation']['loop']), ('Death_A', False))
        self.assertFalse(a.take_hit(10))

    def test_reset(self):
        a = PlayerActions()
        a.take_hit(50)
        step(a, 0.01, dodge=True)
        a.reset()
        f = step(a, 0.001)
        self.assertEqual((f['mode'], f['hp'], f['stamina'], f['swing']), ('free', 100, 100, None))
        self.assertEqual(f['animation']['name'], 'Idle')

    def test_stops_after_third(self):
        a = PlayerActions()
        names = []
        t = 0.0
        while t < 3:
            f = step(a, 0.01, attack=True)
            names.append('free' if f['mode'] == 'free' else f['animation']['name'])
            t += 0.01
        start = names.index('1H_Melee_Attack_Chop')
        end = start
        while names[end] == '1H_Melee_Attack_Chop':
            end += 1
        self.assertGreater(start, 0)
        self.assertEqual(names[end], 'free')

    def test_attack_power(self):
        def first_swing(actions):
            actions.update(1 / 60, {'attack': True})
            swing = None
            for _ in range(30):
                swing = actions.update(1 / 60, {})['swing']
                if swing:
                    return swing
        self.assertEqual({k: first_swing(PlayerActions())[k] for k in ('damage', 'power', 'stage')}, {'damage': 10, 'power': 1, 'stage': 0})
        strong = PlayerActions(attack=35)
        self.assertEqual(first_swing(strong)['damage'], 35)
        strong.set_attack(10)
        self.assertEqual(strong.attack(), 10)


if __name__ == '__main__':
    unittest.main()
