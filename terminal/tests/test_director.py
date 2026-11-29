# 段階1：物語の進行役。Web 版の tests/director.test.js と同じ内容
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))

from crown.story.director import QUIET, Director, line_seconds  # noqa: E402
from crown.story.progress import MemoryStorage, Progress  # noqa: E402
from crown.story.script import OBJECTIVES  # noqa: E402


def run(director, seconds, **signals):
    """秒数ぶん進め、出てきた字幕と合図を集める（知らせは最初の1回だけ）"""
    said, actions, out = [], [], None
    t = 0.0
    while t < seconds:
        out = director.update(0.1, {**QUIET, **signals})
        if out['subtitle'] and (not said or said[-1] != out['subtitle']['text']):
            said.append(out['subtitle']['text'])
        actions += out['actions']
        signals = {}
        t += 0.1
    return said, actions, out


def tap_through(director, taps):
    said = []
    for _ in range(taps):
        out = None
        for _ in range(200):
            out = director.update(0.1, QUIET)
            if out['waitingTap']:
                break
        said.append(out['subtitle']['text'])
        director.update(0.1, {**QUIET, 'advance': True})
    return said


def after_wake():
    progress = Progress(MemoryStorage())
    director = Director(progress)
    director.begin()
    tap_through(director, 3)
    run(director, 15)
    return progress, director


def at_chapel():
    progress, director = after_wake()
    progress.set('gateOpen')
    run(director, 12, zones=['chapelFront'])
    run(director, 8, zones=['nave'])
    return progress, director


def step(director, **signals):
    return director.update(0.1, {**QUIET, **signals})


