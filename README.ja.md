<p align="center">
  <img src=".github/assets/logo.png" width="120" alt="minibt desk logo">
</p>

<h1 align="center">minibt desk</h1>

<p align="center"><b>マーケットデータ、リサーチ、戦略、取引を、すべて自分の PC に。</b></p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-Apache--2.0-1f1f1f?style=flat-square" alt="License: Apache-2.0"></a>
  <img src="https://img.shields.io/badge/platform-Windows%20x64-1f1f1f?style=flat-square" alt="Platform: Windows x64">
  <img src="https://img.shields.io/badge/python-3.12%20%7C%203.13-1f1f1f?style=flat-square" alt="Python 3.12 | 3.13">
  <a href="https://github.com/MiniBtMaster/minibt/releases"><img src="https://img.shields.io/github/v/release/MiniBtMaster/minibt?style=flat-square&color=1f1f1f" alt="Latest release"></a>
  <a href="https://github.com/MiniBtMaster/minibt/stargazers"><img src="https://img.shields.io/github/stars/MiniBtMaster/minibt?style=flat-square&color=1f1f1f" alt="Stars"></a>
  <img src="https://img.shields.io/badge/free-open%20source-f36b21?style=flat-square" alt="Free and open source">
</p>

<p align="center">
  <a href="README.md">English</a> ·
  <a href="README.zh-CN.md">简体中文</a> ·
  <a href="README.zh-TW.md">繁體中文</a> ·
  <b>日本語</b> ·
  <a href="README.ko.md">한국어</a> ·
  <a href="README.es.md">Español</a> ·
  <a href="README.ru.md">Русский</a>
</p>

**自分の PC 上で動作し、UI からツールチェーンまでオープンに確認できるローカル・クオンツワークスペース。**

マーケットデータ、チャート、バックテスト、ストラテジーラボ、監査可能な AI Agent が 1 つのデスクトップに揃っています。データ、戦略、レイアウト、ログはマシン上に残り、アカウントとキーは自分の手元にあります。無料・オープンソースで、オフラインでもローカルワークスペースをそのまま開けます。

<p align="center"><img src="docs/assets/desk-home.png" alt="minibt desk オフラインワークスペース"></p>

> スクリーンショット：`minibt desk --offline`（v1.4.1、Windows、同梱の `l2609_60` サンプルデータ）。
> 同梱 CSV（`sample_btc_daily`、`sample_eth_daily`、`sample_spy_daily` と先物サンプル）はすべて**合成デモデータ**で、実際のマーケットデータではありません。

## オープンな設計

minibt desk は巨大な閉鎖型アプリではなく、ローカルファーストのプラットフォームと明確に責務を分けたモジュール群です。

- **ローカルファーストで、クラウドに縛られない。** マーケットキャッシュ、レイアウト、戦略、ログ、ペーパー口座はすべてマシン上に保存されます。`--offline` ではマーケットデータ口座なしでローカルチャートとサンプルデータを開けます。
- **内外で同じ契約を使う。** データソース、インジケーター、戦略は公開契約と `PluginManifest` を通じて接続され、組み込み機能とサードパーティ拡張は同じ検出・有効化・検証の仕組みを使います。
- **人と AI が同じアクションを使う。** UI でできることは PI アシスタント、MCP、CLI からも同じコマンド / ツールテーブルで実行できます。すべてのツール呼び出しはカードで記録され、危険な操作や実口座の発注には権限確認が必要です。
- **リサーチから取引まで、同じ戦略コードを使う。** インジケーター、バックテスト、リプレイ、ペーパートレード、対応済みの実取引が同じ Python 戦略を共有します。バックテスト結果は再現用マニフェストと共有レポートに書き出せます。
- **魔法はなく、すべて確認可能。** データの出どころ、遅延の有無、欠落の数、フィードの健全性、AI が変更した箇所を、UI 上で出典と状態付きで示します。

<p align="center"><img src="docs/assets/desk-slideshow.gif" alt="minibt desk 機能スライドショー"></p>

## コアモジュール

