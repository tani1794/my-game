#!/usr/bin/env python3
# THE SILENT CROWN（ターミナル版）を遊ぶ：python3 terminal/play.py
#   --256      24ビット色に対応していない端末（macOS のターミナル.app など）で、256色で表示する
#   --seed N   結晶獣の攻撃の順番を固定する
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from crown.game import run  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description='THE SILENT CROWN — ターミナル版')
    parser.add_argument('--256', dest='palette256', action='store_true', help='256色で表示する')
    parser.add_argument('--truecolor', action='store_true', help='24ビット色で表示する（自動で判定できない端末向け）')
    parser.add_argument('--seed', type=int, default=None)
    args = parser.parse_args()
    truecolor = False if args.palette256 else (True if args.truecolor else None)
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        print('ターミナルから実行してください（python3 terminal/play.py）')
        return 1
    try:
        run(seed=args.seed, truecolor=truecolor)
    except KeyboardInterrupt:
        pass
    print('THE SILENT CROWN — また遊んでください。')
    return 0


if __name__ == '__main__':
    sys.exit(main())
