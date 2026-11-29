# 段階1：エリアの一覧・保存・ダメージの式。Web 版の tests/world.test.js・progress.test.js・damage.test.js と同じ内容
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))

from crown.story.damage import COMBO_POWER, STANDARD_DEFENSE, attack_power, compute_damage, js_round  # noqa: E402
from crown.story.progress import PHASES, SAVE_KEY, FileStorage, MemoryStorage, Progress  # noqa: E402
from crown.story.world import AREA_ORDER, AREAS, area_of, is_checkpoint, playable_start  # noqa: E402


class WorldTest(unittest.TestCase):
    def test_order(self):
        self.assertEqual(AREA_ORDER, ['chapter1', 'rose', 'cave', 'crystal', 'frost', 'ash', 'swords'])

    def test_checkpoints_belong_to_one_area(self):
        everything = [c for a in AREA_ORDER for c in AREAS[a]['checkpoints']]
        self.assertEqual(len(set(everything)), len(everything))
        self.assertEqual(area_of('garden'), 'rose')
        self.assertEqual(area_of('caveMid'), 'cave')
        self.assertEqual(area_of('crystalGate'), 'crystal')
        self.assertTrue(is_checkpoint('crystal', 'crystalMid'))
        self.assertFalse(is_checkpoint('rose', 'crystalMid'))

    def test_valleys(self):
        for a in ('crystal', 'frost', 'ash', 'swords'):
            self.assertEqual(AREAS[a]['checkpoints'], [f'{a}Entry', f'{a}Mid', f'{a}Gate', f'{a}After'])

    def test_playable_start(self):
        self.assertEqual(playable_start('frost', ['rose', 'cave', 'crystal']), {'area': 'crystal', 'checkpoint': 'crystalAfter'})
        self.assertEqual(playable_start('swords', ['rose', 'cave']), {'area': 'cave', 'checkpoint': 'caveMid'})
        self.assertIsNone(playable_start('crystal', ['rose', 'cave', 'crystal']))


class BrokenStorage:
    def get_item(self, key):
        raise OSError('x')

    set_item = remove_item = get_item


