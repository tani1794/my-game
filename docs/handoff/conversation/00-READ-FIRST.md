# 別のチャットへの引き継ぎ（最初にこれを読む）— THE SILENT CROWN

## このプロジェクト
- ユーザーは日本語話者の個人開発者。三人称の代名詞を使うときは「they/them」。返答は平易な日本語。
- 「THE SILENT CROWN」：three.js r186 + Vite のゲーム。**iPhone 14 の Safari 横画面**向け。ブランチ `chapter2`（main に GitHub への push は未実施）。
- 確認は、画面を出さない Chrome（puppeteer-core）で行っている。テストは Vitest（`npx vitest run`、543件）。`npm run build` も通る。
- 開発サーバー：5173/5174（vite）、本番ビルドの確認：4173（`vite preview`）。iPhone からは iPhone のインターネット共有に Mac をつなぎ、`http://<Mac のアドレス>:4173/`。

## ユーザーの決まり（必ず守る）
- public・src などのフォルダ全体を消さない・置き換えない。`git reset --hard`・`git clean`・変更全体を戻す `git restore` は使わない。
- 作業前に `git status` を見て、未コミットの変更を守る。編集するファイルだけを、プロジェクトの外の日時付きフォルダへバックアップする（例：`/Users/user/my-game-backups/<日時>/`）。
- 元の GLB は残し、新しい模型は別名で出す。外部サービス・モデリング API・有料素材は使わない。コネクタは使わない。
- **GitHub への push、外部への公開（トンネル等）、有料の購入は、必ず先に確認する。**
- 実機で測っていない fps を推測で書かない。できなかった確認を「成功」と書かない。「作ったコード」と「実際に生成した GLB」を区別する。
- 依頼が「コミットや push はしない」なら、しない。

## このチャットでやったこと（時系列）
1. **敵6体の見た目の作り直し（第1版）**：主人公（王冠の騎士）→ 結晶獣 → サブ敵5体。
2. **参考画像（3方向）に合わせた第2版**：結晶獣・晶牙ハウンド・硝子羽の蝙蝠・結晶甲虫・晶糸の蜘蛛・晶槍の亡兵。
3. **確認**：本番ビルドで結晶の谷を通し（17体を実際に斬って倒し、ボス撃破、霜葬峡谷へ）。変更前後を同じ手順で比較（戦いは変わらず、画面のない Chrome での描画が約1割重い。実機の fps ではない）。
4. **実機の表示不具合の修正**（洞穴・峡谷）：壁の岩（当たり判定がない）が歩ける道の上に置かれ、カメラや主人公が岩の中に入っていた。岩の位置の一覧（`rocks.js`）で道から離し、カメラの遮り判定を1本から15本（`cameraClearance`）にした。水色の領域の正体は、洞穴の外に置いた遠景の結晶。

## 作ったものの場所
| もの | 場所 |
|---|---|
| 主人公 | `public/models/knight-crowned.glb` ← `scripts/models/crownedKnight.js` |
| 結晶獣（ボス） | `public/models/beast-crystal-v2.glb` ← `scripts/models/crystalBeast.js`（動きは `src/world/beast.js` の `jointPose` / `slamBody`） |
| ハウンド・蝙蝠・甲虫・蜘蛛 | 起動時にコードで作る：`src/areas/creatures.js`（形の道具 `creatureKit.js`）、表示 `src/areas/foeViews.js` |
| 晶槍の亡兵 | `public/models/revenant-spear-v2.glb` ← `scripts/models/spearRevenant.js` |
| 洞穴・峡谷の岩 | `src/areas/rocks.js`、`src/areas/cave/rocks.js`、`src/areas/crystal/rocks.js` |
| カメラ | `src/camera.js`（`cameraClearance`）、`src/areas/runner.js`（`limitCamera`） |
| 確認用スクリプト | `scripts/checks/`（`crystal-e2e.mjs`・`terrace.mjs` ほか） |
| 確認画像 | `docs/models/`、`docs/camera-fix/` |
| 詳しい経過 | `PROGRESS.md`、`docs/handoff/resume-enemies-v2.md` |

## 直した不具合（ユーザーの別のコミット 873cf9f「mygame1030」に入っている）
- 主人公のマントの裾の破れ：GLB は alphaMap を保存しないため、模様の画像に透明を焼き込んだ。
- 骸骨兵の持ち物が出ない：読み込みで骨の名前の「.」が消える（`handslot.r` → `handslotr`）。コードを直した。ただし持ち物の**向き**は目で見て確かめていない。

## まだ終わっていないこと
1. **iPhone 14 の実機での確認**（見た目・動き・fps）。ユーザーの端末での作業。
2. 結晶獣の叩きつけの瞬間を、ゲーム内で近くから撮る（`scripts/checks/slam-shots.mjs`）。
3. 峡谷の上の段から門まで、カメラの修正後の通しの確認（Mac のメモリ不足で途中で止まった）。
4. 旧坑道の部屋の縁で、壁の岩が床に約 0.5m かかっている（今回は直していない）。
5. 霜葬峡谷：地図・決まり・敵・ボスは作ってあり、テストは成功。画面のない Chrome での通しは未確認（`PROGRESS.md` の「次の作業」）。その先は灰燼峡谷 → 千剣葬峡。

## 注意（Mac が重いとき）
- ChatGPT/Codex・VS Code・Chrome を同時に開くと、メモリ不足（スワップ 5GB 超）で、確認用のブラウザが「Target closed」で落ちたり固まったりする。確認は1本ずつ、ほかのアプリを閉じてから行う。落ちたときは、コードを疑う前に `vm_stat` と `sysctl vm.swapusage` を見る。

## このフォルダの中身
- `00-READ-FIRST.md`（このファイル）：最初に読む。
- `chat-2026-10-28-text.md`：このチャットの会話の全文（あなた／Claude の文章のみ。道具の長い出力は省略）。大きい（約 590KB）ので、必要な所だけ探して読む。冒頭から全部は読まない。

## 別のチャットへの送り方
新しいチャットで、次のように送る：
「`docs/handoff/conversation/00-READ-FIRST.md` を読んで、続きを手伝って。まず `git status` とブランチを確認して。」
