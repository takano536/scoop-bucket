# 配布物のルール

このbucketは、stableの配布物を上流の公式配布元からビルドして同じリポジトリのGitHub Releasesで配布し、canaryは公式のLight x64 MSIXをmanifestから直接参照します。対象は`hermes-desktop-light`と`hermes-desktop-light-canary`です。

## 配布元

- 公式channelのfeedと配布物だけを使い、公開されたtag・commit・パッケージの対応を確認する
- 公式の配布物と一致しない場合や、main・draft・未公開ビルドしかない場合は公開しない
- stableとcanaryは別パッケージとして扱い、追従するchannelと用意方法を混ぜない
- canaryは公式MSIXのimmutableなURLとSHA256をmanifestに固定し、bucket独自の配布物を置かない

## Release

- Releaseタグとassetはimmutableとし、同じ版のassetを上書きしない
- stableの配布ZIPはGitにcommitせず、manifestはRelease assetのURLとSHA256を固定して指す
- 過去のReleaseとZIPは削除・変更せず保持する
- stableの各Releaseには`provenance.json`、MITライセンス、第三者ライセンス通知、非公式・unsignedである旨を同梱する
- Release本文は利用者向けに、追従channel、インストール・更新方法、非公式であること、SHA256を示す

## 公開前の確認

共通として、公式配布元との対応、配布物のSHA256を確認します。

- stable: exact sourceからのビルド、配布物の構成、ローカルagentが含まれないこと、MIT/第三者ライセンス通知、native起動確認、Scoopでの更新とremote gatewayの受入確認を行う
- canary: manifestが公式feed・tagのLight x64 MSIXのURLとSHA256を直接指すこと、Scoopで展開・更新できる構成であることを静的に確認する。インストール時にローカルagentが含まれないこととScoopが更新を扱う設定への切り替えを確認し、条件を満たさない場合は失敗する。native起動やgateway受入は行わない
- canaryのライセンス類は、公式MSIXに含まれるものを変更せず使用する

公開前の確認がすべて成功した場合だけ配布物を公開し、manifestとアプリ一覧を更新します。stableはReleaseを作成し、canaryはmanifestだけを更新します。失敗・skip時は現在のmanifestを変更せず、同じ上流版をやり直す場合も公開済みassetを再利用または上書きしません。canaryのインストール時確認は公開後のBucket installで実行します。

## 公開後

公開後のmanifestも、汎用のBucket installで実際に`scoop install`/uninstallできること、Autoupdate validationで更新URLとSHA256が正しいことを確認します。

## 利用者向けの注意

- このbucketのHermes Desktop Lightは公式Hermes Desktopの配布チャネルではありません
- stableはbucketがビルドしたunsigned配布物、canaryは公式ビルドのMSIXを土台にしたunsignedパッケージです
- ローカルのPythonやagentは含まず、既存のHermes gatewayへ接続して使います
- 更新はScoopの`scoop update <アプリ名>`で行います
