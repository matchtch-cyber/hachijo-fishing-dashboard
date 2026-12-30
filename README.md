# 八丈島釣りダッシュボード（GitHub Pages版）

八丈島の潮見・マズメ・風波・釣果・カゴ釣りの目安をまとめた静的サイト。
GitHub Actions が毎朝 5:00 JST にデータを取得して GitHub Pages へ再デプロイします。

## 構成

- `docs/index.html` — ページ本体
- `docs/data.json` — 潮汐・天気・波（`scripts/fetch_data.py` が生成。手で編集しない）
- `docs/catch.json` — 釣果（**手動更新**。自動取得が難しいため。陸っぱりのみ、船釣りは含めない）
- `scripts/fetch_data.py` — 気象庁潮位表（神湊・八重根。底土・藍ヶ江は神湊で代用）と
  Open-Meteo（天気・風・日の出入り・波）を取得して `docs/data.json` を生成
- `.github/workflows/update.yml` — 毎朝 5:00 JST（UTC 20:00）に実行して Pages へデプロイ

## 釣果の更新方法

`docs/catch.json` の `reports` 先頭に新しい報告を追加し、`updated_at` を更新して push する。
出典（サイト名・投稿者など）と確認日を必ず入れる。確認できない釣果は載せない。

## ローカル確認

```bash
python3 scripts/fetch_data.py
python3 -m http.server -d docs 8000
# http://localhost:8000 を開く
```

## GitHub Pages の有効化（初回のみ）

1. このリポジトリを GitHub に push する
2. リポジトリの Settings → Pages → Build and deployment → Source を **GitHub Actions** にする
3. Actions タブで「Update and deploy dashboard」を手動実行（workflow_dispatch）して初回デプロイ
4. 以後は毎朝 5:00 JST に自動更新される

## 出典・注意

- 潮汐：気象庁 潮位表。底土・藍ヶ江は検潮所がないため神湊の推算値で代用（実際の満干潮は数分ずれることがある）
- 天気・波：Open-Meteo。予報は変わるため、出発前に最新情報を確認すること
- 釣り場は漁港・港湾施設。現地の立入表示と島内釣具店の案内に従うこと
