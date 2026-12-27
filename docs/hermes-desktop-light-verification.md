# Hermes Desktop Light 検証

Hermes Desktop Lightは、公式Hermes DesktopのWindows channelを追従するunofficial remote-onlyパッケージです。

| パッケージ | 追従元 | 用意方法 |
| --- | --- | --- |
| `hermes-desktop-light` | 公式Desktop Windows stable | exact sourceからLightをビルドし、Releaseで配布 |
| `hermes-desktop-light-canary` | 公式Light Windows canary | 公式ビルドのLight x64 MSIXをmanifestから直接参照 |

## 公開前の確認

共通で、公式feed・tag・配布物の対応、配布物のSHA256を確認します。

- stable: sourceからLightをビルドし、配布物の構成、ローカルagentが含まれないこと、MIT/第三者ライセンス通知、native起動確認、Scoopでの更新、remote gatewayの受入確認まで行う。受入確認の成功証拠がない場合は公開しない
- canary: manifestが公式feed・tagのLight x64 MSIXのURLとSHA256を直接指すこと、Scoopで展開・更新できる構成であることを静的に確認する。native起動やgateway受入は行わない

どちらのchannelも、公開前の確認がすべて成功した場合だけmanifestを更新します。stableはimmutableなReleaseも作成します。失敗・skip時は現在の配布版を変更しません。

## 公開後

- 汎用のBucket installで、公開されたmanifestをWindows上で実際に`scoop install`し、導入結果を確認してuninstallする
- canaryはインストール時に、ローカルagentが含まれないこととScoopが更新を扱う設定への切り替えを確認し、条件を満たさない場合は失敗する。この確認は公開後のBucket installで実行する
- Autoupdate validationで、`checkver`/`autoupdate`が次の版のURLとSHA256を正しく扱えるか確認する

## 既知の限界

- canaryは公式ビルドのMSIXをそのまま土台にし、ライセンス類も公式MSIXに含まれるものを変更せず使用する。canaryのアプリ起動やgateway接続は自動テストしない
- canaryのインストール時の設定切り替えは、公開後のBucket installで確認する。公開前のmanifest検証だけでは実行時の挙動を保証しない
- canaryのアプリ内更新UIではなく、Scoopによる更新経路を配布物の更新方法として扱う
- stableの起動・gateway受入はWindowsのCI上でのみ確認しており、すべての端末環境を保証するものではない
- 上流の将来の変更、配布元の障害、未公開の変更を事前に保証するものではない
