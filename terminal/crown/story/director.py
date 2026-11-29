# 物語の進行役。Web 版 src/story/director.js と同じ：
# 場所に入った・調べた・敵に気づかれた・敵を倒した、という知らせを受けて、台本の場面を流す。
# 場面の結果（印・段階・復帰地点）は progress に保存し、字幕・目的・描画への合図を返す。
# エリアごとの決まり（台本・目的・調べられる物・知らせへの反応）は rules で渡す。省くと第一章の決まり。
from .script import OBJECTIVES, SCENES

LINE_BASE = 1.4
LINE_PER_CHAR = 0.09
LINE_MIN = 2.2
PHASE_ORDER = ['TITLE', 'PROLOGUE', 'FOREST', 'CHAPEL_APPROACH', 'CHAPEL_INTERIOR', 'CHAPTER_COMPLETE', 'CRYSTAL_BATTLE']


def line_seconds(text):
    return max(LINE_MIN, LINE_BASE + LINE_PER_CHAR * len(text))


def at_least(progress, phase):
    return PHASE_ORDER.index(progress.phase()) >= PHASE_ORDER.index(phase)


# ── 第一章の決まり ──
def objective_for(progress):
    """保存から再開したときの目的"""
    phase = progress.phase()
    if phase == 'PROLOGUE':
        return None
    if phase in ('CHAPTER_COMPLETE', 'CRYSTAL_BATTLE'):
        return OBJECTIVES['next']
    if phase == 'CHAPEL_INTERIOR':
        return OBJECTIVES['altar'] if progress.flag('memorySeen') else OBJECTIVES['mural']
    if phase == 'CHAPEL_APPROACH':
        return OBJECTIVES['enterChapel']
    if progress.flag('gateOpen'):
        return OBJECTIVES['toChapel']
    if progress.flag('gateInspected'):
        return OBJECTIVES['winch']
    if progress.seen('bridgeGone'):
        return OBJECTIVES['eastGate']
    if progress.seen('plaza'):
        return OBJECTIVES['gatehouse']
    return OBJECTIVES['forest']


def interactables_for(progress):
    """今、調べられる物"""
    out = []
    if not progress.flag('flowers'):
        out.append('flowers')
    if not progress.seen('memorial'):
        out.append('memorial')
    if not progress.flag('gateOpen'):
        out += ['gate', 'lever']
    if not progress.flag('winchFreed'):
        out.append('winch')
    if at_least(progress, 'CHAPEL_INTERIOR') and not progress.flag('memorySeen'):
        out.append('mural')
    if progress.flag('memorySeen') and not at_least(progress, 'CHAPTER_COMPLETE'):
        out.append('altar')
    if at_least(progress, 'CHAPTER_COMPLETE'):
        out.append('pilgrimPath')
    return out


def chapter1_react(signals, tools):
    play, progress, action = tools['play'], tools['progress'], tools['action']
    for zone in signals['zones']:
        if zone == 'plaza' and not progress.seen('bridgeGone'):
            play('plaza')
        if zone == 'overlook':
            play('bridgeGone')
        if zone == 'chapelFront' and progress.flag('gateOpen'):
            play('chapelArrive')
        if zone == 'nave' and at_least(progress, 'CHAPEL_APPROACH'):
            play('nave')
    for item in signals['noticed']:
        if item in ('guard-2', 'guard-3'):
            play('warnTwo', urgent=True)
    for item in signals['defeated']:
        if item == 'guard-1':
            play('afterFirstFight')
    item = signals['interact']
    if not item:
        return
    # 調べたときの反応は、エリアの話より先に出す（タップ待ちの場面には割り込まない）
    now = {'urgent': True, 'resume': False}
    if item == 'flowers':
        play('flowers', **now)
    if item == 'memorial':
        play('memorial', **now)
    if item == 'gate':
        play('gateLocked', once=False, **now)
    if item == 'winch':
        play('winchJammed', **now)
    if item == 'lever':
        if progress.flag('winchFreed'):
            play('leverPulled', **now)
        else:
            play('leverStuck', once=False, **now)
    if item == 'mural':
        play('memory', **now)
    if item == 'altar':
        play('altar', **now)
    if item == 'pilgrimPath':
        action('toCrystal')


