# 第一章からの進み具合と保存。Web 版 src/story/progress.js と同じ決まり。
# 段階・復帰地点・印・一度きりの会話・倒した敵を覚え、変わるたびに保存する。
# 保存先：Web 版は localStorage の 'oa-story'、ターミナル版は ~/.silent_crown/save.json（中身の形は同じ）。
import json
import os

from .world import AREAS, is_checkpoint

PHASES = ['TITLE', 'PROLOGUE', 'FOREST', 'CHAPEL_APPROACH', 'CHAPEL_INTERIOR', 'CHAPTER_COMPLETE', 'CRYSTAL_BATTLE']
CHECKPOINT_NAMES = AREAS['chapter1']['checkpoints']
SAVE_KEY = 'oa-story'
VERSION = 2  # 版2：エリアを足した。版1（第一章だけ）は読み込むときに移し替える


class FileStorage:
    """localStorage の代わり：キーごとに1つの JSON ファイル（oa-story → save.json）"""

    def __init__(self, folder=None):
        self.folder = folder or os.path.join(os.path.expanduser('~'), '.silent_crown')

    def _path(self, key):
        return os.path.join(self.folder, 'save.json' if key == SAVE_KEY else key + '.json')

    def get_item(self, key):
        try:
            with open(self._path(key), encoding='utf-8') as f:
                return f.read()
        except OSError:
            return None

    def set_item(self, key, value):
        # 書いている途中で止まっても壊れないよう、別名で書いてから置き換える
        os.makedirs(self.folder, exist_ok=True)
        tmp = self._path(key) + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            f.write(value)
        os.replace(tmp, self._path(key))

    def remove_item(self, key):
        try:
            os.remove(self._path(key))
        except FileNotFoundError:
            pass


class MemoryStorage:
    """テスト・画面写真用の、ファイルに書かない保存先"""

    def __init__(self, initial=None):
        self.data = dict(initial or {})

    def get_item(self, key):
        return self.data.get(key)

    def set_item(self, key, value):
        self.data[key] = value

    def remove_item(self, key):
        self.data.pop(key, None)


def fresh():
    return {'area': 'chapter1', 'phase': 'PROLOGUE', 'checkpoint': 'start', 'flags': {}, 'seen': [], 'defeated': []}


def _is_string_list(value):
    return isinstance(value, list) and all(isinstance(x, str) for x in value)


def read(storage):
    """版が違う・形がおかしい・矛盾した保存は None（はじめから）"""
    try:
        raw = storage.get_item(SAVE_KEY) if storage is not None else None
        data = json.loads(raw) if raw is not None else None
        if not isinstance(data, dict):
            return None
        if data.get('version') == 1:
            data = {**data, 'version': 2, 'area': 'chapter1'}
        if data.get('version') != VERSION:
            return None
        phase = data.get('phase')
        if phase not in PHASES or phase == 'TITLE':
            return None
        if data.get('area') not in AREAS or not is_checkpoint(data['area'], data.get('checkpoint')):
            return None
        flags = data.get('flags')
        if not isinstance(flags, dict) or not _is_string_list(data.get('seen')) or not _is_string_list(data.get('defeated')):
            return None
        gate_open = flags.get('gateOpen') is True
        at_chapel = PHASES.index(phase) >= PHASES.index('CHAPEL_APPROACH')
        if data['checkpoint'] != 'start' and not gate_open:
            return None
        if data['area'] == 'chapter1' and at_chapel and (not gate_open or data['checkpoint'] != 'chapel'):
            return None
        if data['area'] != 'chapter1' and PHASES.index(phase) < PHASES.index('CHAPTER_COMPLETE'):
            return None
        return {'area': data['area'], 'phase': phase, 'checkpoint': data['checkpoint'], 'flags': dict(flags),
                'seen': list(data['seen']), 'defeated': list(data['defeated'])}
    except Exception:  # noqa: BLE001（読めない保存は、どんな理由でも、はじめから）
        return None


class Progress:
    def __init__(self, storage='default'):
        self.storage = FileStorage() if storage == 'default' else storage
        loaded = read(self.storage)
        self.saved = loaded is not None
        self.state = loaded or fresh()

    def _save(self):
        self.saved = True
        try:
            if self.storage is not None:
                self.storage.set_item(SAVE_KEY, json.dumps({'version': VERSION, **self.state}, ensure_ascii=False))
        except Exception:  # noqa: BLE001（保存できない環境では、その起動の間だけ覚えておく）
            pass

    # 読む
    def area(self):
        return self.state['area']

    def phase(self):
        return self.state['phase']

    def checkpoint(self):
        return self.state['checkpoint']

    def flag(self, name):
        return self.state['flags'].get(name) is True

    def value(self, name, default=None):
        return self.state['flags'].get(name, default)

    def seen(self, item):
        return item in self.state['seen']

    def defeated(self, item):
        return item in self.state['defeated']

    def has_save(self):
        return self.saved

    # 変える（変わったら、その場で保存）
    def advance(self, phase):
        """段階は先へだけ進む"""
        if PHASES.index(phase) <= PHASES.index(self.state['phase']):
            return
        self.state['phase'] = phase
        self._save()

    def set(self, name, value=True):
        if name in self.state['flags'] and self.state['flags'][name] == value:
            return
        self.state['flags'][name] = value
        self._save()

    def mark_seen(self, item):
        if item in self.state['seen']:
            return
        self.state['seen'] = self.state['seen'] + [item]
        self._save()

    def defeat(self, item):
        if item in self.state['defeated']:
            return
        self.state['defeated'] = self.state['defeated'] + [item]
        self._save()

    def reach(self, checkpoint):
        self.state['checkpoint'] = checkpoint
        self._save()

    def enter_area(self, area, checkpoint):
        """次のエリアへ移る（エリアと復帰地点を一緒に保存）"""
        self.state['area'] = area
        self.state['checkpoint'] = checkpoint
        self._save()

    def new_game(self):
        self.state = fresh()
        self.saved = False
        try:
            if self.storage is not None:
                self.storage.remove_item(SAVE_KEY)
        except Exception:  # noqa: BLE001（消せない環境でも、この起動の間ははじめから）
            pass