class ProgressTest(unittest.TestCase):
    def test_phases(self):
        self.assertEqual(PHASES, ['TITLE', 'PROLOGUE', 'FOREST', 'CHAPEL_APPROACH', 'CHAPEL_INTERIOR', 'CHAPTER_COMPLETE', 'CRYSTAL_BATTLE'])

    def test_fresh(self):
        p = Progress(MemoryStorage())
        self.assertFalse(p.has_save())
        self.assertEqual((p.phase(), p.checkpoint()), ('PROLOGUE', 'start'))
        self.assertFalse(p.flag('flowers'))

    def test_phase_only_forward(self):
        p = Progress(MemoryStorage())
        for phase in ('FOREST', 'CHAPEL_APPROACH', 'FOREST'):
            p.advance(phase)
        self.assertEqual(p.phase(), 'CHAPEL_APPROACH')

    def test_save_and_reload(self):
        storage = MemoryStorage()
        p = Progress(storage)
        p.advance('FOREST')
        p.set('flowers')
        p.set('gateOpen')
        p.mark_seen('wake')
        p.defeat('guard-1')
        p.reach('gate')
        self.assertEqual(json.loads(storage.data[SAVE_KEY])['version'], 2)
        again = Progress(storage)
        self.assertTrue(again.has_save())
        self.assertEqual((again.phase(), again.checkpoint()), ('FOREST', 'gate'))
        self.assertTrue(again.flag('flowers') and again.flag('gateOpen') and again.seen('wake') and again.defeated('guard-1'))
        self.assertFalse(again.seen('plaza') or again.defeated('guard-2'))

    def test_saved_immediately(self):
        storage = MemoryStorage()
        Progress(storage).mark_seen('flowers-talk')
        self.assertTrue(Progress(storage).seen('flowers-talk'))

    def test_broken_saves_start_fresh(self):
        bad = ['{', 'null', '[]', json.dumps({'version': 99, 'phase': 'FOREST'}),
               json.dumps({'version': 1, 'phase': 'NOPE', 'checkpoint': 'start'}),
               json.dumps({'version': 1, 'phase': 'FOREST', 'checkpoint': 'moon'})]
        for raw in bad:
            p = Progress(MemoryStorage({SAVE_KEY: raw}))
            self.assertFalse(p.has_save())
            self.assertEqual((p.phase(), p.checkpoint()), ('PROLOGUE', 'start'))

    def test_unsavable_environment_remembers(self):
        for storage in (BrokenStorage(), None):
            p = Progress(storage)
            p.set('gateOpen')
            p.reach('gate')
            self.assertTrue(p.flag('gateOpen'))
            self.assertEqual(p.checkpoint(), 'gate')

    def test_new_game(self):
        storage = MemoryStorage()
        p = Progress(storage)
        p.set('flowers')
        p.reach('chapel')
        p.new_game()
        self.assertFalse(p.flag('flowers'))
        self.assertEqual((p.checkpoint(), p.phase()), ('start', 'PROLOGUE'))
        self.assertFalse(Progress(storage).has_save())

    def test_contradictions_start_fresh(self):
        bad = [
            {'version': 1, 'phase': 'FOREST', 'checkpoint': 'chapel', 'flags': {}, 'seen': [], 'defeated': []},
            {'version': 1, 'phase': 'FOREST', 'checkpoint': 'gate', 'flags': {}, 'seen': [], 'defeated': []},
            {'version': 1, 'phase': 'CHAPEL_INTERIOR', 'checkpoint': 'chapel', 'flags': {}, 'seen': [], 'defeated': []},
            {'version': 1, 'phase': 'CHAPEL_APPROACH', 'checkpoint': 'start', 'flags': {'gateOpen': True}, 'seen': [], 'defeated': []},
        ]
        for data in bad:
            p = Progress(MemoryStorage({SAVE_KEY: json.dumps(data)}))
            self.assertFalse(p.has_save())
            self.assertEqual(p.checkpoint(), 'start')
        good = {'version': 1, 'phase': 'CHAPEL_INTERIOR', 'checkpoint': 'chapel', 'flags': {'gateOpen': True}, 'seen': [], 'defeated': []}
        self.assertTrue(Progress(MemoryStorage({SAVE_KEY: json.dumps(good)})).has_save())

    def test_v1_migrates(self):
        v1 = {'version': 1, 'phase': 'CHAPEL_INTERIOR', 'checkpoint': 'chapel', 'flags': {'gateOpen': True}, 'seen': ['wake'], 'defeated': ['guard-1']}
        storage = MemoryStorage({SAVE_KEY: json.dumps(v1)})
        p = Progress(storage)
        self.assertTrue(p.has_save())
        self.assertEqual((p.area(), p.checkpoint()), ('chapter1', 'chapel'))
        self.assertTrue(p.seen('wake'))
        p.set('x')
        self.assertEqual(json.loads(storage.data[SAVE_KEY])['version'], 2)

    def test_enter_area(self):
        storage = MemoryStorage()
        p = Progress(storage)
        p.set('gateOpen')
        p.advance('CHAPTER_COMPLETE')
        p.enter_area('rose', 'roseEntry')
        again = Progress(storage)
        self.assertEqual((again.area(), again.checkpoint()), ('rose', 'roseEntry'))

    def test_area_checkpoint_mismatch(self):
        bad = {'version': 2, 'area': 'rose', 'phase': 'CHAPTER_COMPLETE', 'checkpoint': 'crystalMid', 'flags': {'gateOpen': True}, 'seen': [], 'defeated': []}
        self.assertFalse(Progress(MemoryStorage({SAVE_KEY: json.dumps(bad)})).has_save())
        self.assertFalse(Progress(MemoryStorage({SAVE_KEY: json.dumps({**bad, 'area': 'moon', 'checkpoint': 'roseEntry'})})).has_save())

    def test_file_storage(self):
        """ターミナル版だけ：~/.silent_crown/save.json の代わりに一時フォルダで、書いて読み直せる"""
        with tempfile.TemporaryDirectory() as folder:
            p = Progress(FileStorage(folder))
            p.advance('FOREST')
            self.assertTrue(os.path.exists(os.path.join(folder, 'save.json')))
            self.assertEqual(Progress(FileStorage(folder)).phase(), 'FOREST')
            p.new_game()
            self.assertFalse(os.path.exists(os.path.join(folder, 'save.json')))


class DamageTest(unittest.TestCase):
    def test_base(self):
        atk = attack_power(False)
        self.assertEqual(atk, 10)
        self.assertEqual([compute_damage(atk, p, 0) for p in COMBO_POWER], [10, 12, 22])

    def test_evolved(self):
        self.assertEqual(attack_power(True), 35)

    def test_standard_defense_average(self):
        hits = [compute_damage(35, p, STANDARD_DEFENSE) for p in COMBO_POWER]
        self.assertTrue(30 <= sum(hits) / 3 <= 40)
        self.assertEqual(len(set(hits)), 3)

    def test_multipliers(self):
        base = compute_damage(35, 1, 45)
        self.assertEqual(compute_damage(35, 1, 45, weak=True), js_round(base * 1.5))
        self.assertEqual(compute_damage(35, 1, 45, critical=True), js_round(base * 1.5))
        self.assertEqual(compute_damage(35, 1, 45, guarding=True), max(1, js_round(base * 0.3)))
        self.assertLess(compute_damage(35, 1, 120), base)
        self.assertEqual(compute_damage(1, 1, 999, guarding=True), 1)

    def test_js_round(self):
        self.assertEqual([js_round(v) for v in (0.5, 1.5, 2.5, -0.5)], [1, 2, 3, 0])


if __name__ == '__main__':
    unittest.main()
