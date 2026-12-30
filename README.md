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
| [hermes-desktop-light](bucket/hermes-desktop-light.json) | v1.1.2-rc.1 | Hermes Desktop Light unofficial remote-only build from an official Hermes Desktop stable | [github.com/NousResearch/hermes-agent](https://github.com/NousResearch/hermes-agent) |
| [hermes-desktop-light-canary](bucket/hermes-desktop-light-canary.json) | v1.1.2+canary.20261230T064714Z | Hermes Desktop Light unofficial remote-only package from the official Hermes Desktop canary MSIX | [github.com/NousResearch/hermes-agent](https://github.com/NousResearch/hermes-agent) |
| [meltype](bucket/meltype.json) | 1.9.1 | Japanese input helper for Windows that types Japanese and English without toggling the input mode | [github.com/yksr-melt/Meltype](https://github.com/yksr-melt/Meltype) |
| [UDEVGothic-NF](bucket/UDEVGothic-NF.json) | 2.2.0 | UDEV Gothic with Nerd Fonts and ligatures (UDEVGothic35NFLG, half-width/full-width ratio 3:5). | [github.com/yuru7/udev-gothic](https://github.com/yuru7/udev-gothic) |

<!-- END GENERATED APPS -->

## ✅ 更新と確認

上流の更新を検出するとmanifestを自動更新します。追加・変更されたmanifestはWindowsで実際に`scoop install`/uninstallし、次の版のURLとSHA256、展開先が正しいかも確認します。

Hermes Desktop Lightは、公式Desktopの更新を確認し、stableはビルドと起動・gateway受入、canaryは公式MSIXを直接参照するmanifestの検証を行います。確認内容の詳細は[検証内容](docs/verification.md)、配布物の扱いは[配布ルール](docs/distribution-policy.md)にまとめています。

## Hermes Desktop Light

公式Hermes DesktopのWindows版をScoopで使うための非公式パッケージです。ローカルのPythonやagentは含まず、既存のHermes gatewayへ接続します。

| パッケージ | 特徴 |
| --- | --- |
| `hermes-desktop-light` | 公式stableからbucketでビルド。安定版向け |
| `hermes-desktop-light-canary` | 公式canaryのLight MSIXをそのまま使用。早めに試したい方向け |

- 公式の配布チャネルではなく、unsignedです
- 更新は `scoop update <アプリ名>`。アプリ内の更新UIではなくScoopで管理します
- 2つは別々にインストールでき、同時に使えます
- canaryのライセンス類は公式MSIXのものをそのまま使います

### 確認していること

- 公式の配布元とtag・配布物の対応、URL・SHA256
- stable: ソースからのビルド、ライセンス通知、起動、Scoop更新、gateway接続
- canary: manifestが公式MSIXのURL・SHA256を直接指すこと、Scoopで展開・更新できる構成。インストール時にローカルagentが含まれないことと、更新をScoop側で扱えることを確認
- 公開後: Windowsでの`scoop install`/uninstall、更新URL・SHA256・展開先の確認

canaryはnative起動やgateway接続の自動テストをしていません。確認内容と既知の限界は[Hermes Desktop Lightの検証](docs/hermes-desktop-light-verification.md)にまとめています。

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
