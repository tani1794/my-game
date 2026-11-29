# 段階1：攻撃の形と敵の群れ。Web 版の tests/shapes.test.js・tests/foes.test.js と同じ内容
import math
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))

from crown.story.foes import Foes  # noqa: E402
from crown.story.shapes import angle_diff, angle_to, sector_hits_circle, shape_contains  # noqa: E402


def P(x, z):
    return {'x': x, 'z': z}


class ShapesTest(unittest.TestCase):
    def test_circle(self):
        c = {'type': 'circle', 'x': 0, 'z': 0, 'radius': 2}
        self.assertTrue(shape_contains(c, P(2, 0)))
        self.assertFalse(shape_contains(c, P(2.01, 0)))

    def test_sector(self):
        s = {'type': 'sector', 'x': 0, 'z': 0, 'angle': 0, 'radius': 5, 'spread': math.radians(100)}
        self.assertTrue(shape_contains(s, P(0, 4)))
        self.assertFalse(shape_contains(s, P(0, -1)))
        self.assertFalse(shape_contains(s, P(4, 1)))
        self.assertFalse(shape_contains(s, P(0, 5.1)))

    def test_band(self):
        b = {'type': 'band', 'x': 0, 'z': 0, 'angle': math.pi, 'width': 4, 'length': 14}
        self.assertTrue(shape_contains(b, P(1.9, -13)))
        self.assertFalse(shape_contains(b, P(2.1, -5)))
        self.assertFalse(shape_contains(b, P(0, 0.5)))

    def test_sector_circle_overlap(self):
        s = {'type': 'sector', 'x': 0, 'z': 0, 'angle': 0, 'radius': 2.2, 'spread': math.radians(120)}
        self.assertTrue(sector_hits_circle(s, {'x': 0, 'z': 4, 'radius': 2}))
        self.assertFalse(sector_hits_circle(s, {'x': 0, 'z': -3, 'radius': 0.5}))

    def test_angles(self):
        self.assertAlmostEqual(angle_to(P(0, 0), P(1, 0)), math.pi / 2)
        self.assertAlmostEqual(angle_diff(math.pi - 0.1, -math.pi + 0.1), 0.2)

    def test_rotated_sector_and_band(self):
        a = math.pi / 4
        s = {'type': 'sector', 'x': -3, 'z': -4, 'angle': a, 'radius': 4, 'spread': math.pi / 3}
        self.assertTrue(shape_contains(s, P(s['x'] + math.sin(a) * 3, s['z'] + math.cos(a) * 3)))
        self.assertFalse(shape_contains(s, P(s['x'] + math.sin(a + math.pi / 2) * 2, s['z'] + math.cos(a + math.pi / 2) * 2)))
        b = {'type': 'band', 'x': -5, 'z': -3, 'angle': a, 'width': 2, 'length': 6}
        f, sd = (math.sin(a), math.cos(a)), (math.cos(a), -math.sin(a))
        self.assertTrue(shape_contains(b, P(b['x'] + f[0] * 5 + sd[0] * 0.9, b['z'] + f[1] * 5 + sd[1] * 0.9)))
        self.assertFalse(shape_contains(b, P(b['x'] + f[0] * 3 + sd[0] * 1.01, b['z'] + f[1] * 3 + sd[1] * 1.01)))
        self.assertFalse(shape_contains(b, P(b['x'] - f[0] * 0.01, b['z'] - f[1] * 0.01)))

    def test_circle_touches_sector_edges_tip_and_arc(self):
        s = {'type': 'sector', 'x': 0, 'z': 0, 'angle': 0, 'radius': 5, 'spread': math.pi / 2}
        for side in (-1, 1):
            edge = side * s['spread'] / 2
            out = (side * math.cos(edge), -side * math.sin(edge))
            for gap, expected in ((0.5, True), (0.50001, False)):
                c = {'x': math.sin(edge) * 3 + out[0] * gap, 'z': math.cos(edge) * 3 + out[1] * gap, 'radius': 0.5}
                self.assertEqual(sector_hits_circle(s, c), expected)
        self.assertTrue(sector_hits_circle(s, {'x': 0, 'z': -1, 'radius': 1}))
        self.assertFalse(sector_hits_circle(s, {'x': 0, 'z': -1.001, 'radius': 1}))
        self.assertTrue(sector_hits_circle(s, {'x': 0, 'z': 6, 'radius': 1}))
        self.assertFalse(sector_hits_circle(s, {'x': 0, 'z': 6.001, 'radius': 1}))


