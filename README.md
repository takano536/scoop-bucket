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
| [hermes-desktop-light-canary](bucket/hermes-desktop-light-canary.json) | v1.1.1+canary.20261225T064627Z | Hermes Desktop Light unofficial remote-only build from an official Hermes Desktop canary | [github.com/NousResearch/hermes-agent](https://github.com/NousResearch/hermes-agent) |
| [meltype](bucket/meltype.json) | 1.8.0 | Japanese input helper for Windows that types Japanese and English without toggling the input mode | [github.com/yksr-melt/Meltype](https://github.com/yksr-melt/Meltype) |
| [UDEVGothic-NF](bucket/UDEVGothic-NF.json) | 2.2.0 | UDEV Gothic with Nerd Fonts and ligatures (UDEVGothic35NFLG, half-width/full-width ratio 3:5). | [github.com/yuru7/udev-gothic](https://github.com/yuru7/udev-gothic) |

<!-- END GENERATED APPS -->

## 🤖 自動化

| Workflow | 役割 |
| --- | --- |
| [CI](.github/workflows/ci.yml) | PR・`main` への push 時に、Scoop 標準の manifest テストを Windows PowerShell / PowerShell 7 で実行 |
| [Excavator](.github/workflows/excavator.yml) | 4時間ごと・手動実行で上流の更新を確認し、manifest を default branch に直接 commit・push |
| [Autoupdate validation](.github/workflows/autoupdate.yml) | PR・push・毎日・手動・Excavator 終了後に、版の検出・更新生成・成果物を Windows で検証 |
| [README](.github/workflows/readme.yml) | PR で生成処理を検証し、`main` の変更・Excavator 終了後・手動実行でアプリ一覧を自動更新 |

Excavator と Hermes Desktop Light の `GITHUB_TOKEN` による push は、通常の push workflow を起動しません。
更新検証は両workflowの成功後に `workflow_run` でも起動し、信頼済みの `main` を読み直します。
Desktop Light公開後はScoop標準CIも起動します。READMEはExcavator後のworkflowとDesktop Light publisher自身で
更新し、検証してからcommitします。
README の自動 commit は生成結果に差分がある場合だけ行います。PR や fork のコードを
書き込み権限付きで実行することはありません。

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

## ビルド済みアプリの配布

このbucketでビルドするアプリは、同じリポジトリのReleasesで配布します。
ZIPはGitにcommitせず、アプリ名でReleaseタグを分けます。

| 項目 | 形式 |
| --- | --- |
| Releaseタグ | `<アプリ名>/<version>` |
| Scoop version | canary: `v<X.Y.Z>+canary.<YYYYMMDD>T<HHMMSS>Z` / stable: `v<X.Y.Z>-rc.<N>` |
| ZIP | `<アプリ名>-<version>-windows-<arch>.zip` |

versionはcanaryではupstreamのbuild tagをScoop version identityへ正規化したもので、
stableでは公式Desktopのbuild tag（`rc.<N>-v<X.Y.Z>`）のSemVerと試行番号を
Scoopの比較順に並べ替えた`v<X.Y.Z>-rc.<N>`です。Hermes Desktop Lightのcanary
canonical tagは`canary.<YYYYMMDD>T<HHMMSS>Z-v<X.Y.Z>`、移行期間の旧形式tagは
`v<X.Y.Z>+canary.<YYYYMMDD>T<HHMMSS>Z`であり、前者は`hermes-desktop-light.py`で後者の
identityへ正規化される。canaryが`v<X.Y.Z>+canary.<YYYYMMDD>T<HHMMSS>Z`（例
`v0.22.5+canary.20261023T070057Z`）、stableが`v<X.Y.Z>-rc.<N>`（例
`v0.22.0-rc.3`）です。bucket独自の改訂番号は付けません。
同じ内容の再実行はidempotent no-opにし、公開済みファイルを上書きしません。
アプリごとに公開・検証成功後のmanifestを最新版の正本とし、リポジトリ全体の
Latest Releaseや他アプリの公開順には依存しません。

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

どちらも同じunofficial remote-only Lightパッケージ（ローカルのPython/agentを含まない）で、
異なるのは追従するupstream channelと用意方法。stableはexact sourceからLightをビルドし、
canaryは公式Light x64 MSIXを展開して再梱包する（Electronの自前ビルドなし）。Release/tagは
`hermes-desktop-light/`名前空間を共有し、versionがchannelを表す。shortcut名とmanifest/pointerは
別なので2つを同時にインストールできる。

それぞれのworkflow（[caller](.github/workflows/hermes-desktop-light.yml) /
[release train](.github/workflows/hermes-desktop-light-release.yml)）は4時間ごとに両channelを
計画し、Desktop releaseに対応するexact source commitを決める。feedの4要素product version、
MSIX URL/HEAD、MSIX URIが指すimmutable build tag archive、upstream annotated tag、R2の
immutable handoff/metadataを突き合わせる。stableは`HermesBundled` identity、
`handoff-windows-universal.json`と`metadata-windows-x64.json`。canaryは
`HermesLightCanary` identity、bundleのみの`handoff-light-windows-universal.json`と
x64 MSIX＋metadataだけの`handoff-light-win32-x64.json`を検証し、公式x64 MSIXを
Scoop payloadへ展開する。agent-only GitHub Release、main commit、commit-only build、draftだけの
tag、同じpublished buildの再観測は更新を起こさない。`hermes-desktop-light`はstable feedを既定とし、
`hermes-desktop-light-canary`は公式Light canary feedを追従する。

source commitのLight contractが無い場合は理由付きで成功skipし、現在のmanifestを保持する。
API障害やtag/handoff provenance不明はunsupportedとは区別して失敗する。upstream sourceの
channelと、このbucketの**unofficial Light build**であることは別属性である。

versionはcanaryのcanonical build tagを`hermes-desktop-light.py`が
`v<X.Y.Z>+canary.<YYYYMMDD>T<HHMMSS>Z` identityへ正規化したもの。
stableは公式Desktopのbuild tag（`rc.<N>-v<X.Y.Z>`）のSemVerと試行番号を
Scoopの比較順に並べ替えた`v<X.Y.Z>-rc.<N>`。
canaryは`v<X.Y.Z>+canary.<YYYYMMDD>T<HHMMSS>Z`（例
`v0.22.5+canary.20261023T070057Z`）、stableは`v<X.Y.Z>-rc.<N>`（例
`v0.22.0-rc.3`）。旧product version形式（`2026.6864.2132.0-r1`、
`26.1014.7.54-alpha.dev.1-r1`、`0.0.0-alpha.dev.1-r1`）と、旧bucket改訂番号付き
official-tag形式（`...-r<N>`）は既存Release/pointerの解決と移行比較のためだけに
許容し、いずれも新形式より小さい。既存の公開済み版からも通常のScoop updateで進む。
canaryとstableは別のパッケージで互いの大小は順序の根拠にしない。
同じpublished build/conditionsの再実行は同じRelease/assetsを再利用して
idempotent no-opにし、build conditionsが変わっても同じ上流版では再配布しない。

build/acceptanceはWindows Actionsでのみ実行し、Light payload、MIT/license notices、
native smoke、remote gateway/Scoop acceptance、artifactと公開URLのSHA256を検証する。
公開Release本文とprovenanceには公式Desktop channel/version、distribution source URL、
upstream build tag/release tag/claim object、commit、bucket-side build commit、両artifactの
hashを記録する。公開済みassetは上書きせず、失敗時は現在のinstallable versionを変更しない。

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
