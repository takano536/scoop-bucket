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
| [hermes-desktop-light-canary](bucket/hermes-desktop-light-canary.json) | v1.1.1+canary.20261226T205946Z | Hermes Desktop Light unofficial remote-only repack of the official Hermes Desktop Light canary MSIX | [github.com/NousResearch/hermes-agent](https://github.com/NousResearch/hermes-agent) |
| [meltype](bucket/meltype.json) | 1.8.0 | Japanese input helper for Windows that types Japanese and English without toggling the input mode | [github.com/yksr-melt/Meltype](https://github.com/yksr-melt/Meltype) |
| [UDEVGothic-NF](bucket/UDEVGothic-NF.json) | 2.2.0 | UDEV Gothic with Nerd Fonts and ligatures (UDEVGothic35NFLG, half-width/full-width ratio 3:5). | [github.com/yuru7/udev-gothic](https://github.com/yuru7/udev-gothic) |

<!-- END GENERATED APPS -->

## 🤖 自動検証

| Workflow | 確認内容 |
| --- | --- |
| [CI](.github/workflows/ci.yml) | PRと`main`で、manifestの形式・命名・バージョン比較・自動更新処理などの共通テストを実行 |
| [Excavator](.github/workflows/excavator.yml) | 上流の更新を確認し、更新があればmanifestを`main`へ反映 |
| [Autoupdate validation](.github/workflows/autoupdate.yml) | `checkver`/`autoupdate`が次の版のURLとSHA256を正しく取得できるか、現在のmanifestと一致するかを確認（インストールはしない） |
| [Bucket install](.github/workflows/bucket-install.yml) | 変更されたmanifestをWindowsで実際に`scoop install`し、導入結果を確認してからuninstall |
| [Hermes Desktop Light](.github/workflows/hermes-desktop-light.yml) | 公式Desktopの更新を確認し、stableはビルドと起動・gateway受入、canaryは公式MSIXの再梱包と静的チェックを実施。成功したものだけを新しいReleaseとmanifestとして公開 |
| [README](.github/workflows/readme.yml) | アプリ一覧が最新の生成結果と一致しているかを確認し、差分があれば更新 |

配布物の公開後にも、実際の`scoop install`/uninstallと更新URL・SHA256の検証を行います。

## 📦 配布物のルール

このbucketが配布するアプリは、同じリポジトリのReleasesで配布します。

- 配布ZIPはGitにcommitせず、アプリごとにimmutableなReleaseとして固定する
- manifestはRelease assetのURLとSHA256を指し、branchやdraftの可変なassetをinstall元にしない
- 過去のReleaseとZIPは保持し、上書きしない
- 各Releaseには出典とSHA256を記録した`provenance.json`、ライセンス、第三者通知、非公式ビルドである旨を同梱する
- 失敗やskipの場合は、現在インストールできる版を変更しない

アプリ固有の配布元・検証内容は[配布ルール](docs/distribution-policy.md)と[検証内容](docs/verification.md)を参照してください。

## Hermes Desktop Light

公式Hermes DesktopのWindows channelを追従する、unofficial remote-onlyのLightパッケージです。

| パッケージ | 追従元 | 配布物の用意 |
| --- | --- | --- |
| `hermes-desktop-light` | 公式Desktop Windows **stable** | 公式stableのexact sourceからLightをビルド |
| `hermes-desktop-light-canary` | 公式Light Windows **canary** | 公式ビルドのLight x64 MSIXを展開し、Scoop用に再梱包（Electronの自前ビルドなし） |

stableは公式ソースからのビルド、canaryは公式ビルドMSIXの再梱包ですが、配布物はいずれも公式の署名付き配布物ではなくunsignedです。ローカルのPythonやagentは含まず、既存のHermes gatewayへ接続します。更新はScoopが行い、2つのパッケージは別のshortcut・manifestなので同時にインストールできます。

### 何を確認しているか

| 対象 | 確認内容 |
| --- | --- |
| 共通 | 公式feed・tag・配布物の対応とSHA256、ローカルagentが含まれないこと、MIT/第三者ライセンス通知、配布物の構成 |
| stable | exact sourceからのビルド、native起動確認、Scoopでの更新とremote gatewayの受入確認。すべて成功した場合だけ公開 |
| canary | 公式ビルドのLight x64 MSIXの取得とSHA256照合、Scoopが更新を所有する設定への切り替え、ライセンス通知、再梱包物の静的チェック。native起動やgateway受入は行わない |
| 公開後 | 汎用のBucket installで`scoop install`/uninstall、Autoupdate validationで更新URL・SHA256を確認 |

canaryは上流の公式ビルドであるLight x64 MSIXを土台にし、このbucketが加える再梱包部分だけを静的に確認します。そのため、再梱包後のアプリ起動やgateway接続は自動テストしていません。既知の限界は[Hermes Desktop Lightの検証](docs/hermes-desktop-light-verification.md)に記載しています。

## 🛠️ メンテナンス

manifestを追加・変更すると、マージ後にアプリ一覧へ反映されます。
一覧の生成範囲はコメントで囲まれた部分だけです。表は直接編集せず、manifestを変更してください。

ローカルでREADMEを生成・検証するにはPython 3を使います（追加パッケージ不要）。

```powershell
python scripts/update-readme.py
python scripts/update-readme.py --check
python -m unittest discover -s tests -p test_readme.py -v
```

manifestの仕様は[App Manifests](https://github.com/ScoopInstaller/Scoop/wiki/App-Manifests)を参照してください。
