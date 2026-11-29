# 段階1：結晶獣の頭脳とボス戦。Web 版の tests/beastBrain.test.js・tests/bossLogic.test.js と同じ内容
import math
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))

from crown.story.beast_brain import BEAST_MAX_HP, BeastBrain, body_colliders  # noqa: E402
from crown.story.boss_logic import BossLogic  # noqa: E402
from crown.story.rng import mulberry32  # noqa: E402

START = {'x': 0, 'z': -6, 'facing': 0}


def front(d):
    return {'x': 0, 'z': -6 + d}


def behind(d):
    return {'x': 0, 'z': -6 - d}


def steps(limit, dt):
    t = 0.0
    while t < limit:
        yield t
        t += dt


def until_telegraph(brain, player, limit=10, dt=0.01):
    for _ in steps(limit, dt):
        f = brain.update(dt, player)
        if f['phase'] == 'telegraph':
            return f
    raise AssertionError('予告が出なかった')


def until_strike(brain, player, limit=10, dt=0.01):
    for t in steps(limit, dt):
        f = brain.update(dt, player)
        if f['strikes']:
            return f, t
    raise AssertionError('攻撃が当たらなかった')


def enraged_brain(seed):
    brain = BeastBrain(start=START, seed=seed, max_hp=1600)
    for amount in (299, 299, 299, 10):
        brain.take_damage(amount)
    for _ in steps(2.5, 0.01):
        brain.update(0.01, front(8))
    return brain


class RandomTest(unittest.TestCase):
    def test_same_numbers_as_js(self):
        # node -e で Web 版の mulberry32(1) を3回呼んだ値
        r = mulberry32(1)
        self.assertEqual([r() for _ in range(3)], [0.6270739405881613, 0.002735721180215478, 0.5274470399599522])