class DirectorTest(unittest.TestCase):
    def test_line_seconds(self):
        self.assertEqual(line_seconds('あ'), 2.2)
        self.assertAlmostEqual(line_seconds('あ' * 20), 1.4 + 0.09 * 20)

    def test_wake_taps_then_control(self):
        progress = Progress(MemoryStorage())
        director = Director(progress)
        self.assertFalse(director.begin()['control'])
        self.assertEqual(tap_through(director, 3), ['……聞こえますか？', 'よかった。今度は、届いた。', 'ここです。あなたがかぶっている、その王冠から。'])
        later, _, out = run(director, 15)
        self.assertTrue(out['control'])
        self.assertIn('私はエリア。……城へ帰らなければいけないんです。', later)
        self.assertEqual(out['objective'], OBJECTIVES['forest'])
        self.assertEqual(progress.phase(), 'FOREST')

    def test_waits_for_tap(self):
        director = Director(Progress(MemoryStorage()))
        director.begin()
        _, _, out = run(director, 20)
        self.assertTrue(out['waitingTap'])
        self.assertEqual(out['subtitle']['text'], '……聞こえますか？')

    def test_plaza_once(self):
        _, director = after_wake()
        said, _, out = run(director, 12, zones=['plaza'])
        self.assertIn('この広場……北に、古い門衛所があったはずです。', said)
        self.assertEqual(out['objective'], OBJECTIVES['gatehouse'])
        self.assertEqual(run(director, 12, zones=['plaza'])[0], [])

    def test_flowers(self):
        progress, director = after_wake()
        self.assertIn('flowers', step(director)['interactables'])
        said, _, out = run(director, 15, interact='flowers')
        self.assertIn('……誰と一緒だったのかは、思い出せません。', said)
        self.assertTrue(progress.flag('flowers'))
        self.assertNotIn('flowers', out['interactables'])

    def test_gate_puzzle(self):
        progress, director = after_wake()
        said, _, _ = run(director, 6, interact='lever')
        self.assertIn('レバーは動かない', said[0])
        self.assertFalse(progress.flag('gateOpen'))
        _, actions, _ = run(director, 10, interact='winch')
        self.assertIn('clearRubble', actions)
        self.assertTrue(progress.flag('winchFreed'))
        _, actions, out = run(director, 10, interact='lever')
        self.assertIn('openGate', actions)
        self.assertTrue(progress.flag('gateOpen'))
        self.assertEqual(progress.checkpoint(), 'gate')
        self.assertEqual(out['objective'], OBJECTIVES['toChapel'])
        self.assertNotIn('gate', out['interactables'])
        self.assertNotIn('lever', out['interactables'])

    def test_gate_first(self):
        _, director = after_wake()
        self.assertEqual(run(director, 8, interact='gate')[2]['objective'], OBJECTIVES['winch'])

    def test_first_fight_and_warning(self):
        progress, director = after_wake()
        self.assertIn('怪我は……？', run(director, 15, defeated=['guard-1'])[0])
        self.assertTrue(progress.defeated('guard-1'))
        run(director, 2, zones=['plaza'])
        warn = step(director, noticed=['guard-2'])
        self.assertEqual(warn['subtitle']['text'], '二人います。……気をつけて。')
        self.assertIn('その先の橋を渡れば、礼拝堂へ行けます。', run(director, 15)[0])
        self.assertNotIn('二人います。……気をつけて。', run(director, 5, noticed=['guard-3'])[0])

    def test_respawn_keeps_results(self):
        progress, director = after_wake()
        run(director, 10, interact='winch')
        step(director, interact='lever')
        director.respawn()
        self.assertTrue(progress.flag('gateOpen'))
        said, _, out = run(director, 10)
        self.assertEqual(said, [])
        self.assertEqual(out['objective'], OBJECTIVES['toChapel'])

    def test_continue_from_save(self):
        storage = MemoryStorage()
        before = Progress(storage)
        before.advance('FOREST')
        before.mark_seen('wake')
        before.set('gateOpen')
        director = Director(Progress(storage))
        out = director.begin()
        self.assertTrue(out['control'])
        self.assertEqual(out['objective'], OBJECTIVES['toChapel'])
        self.assertEqual(run(director, 5)[0], [])

    def test_chapel(self):
        progress, director = at_chapel()
        self.assertEqual(progress.phase(), 'CHAPEL_INTERIOR')
        self.assertEqual(progress.checkpoint(), 'chapel')
        out = step(director)
        self.assertEqual(out['objective'], OBJECTIVES['mural'])
        self.assertIn('mural', out['interactables'])

    def test_memory_skip_without_flowers(self):
        progress, director = at_chapel()
        step(director, interact='mural')
        self.assertIn('memoryEnd', run(director, 1, skip=True)[1])
        self.assertTrue(progress.flag('memorySeen'))
        said, _, out = run(director, 20)
        self.assertIn('白い花を……持っていた気がします。', said)
        self.assertEqual(out['objective'], OBJECTIVES['altar'])
        self.assertNotIn('mural', out['interactables'])

    def test_memory_with_flowers(self):
        progress, director = at_chapel()
        progress.set('flowers')
        step(director, interact='mural')
        tap_through(director, 4)
        self.assertIn('さっきの花。あのときも、持っていました。', run(director, 20)[0])

    def test_altar_ends_chapter(self):
        progress, director = at_chapel()
        step(director, interact='mural')
        run(director, 1, skip=True)
        run(director, 20)
        _, actions, out = run(director, 20, interact='altar')
        self.assertIn('chapterComplete', actions)
        self.assertEqual(progress.phase(), 'CHAPTER_COMPLETE')
        self.assertEqual(out['objective'], OBJECTIVES['next'])
        self.assertIn('pilgrimPath', out['interactables'])
        self.assertIn('toCrystal', step(director, interact='pilgrimPath')['actions'])

    def test_warning_waits_for_blocking_scene(self):
        director = Director(Progress(MemoryStorage()))
        director.begin()
        out = None
        for _ in range(50):
            out = step(director)
            if out['waitingTap']:
                break
        out = step(director, noticed=['guard-2'])
        self.assertTrue(out['waitingTap'])
        self.assertEqual(out['subtitle']['text'], '……聞こえますか？')
        self.assertEqual(tap_through(director, 3)[0], '……聞こえますか？')
        self.assertIn('二人います。……気をつけて。', run(director, 30)[0])

    def test_interrupted_line_restarts(self):
        _, director = after_wake()
        step(director, zones=['plaza'])
        run(director, 1)
        step(director, noticed=['guard-3'])
        said = run(director, 20)[0]
        self.assertIn('この広場……北に、古い門衛所があったはずです。', said)
        self.assertIn('その先の橋を渡れば、礼拝堂へ行けます。', said)

    def test_interact_reply_is_immediate(self):
        _, director = after_wake()
        step(director, zones=['plaza'])
        run(director, 1)
        self.assertEqual(step(director, interact='winch')['subtitle']['text'], '巻き上げ機の歯車に噛んでいた瓦礫を、取り除いた。')

    def test_lever_ready_right_after_rubble(self):
        progress, director = after_wake()
        self.assertIn('clearRubble', step(director, interact='winch')['actions'])
        self.assertTrue(progress.flag('winchFreed'))

    def test_objective_altar_after_interrupted_nave(self):
        progress, director = after_wake()
        progress.set('gateOpen')
        run(director, 12, zones=['chapelFront'])
        step(director, zones=['nave'])
        step(director, interact='mural')
        run(director, 1, skip=True)
        self.assertEqual(run(director, 30)[2]['objective'], OBJECTIVES['altar'])

    def test_can_move_after_memory(self):
        progress, director = at_chapel()
        step(director, interact='mural')
        run(director, 1, skip=True)
        out = run(director, 2)[2]
        self.assertTrue(progress.flag('memorySeen'))
        self.assertFalse(out['blocking'])
        self.assertFalse(out['inMemory'])

    def test_leaving_midscene_does_not_mark_seen(self):
        storage = MemoryStorage()
        progress = Progress(storage)
        progress.set('gateOpen')
        progress.reach('chapel')
        progress.advance('CHAPEL_INTERIOR')
        progress.mark_seen('wake')
        director = Director(progress)
        director.begin()
        step(director, interact='mural')
        run(director, 2)
        again = Director(Progress(storage))
        again.begin()
        self.assertIn('mural', step(again)['interactables'])
        step(again, interact='mural')
        self.assertIn('memoryEnd', run(again, 1, skip=True)[1])

    def test_same_scene_not_doubled(self):
        _, director = after_wake()
        step(director, interact='flowers')
        step(director, interact='flowers')
        said = run(director, 20)[0]
        self.assertEqual(said.count('……誰と一緒だったのかは、思い出せません。'), 1)

    def test_after_battle_objective(self):
        storage = MemoryStorage()
        progress = Progress(storage)
        progress.set('gateOpen')
        progress.advance('CRYSTAL_BATTLE')
        progress.reach('chapel')
        director = Director(Progress(storage))
        self.assertEqual(director.begin()['objective'], OBJECTIVES['next'])
        self.assertIn('pilgrimPath', step(director)['interactables'])

    def test_interrupted_by_interact_not_replayed(self):
        progress, director = after_wake()
        progress.set('gateOpen')
        run(director, 12, zones=['chapelFront'])
        step(director, zones=['nave'])
        run(director, 0.5)
        step(director, interact='mural')
        run(director, 1, skip=True)
        self.assertNotIn('奥へ。左の壁に、絵があったはずです。', run(director, 30)[0])
        self.assertTrue(progress.seen('nave'))


if __name__ == '__main__':
    unittest.main()