SWIPE = {'name': 'swipe', 'range': [0, 2], 'windup': 0.5, 'active': 0.2, 'recover': 0.8, 'cooldown': 1, 'damage': 10, 'shape': 'sector', 'radius': 2}
DEFS = {
    'grunt': {'kind': 'grunt', 'hp': 100, 'defense': 0, 'awaken': 0.1, 'attacks': [SWIPE]},
    'boss': {'kind': 'boss', 'hp': 100, 'defense': 0, 'awaken': 0.1, 'elite': True, 'attacks': [SWIPE]},
    'webber': {'kind': 'webber', 'hp': 100, 'defense': 0, 'awaken': 0.1, 'keepDistance': 4,
               'attacks': [{'name': 'web', 'range': [2, 10], 'windup': 0.5, 'active': 0.2, 'recover': 1, 'cooldown': 6, 'damage': 2,
                            'shape': 'circle', 'radius': 1.5, 'aim': 'target', 'spawn': {'type': 'web', 'radius': 1.5, 'life': 5}}]},
    'priest': {'kind': 'priest', 'hp': 100, 'defense': 0, 'awaken': 0.1,
               'attacks': [{'name': 'chant', 'range': [0, 20], 'windup': 0.5, 'recover': 1, 'cooldown': 30, 'buff': {'radius': 8, 'seconds': 6}}]},
}
MIRROR = {'kind': 'mirror', 'hp': 300, 'defense': 0, 'awaken': 0.1, 'keepDistance': 3,
          'attacks': [{'name': 'split', 'range': [0, 12], 'windup': 0.4, 'active': 0.1, 'recover': 1, 'cooldown': 30, 'damage': 0,
                       'shape': 'circle', 'radius': 0.1, 'spawn': {'type': 'clone', 'count': 2, 'life': 4}}],
          'clone': {'kind': 'mirror', 'hp': 1, 'defense': 0, 'awaken': 0.1, 'attacks': [SWIPE], 'footprints': False}}
WALLS = {'kind': 'stag', 'hp': 500, 'defense': 0, 'awaken': 0.1,
         'attacks': [{'name': 'wall', 'range': [0, 20], 'windup': 0.4, 'active': 0.1, 'recover': 1, 'cooldown': 30, 'damage': 0,
                      'shape': 'circle', 'radius': 0.1, 'aim': 'target', 'spawn': {'type': 'wall', 'length': 6, 'life': 3}}]}
FROST = {'kind': 'breath', 'hp': 100, 'defense': 0, 'awaken': 0.1, 'keepDistance': 5,
         'attacks': [{'name': 'blizzard', 'range': [2, 12], 'windup': 0.4, 'active': 0.1, 'recover': 1, 'cooldown': 30, 'damage': 0,
                      'shape': 'circle', 'radius': 3, 'aim': 'target', 'spawn': {'type': 'blizzard', 'radius': 3, 'life': 3}}]}


def free_for(_y):
    return lambda pos, d, dist: {'x': pos['x'] + d['x'] * dist, 'z': pos['z'] + d['z'] * dist}


def run(foes, seconds, player, hit_player=lambda dmg, frame: True):
    outs = []
    t = 0.0
    while t < seconds:
        outs.append(foes.update(1 / 30, player, lambda *a: True, free_for, hit_player))
        t += 1 / 30
    return outs


