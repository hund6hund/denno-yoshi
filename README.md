# 電脳余師

人文社会系の文献のための対訳リーダーです。PDFとEPUBの原文と日本語訳を、左右に並べて表示します。翻訳はPC内で行います。

## 主な機能

- 原文と訳文の対訳表示
- 通読表示への切り替え（横書き・縦書き）
- ローカルLLM（PLaMo 3）による翻訳
- 用語集、人名表記の統一、訳文の手直し
- 否定や間接話法などの訳し落としの警告
- Zoteroとの連携（文献管理・マーカー）
- WordとEPUBへの書き出し

## 対応言語

| 原文 | 使用するモデル |
|---|---|
| 英語 | PLaMo 3 Translate 2B |
| ドイツ語 | PLaMo 3 Translate 8B |

訳文は日本語です。

## 動作環境

| 項目 | 最小構成（英語のみ） | 推奨構成（英語・ドイツ語） |
|---|---|---|
| OS | Windows 10（1809以降）/ 11、64ビット | 同左 |
| メモリ | 8GB以上 | 16GB以上 |
| 翻訳時のメモリ使用量 | 約2.5GB | 約6.8GB |
| ストレージの空き | 約2.3GB | 約9.4GB |
| GPU | 不要（Vulkan対応GPUを推奨） | 同左 |
| ネットワーク | インストール時のみ | 同左 |

文字認識（オプション）には、ほかに約0.8GBの空きが必要です。

GPUがない場合はCPUで翻訳するため、時間がかかります。

動作確認済みの環境：Windows 11 Pro（26H2）、Intel Core Ultra 7 155H（内蔵Intel Arc）、メモリ32GB

## インストール

1. `denno-yoshi-1.2-setup.zip` を解凍し、中の `denno-yoshi-1.2-setup.exe` を実行します。管理者権限は不要です。
2. 構成を選びます。
3. モデルの利用条件に同意すると、モデルのダウンロードが始まります。中断しても、インストーラーをもう一度実行すると続きから再開します。

署名がないため、Windowsの警告が表示されることがあります。

スマートアプリコントロールでブロックされる場合は、`denno-yoshi-1.2-smart-app-control.zip` を解凍し、中の `インストール.exe` を実行します。

### Zoteroと連携する

1. Zoteroの「ツール → プラグイン → 歯車 → Install Plugin From File…」で、`ドキュメント\電脳余師\余師で開く.xpi` を選びます。
2. 線を引く場合は、Zoteroの「設定 → 詳細」で、ほかのアプリケーションとの通信を許可します。

## 使い方

PDFまたはEPUBを、ウィンドウにドラッグ＆ドロップします。連携を設定していれば、Zoteroからも開けます。

## データの保存先

| 内容 | 場所 |
|---|---|
| 論文、訳、用語集 | `%LOCALAPPDATA%\Yoshi` |
| バックアップ | `ドキュメント\余師の控え（インストール版）` |

翻訳と文字認識はPC内で処理し、文章を外部に送信しません。

## アンインストール

Windowsの「設定 → アプリ」から削除します。論文や訳、用語集のデータも削除するかを選べます。バックアップは残ります。

## 注意事項

- 訳文は機械翻訳です。引用の際は、必ず原文を確認してください。
- スキャンPDFでは、文字や注の読み取りを誤ることがあります。

## 作者・連絡先

ふんと（hund6hund@gmail.com）

不具合の報告は [GitHubのIssues](https://github.com/hund6hund/denno-yoshi/issues) へお願いします。個別のお問い合わせにはお応えできないことがあります。

## ライセンス

Copyright (C) 2026-2027 ふんと

電脳余師は AGPL-3.0 で公開しています（`LICENSE`）。ソースコードはインストール先のフォルダに含まれています。

Built with PLaMo

翻訳と文字認識のモデルには、それぞれの利用条件が適用されます。学術目的・個人利用は無料です。商用利用の条件は、リンク先を確認してください。

- [PLaMoコミュニティライセンス](https://plamo.preferredai.jp/info/plamo-community-license-ja)
- [Surya MODEL_LICENSE](https://github.com/datalab-to/surya/blob/master/MODEL_LICENSE)

その他の部品とライセンスは `使っている部品.md` を参照してください。

### AI training

Please do not use this repository to train machine learning models, or use AI tools to copy its design without credit. Using AI tools to study, fix or modify the software is fine. This is a request and does not change the terms of the AGPL-3.0.
