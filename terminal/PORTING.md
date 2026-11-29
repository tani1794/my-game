# ターミナル版への移植の一覧表

Web 版（ブランチ `chapter2`、675b1c2 時点）の内容を、ターミナル版（`terminal/`）へ移すための一覧。
正しい内容は Web 版のコードとテストにある。数値（体力・攻撃力・時間・範囲）は Web 版と同じにする。
状態：□ 未着手　△ 作業中　■ 済み（段階1の終わりに更新）

## 共通の部品（段階1）

| 部品 | Web 版の元 | テストの元 | 状態 |
|---|---|---|---|
| エリアの一覧と順番（chapter1 → rose → cave → crystal → frost → ash → swords）・復帰地点 | `src/story/world.js` | `tests/world.test.js` | ■ `crown/story/world.py` |
| 保存（版2、版1からの移し替え、壊れていたら新規。Web 版の `localStorage` の `oa-story` → `~/.silent_crown/save.json`） | `src/story/progress.js` | `tests/progress.test.js` | ■ `crown/story/progress.py`・タイトルの「続きから／はじめから」 |
| 進行役（エリアごとの決まりを受け取る） | `src/story/director.js` | `tests/director.test.js` | ■ `crown/story/director.py` |
| 会話（自動送り：1行 1.4 秒＋1文字 0.09 秒、タップ送りの場面、スキップ） | `src/story/script.js`・`src/ui/storyHud.js` | `tests/storyHud.test.js` | ■ `crown/story/script.py`（第一章）・`crown/ui.py`（会話の枠）。履歴の板と暗転は未 |
| ダメージの式（攻撃力 × 技の倍率 × 防御の係数 × 弱点・会心・防御中。攻撃力は進化前 10・誓剣ルーメン 35） | `src/combat/damage.js` | `tests/damage.test.js` | ■ `crown/story/damage.py` |
| 主人公の行動（移動・3段攻撃・回避・のけぞり・スタミナ） | `src/combat/playerActions.js` | `tests/playerActions.test.js` | ■ `crown/story/player_actions.py`（物語と「結晶獣と戦う」の両方で使う） |
| 敵の共通の頭脳（予兆 → 攻撃 → 隙、回り込み、飛行、正面の装甲、背中の弱点、盾、詠唱、糸、突進） | `src/story/enemy.js` | `tests/enemy.test.js` | ■ `crown/story/enemy.py`（攻撃の形は `shapes.py`） |
| 群れのまとめ役（同じ攻撃は一度だけ当たる、糸で遅くなる、精鋭の撃破記録） | `src/areas/foes.js` | `tests/foes.test.js` | ■ `crown/story/foes.py` |
| 地図の部品（重なる床・坂・仕掛けで出る床・消える壁） | `src/areas/kit.js` | `tests/kit.test.js` | ■ `crown/story/kit.py` |
| ボス戦の頭脳（結晶獣の頭脳＋ダメージの式） | `src/areas/bossLogic.js`・`src/combat/beastBrain.js` | `tests/beastBrain.test.js`・`tests/bossLogic.test.js` | ■ `crown/story/beast_brain.py`・`boss_logic.py`（乱数 mulberry32 も同じ数が出る） |
| 結晶獣との戦い（「結晶獣と戦う」） | `src/combat/battle.js` | `tests/battle.test.js` | ■ `crown/story/battle.py`・`crown/arena.py`（今までの簡易版 `combat.py` は外した）。自動の操作役の釣り合いのテスト（`tests/balance.test.js`）は未 |
| 一時停止（続ける・チェックポイントからやり直す・タイトルへ） | `src/ui/pauseMenu.js` | `tests/pauseMenu.test.js` | ■ 物語：続ける・チェックポイントからやり直す・タイトルへ／戦い：続ける・やり直す・タイトルへ（音と画質の切り替えはターミナルにないので除く） |
| 場面の切り替え（タイトル → 物語 → エリア → 戦い → 章の終わり） | `src/game/flow.js`・`src/main.js` | `tests/flow.test.js` | △ 流れの表は ■ `crown/story/flow.py`。タイトル → 物語 ⇄ 一時停止、タイトル → 戦い は動く。エリアと章の終わりは地図ができてから（段階2〜） |

