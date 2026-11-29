# 段階1：地図の部品。Web 版の tests/kit.test.js と同じ内容
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))

from crown.story.kit import Level, reachable  # noqa: E402

LEVEL = Level(
    floors=[
        {'id': 'low', 'type': 'rect', 'x0': 0, 'x1': 10, 'z0': 0, 'z1': 10, 'y': 0},
        {'id': 'high', 'type': 'rect', 'x0': 0, 'x1': 10, 'z0': 20, 'z1': 30, 'y': 5},
        {'id': 'ledge', 'type': 'rect', 'x0': 2, 'x1': 8, 'z0': 4, 'z1': 8, 'y': 5},
        {'id': 'ramp', 'type': 'path', 'points': [[5, 10, 0], [5, 20, 5]], 'width': 3},
        {'id': 'bridge', 'type': 'path', 'points': [[10, 25, 5], [30, 25, 5]], 'width': 2, 'when': 'bridgeDown'},
        {'id': 'far', 'type': 'circle', 'x': 34, 'z': 25, 'radius': 4, 'y': 5},
        {'id': 'flooded', 'type': 'rect', 'x0': -10, 'x1': 0, 'z0': 0, 'z1': 4, 'y': -1, 'when': 'drained'},
    ],
    walls=[{'from': [0, 15], 'to': [4, 15], 'thickness': 0.6, 'height': 3, 'unless': 'wallDown'}],
)


class KitTest(unittest.TestCase):
    def test_heights_and_ramp(self):
        self.assertEqual(LEVEL.height_at(5, 5, 0), 0)
        self.assertAlmostEqual(LEVEL.height_at(5, 15, 2.5), 2.5)
        self.assertEqual(LEVEL.height_at(5, 25, 5), 5)

    def test_overlap_uses_nearest_height(self):
        self.assertEqual(LEVEL.height_at(5, 6, 0), 0)
        self.assertEqual(LEVEL.height_at(5, 6, 5), 5)

    def test_cannot_walk_off_ledge(self):
        self.assertTrue(LEVEL.walkable(5, 6, 5, {}))
        self.assertFalse(LEVEL.walkable(5, 9, 5, {}))
        self.assertTrue(LEVEL.walkable(5, 9, 0, {}))

    def test_switch_floors_and_walls(self):
        self.assertFalse(LEVEL.walkable(20, 25, 5, {}))
        self.assertTrue(LEVEL.walkable(20, 25, 5, {'bridgeDown': True}))
        self.assertFalse(LEVEL.walkable(-5, 2, 0, {}))
        self.assertTrue(LEVEL.walkable(-5, 2, -0.5, {'drained': True}))
        self.assertEqual(len(LEVEL.colliders({})), 1)
        self.assertEqual(len(LEVEL.colliders({'wallDown': True})), 0)

    def test_reachable_changes_with_switch(self):
        start, goal = {'x': 5, 'z': 2, 'y': 0}, {'x': 34, 'z': 25}
        self.assertFalse(reachable(LEVEL, start, goal, {}))
        self.assertTrue(reachable(LEVEL, start, goal, {'bridgeDown': True}))


if __name__ == '__main__':
    unittest.main()