**マーケットとクオート：気配、スクリーナー、ヒートマップ、ウォッチリスト。** 複数市場を 1 つのクオート画面で扱えます。
- 市場カテゴリは All、先物、株式、暗号資産、グローバルに対応。種類 / 取引所フィルター、検索、仮想スクロール気配表、sparkline、下部ティッカー
- ウォッチリストとグループ、気配一覧、値動き / 急変 / レンジアラート、株式スクリーナー、ヒートマップとドリルダウン、経済カレンダーとニュース、銘柄詳細
- 複数のマーケットデータフィード：TQSDK（天勤）、CTP / XTP カウンター、Futu OpenD、Binance / Bybit / OKX、Yahoo 遅延グローバル気配、Swissquote リアルタイム FX、MT5、IB
- フィード健全性ステートマシン：状態パネル、失敗時のバックオフ、読み込み停止 / 再接続、切断時の一時停止通知と復旧後の補完更新。データ品質（合成 / ローカル / リアルタイム / 遅延 / 履歴）、欠落や最終バーの古さの通知
- ローカルデータ：CSV、Parquet、TDX ローカルデータ、マーケット録画。読み込んだファイルにインジケーター、戦略、バックテストを適用可能

<p align="center"><img src="docs/assets/desk-quote1.png" alt="minibt desk クオート一覧"></p>
<p align="center"><img src="docs/assets/desk-quote2.png" alt="minibt desk マーケットヒートマップ"></p>

**チャート：TradingView 風の Python ネイティブチャート。**
- マルチチャートレイアウト：1 / 2 / 3 / 4 / 6 / 9 画面プリセット。各セルごとに銘柄 / 時間足 / インジケーターを設定でき、レイアウトの保存・読み込み・書き出しが可能
- 20 種類のチャート：バー、ローソク足、中空ローソク足、黒金ローソク足、出来高ローソク足、ライン、ステップライン、エリア、HLC エリア、ベースライン、カラム、ハイロー、平均足、Renko、Kagi、P&F、Line Break、Range、Footprint
- インジケーターは Python：Pandas-TA、TA-Lib、TradingView、Tulip、FinTA、BtInd、TqTa、TqFunc、Factors、Pair、Alpha101 / Alpha191 などを内蔵。カスタム `BtIndicator`、パラメータ保存、メイン / サブペイン、共有サブペインに対応
- 描画とアラート：トレンドライン、水平線、チャネル、フィボナッチ、パターン、矢印、テキストなどの描画ツールとツールボックス。価格 / インジケーターライン / インジケーターシグナル / 描画条件のアラート、複数条件の組み合わせ、クールダウンによる重複抑止、音声 / デスクトップ / Ops 通知
- チャート詳細：レベル 2 気配、DOM、出来高プロファイル、銘柄比較、タイムゾーン切替、休場ギャップ圧縮、バー単位リプレイ、マルチタイムフレーム戦略の自動分割。右サイドバーにウォッチリスト、アラート、オブジェクトツリー、データ品質、PI セッションを統合

<p align="center"><img src="docs/assets/desk-chart.png" alt="minibt desk チャート画面"></p>

**クオンツリサーチとバックテスト：アイデアから再現可能な結果へ。**
- 簡潔な戦略 API：約 20 行で戦略を記述。`Bt().run()` は既定で pylightcharts ネイティブウィンドウを使い、Bokeh とブラウザモードにも対応
- 2 つのバックテストエンジン：バー単位戦略バックテスト + Cython 信号レベル高速バックテスト。資産曲線、ドローダウン、取引明細、損切り / 利確、複数戦略の比較
- パラメータ最適化：グリッドサーチ、Optuna ベイズ最適化、単目的 / 多目的 / 重み付き。最適化の進行状況と試行テーブルはストラテジーラボで確認
- リサーチワークベンチ：`minibt.lab` が因子評価、walk-forward、Sharpe / PSR / DSR / PBO、bootstrap、実験台帳、受入ゲートを提供
- 戦略エディター：LSP（補完 / ホバー / ジャンプ / 診断）、ブレークポイントデバッグ、ホットリロード、下書き復元、履歴スナップショット、テンプレートとスニペット、分割表示、読み取り専用オーバーレイ
- 結果出力：再現可能な manifest（`minibt repro show / verify`）、自己完結型 HTML 共有レポート、CSV / JSON 書き出し

