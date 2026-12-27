# Hermes Desktop Light 検証

Hermes Desktop Lightは、公式Hermes DesktopのWindows channelを追従するunofficial remote-onlyパッケージです。

## 確認していること

- 共通: 公式feed・tag・配布物の対応、配布物のSHA256
- stable: ソースからのビルド、ライセンス通知、ローカルagent不在、native起動、Scoop更新、remote gateway接続。受入確認の成功証拠がない場合は公開しない
- canary: manifestが公式Light x64 MSIXのURL・SHA256を直接指すこと、Scoopで展開・更新できる構成。native起動やgateway受入は行わない
- 公開後: Windowsで実際に`scoop install`/uninstallできること、更新URL・SHA256・展開先が正しいこと

## 使い方と注意

- 更新は `scoop update <アプリ名>` で行う
- 公式の配布チャネルではなく、unsigned
- ローカルのPythonやagentは含まず、既存のHermes gatewayへ接続する
- canaryは公式MSIXのライセンス類をそのまま使用する

## 既知の限界

- canaryはnative起動やgateway接続を自動テストしない
- canaryのインストール時の確認は公開後のインストール確認で実行し、公開前のmanifest検証だけでは実行時の挙動を保証しない
- canaryはアプリ内更新UIではなくScoopで更新する
- stableの起動・gateway受入はWindows CI上のみで確認しており、すべての端末環境を保証しない
- 上流の将来の変更、配布元の障害、未公開の変更を事前に保証しない
