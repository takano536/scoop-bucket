# 📦 scoop-bucket

個人用の [Scoop](https://scoop.sh) bucket です。
[ScoopInstaller/BucketTemplate](https://github.com/ScoopInstaller/BucketTemplate) を元にしています。

[![CI](https://github.com/takano536/scoop-bucket/actions/workflows/ci.yml/badge.svg)](https://github.com/takano536/scoop-bucket/actions/workflows/ci.yml)
[![Autoupdate validation](https://github.com/takano536/scoop-bucket/actions/workflows/autoupdate.yml/badge.svg)](https://github.com/takano536/scoop-bucket/actions/workflows/autoupdate.yml)
[![Excavator](https://github.com/takano536/scoop-bucket/actions/workflows/excavator.yml/badge.svg)](https://github.com/takano536/scoop-bucket/actions/workflows/excavator.yml)
[![README](https://github.com/takano536/scoop-bucket/actions/workflows/readme.yml/badge.svg)](https://github.com/takano536/scoop-bucket/actions/workflows/readme.yml)

## 🚀 インストール

```powershell
scoop bucket add takano536 https://github.com/takano536/scoop-bucket
scoop install takano536/<アプリ名>
```

導入済みアプリの更新は `scoop update <アプリ名>` で行います。

## 📦 アプリケーション

<!-- BEGIN GENERATED APPS -->

| アプリ | バージョン | 説明 | リンク |
| --- | --- | --- | --- |
| [hermes-desktop-light](bucket/hermes-desktop-light.json) | v1.1.1-rc.1 | Hermes Desktop Light unofficial remote-only build from an official Hermes Desktop stable | [github.com/NousResearch/hermes-agent](https://github.com/NousResearch/hermes-agent) |
| [hermes-desktop-light-canary](bucket/hermes-desktop-light-canary.json) | v1.1.1+canary.20261226T064437Z | Hermes Desktop Light unofficial remote-only repack of the official Hermes Desktop Light canary MSIX | [github.com/NousResearch/hermes-agent](https://github.com/NousResearch/hermes-agent) |
| [meltype](bucket/meltype.json) | 1.8.0 | Japanese input helper for Windows that types Japanese and English without toggling the input mode | [github.com/yksr-melt/Meltype](https://github.com/yksr-melt/Meltype) |
| [UDEVGothic-NF](bucket/UDEVGothic-NF.json) | 2.2.0 | UDEV Gothic with Nerd Fonts and ligatures (UDEVGothic35NFLG, half-width/full-width ratio 3:5). | [github.com/yuru7/udev-gothic](https://github.com/yuru7/udev-gothic) |

<!-- END GENERATED APPS -->

## 🤖 自動化

| Workflow | 役割 |
| --- | --- |
| [CI](.github/workflows/ci.yml) | PR・`main` push・手動・`Hermes Desktop Light`完了後に、Scoop標準のbucket/manifestテスト、配布名ガード、version比較、CDPタイムアウトテストをWindows PowerShell / PowerShell 7で実行 |
| [Excavator](.github/workflows/excavator.yml) | 4時間ごと・手動実行で上流の更新を確認し、manifestを`main`へ直接commit・push |
| [Autoupdate validation](.github/workflows/autoupdate.yml) | PR・push・毎日・手動・Excavator/Hermes Desktop Light完了後に、checkver/autoupdate回帰と全manifestのlive URL・hash・`extract_dir`を検証（installなし） |
| [Bucket install](.github/workflows/bucket-install.yml) | PR・pushでは変更されたmanifest、手動では`scope`に従い対象を選び、Windowsで実際に`scoop install`して導入結果を確認後にuninstall |
| [Hermes Desktop Light](.github/workflows/hermes-desktop-light.yml) | 4時間ごと・手動・関連PRでstable/canaryをplanし、更新があればWindowsでbuild/acceptanceを実行。`main`のschedule/dispatch時だけpublishし、検証済みcommitからmanifestとREADMEを書き戻す |
| [Hermes Desktop Light public Scoop install](.github/workflows/hermes-desktop-light-scoop-install.yml) | `Hermes Desktop Light`完了後と手動で、公開済み`main`のmanifestを使ったScoop install/updateをWindowsで検証 |
| [README](.github/workflows/readme.yml) | PRで生成・`--check`を検証し、`main`の関連ファイル変更・Excavator完了後・手動でアプリ一覧を更新 |

`main`への書き戻しはdeploy keyで行い、`Excavator`と`Hermes Desktop Light`の成功後は
`workflow_run`でも検証を起動して、信頼できる`main`を読み直します。READMEの自動commitは
差分がある場合だけ行い、Pull Requestやforkを書き込み権限で実行しません。

## 🔧 標準テンプレートとの違い

- テンプレート用 README と manifest の見本を、実際の bucket 用の案内に置き換え。
- 通常の manifest テストに加え、黙ったスキップも失敗にする **自動更新経路の検証**を追加。
- `bucket/*.json` から **アプリ一覧を自動生成**。テンプレート全体の自動同期は行いません。

### 自動更新の検証範囲

`bin/test-autoupdate.ps1` は原本のバージョンを保持した一時コピーで、Scoop の
`checkver.ps1 -ForceUpdate -ThrowError` を実行します。実際の `Invoke-AutoUpdate`
呼び出し前後を観測し、対象 manifest の更新処理が1回呼ばれ、正常完了することを
必須条件にします。同じ版の再生成でも合格できますが、黙ったスキップは失敗します。
Scoop の観測箇所が変更された場合も、失敗して見逃しを防ぎます。

- `checkver` / `autoupdate` / アーキテクチャ別 URL の不足、未展開の変数などを検出。
- 再生成 URL からダウンロードし、ハッシュと、指定があれば `extract_dir` を検証。
- 既に最新版なら、再生成した URL・ハッシュ・展開先が登録済みの値と一致するか確認。
- ローカル HTTP サーバーによる回帰テストで、同じ版の再生成・旧版の更新・黙ったスキップなどを検証。

外部サイト障害も失敗として扱います。空 bucket は未検証と明示します。
インストール・アンインストールの hook は実行せず、ダウンロードキャッシュは作成されます。
将来の上流変更、別製品・別版の正常なファイルを取得する問題、PC 上のインストール・GUI 動作、
Excavator の commit・push 権限は保証しません。複雑な hook や複数アーカイブは個別の検証が必要です。

## 配布物のルール

このbucketでビルドまたは公式配布物から再梱包して配布するアプリは、同じリポジトリのReleasesで配布します。
ZIPはGitにcommitせず、アプリ名でReleaseタグを分けます。Release assetは上書きせず、
配布ごとにimmutableなRelease `<アプリ名>/<version>`を固定します。
`main`のmanifestはそのRelease assetのURLとSHA256だけを指し、branchやdraftの可変assetを
install元にしません。

| 項目 | 形式 |
| --- | --- |
| Releaseタグ | `<アプリ名>/<version>` |
| Scoop version | manifestの`version`（例: canary `v<X.Y.Z>+canary.<YYYYMMDD>T<HHMMSS>Z` / stable `v<X.Y.Z>-rc.<N>`） |
| ZIP | `<アプリ名>-<version>-windows-<arch>.zip` |

アプリごとに公開・検証成功後のmanifestを最新版の正本とし、リポジトリ全体のLatest Releaseや
他アプリの公開順には依存しません。同じ内容の再実行はidempotent no-opにし、版を変える場合は
新しい上流版を待ちます。

過去のReleaseとZIPも保持します。各Releaseには上流commit・SHA256を記録した
`provenance.json`と、その版のScoop manifestを添付します。
過去版のZIPは[Releases](https://github.com/takano536/scoop-bucket/releases)から取得できます。
過去版manifestの`checkver`は現在の正常版を参照するため、導入後の更新は最新版へ進みます。
過去版への固定・ダウングレードは通常の最新版インストールとは別の操作です。
詳細は[配布ルール](docs/distribution-policy.md)を参照してください。

## Hermes Desktop Light

公式Desktop channelごとに1パッケージを配布する。

| パッケージ | 追従先 |
| --- | --- |
| `hermes-desktop-light` | 公式Desktop Windows **stable** feed |
| `hermes-desktop-light-canary` | 公式Desktop Light Windows **canary** feed |

どちらもunofficial remote-only Lightパッケージで、ローカルのPython/uv/agentを含まず、
既存のHermes gatewayへ接続する。追従するupstream channelと用意方法は別である:
stableはexact sourceからLightをビルドし、canaryは公式Light x64 MSIXを展開して再梱包する
（Electronの自前ビルドなし）。Release/tagは`hermes-desktop-light/`名前空間を共有し、
versionがchannelを表す。shortcut名とmanifest/pointerは別なので2つを同時にインストールできる。

それぞれのworkflow（[caller](.github/workflows/hermes-desktop-light.yml) /
[release train](.github/workflows/hermes-desktop-light-release.yml)）は4時間ごとに両channelを
計画し、Desktop releaseに対応するexact source commitを決める。feedの4要素product version、
MSIX URL/HEAD、R2のimmutable handoff/metadata、upstream annotated tagを突き合わせ、
展開・ビルド対象の公式パッケージを一意に決める。stableは`HermesBundled` identity、
`handoff-windows-universal.json`と`metadata-windows-x64.json`。canaryは
`HermesLightCanary` identity、bundleのみの`handoff-light-windows-universal.json`と
x64 MSIX＋metadataだけの`handoff-light-win32-x64.json`を検証し、公式x64 MSIXを
Scoop payloadへ展開する。`hermes-desktop-light`はstable feed、
`hermes-desktop-light-canary`は公式Light canary feedにそれぞれ対応する。
agent-only GitHub Release、main commit、commit-only build、draftだけのtag、
同じpublished buildの再観測は更新を起こさない。

source commitのLight contractが無い場合は理由付きで成功skipし、現在のmanifestを保持する。
API障害やtag/handoff provenance不明はunsupportedとは区別して失敗する。upstream配布物の
channelと、このbucketの**unofficial配布物**であることは別属性である。

Scoop versionは、canaryがcanonical build tagを正規化した
`v<X.Y.Z>+canary.<YYYYMMDD>T<HHMMSS>Z`、stableが公式Desktopのbuild tag
（`rc.<N>-v<X.Y.Z>`）のSemVerと試行番号を並べ替えた`v<X.Y.Z>-rc.<N>`を使い、
bucket独自の改訂番号は付けない。旧product version形式と`...-r<N>`形式は既存Release/pointerの
解決と移行比較のためだけに許容し、新形式より小さい。既存の公開済み版からも通常のScoop updateで
進む。canaryとstableは別のパッケージで互いの大小は順序の根拠にしない。同じpublished
build/conditionsの再実行は同じRelease/assetsを再利用し、build conditionsが変わっても
同じ上流版では再配布しない。

build/acceptanceはWindows Actionsでのみ実行し、channelごとの配布物（stableはexact sourceからの
Light build、canaryは公式Light x64 MSIXの展開・再梱包）について、Light payload、
MIT/license notices、native smoke、remote gateway/Scoop acceptanceを検証する。publishは
検証済みZIPをimmutableなunofficial prereleaseとして公開し、artifactと公開URLのSHA256を
確認してからmanifestとREADMEを書き戻す。公開Release本文とprovenanceには公式Desktop
channel/version、配布源URL、上流build tag、commit、bucket-side build commit、公式packageと
Light ZIPのSHA256を記録する。公開済みassetは上書きせず、失敗時は現在のinstallable versionを
変更しない。

publish gateは既存の開発用設定（`HERMES_DESKTOP_LIGHT_DEV_RELEASE_ENABLED`）で制御し、
このポリシーでは設定値を変更しない。過去Releaseを削除・変更しない。manifestのcheckver
regexは追従中のchannelのversion形式だけに一致する。

[実Windows CIの検証結果](docs/hermes-desktop-light-verification.md)と
[配布ポリシー](docs/distribution-policy.md)に検出・provenance・skip/failureの契約を記録
しています。

## 🛠️ メンテナンス

manifest を追加・変更すると、マージ後にアプリ一覧へ反映されます。
一覧の生成範囲はコメントで囲まれた部分だけです。表は直接編集せず、manifest を変更してください。

ローカルで README を生成・検証するには Python 3 を使います（追加パッケージ不要）。

```powershell
python scripts/update-readme.py
python scripts/update-readme.py --check
python -m unittest discover -s tests -p test_readme.py -v
```

更新経路の検証は Scoop・PowerShell 7・7-Zip がある Windows 環境で実行できます。

```powershell
.\bin\test-autoupdate.ps1 -ScoopHome (scoop prefix scoop)
```

GitHub Actions の手動実行：

```powershell
gh workflow run excavator.yml --repo takano536/scoop-bucket --ref main
gh workflow run autoupdate.yml --repo takano536/scoop-bucket --ref main
gh workflow run readme.yml --repo takano536/scoop-bucket --ref main
```

manifest の仕様は [App Manifests](https://github.com/ScoopInstaller/Scoop/wiki/App-Manifests) を参照してください。
