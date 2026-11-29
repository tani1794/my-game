# 段階1：画面の流れ・会話の枠・メニュー・保存と続きから。
# 流れは Web 版の tests/flow.test.js、文字の状態は tests/storyHud.test.js・tests/pauseMenu.test.js と同じ働きを確かめる
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))

from crown.game import Game  # noqa: E402
from crown.render import text_width  # noqa: E402
from crown.story.flow import next_state  # noqa: E402
from crown.story.progress import MemoryStorage, Progress  # noqa: E402
from crown.ui import Menu, StoryHud, wrap  # noqa: E402

DT = 1 / 30


def screen_text(cv):
    return ''.join(cell[0] for cell in cv.text.values() if cell)


def run(game, seconds, keys_at=None, move=(0, 0)):
    t = 0.0
    while t < seconds:
        game.update(DT, keys_at(t) if keys_at else [], move)
        t += DT


class FlowTest(unittest.TestCase):
    def test_allowed(self):
        cases = [('title', 'start', 'playing'), ('playing', 'pause', 'paused'), ('playing', 'finish', 'result'),
                 ('paused', 'resume', 'playing'), ('paused', 'retry', 'playing'), ('paused', 'title', 'title'),
                 ('result', 'retry', 'playing'), ('result', 'title', 'title')]
        for state, action, target in cases:
            self.assertEqual(next_state(state, action), target)

    def test_not_allowed(self):
        for state, action in (('title', 'pause'), ('result', 'pause'), ('paused', 'finish'), ('playing', 'start'), ('title', 'retry')):
            self.assertIsNone(next_state(state, action))

    def test_story(self):
        self.assertEqual(next_state('title', 'story'), 'story')
        self.assertEqual(next_state('story', 'pause'), 'storyPaused')
        for action, target in (('resume', 'story'), ('retry', 'story'), ('title', 'title')):
            self.assertEqual(next_state('storyPaused', action), target)

    def test_story_to_battle(self):
        self.assertEqual(next_state('story', 'battle'), 'playing')
        for state, action in (('title', 'battle'), ('story', 'finish'), ('storyPaused', 'battle')):
            self.assertIsNone(next_state(state, action))


class HudTest(unittest.TestCase):
    def test_hidden_until_visible(self):
        hud = StoryHud()
        self.assertFalse(hud.visible)
        hud.set_visible(True)
        self.assertTrue(hud.visible)

    def test_objective(self):
        hud = StoryHud()
        hud.set_objective('霧の森を進む')
        self.assertEqual(hud.objective, '霧の森を進む')
        hud.set_objective(None)
        self.assertIsNone(hud.objective)

    def test_subtitle_replaced_and_logged(self):
        hud = StoryHud()
        hud.say({'speaker': 'エリア', 'text': '……聞こえますか？'})
        hud.say({'speaker': 'エリア', 'text': 'よかった。今度は、届いた。'})
        self.assertEqual(hud.subtitle, {'speaker': 'エリア', 'text': 'よかった。今度は、届いた。'})
        self.assertEqual(hud.log(), [{'speaker': 'エリア', 'text': '……聞こえますか？'},
                                     {'speaker': 'エリア', 'text': 'よかった。今度は、届いた。'}])
        hud.clear_subtitle()
        self.assertIsNone(hud.subtitle)

    def test_interact_advance_skip(self):
        hud = StoryHud()
        hud.show_interact('レバーを引く')
        self.assertEqual(hud.interact, 'レバーを引く')
        hud.show_interact(None)
        self.assertIsNone(hud.interact)
        hud.set_advance(True)
        hud.set_skip(True)
        self.assertTrue(hud.advance and hud.skip)

    def test_wrap_keeps_width_and_punctuation(self):
        text = 'ここです。あなたがかぶっている、その王冠から。'
        lines = wrap(text, 20)
        self.assertEqual(''.join(lines), text)
        for line in lines:
            self.assertLessEqual(text_width(line), 22)
            self.assertNotIn(line[0], '、。')


class MenuTest(unittest.TestCase):
    def test_move_and_choose(self):
        menu = Menu([('resume', '続ける'), ('retry', 'チェックポイントからやり直す'), ('title', 'タイトルへ')])
        self.assertEqual(menu.handle(['enter']), 'resume')
        self.assertEqual(menu.handle(['down', 'enter']), 'retry')
        self.assertEqual(menu.handle(['down', 'down', 'enter']), 'resume', '下の端から上へ回る')
        self.assertIsNone(menu.handle(['up']))
        self.assertEqual(menu.selected, 2)