def chapter1_begin(tools):
    """物語の始まり：目覚めをまだ見ていなければ流し、操作を止める"""
    progress = tools['progress']
    if progress.phase() == 'PROLOGUE' and not progress.seen('wake'):
        tools['play']('wake')
        return {'control': False}
    return {'control': True}


CHAPTER1_RULES = {
    'scenes': SCENES,
    'blocking': {'wake', 'memory'},  # タップで送る場面。危険の知らせでも割り込まない
    'objective_for': objective_for,
    'interactables_for': interactables_for,
    'react': chapter1_react,
    'begin': chapter1_begin,
}

QUIET = {'zones': [], 'interact': None, 'noticed': [], 'defeated': [], 'advance': False, 'skip': False}


class Director:
    def __init__(self, progress, rules=CHAPTER1_RULES):
        self.progress = progress
        self.rules = rules
        self.scenes = rules['scenes']
        self.blocking_scenes = rules.get('blocking', set())
        self.current = None  # {'id', 'steps', 'index', 'timer', 'once'}
        self.queue = []
        self.subtitle = None
        self.subtitle_left = 0.0
        self.waiting_tap = False
        self.objective = None
        self.control = True
        self.actions = []

    def _active(self, scene_id):
        return (self.current is not None and self.current['id'] == scene_id) or any(s['id'] == scene_id for s in self.queue)

    def play(self, scene_id, once=True, urgent=False, resume=True):
        """once の場面は、最後まで流れたときに「見た」と記録する（途中で物語を離れても、もう一度起こせる）。
        urgent：今の会話より先に流す。resume が False なら、割り込まれた会話は結果だけ確定して終える"""
        if self._active(scene_id):
            return
        if once and self.progress.seen(scene_id):
            return
        scene = {'id': scene_id, 'steps': self.scenes[scene_id], 'index': 0, 'timer': 0.0, 'once': once}
        if urgent:
            # タップ待ちの場面（目覚め・記憶）は止めず、その直後に流す
            if self.current is not None and self.current['id'] in self.blocking_scenes:
                self.queue.insert(0, scene)
                return
            # 危険の知らせ：今の場面を一旦止めて、先に流す。止めた場面は、その行の頭から出し直す
            if self.current is not None and resume:
                self.current['timer'] = 0.0
                self.queue.insert(0, self.current)
            elif self.current is not None:
                self._flush(self.current)
            self.current = scene
            self.subtitle = None
            self.waiting_tap = False
            return
        if self.current is not None:
            self.queue.append(scene)
        else:
            self.current = scene

    def _apply(self, step):
        """字幕以外の手順を、すぐに実行する。目的はいつも今の進み具合から決める"""
        progress = self.progress
        if 'objective' in step:
            if self.current is not None and self.current['once']:
                progress.mark_seen(self.current['id'])
            self.objective = self.rules['objective_for'](progress)
        if step.get('set'):
            progress.set(step['set'])
        if step.get('phase'):
            progress.advance(step['phase'])
        if step.get('checkpoint'):
            progress.reach(step['checkpoint'])
        if step.get('toast'):
            self.actions.append('toast:' + step['toast'])
        if step.get('action'):
            if step['action'] == 'control':
                self.control = True
            self.actions.append(step['action'])

    def _line_of(self, step):
        if step.get('say'):
            return step['say']
        if step.get('sayIf'):
            cond = step['sayIf']
            return cond['yes'] if self.progress.flag(cond['flag']) else cond['no']
        return None

    def _advance_scene(self, dt, signals):
        while self.current is not None:
            cur = self.current
            if cur['index'] >= len(cur['steps']):
                if cur['once']:
                    self.progress.mark_seen(cur['id'])
                self.current = self.queue.pop(0) if self.queue else None
                continue
            step = cur['steps'][cur['index']]

            line = self._line_of(step)
            if line:
                if cur['timer'] == 0:
                    self.subtitle = {'speaker': line[0], 'text': line[1]}
                    self.subtitle_left = line_seconds(line[1])
                    self.waiting_tap = bool(step.get('block'))
                cur['timer'] += dt
                if step.get('block'):
                    if not signals['advance'] or cur['timer'] <= dt:
                        return
                elif cur['timer'] < line_seconds(line[1]):
                    return
                # 送った字幕は、次の行が出るまで残さない（block の行）／自然に消えるまで残す（自動の行）
                if step.get('block'):
                    self.subtitle = None
                self.waiting_tap = False
                cur['index'] += 1
                cur['timer'] = 0.0
                continue

            if 'wait' in step:
                cur['timer'] += dt
                if cur['timer'] < step['wait']:
                    return
                cur['index'] += 1
                cur['timer'] = 0.0
                continue

            self._apply(step)
            cur['index'] += 1
            cur['timer'] = 0.0

    def _memory_end(self):
        if self.current is None:
            return -1
        return next((i for i, s in enumerate(self.current['steps']) if s.get('label') == 'memoryEnd'), -1)

    def _skip_memory(self):
        """記憶のスキップ：label 'memoryEnd' の手順まで、字幕を飛ばして進める"""
        end = self._memory_end()
        if end < 0 or self.current['index'] >= end:
            return
        self.current['index'] = end
        self.current['timer'] = 0.0
        self.subtitle = None
        self.waiting_tap = False

    def _flush(self, scene):
        """場面の残りを、字幕と間を飛ばして結果だけ実行する（倒れて復帰するとき）"""
        for step in scene['steps'][scene['index']:]:
            if not self._line_of(step) and 'wait' not in step and step.get('action') not in ('wakeIntro', 'lookAround'):
                self._apply(step)
        if scene['once']:
            self.progress.mark_seen(scene['id'])

    def _react(self, signals):
        for item in signals['defeated']:
            self.progress.defeat(item)
        allowed = signals['interact'] and signals['interact'] in self.rules['interactables_for'](self.progress)
        tools = {'play': self.play, 'progress': self.progress, 'action': self.actions.append,
                 'at_least': lambda phase: at_least(self.progress, phase)}
        self.rules['react']({**signals, 'interact': signals['interact'] if allowed else None}, tools)

    def _in_memory_part(self):
        """記憶など、タップで送れてスキップできる部分（label 'memoryEnd' の手前まで）にいるか"""
        end = self._memory_end()
        return end >= 0 and self.current['index'] < end

    def _output(self):
        memory = self._in_memory_part()
        blocking_scene = self.current is not None and self.current['id'] in self.blocking_scenes
        out = {
            'subtitle': self.subtitle,
            'waitingTap': self.waiting_tap,
            'objective': self.objective,
            'control': self.control,
            'blocking': self.waiting_tap or memory or (blocking_scene and not self.control),
            'inMemory': memory,
            'actions': self.actions,
            'interactables': self.rules['interactables_for'](self.progress),
        }
        self.actions = []
        return out

    def begin(self):
        """物語の始まり（はじめて／途中から）"""
        self.current = None
        self.queue = []
        self.subtitle = None
        self.waiting_tap = False
        self.objective = self.rules['objective_for'](self.progress)
        self.control = True
        begin = self.rules.get('begin')
        self.control = begin({'play': self.play, 'progress': self.progress})['control'] if begin else True
        return self._output()

    def update(self, dt, signals=None):
        """signals = {zones: [id], interact: id or None, noticed: [id], defeated: [id], advance: bool, skip: bool}"""
        signals = {**QUIET, **(signals or {})}
        self._react(signals)
        if signals['skip']:
            self._skip_memory()
        self._advance_scene(dt, signals)
        # 自動の字幕は、読み終わる時間がたったら消す
        if self.subtitle and not self.waiting_tap:
            self.subtitle_left -= dt
            step = {}
            if self.current is not None and self.current['index'] < len(self.current['steps']):
                step = self.current['steps'][self.current['index']]
            if self.subtitle_left <= 0 and not self._line_of(step):
                self.subtitle = None
        return self._output()

    def respawn(self):
        """倒れて復帰点へ戻るとき：流れている場面の結果だけを確定させ、字幕を消す"""
        if self.rules.get('respawn'):
            self.rules['respawn']()
        if self.current is not None:
            self._flush(self.current)
        for scene in self.queue:
            self._flush(scene)
        self.current = None
        self.queue = []
        self.subtitle = None
        self.waiting_tap = False
        self.control = True
        self.objective = self.rules['objective_for'](self.progress)
        self.actions = []
