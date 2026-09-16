# OpenAI Codex CLI セットアップ手順

[OpenAI Codex CLI](https://www.npmjs.com/package/@openai/codex) をインストールし、ログインするための手順です。

## 前提条件

- [Node.js](https://nodejs.org/) と npm がインストールされていること

## インストール

```bash
npm install -g @openai/codex
```

グローバルインストールが完了すると、`codex` コマンドが使えるようになります。

インストールを確認する:

```bash
codex --version
```

## ログイン

```bash
codex login
```

実行するとブラウザが起動し、OpenAI アカウントでの認証を求められます。ブラウザ環境がない場合は、表示される URL を手動で開いて認証を完了してください。

ログイン状態を確認する:

```bash
codex login status
```

ログアウトする場合:

```bash
codex logout
```

## トラブルシューティング

- `codex: command not found` と表示される場合は、npm のグローバルインストール先が `PATH` に含まれているか確認してください（`npm config get prefix` で確認できます）。
- 権限エラーが出る場合は、`sudo` を付けて実行するか、npm のグローバルインストール先をユーザー権限で書き込める場所に変更してください。
