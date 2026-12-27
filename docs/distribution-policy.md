# 配布物のルール

このbucketは、stableの配布物を公式の配布元からビルドしてGitHub Releasesで配布し、canaryは公式のLight x64 MSIXをmanifestから直接参照します。

## 基本方針

- 公式の配布物だけを使い、公式channel・tag・配布物の対応とSHA256を確認する
- stableは同じ版のRelease assetを上書きせず、過去の配布物も保持する
- canaryは公式MSIXのimmutableなURLとSHA256をmanifestに固定し、bucketのReleaseは作らない
- canaryのライセンス類は、公式MSIXに含まれるものを変更せず使用する
- 公開前の確認に失敗した場合やskip時は、現在インストールできる版を変更しない

stableは公開前に、配布物の構成、MIT/第三者ライセンス通知、起動・Scoop更新・remote gateway接続まで確認します。canaryはmanifestの参照先とScoopで扱える構成を静的に確認し、native起動やgateway受入は行いません。

## 使い方

- このbucketのHermes Desktop Lightは公式Hermes Desktopの配布チャネルではありません
- stableはbucketがビルドしたunsigned配布物、canaryは公式ビルドのMSIXを土台にしたunsignedパッケージです
- ローカルのPythonやagentは含まず、既存のHermes gatewayへ接続します
- 更新は `scoop update <アプリ名>` で行います