class StoryGameTest(unittest.TestCase):
    def make(self, storage=None):
        return Game(100, 30, seed=2, storage=storage if storage is not None else MemoryStorage())

    def test_title_without_save_offers_new_and_battle(self):
        game = self.make()
        self.assertEqual(game.title_menu.labels(), ['はじめから', '結晶獣と戦う'])
        self.assertIn('はじめから', screen_text(game.render()))

    def test_new_story_shows_wake_dialogue_and_waits_for_tap(self):
        game = self.make()
        game.update(DT, ['enter'], (0, 0))
        self.assertEqual(game.state, 'story')
        run(game, 1.6)
        hud = game.story.hud
        self.assertEqual(hud.subtitle, {'speaker': 'エリア', 'text': '……聞こえますか？'})
        self.assertTrue(hud.advance)
        self.assertIn('聞こえますか', screen_text(game.render()))
        x0 = game.story.x
        run(game, 3, move=(1, 0))
        self.assertEqual(hud.subtitle['text'], '……聞こえますか？', 'タップするまで送らない')
        self.assertEqual(game.story.x, x0, '目覚めの会話の間は歩けない')
        game.update(DT, ['enter'], (0, 0))
        run(game, 1.2)
        self.assertEqual(hud.subtitle['text'], 'よかった。今度は、届いた。')

    def tap_through_wake(self, game):
        game.update(DT, ['enter'], (0, 0))
        for _ in range(3):
            run(game, 2.5)
            game.update(DT, ['enter'], (0, 0))
        run(game, 1.0)

    def test_after_wake_player_walks_and_objective_shows(self):
        game = self.make()
        self.tap_through_wake(game)
        out = game.story.out
        self.assertTrue(out['control'])
        self.assertIsNone(game.story.hud.objective, '目的は、続く2行（自動で送る）のあとに出る')
        run(game, 8.0)
        self.assertEqual(game.story.hud.objective, '霧の森を進む')
        x0 = game.story.x
        run(game, 1.0, move=(1, 0))
        self.assertAlmostEqual(game.story.x - x0, 3.0, delta=0.3, msg='Web 版と同じ 3m/秒')
        self.assertIn('霧の森を進む', screen_text(game.render()))

    def test_save_then_continue_from_title(self):
        storage = MemoryStorage()
        game = self.make(storage)
        self.tap_through_wake(game)
        self.assertEqual(game.progress.phase(), 'FOREST')
        game.update(DT, ['pause'], (0, 0))
        self.assertEqual(game.state, 'story_pause')
        game.update(DT, ['down', 'down', 'enter'], (0, 0))
        self.assertEqual(game.state, 'title')
        # 起動し直しても、続きから選べる（同じ保存先を読む）
        again = self.make(storage)
        self.assertEqual(again.title_menu.labels(), ['続きから', 'はじめから', '結晶獣と戦う'])
        again.update(DT, ['enter'], (0, 0))
        self.assertEqual(again.state, 'story')
        self.assertEqual(again.progress.phase(), 'FOREST')
        self.assertTrue(again.story.out['control'], '目覚めは見たので、すぐ歩ける')
        self.assertIsNone(again.story.hud.subtitle)

    def test_new_game_over_save_asks_first(self):
        storage = MemoryStorage()
        game = self.make(storage)
        self.tap_through_wake(game)
        game.update(DT, ['pause'], (0, 0))
        game.update(DT, ['up', 'enter'], (0, 0))  # タイトルへ（上の端から下へ回る）
        self.assertEqual(game.state, 'title')
        game.update(DT, ['down', 'enter'], (0, 0))  # はじめから
        self.assertEqual(game.state, 'title')
        self.assertIsNotNone(game.confirm)
        self.assertIn('はじめから', screen_text(game.render()))
        game.update(DT, ['enter'], (0, 0))  # やめる
        self.assertIsNone(game.confirm)
        self.assertEqual(Progress(storage).phase(), 'FOREST', 'やめたら保存は残る')
        game.update(DT, ['enter'], (0, 0))
        game.update(DT, ['down', 'enter'], (0, 0))
        self.assertEqual(game.state, 'story')
        self.assertEqual(game.progress.phase(), 'PROLOGUE')

    def test_pause_menu_retry_from_checkpoint(self):
        game = self.make()
        self.tap_through_wake(game)
        run(game, 1.5, move=(1, 1))
        moved = (game.story.x, game.story.z)
        game.update(DT, ['pause'], (0, 0))
        self.assertEqual(game.pause_menu.labels(), ['続ける', 'チェックポイントからやり直す', 'タイトルへ'])
        self.assertIn('チェックポイントからやり直す', screen_text(game.render()))
        game.update(DT, ['down', 'enter'], (0, 0))
        self.assertEqual(game.state, 'story')
        self.assertNotEqual((game.story.x, game.story.z), moved, '復帰地点へ戻る')
        self.assertEqual(game.progress.phase(), 'FOREST')

    def test_pause_resume_keeps_position(self):
        game = self.make()
        self.tap_through_wake(game)
        run(game, 0.5, move=(1, 0))
        pos = (game.story.x, game.story.z)
        game.update(DT, ['pause'], (0, 0))
        run(game, 1.0, move=(1, 0))
        self.assertEqual((game.story.x, game.story.z), pos, '止めている間は動かない')
        game.update(DT, ['enter'], (0, 0))
        self.assertEqual(game.state, 'story')

    def test_story_renders_at_many_sizes(self):
        for cols, rows in ((80, 24), (120, 36), (200, 50)):
            game = Game(cols, rows, seed=4, storage=MemoryStorage())
            game.update(DT, ['enter'], (0, 0))
            for i in range(90):
                game.update(DT, ['enter'] if i % 20 == 0 else [], (1, 0))
                cv = game.render()
            self.assertEqual(len(cv.to_rows()), rows)


if __name__ == '__main__':
    unittest.main()