class BeastBrainTest(unittest.TestCase):
    def test_slam_in_front_spin_behind(self):
        a = until_telegraph(BeastBrain(start=START), front(4))
        self.assertEqual(a['attack']['kind'], 'slam')
        self.assertEqual((a['attack']['shapes'][0]['type'], a['attack']['shapes'][0]['radius']), ('sector', 5))
        b = until_telegraph(BeastBrain(start=START), behind(4))
        self.assertEqual(b['attack']['kind'], 'spin')
        s = b['attack']['shapes'][0]
        self.assertEqual((s['type'], s['radius'], s['x'], s['z']), ('circle', 6, 0, -6))

    def test_progress_and_single_strike_frame(self):
        brain = BeastBrain(start=START)
        self.assertLess(until_telegraph(brain, front(4))['attack']['progress'], 0.05)
        mid, strike_frames = None, 0
        for _ in steps(1.2, 0.01):
            f = brain.update(0.01, front(4))
            if not mid and f['attack'] and 0.45 < f['attack']['progress'] < 0.55:
                mid = f
            strike_frames += 1 if f['strikes'] else 0
        self.assertIsNotNone(mid)
        self.assertEqual(strike_frames, 1)

    def test_slam_timing_and_impact(self):
        brain = BeastBrain(start=START)
        until_telegraph(brain, front(4))
        _, t = until_strike(brain, front(4))
        self.assertAlmostEqual(t, 0.9, places=1)
        self.assertTrue(brain.update(0.1, front(4))['attack']['impact'])
        brain.update(0.1, front(4))
        self.assertIsNone(brain.update(0.01, front(4))['attack'])

    def test_telegraph_is_fixed(self):
        brain = BeastBrain(start=START)
        shape = dict(until_telegraph(brain, front(4))['attack']['shapes'][0])
        self.assertEqual(brain.update(0.3, {'x': 5, 'z': -2})['attack']['shapes'][0], shape)

    def test_no_same_attack_twice(self):
        brain = BeastBrain(start=START, seed=7)
        spots = [front(4), behind(4), front(9), front(20), {'x': 5, 'z': -6}]
        kinds = []
        for i in range(20):
            spot = spots[i % len(spots)]
            kinds.append(until_telegraph(brain, spot)['attack']['kind'])
            until_strike(brain, spot)
        for a, b in zip(kinds, kinds[1:]):
            self.assertNotEqual(a, b)

    def test_middle_distance_rain_or_charge(self):
        for seed in range(1, 7):
            self.assertIn(until_telegraph(BeastBrain(start=START, seed=seed), front(9))['attack']['kind'], ('rain', 'charge'))

    def test_rain(self):
        found = None
        for seed in range(1, 30):
            brain = BeastBrain(start=START, seed=seed)
            f = until_telegraph(brain, front(9))
            if f['attack']['kind'] == 'rain':
                found = (brain, f)
                break
        brain, f = found
        circles = f['attack']['shapes']
        self.assertEqual(len(circles), 5)
        self.assertEqual((circles[0]['x'], circles[0]['z'], circles[0]['radius']), (0, 3, 1.6))
        for c in circles:
            self.assertLessEqual(math.hypot(c['x'], c['z'] - 3), 3.0001)
        for i in range(5):
            for j in range(i + 1, 5):
                self.assertGreaterEqual(math.hypot(circles[i]['x'] - circles[j]['x'], circles[i]['z'] - circles[j]['z']), 2.4)
        times = []
        for t in steps(3, 0.01):
            if brain.update(0.01, front(9))['strikes']:
                times.append(t)
            if len(times) == 5:
                break
        self.assertEqual(len(times), 5)
        self.assertAlmostEqual(times[1] - times[0], 0.15, places=1)

    def test_charge_length_and_bounds(self):
        f = None
        for seed in range(1, 40):
            g = until_telegraph(BeastBrain(start=dict(START), seed=seed), front(7))
            if g['attack']['kind'] == 'charge':
                f = g
                break
        band = f['attack']['shapes'][0]
        self.assertEqual((band['type'], band['width']), ('band', 4))
        self.assertAlmostEqual(band['length'], 11)
        for seed in range(1, 40):
            g = until_telegraph(BeastBrain(start={'x': 0, 'z': 8, 'facing': 0}, seed=seed), {'x': 0, 'z': 22})
            if g['attack']['kind'] != 'charge':
                continue
            b = g['attack']['shapes'][0]
            end = (b['x'] + math.sin(b['angle']) * b['length'], b['z'] + math.cos(b['angle']) * b['length'])
            self.assertLessEqual(math.hypot(*end), 13.0001)
            return
        self.fail('突進が選ばれなかった')

    def test_stagger(self):
        brain = BeastBrain(start=START)
        until_telegraph(brain, front(4))
        self.assertTrue(brain.take_damage(350)['stagger'])
        f = brain.update(0.01, front(4))
        self.assertEqual(f['phase'], 'stagger')
        self.assertIsNone(f['attack'])
        self.assertFalse(any(brain.update(0.01, front(4))['strikes'] for _ in steps(1.9, 0.01)))
        self.assertFalse(brain.take_damage(250)['stagger'])

    def test_stagger_threshold_can_change(self):
        brain = BeastBrain(start=START, max_hp=9000, stagger_every=900)
        self.assertFalse(brain.take_damage(800)['stagger'])
        self.assertTrue(brain.take_damage(150)['stagger'])

    def test_enrage_shortens_telegraph_with_floor(self):
        brain = BeastBrain(start=START, max_hp=1600)
        for _ in range(4):
            brain.take_damage(200)
        self.assertFalse(brain.update(0.01, front(4))['enraged'])
        self.assertTrue(brain.take_damage(10)['enraged'])
        for _ in steps(2.1, 0.01):
            brain.update(0.01, front(4))
        until_telegraph(brain, front(4))
        _, t = until_strike(brain, front(4))
        self.assertGreaterEqual(t, 0.685)
        self.assertLess(t, 0.72)

    def test_enraged_double_charge_aims_again(self):
        for seed in range(1, 80):
            brain = enraged_brain(seed)
            if until_telegraph(brain, front(8))['attack']['kind'] != 'charge':
                continue
            until_strike(brain, front(8))
            second = until_telegraph(brain, front(8))
            self.assertEqual(second['attack']['kind'], 'charge')
            band = second['attack']['shapes'][0]
            to_player = math.atan2(0 - band['x'], 2 - band['z'])
            self.assertLess(abs(math.atan2(math.sin(band['angle'] - to_player), math.cos(band['angle'] - to_player))), 0.3)
            return
        self.fail('怒り状態の突進が選ばれなかった')

    def test_dead_and_reset(self):
        brain = BeastBrain(start=START)
        self.assertTrue(brain.take_damage(BEAST_MAX_HP)['dead'])
        for _ in steps(5, 0.05):
            f = brain.update(0.05, front(4))
            self.assertEqual(f['phase'], 'dead')
            self.assertEqual(f['strikes'], [])
        brain.reset()
        f = brain.update(0.01, front(4))
        self.assertEqual(f['hp'], BEAST_MAX_HP)
        self.assertNotEqual(f['phase'], 'dead')
        self.assertEqual(f['position'], {'x': 0, 'z': -6})

    def test_approach_and_turn_speed(self):
        brain = BeastBrain(start=START)
        far = {'x': 20, 'z': -6}
        f = brain.update(0.5, far)
        self.assertLessEqual(abs(f['facing']), math.pi / 4 + 1e-6)
        for _ in steps(0.5, 0.01):
            f = brain.update(0.01, far)
        self.assertGreater(math.hypot(f['position']['x'], f['position']['z'] + 6), 0.5)

    def test_head_stays_inside_tree_line(self):
        for spot in ({'x': 0, 'z': 22}, {'x': 20, 'z': 0}, {'x': -15, 'z': -15}, {'x': 0, 'z': -22}):
            for seed in range(1, 6):
                brain = BeastBrain(start=START, seed=seed)
                for _ in steps(20, 0.02):
                    f = brain.update(0.02, spot)
                    tip = (f['position']['x'] + math.sin(f['facing']) * 5.35, f['position']['z'] + math.cos(f['facing']) * 5.35)
                    self.assertLessEqual(math.hypot(*tip), 14.5001)