def sword(x, z, angle):
    return {'type': 'sector', 'x': x, 'z': z, 'angle': angle, 'radius': 1.6, 'spread': math.radians(120)}


def make(posts, defs=DEFS):
    return Foes(posts, defs, random=lambda: 0.9)


class FoesTest(unittest.TestCase):
    def test_enemy_attack_hits_only_once(self):
        rush = {'name': 'rush', 'range': [0, 3], 'windup': 0.4, 'active': 1, 'recover': 1, 'cooldown': 9, 'damage': 20,
                'shape': 'circle', 'radius': 2, 'continuous': True}
        foes = make([{'id': 'r', 'type': 'rusher', 'x': 0, 'z': 0, 'y': 0}],
                    {**DEFS, 'rusher': {'kind': 'rusher', 'hp': 100, 'defense': 0, 'awaken': 0.1, 'attacks': [rush]}})
        calls = []
        run(foes, 2.5, {'x': 0, 'z': 1.2, 'y': 0}, lambda d, f: calls.append(d) and False)
        self.assertEqual(len(calls), 1)

    def test_other_level_ignores_player(self):
        foes = make([{'id': 'a', 'type': 'grunt', 'x': 0, 'z': 0, 'y': 8}])
        calls = []
        outs = run(foes, 2, {'x': 0, 'z': 1.2, 'y': 0}, lambda d, f: calls.append(d))
        self.assertEqual(calls, [])
        self.assertEqual(outs[-1]['frames'][0]['phase'], 'dormant')

    def test_sword_hits_only_inside_and_records_defeat(self):
        foes = make([{'id': 'a', 'type': 'grunt', 'x': 0, 'z': 1, 'y': 0}, {'id': 'b', 'type': 'grunt', 'x': 0, 'z': -3, 'y': 0}])
        results = foes.sword_hit(sword(0, 0, 0), 100, 1, False, 0)
        self.assertEqual([r['id'] for r in results], ['a'])
        self.assertTrue(results[0]['dead'])
        self.assertEqual(foes.take_defeated(), ['a'])
        self.assertEqual(foes.take_defeated(), [])

    def test_web_slows_and_is_cut(self):
        foes = make([{'id': 'w', 'type': 'webber', 'x': 0, 'z': 0, 'y': 0}])
        run(foes, 1.5, {'x': 0, 'z': 6, 'y': 0})
        self.assertEqual(len(foes.webs()), 1)
        self.assertLess(foes.slow_at(0, 6, 0), 1)
        self.assertEqual(foes.slow_at(5, 6, 0), 1)
        results = foes.sword_hit(sword(0, 4.6, 0), 10, 1, False, 0)
        self.assertTrue(any(r.get('web') for r in results))
        self.assertEqual(foes.webs(), [])

    def test_web_expires(self):
        foes = make([{'id': 'w', 'type': 'webber', 'x': 0, 'z': 0, 'y': 0}])
        run(foes, 1.5, {'x': 0, 'z': 6, 'y': 0})
        self.assertEqual(len(foes.webs()), 1)
        run(foes, 6, {'x': 0, 'z': 30, 'y': 0})
        self.assertEqual(foes.webs(), [])

    def test_priest_buffs_ally(self):
        foes = make([{'id': 'p', 'type': 'priest', 'x': 0, 'z': 0, 'y': 0}, {'id': 'g', 'type': 'grunt', 'x': 3, 'z': 0, 'y': 0}])
        outs = run(foes, 1.5, {'x': 0, 'z': 9, 'y': 0})
        self.assertTrue(any(next(f for f in o['frames'] if f['id'] == 'g')['buffed'] for o in outs))

    def test_reset_keeps_defeated_elite_dead(self):
        foes = make([{'id': 'g', 'type': 'grunt', 'x': 0, 'z': 1, 'y': 0}, {'id': 'e', 'type': 'boss', 'x': 0, 'z': 1.2, 'y': 0, 'elite': True}])
        foes.sword_hit(sword(0, 0, 0), 1000, 1, False, 0)
        foes.reset(lambda i: i == 'e')
        self.assertEqual({e.id: e.alive() for e in foes.list()}, {'g': True, 'e': False})

    def test_colliders_same_level_only(self):
        foes = make([{'id': 'a', 'type': 'grunt', 'x': 0, 'z': 1, 'y': 0}, {'id': 'b', 'type': 'grunt', 'x': 5, 'z': 1, 'y': 8}])
        self.assertEqual([c['x'] for c in foes.colliders(0)], [0])

    def test_clones(self):
        foes = make([{'id': 'm', 'type': 'mirror', 'x': 0, 'z': 0, 'y': 0}], {'mirror': MIRROR})
        run(foes, 1, {'x': 0, 'z': 6, 'y': 0})
        clones = [e for e in foes.list() if e.id.startswith('m-clone')]
        self.assertEqual(len(clones), 2)
        c = clones[0].position()
        results = foes.sword_hit(sword(c['x'], c['z'] - 1, 0), 10, 1, False, 0)
        self.assertTrue(next(r for r in results if r['id'] == clones[0].id)['dead'])
        self.assertEqual(foes.take_defeated(), [])
        run(foes, 5, {'x': 0, 'z': 30, 'y': 0})
        self.assertEqual([e.id for e in foes.list()], ['m'])

    def test_clone_frame_has_clone_of(self):
        foes = make([{'id': 'm', 'type': 'mirror', 'x': 0, 'z': 0, 'y': 0}], {'mirror': MIRROR})
        outs = run(foes, 1, {'x': 0, 'z': 6, 'y': 0})
        frame = next(f for f in outs[-1]['frames'] if f['id'].startswith('m-clone'))
        self.assertEqual(frame['cloneOf'], 'm')

    def test_ice_wall(self):
        foes = make([{'id': 's', 'type': 'stag', 'x': 0, 'z': 0, 'y': 0}], {'stag': WALLS})
        run(foes, 0.8, {'x': 0, 'z': 8, 'y': 0})
        self.assertEqual(len(foes.walls), 1)
        box = foes.wall_colliders(0)[0]
        self.assertEqual((box['type'], box['x'], box['z'], box['hx']), ('box', 0, 8, 3))
        run(foes, 4, {'x': 0, 'z': 8, 'y': 0})
        self.assertEqual(foes.walls, [])

    def test_blizzard_slows(self):
        foes = make([{'id': 'b', 'type': 'breath', 'x': 0, 'z': 0, 'y': 0}], {'breath': FROST})
        run(foes, 0.8, {'x': 0, 'z': 8, 'y': 0})
        self.assertTrue(any(h['kind'] == 'blizzard' for h in foes.hazards))
        self.assertAlmostEqual(foes.slow_at(0, 8, 0), 0.75)

    def test_reset_clears_spawns(self):
        foes = make([{'id': 'm', 'type': 'mirror', 'x': 0, 'z': 0, 'y': 0}, {'id': 's', 'type': 'stag', 'x': 4, 'z': 0, 'y': 0}],
                    {'mirror': MIRROR, 'stag': WALLS})
        run(foes, 1, {'x': 0, 'z': 6, 'y': 0})
        foes.reset(lambda i: False)
        self.assertEqual([e.id for e in foes.list()], ['m', 's'])
        self.assertEqual(foes.walls, [])

    def test_wake_hidden_boss(self):
        foes = make([{'id': 'boss', 'type': 'sleeper', 'x': 0, 'z': 0, 'y': 0}],
                    {'sleeper': {'kind': 'sleeper', 'hp': 100, 'awaken': 0.1, 'startHidden': True, 'ambush': 0, 'attacks': [SWIPE]}})
        foes.wake('boss')
        self.assertNotEqual(run(foes, 0.5, {'x': 0, 'z': 2, 'y': 0})[-1]['frames'][0]['phase'], 'hidden')


if __name__ == '__main__':
    unittest.main()
