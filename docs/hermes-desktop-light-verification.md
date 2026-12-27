# Hermes Desktop Light 検証

Hermes Desktop Lightは、公式Hermes DesktopのWindows channelを追従するunofficial remote-onlyパッケージです。

| パッケージ | 追従元 | 用意方法 |
| --- | --- | --- |
| `hermes-desktop-light` | 公式Desktop Windows stable | exact sourceからLightをビルド |
| `hermes-desktop-light-canary` | 公式Light Windows canary | 公式ビルドのLight x64 MSIXを展開してScoop用に再梱包 |

## 公開前の確認

共通で、公式feed・tag・配布物の対応、配布物のSHA256、ローカルagentが含まれないこと、MIT/第三者ライセンス通知、配布物の構成を確認します。

- stable: sourceからLightをビルドし、native起動確認、Scoopでの更新、remote gatewayの受入確認まで行う。受入確認の成功証拠がない場合は公開しない
- canary: 公式ビルドのLight x64 MSIXを取得してSHA256を照合し、Scoopが更新を所有する設定へ切り替えて再梱包する。再梱包物の構成・設定・ライセンス通知を静的に確認し、native起動やgateway受入は行わない

どちらのchannelも、公開前の確認がすべて成功した場合だけimmutableなReleaseとmanifestを作成します。失敗・skip時は現在の配布版を変更しません。

## 公開後

- 汎用のBucket installで、公開されたmanifestをWindows上で実際に`scoop install`し、導入結果を確認してuninstallする
- Autoupdate validationで、`checkver`/`autoupdate`が次の版のURLとSHA256を正しく扱えるか確認する

## 既知の限界

- canaryは上流の公式ビルドであるMSIXを土台にする。このbucketが加える再梱包の差分は静的に確認するが、再梱包後のアプリ起動やgateway接続は自動テストしない
- canaryのアプリ内更新UIではなく、Scoopによる更新経路を配布物の更新方法として扱う
- stableの起動・gateway受入はWindowsのCI上でのみ確認しており、すべての端末環境を保証するものではない
- 上流の将来の変更、配布元の障害、未公開の変更を事前に保証するものではない