<p align="center"><img src="docs/assets/desk-lap.png" alt="minibt desk ストラテジーラボ"></p>

**AI Agent：PI アシスタント、MCP、CLI が監査可能なツールを共有。**
- アプリ内 PI アシスタント：独立した PI ワークスペース、チャート右サイドバーの PI セッション画面、フローティングボタン。ツールカードで Agent が呼んだ desk コマンドを表示し、複数セッション、分岐 / 再生成、コンテキスト圧縮、コスト / 使用量表示に対応
- 外部接続：stdio MCP サーバー（`python -m minibt.desk.mcp`）、HTTP / CLI スクリプト入口（`python -m minibt.desk.cli`）、VS Code 拡張 `minibt-charts`
- 権限と監査：危険ツールの確認カード、実口座発注の二段階確認、リスク監査フィールド、監査ログ `~/.minibt/ai/audit.jsonl`。モデルと API キーの設定はマシン上に保持
- モデル設定：PI で任意のモデルプロバイダーを接続。Agent は隠れた操作ではなく、明示的なツールを通じて現在のチャート / バックテストのコンテキストを読み取ります

<p align="center"><img src="docs/assets/desk-pi.png" alt="minibt desk PI アシスタント"></p>

**取引、口座、マーケットデータ：既定はペーパー、実取引は明示確認。**
- 口座と取引：口座概要カード、ポジション / 注文 / 約定 / 未約定注文、発注 / 決済 / 取消 / 反転 / 全取消、ペーパー口座と複数口座切替（ページ / チャートセル単位で分離）
- 接続チャネル：TQSDK 先物（快期シミュレーション / 実取引）、CTP / XTP 先物カウンター、Futu OpenD 株式とペーパートレード、ローカルペーパー口座。暗号資産は現在読み取り専用の気配
- リプレイとシミュレーション：バー単位リプレイ、ローカル模擬約定と台帳、戦略実取引のマルチプロセス実行と停止
- セキュリティ境界：ローカルファーストで既定は `127.0.0.1` のみにバインド。API トークン、MCP ツールスコープ、実取引確認は設定可能。口座認証情報とサードパーティのマーケットデータはインストーラーに同梱しません

<p align="center"><img src="docs/assets/desk-chart-pi.png" alt="minibt desk チャートと PI アシスタント"></p>

**開発者と拡張：データ、インジケーター、戦略を再利用可能なプラグインへ。**
- プラグインシステム：`PluginManifest`、`PluginRegistry`、デスクトップのプラグイン管理画面。アダプター、戦略、インジケーターなどに対応し、組み込みとサードパーティのプラグインが同じインデックス書き出し / 検証 / 認定フローを利用
- コントリビューテンプレート：`contrib/templates/` にデータアダプター、戦略、インジケーターのテンプレートと合成 fixtures を用意。提出前に `python scripts/check_plugin_templates.py` を実行
- 拡張ポイント：Python インジケーター / 戦略、MCP ツール、コマンドテーブル、モジュール SDK、VS Code 拡張。公開契約には `BacktestResult`、`DataCatalog`、`ChartModel`、`PluginManifest` など
- ローカル開発ツール：`minibt doctor` 環境チェック、`minibt bench` 性能ベンチマーク、`minibt plugins` プラグイン索引、`python -m minibt desk.headless` ヘッドレスサービス

## コミュニティと拡張

コミュニティ提供のデータアダプター、戦略、インジケーターは公式と同じ公開契約を使い、プラグインシステムから有効化・検証できます。

