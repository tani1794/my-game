# 画面の流れ。Web 版 src/game/flow.js と同じ表：
# タイトル → 物語 → 戦い ⇄ 一時停止、戦い → 結果 → 戦い／タイトル。物語 ⇄ 物語の一時停止、物語 → 結晶獣戦
TRANSITIONS = {
    'title': {'start': 'playing', 'story': 'story'},
    'story': {'pause': 'storyPaused', 'battle': 'playing'},
    'storyPaused': {'resume': 'story', 'retry': 'story', 'title': 'title'},
    'playing': {'pause': 'paused', 'finish': 'result'},
    'paused': {'resume': 'playing', 'retry': 'playing', 'title': 'title'},
    'result': {'retry': 'playing', 'title': 'title'},
}


def next_state(state, action):
    """次の状態。その状態で許されない操作なら None"""
    return TRANSITIONS.get(state, {}).get(action)