BOSS = {'start': {'x': 0, 'z': -6, 'facing': 0}, 'bounds': 9, 'hp': 1000, 'defense': 45}


def sword(x, z, angle):
    return {'type': 'sector', 'x': x, 'z': z, 'angle': angle, 'radius': 1.6, 'spread': math.radians(120)}


class BossLogicTest(unittest.TestCase):
    def test_idle_until_started(self):
        logic = BossLogic(BOSS)
        calls = []
        for _ in steps(5, 0.05):
            logic.update(0.05, {'x': 0, 'z': 0}, lambda d: calls.append(d) or True)
        self.assertEqual(calls, [])
        self.assertFalse(logic.active())
        self.assertIsNone(logic.sword_hit(sword(0, -2.5, math.pi), 35, 1, False))

    def test_attacks_after_start(self):
        logic = BossLogic(BOSS)
        logic.start()
        damages = []
        for _ in steps(12, 0.02):
            logic.update(0.02, {'x': 0, 'z': -1}, lambda d: damages.append(d) or True)
        self.assertGreater(len(damages), 0)
        self.assertTrue(all(d in (20, 25, 30, 35) for d in damages))

    def _front_hit(self, logic, power):
        frame = logic.update(0.01, {'x': 0, 'z': 0}, lambda d: False)
        c = body_colliders(frame['position'], frame['facing'])[0]
        return logic.sword_hit(sword(c['x'], c['z'] + c['radius'] + 1, math.pi), 35, power, False)

    def test_damage_with_defense(self):
        logic = BossLogic(BOSS)
        logic.start()
        self.assertEqual(self._front_hit(logic, 1)['damage'], 24)
        self.assertEqual(logic.update(0.01, {'x': 0, 'z': 0}, lambda d: False)['hp'], 976)

    def test_defeated_once_then_silent(self):
        logic = BossLogic({**BOSS, 'hp': 30})
        logic.start()
        self.assertTrue(self._front_hit(logic, 2.2)['dead'])
        events, calls = [], []
        for _ in steps(5, 0.05):
            events += logic.update(0.05, {'x': 0, 'z': -1}, lambda d: calls.append(d) or True)['events']
        self.assertEqual(len([e for e in events if e['type'] == 'defeated']), 1)
        self.assertEqual(calls, [])

    def test_reset(self):
        logic = BossLogic(BOSS)
        logic.start()
        for _ in steps(3, 0.05):
            logic.update(0.05, {'x': 5, 'z': 0}, lambda d: True)
        logic.reset()
        self.assertFalse(logic.active())
        frame = logic.update(0.01, {'x': 0, 'z': 0}, lambda d: True)
        self.assertEqual(frame['hp'], 1000)
        self.assertEqual(frame['position'], {'x': 0, 'z': -6})


if __name__ == '__main__':
    unittest.main()