- コントリビューテンプレートとレビューチェックリスト：[`contrib/README.md`](contrib/README.md) · [`contrib/REVIEW_CHECKLIST.md`](contrib/REVIEW_CHECKLIST.md)
- プラグインテンプレートの説明：[`docs/en/plugin-templates.md`](docs/en/plugin-templates.md)
- 行動規範：[`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md) · セキュリティ：[`SECURITY.md`](SECURITY.md)
- コントリビュートガイド：[`CONTRIBUTING.md`](CONTRIBUTING.md)

## 利用ガイド

minibt desk は初めてですか？まずオフラインワークスペースを試し、目的に合った 5 分ガイドを選んでください：

- ドキュメント索引：[`docs/en/README.md`](docs/en/README.md) · 中国語フルドキュメント：[minibt.cn](https://www.minibt.cn)
- 中国語ガイド：[minibt バックテストフレームワーク入門](docs/zh/backtest-framework.md) · [バージョン更新ハイライト](docs/zh/release-highlights.md) · [VS Code 拡張 minibt-charts](docs/zh/minibt-charts.md)
- 5 分クイックスタート：[バックテスト](docs/en/quickstart-backtest.md) · [CSV / Parquet](docs/en/quickstart-csv.md) · [MCP / Agent](docs/en/quickstart-mcp.md) · [Docker / ヘッドレス](docs/en/quickstart-docker.md)
- チュートリアル：[ローカル CSV チャートとバックテスト](docs/en/tutorial-csv-desk.md) · [暗号資産の読み取り専用気配](docs/en/tutorial-crypto.md) · [米国 / 香港株](docs/en/tutorial-us-stocks.md)
- デモとプロトタイプ：[60 秒デモスクリプト](docs/en/demo-60s.md) · [ブラウザ Playground](docs/en/playground/index.html) · [共有レポート例](docs/en/report-example.html)
- リリースと検証：[グローバルプレビュー説明](docs/en/global-preview.md) · [ベンチマーク](docs/en/benchmark.md) · [リリースチェックリスト](docs/RELEASE_CHECKLIST.md) · [機械可読サマリー](docs/en/llms.txt)

## クイックスタート

[Releases](https://github.com/MiniBtMaster/minibt/releases) から Windows インストーラーをダウンロードして実行するか、ソース / PyPI から起動します：

```bash
pip install minibt
minibt desk --offline          # デスクトップウィンドウ（Qt）
# または：minibt desk --offline --browser   # ブラウザシェル
```

国内先物（天勤 / 快期シミュレーション）に接続する場合は、認証情報を渡すかログイン画面からログインします：

```bash
minibt desk --user アカウント --password パスワード
minibt desk --user アカウント --password パスワード --no-stocks
minibt desk --futu-host 127.0.0.1 --futu-port 11111   # 株式：ローカル FutuOpenD
```

**現在のプラットフォーム対応：**

| 経路 | 状態 |
|---|---|
| Windows x64 デスクトップインストーラー | 利用可能（**未署名**、SmartScreen の警告が出る場合あり） |
| `pip install minibt` + `minibt desk` | Windows で利用可能。macOS / Linux の Qt ウィンドウは Qt / WebEngine 環境に依存 |
| ブラウザシェル / ヘッドレスサービス | `minibt desk --browser`、`python -m minibt.desk.headless` |
| Docker / セルフホスト | ローカルの `Dockerfile` / `docker-compose.yml` が利用可能（イメージ公開は未実施） |
| ブラウザ Playground | ローカル静的プロトタイプ（`docs/en/playground/index.html`）、ホスト版は未公開 |
| 英語 UI | Beta：`Settings → language`（設定内の表示言語）。ソース言語は中国語優先 |

> 詳細なプラットフォームマトリクスと既知の制限は [`docs/en/global-preview.md`](docs/en/global-preview.md) を参照。
> 開発とローカルチェック：`python minibt/scripts/check_all.py`、`pytest -q`。完全なパッケージングとリリース手順は [`RELEASING.md`](RELEASING.md) と [`docs/RELEASE_CHECKLIST.md`](docs/RELEASE_CHECKLIST.md) を参照。

## データの出どころ

minibt desk は**サードパーティのマーケットデータを同梱していません**。データは自分で設定したフィード、ゲートウェイ、ローカルファイルから取得し、取得したデータはローカルに保存され、以後の読み込みはローカルキャッシュを優先します。

- **国内先物：** TQSDK 天勤（快期シミュレーション / 実取引）、CTP / XTP 先物カウンター。TQSDK アカウントまたは証券会社 / シミュレーションカウンターと対応ランタイムが必要。
- **株式：** Futu OpenAPI（ローカル FutuOpenD、既定 `127.0.0.1:11111`）、香港 / 米国株など Futu が対応する市場に対応。
- **暗号資産：** Binance、Bybit、OKX の公開マーケットデータ API（現在は読み取り専用気配）。
- **グローバルとリアルタイム：** Yahoo 遅延気配（グローバル指数 / FX / 商品 / 米国債利回り / 暗号資産）、Swissquote リアルタイム FX / 貴金属、MetaTrader 5、Interactive Brokers（ローカルに設定したゲートウェイ / ターミナルの機能に依存）。
- **ローカルとオフライン：** CSV、Parquet、TDX ローカルデータ（`.day` / `.lc5` / `.lc1`）とマーケット録画。サンプル CSV はすべて合成データ。

各データ提供元には独自の利用規約があります。データに接続、保存、書き出し、再配布する前に、適切な権利があることを確認してください。データソースのコンプライアンス一覧と注意事項は [`DATA_SOURCES.md`](DATA_SOURCES.md) を参照。

## 既知の制限

- Python **3.12 / 3.13** 向けに wheel を公開。3.14 のコードは対応済みですが、上流依存の cp314 wheel はまだ揃っていません。
- デスクトップインストーラーは現在 **Windows x64** のみで**未署名**です。オフライン検証は実際のブローカー / 取引所に接続せず、実取引は自分の環境で案内に従って確認・テストする必要があります。
- 同梱サンプルデータは合成データで、実際のマーケットデータではありません。ブラウザ Playground とサンプルレポートはローカル静的プロトタイプです。デスクトップのチャート画面とストラテジーラボは**自己完結型静的 HTML 共有レポート**の書き出しに対応していますが、ホスト型の公開機能は未実装です（hosted report publishing is not implemented）。
- 英語 UI は Beta（`Settings → language`）で、ソース文字列は依然として中国語が中心です。デモ動画 / 5 分チュートリアルの絵コンテと字幕下書きはローカルの [`docs/en/demo-60s.md`](docs/en/demo-60s.md) などのドキュメントにあり、最終的な録画、ナレーション、アップロードは手動の手順です。
- バックテストは過去のシミュレーションであり、**将来の利益を保証しません**。本プロジェクトは投資助言ではありません。取引は既定でペーパー口座を使用し、実口座の発注には明示的な確認が必要です。
- サードパーティの戦略、スクリプト、プラグインはユーザー権限で実行されます。実行前にコードを自分で確認してください。

## ロードマップ

取引と実取引の拡張 · コミュニティプラグインとテンプレート生態系 · ホスト型共有レポート / オンライン Playground · 署名済みインストーラーとさらに広いプラットフォーム検証。

## プロジェクトを支援する

minibt desk が役に立つ場合は、ぜひ：

- Star を付けて、このローカル・クオンツワークスペースをより多くの人に知ってもらいましょう；
- [GitHub Issues](https://github.com/MiniBtMaster/minibt/issues) で問題や要望を報告してください（中国語・英語歓迎）；
- [`CONTRIBUTING.md`](CONTRIBUTING.md) / [`contrib/README.md`](contrib/README.md) からデータソース、インジケーター、戦略、ドキュメントの貢献を提出してください；
- [`docs/RELEASE_CHECKLIST.md`](docs/RELEASE_CHECKLIST.md) と [`contrib/REVIEW_CHECKLIST.md`](contrib/REVIEW_CHECKLIST.md) のコミュニティレビューに参加してください。

## ライセンスと謝辞

minibt / minibt desk は [Apache-2.0](LICENSE) ライセンスです。TradingView Lightweight Charts™（Apache-2.0）、pylightcharts、lightweight-charts-python（MIT）など多くのオープンソースプロジェクトの上に成り立っています。完全なクレジットと旧 MIT ライセンスの声明は [NOTICE](NOTICE) を参照してください。

minibt desk は投資助言ではありません。
