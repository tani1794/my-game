# 結晶獣との戦い。Web 版の tests/battle.test.js と同じ内容
import math
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))

from crown.story.battle import Battle, decide_outcome  # noqa: E402
from crown.story.beast_brain import BEAST_MAX_HP, body_colliders  # noqa: E402

NO_INPUT = {'move': (0, 0), 'run': False, 'attack': False, 'dodge': False, 'facing': math.pi, 'lockOn': False}
NUDGE = {'move': (0.01, 0)}  # 戦いを始めるための、ほぼ0の移動
BEAST_FRONT = {'x': 0, 'z': -2}  # 結晶獣（0, -6、+z 向き）の正面 4m


def step(battle, dt, pos, **over):
    return battle.update(dt, {**NO_INPUT, **over}, pos)


def steps(limit, dt):
    t = 0.0
    while t < limit:
        yield t
        t += dt


def run_until(battle, pos, predicate, limit=10, dt=0.01, **over):
    for _ in steps(limit, dt):
        r = step(battle, dt, pos, **over)
        if predicate(r):
            return r
    raise AssertionError('条件に達しなかった')


def swing_events(battle, pos):
    events = list(step(battle, 0.01, pos, attack=True)['events'])
    for _ in steps(0.5, 0.01):
        events += step(battle, 0.01, pos)['events']
    return [e for e in events if e['type'] == 'beastHit']


class BattleTest(unittest.TestCase):
    def test_body_circles(self):
        circles = body_colliders({'x': 0, 'z': -6}, 0)
        self.assertEqual(sorted(round(c['z'], 6) for c in circles), [-8.75, -6, -3.25])
        self.assertTrue(all(c['radius'] == 2.6 for c in circles))

    def test_one_hit_per_swing(self):
        hits = swing_events(Battle(), {'x': 0, 'z': 0.5})
        self.assertEqual([h['damage'] for h in hits], [10])

    def test_attack_and_defense(self):
        self.assertEqual([h['damage'] for h in swing_events(Battle(attack=35, defense=45), {'x': 0, 'z': 0.5})], [24])

    def test_custom_hp(self):
        self.assertEqual(step(Battle(beast_hp=9000, stagger_every=900), 0.01, {'x': 0, 'z': 6})['beast']['hp'], 9000)

    def test_out_of_reach(self):
        self.assertEqual(swing_events(Battle(), {'x': 0, 'z': 1.2}), [])

    def test_waits_until_player_moves(self):
        battle = Battle()
        for _ in steps(3, 0.05):
            r = step(battle, 0.05, BEAST_FRONT)
            self.assertIsNone(r['beast']['attack'])
            self.assertEqual(r['time'], 0)

    def test_hit_in_shape(self):
        battle = Battle()
        step(battle, 0.01, BEAST_FRONT, **NUDGE)
        hit = run_until(battle, BEAST_FRONT, lambda r: any(e['type'] == 'playerHit' for e in r['events']))
        self.assertEqual(hit['player']['hp'], 70)
        self.assertTrue(any(e['type'] == 'shake' for e in hit['events']))

    def test_dodge_invulnerable(self):
        battle = Battle()
        step(battle, 0.01, BEAST_FRONT, **NUDGE)
        run_until(battle, BEAST_FRONT, lambda r: r['beast']['attack'] and r['beast']['attack']['progress'] > 0.85)
        step(battle, 0.01, BEAST_FRONT, dodge=True)
        after = run_until(battle, BEAST_FRONT, lambda r: r['beast']['phase'] == 'recover')
        self.assertEqual(after['player']['hp'], 100)

    def test_rain_cap(self):
        for seed in range(1, 40):
            battle = Battle(seed=seed)
            mid = {'x': 0, 'z': 3}
            step(battle, 0.01, mid, **NUDGE)
            t = run_until(battle, mid, lambda r: r['beast']['phase'] == 'telegraph')
            if t['beast']['attack']['kind'] != 'rain':
                continue
            drops = t['beast']['attack']['shapes']
            nxt, hp = 0, 100
            for _ in steps(3, 0.01):
                p = drops[min(nxt, len(drops) - 1)]
                r = step(battle, 0.01, {'x': p['x'], 'z': p['z']})
                nxt += len(r['beast']['strikes'])
                hp = r['player']['hp']
                if nxt >= len(drops) and r['beast']['phase'] == 'recover':
                    break
            self.assertEqual(hp, 60)
            return
        self.fail('結晶の雨が選ばれなかった')

    def test_won_and_lost(self):
        won = Battle(beast_hp=10)
        pos = {'x': 0, 'z': 0.5}
        step(won, 0.01, pos, attack=True)
        w = run_until(won, pos, lambda r: r['outcome'] == 'won', 2)
        self.assertGreater(w['time'], 0)
        self.assertTrue(any(e['type'] == 'won' for e in w['events']))
        lost = Battle(player_hp=20)
        step(lost, 0.01, BEAST_FRONT, **NUDGE)
        lose = run_until(lost, BEAST_FRONT, lambda r: r['outcome'] == 'lost')
        self.assertTrue(any(e['type'] == 'lost' for e in lose['events']))
        for _ in steps(5, 0.05):
            r = step(lost, 0.05, BEAST_FRONT)
            self.assertEqual((r['player']['hp'], r['beast']['attack'], r['outcome']), (0, None, 'lost'))

    def test_decide_outcome(self):
        self.assertEqual([decide_outcome(0, 0), decide_outcome(0, 50), decide_outcome(10, 0), decide_outcome(10, 50)],
                         ['won', 'won', 'lost', 'fighting'])

    def test_reset_mid_telegraph(self):
        battle = Battle()
        step(battle, 0.01, BEAST_FRONT, **NUDGE)
        run_until(battle, BEAST_FRONT, lambda r: r['beast']['phase'] == 'telegraph')
        battle.reset(seed=2)
        r = step(battle, 0.01, BEAST_FRONT)
        self.assertEqual((r['outcome'], r['time'], r['player']['hp'], r['beast']['hp']), ('fighting', 0, 100, BEAST_MAX_HP))
        self.assertIsNone(r['beast']['attack'])
        self.assertEqual(r['beast']['position'], {'x': 0, 'z': -6})

    def test_long_frame_is_capped(self):
        battle = Battle()
        step(battle, 0.01, BEAST_FRONT, **NUDGE)
        r = step(battle, 5, BEAST_FRONT)
        self.assertEqual(r['player']['hp'], 100)
        self.assertLessEqual(r['time'], 0.07)

    def test_death_animation_continues(self):
        battle = Battle(beast_hp=10)
        pos = {'x': 0, 'z': 0.5}
        step(battle, 0.01, pos, attack=True)
        run_until(battle, pos, lambda r: r['outcome'] == 'won', 2)
        last = None
        for _ in steps(2, 0.05):
            last = step(battle, 0.05, pos)
        self.assertEqual(last['beast']['cue']['kind'], 'death')
        self.assertAlmostEqual(last['beast']['cue']['t'], 1)
        self.assertEqual(last['beast']['strikes'], [])


if __name__ == '__main__':
    unittest.main()
