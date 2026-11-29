#!/usr/bin/env python3
# 画面写真：ゲームを画面なしで進め、ターミナルで見えるとおり（1文字＝横8×縦16ピクセル）に PNG へ書き出す。
# 使い方: python3 terminal/tools/snapshot.py 出力フォルダ [--cols 120] [--rows 36] [--256]
# Pillow が必要（確認用の道具。ゲーム本体は標準ライブラリだけで動く）
import argparse
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))

from PIL import Image, ImageDraw, ImageFont  # noqa: E402

from crown.combat import BODY_RX  # noqa: E402
from crown.game import Game  # noqa: E402
from crown.palette import rgb256, split, xterm  # noqa: E402
from crown.render import char_width  # noqa: E402
from crown.story.progress import MemoryStorage  # noqa: E402

CELL_W, CELL_H = 8, 16
MONO = '/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf'
WIDE = '/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc'


def _font(path, size):
    try:
        return ImageFont.truetype(path, size)
    except OSError:
        return ImageFont.load_default()


def to_image(canvas, truecolor=True):
    color = (lambda v: split(v)) if truecolor else (lambda v: rgb256(xterm(v)))
    img = Image.new('RGB', (canvas.cols * CELL_W, canvas.rows * CELL_H))
    draw = ImageDraw.Draw(img)
    mono, wide = _font(MONO, 14), _font(WIDE, 14)
    w = canvas.w
    for row in range(canvas.rows):
        for col in range(canvas.cols):
            top = canvas.px[2 * row * w + col] or 0
            bot = canvas.px[(2 * row + 1) * w + col] or 0
            x, y = col * CELL_W, row * CELL_H
            cell = canvas.text.get((col, row), False)
            if cell is None:
                continue
            if cell:
                ch, fg, bg = cell
                bg = bot if bg is None else bg
                cw = char_width(ch) * CELL_W
                draw.rectangle([x, y, x + cw - 1, y + CELL_H - 1], fill=color(bg))
                font = wide if char_width(ch) == 2 or ord(ch) > 0x2fff else mono
                draw.text((x + cw / 2, y + CELL_H / 2), ch, fill=color(fg), font=font, anchor='mm')
            else:
                draw.rectangle([x, y, x + CELL_W - 1, y + CELL_H // 2 - 1], fill=color(top))
                draw.rectangle([x, y + CELL_H // 2, x + CELL_W - 1, y + CELL_H - 1], fill=color(bot))
    return img


def run_script(game, seconds, script, shots, out, truecolor):
    """script: [(開始秒, 終了秒, キー), ...]。押しっぱなしは move、瞬間のキーは開始の1フレームだけ"""
    dt = 1 / 30
    t = 0.0
    taken = set()
    while t < seconds:
        keys, mx, my = [], 0, 0
        for start, end, key in script:
            if start <= t < end:
                if key in ('left', 'right'):
                    mx += 1 if key == 'right' else -1
                elif key in ('up', 'down'):
                    my += 1 if key == 'down' else -1
                elif t - start < dt:
                    keys.append(key)
        game.update(dt, keys, (mx, my))
        for name, when in shots:
            if name not in taken and t >= when:
                taken.add(name)
                to_image(game.render(), truecolor).save(os.path.join(out, name + '.png'))
        t += dt


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('out')
    parser.add_argument('--cols', type=int, default=120)
    parser.add_argument('--rows', type=int, default=36)
    parser.add_argument('--256', dest='palette256', action='store_true')
    args = parser.parse_args()
    os.makedirs(args.out, exist_ok=True)
    truecolor = not args.palette256

    # 保存は使い捨て（あなたの ~/.silent_crown には書かない）
    game = Game(args.cols, args.rows, seed=3, storage=MemoryStorage())
    game.truecolor = truecolor
    run_script(game, 1.0, [], [('01-title', 0.9)], args.out, truecolor)

    # 物語：目覚めの会話（タップ待ち）→ 送る → 歩く → 一時停止のメニュー → チェックポイントからやり直す
    game.update(1 / 30, ['enter'], (0, 0))
    run_script(game, 2.0, [], [('s1-wake-dialogue', 1.8)], args.out, truecolor)
    for _ in range(3):
        game.update(1 / 30, ['enter'], (0, 0))
        run_script(game, 2.5, [], [], args.out, truecolor)
    game.update(1 / 30, ['enter'], (0, 0))
    run_script(game, 10.0, [(0.5, 3.0, 'right'), (1.0, 2.0, 'down')], [('s2-auto-line', 1.5), ('s3-objective', 9.5)], args.out, truecolor)
    game.update(1 / 30, ['pause'], (0, 0))
    game.update(1 / 30, ['down'], (0, 0))
    run_script(game, 0.3, [], [('s4-story-pause', 0.2)], args.out, truecolor)
    game.update(1 / 30, ['enter'], (0, 0))
    run_script(game, 0.5, [], [('s5-after-retry', 0.4)], args.out, truecolor)
    game.update(1 / 30, ['pause'], (0, 0))
    game.update(1 / 30, ['down', 'down', 'enter'], (0, 0))
    run_script(game, 0.6, [], [('s6-title-continue', 0.5)], args.out, truecolor)

    # 戦い：近づく → 3連撃 → 回避 → 結晶獣の攻撃を待つ（タイトルの「結晶獣と戦う」）
    game.update(1 / 30, ['down', 'down', 'enter'], (0, 0))
    script = [(0.2, 1.6, 'right'), (0.6, 1.4, 'up'), (1.7, 1.8, 'attack'), (1.95, 2.0, 'attack'), (2.3, 2.35, 'attack'),
              (3.2, 3.25, 'dodge'), (3.0, 3.6, 'down'), (4.6, 6.5, 'left')]
    shots = [('02-walk', 1.0), ('03-attack', 1.83), ('04-attack3', 2.62), ('05-dodge', 3.3), ('06-beast', 5.0), ('07-later', 8.0)]
    run_script(game, 8.5, script, shots, args.out, truecolor)

    # 勝ち・負けの画面（体力を直接いじって確かめる）
    b = game.battle
    b.beast.hp = 1
    b.player.x, b.player.y = b.beast.x - BODY_RX - 12, b.beast.y
    b.player.facing = 0.0
    b.player.state = 'idle'
    b.beast.state = 'stagger'
    b.beast.timer = 5
    run_script(game, 4.5, [(0.0, 0.1, 'attack')], [('08-beast-dies', 1.2), ('09-victory', 4.2)], args.out, truecolor)

    game.new_battle()
    game.battle.player.hp = 1
    game.battle.beast.x = game.battle.player.x + 60
    game.battle.beast.y = game.battle.player.y
    run_script(game, 9.0, [], [('10-fallen', 5.0), ('11-you-died', 8.5)], args.out, truecolor)
    print('saved to', args.out)


if __name__ == '__main__':
    main()
