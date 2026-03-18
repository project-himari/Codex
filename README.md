# 株式モニター (Windows向け MVP)

複数銘柄を同時に監視し、以下を1画面で確認するための **Windows向けデスクトップアプリ (PySide6)** です。

- ウォッチリスト（複数銘柄）
- 価格チャート（5分足）
- 掲示板リンク（Yahoo!ファイナンス）
- IR情報（EDINET公開書類）
- AIサマリー（OpenAI APIを使う/使わないを切替可能）
- ランキング（騰落率・出来高）

> 注意: 一部情報源は利用規約や認証要件があります。本実装は「合法的に取得可能な公開データ/API」を前提にし、必要に応じて拡張できる設計にしています。

## セットアップ

```bash
python -m venv .venv
# Windows
.venv\Scripts\activate
pip install -r requirements.txt
```

## 実行

```bash
python -m src.app
```

## 環境変数

- `OPENAI_API_KEY` : AIサマリー機能を使う場合に設定
- `OPENAI_MODEL` : 例 `gpt-4.1-mini`（未指定時は `gpt-4.1-mini`）

## できること (MVP)

- 任意銘柄（例: `7011.T, 9432.T, 8306.T`）を監視
- 15秒ごとに株価/騰落率を更新
- 30秒ごとにランキング更新
- Yahoo掲示板/チャートを外部ブラウザで開く
- EDINETの最新提出書類を表示
- AIサマリー（直近ニュースとIRを要約）

## 今後の拡張候補

- SBI/楽天/松井のAPI連携（公式APIまたはユーザー認証連携）
- みんかぶ/各掲示板のコネクタ追加
- websocketベースの低遅延配信
- アラート（価格/出来高/IR公開時）
