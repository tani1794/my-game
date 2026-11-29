# 物語のエリアの一覧。Web 版 src/story/world.js と同じ：進む順番と、それぞれの復帰地点（残響の碑など）
AREA_ORDER = ['chapter1', 'rose', 'cave', 'crystal', 'frost', 'ash', 'swords']


def _valley(area_id, name):
    return {'name': name, 'checkpoints': [f'{area_id}Entry', f'{area_id}Mid', f'{area_id}Gate', f'{area_id}After']}


AREAS = {
    'chapter1': {'name': '霧の森', 'checkpoints': ['start', 'gate', 'chapel']},
    'rose': {'name': '白薔薇の迷宮橋', 'checkpoints': ['roseEntry', 'garden', 'oath']},
    'cave': {'name': '蒼響の洞穴', 'checkpoints': ['caveEntry', 'caveMid']},
    'crystal': _valley('crystal', '晶冠峡谷'),
    'frost': _valley('frost', '霜葬峡谷'),
    'ash': _valley('ash', '灰燼峡谷'),
    'swords': _valley('swords', '千剣葬峡'),
}


def area_of(checkpoint):
    return next((a for a in AREA_ORDER if checkpoint in AREAS[a]['checkpoints']), None)


def is_checkpoint(area, checkpoint):
    return area in AREAS and checkpoint in AREAS[area]['checkpoints']


def playable_start(area, available):
    """まだ作っていないエリアの保存：作ってある最後のエリア（その前まで）の、最後の復帰地点から。作ってあれば None"""
    if area in available:
        return None
    before = [a for a in AREA_ORDER[:AREA_ORDER.index(area)] if a in available]
    if not before:
        return None
    return {'area': before[-1], 'checkpoint': AREAS[before[-1]]['checkpoints'][-1]}
