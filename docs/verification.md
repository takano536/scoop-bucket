# 検証内容

このリポジトリで自動実行している確認の概要です。ここでは「何を確認するか」を書き、実装手順は記載しません。

## 通常の変更

- manifestの形式・命名・バージョン比較・`checkver`/`autoupdate`の回帰テスト
- PRや`main`の変更で追加・更新されたmanifestについて、Windows上で実際に`scoop install`し、導入結果を確認してuninstall
- `checkver`/`autoupdate`が次の版のURLとSHA256を取得でき、現在のmanifestと一致するか
- アプリ一覧がmanifestから生成した結果と一致しているか

Autoupdate validationはインストールを行わず、ダウンロードした配布物のURL・SHA256・必要に応じて展開先を確認します。アプリのGUI操作やインストール後にだけ働くhookの動作は保証しません。

## Hermes Desktop Light

| 対象 | 公開前 | 公開後 |
| --- | --- | --- |
| 共通 | 公式feed・tag・配布物の対応とSHA256 | 汎用Bucket installによる`scoop install`/uninstall、Autoupdate validationによる更新URL・SHA256・展開先の確認 |
| stable | exact sourceからのビルド、配布物の構成、ローカルagentが含まれないこと、MIT/第三者ライセンス通知、native起動確認、Scoopでの更新とremote gatewayの受入確認 | 上記の共通確認 |
| canary | manifestが公式Light x64 MSIXのURLとSHA256を直接指すこと、Scoopで展開・更新できる構成であることの静的確認 | 上記の共通確認。インストール時にローカルagentが含まれないこととScoopが更新を扱う設定への切り替えも確認 |

stableは公開前にnative起動とgateway受入の証拠が必要です。canaryは公式ビルドのMSIXをそのまま土台にし、ライセンス類も公式MSIXの内容を変更せず使用します。canaryのnative起動やgateway受入は行いません。

## 失敗時と公開後

- 公開前の確認に失敗した場合、または対象外と判断した場合は、現在の配布版を変更しない
- stableの公開済みRelease assetは上書きせず、同じ版の再実行では既存の公開物を再利用する
- 公開後の検証は、実際に公開された`main`のmanifestを対象に行う

## 既知の限界

- canaryのアプリ起動・gateway接続は自動テストしていない
- canaryのインストール時の設定切り替えは、公開後のBucket installで確認する。公開前のmanifest検証だけでは実行時の挙動を保証しない
- stableの起動・gateway受入はWindowsのCI上でのみ確認しており、すべての端末環境を保証するものではない
- 上流の将来の変更、配布元の障害、未公開の変更を事前に保証するものではない