## エリア

| エリア | 地図と仕掛け | 敵 | 会話 | 保存（復帰地点） | 状態 |
|---|---|---|---|---|---|
| 第一章「霧の向こうの声」（霧の森）`src/chapter/` | 森・広場・旧門衛所（巻き上げ機とレバー）・東の門・谷の橋・西の沢（寄り道）・礼拝堂（身廊・壁画・祭壇・記憶の場面） | 霧に侵された衛兵（体力50、予備動作0.7秒→当たり0.15秒→隙0.9秒、15ダメージ）×最初1体・橋の先2体 | `script.js` の場面16（目覚め〜祭壇）、目的の表示9つ | start・gate・chapel | □ |
| 白薔薇の迷宮橋 `src/areas/rose/` | 生け垣の迷路、水門 → 排水 → 留め具 → 昇降橋、近道、残響の碑（中央庭園・誓剣の門前）、誓剣ルーメンへの進化（一度だけ・スキップ可・自動保存）、洞窟の入口の確認画面 | — | 日本語の文 約32 | roseEntry・garden・oath | □ |
| 蒼響の洞穴 `src/areas/cave/` | 反射器（南向きから3回で東の受光結晶へ）→ 石扉、中間の碑、水門 → 水車 → 渡り板、出口 | — | 日本語の文 約19 | caveEntry・caveMid | □ |
| 晶冠峡谷 `src/areas/crystal/` | 反射器A・B、結晶糸、旧坑道（支柱を倒して近道・鏡板）、光の橋、共鳴の休み場、巻き上げ機の結晶、3つの共鳴器（輪 → 双刃 → 王冠）、晶冠の門、共鳴の王座 | 通常7種：晶牙ハウンド・硝子羽の蝙蝠・結晶甲虫・晶槍の亡兵・鉱殻の盾衛・共鳴の祈り手・晶糸の蜘蛛／精鋭2種：晶角の突貫獣・砕晶の巨兵／ボス：晶冠の守護獣ヴェルグラス（体力9000・防御45） | 日本語の文 約57（登場・撃破の台詞を含む） | crystalEntry・crystalMid・crystalGate・crystalAfter | □ |
| 霜葬峡谷 `src/areas/frost/` | 風よけ・熱の弁・解凍・避難所の記録・排水・決闘者の門・風見・鎖・猛吹雪 | 霜牙狼・氷羽の梟・雪潜り・凍槍の亡兵・霜盾の墓守・白息の詠唱者・氷鎌の蟷螂・決闘者（2）／精鋭：雪崩の巨人／ボス：霜葬の白角王イスヴァル | 日本語の文 約47 | frostEntry・frostMid・frostGate・frostAfter | □（Web 版でも通しの確認は未済。テストを正解とする） |
| 灰燼峡谷・千剣葬峡 | Web 版でもまだ作っていない（エリアの一覧に名前だけある） | — | — | — | 対象外 |

## 見た目（見下ろし視点）

| もの | 方針 | 状態 |
|---|---|---|
| 主人公 | `crown/hero.py`（4方向・脚・マント・剣の弧） | ■ |
| 結晶獣（ヴェルグラス） | `crown/beast.py`（横向きの絵を2倍、脚は短く、影） | ■（ボスとしての動きは段階5で Web 版に合わせる） |
| 敵の種類（衛兵・峡谷の9種・霜葬の10種） | 種類ごとにドット絵を作る。予兆（オレンジの予告）→ 攻撃 → 隙を見た目で分かるように | □ |
| 床・壁・橋・段差・仕掛け | 文字で描いた小さなタイルとコードの形。高さの違う床は影と縁で表す（表し方は段階2で決めて報告） | □ |
| 会話の枠 | 画面下の罫線の枠、名前の色を分ける | ■ `crown/ui.py` |
