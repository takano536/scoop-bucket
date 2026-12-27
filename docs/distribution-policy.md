# 配布物のルール

このbucketは、上流の公式配布物からビルドし、または公式配布物を再梱包したアプリを、同じリポジトリのGitHub Releasesで配布します。対象は`hermes-desktop-light`と`hermes-desktop-light-canary`です。

## 配布元

- 公式channelのfeedと配布物だけを使い、公開されたtag・commit・パッケージの対応を確認する
- 公式の配布物と一致しない場合や、main・draft・未公開ビルドしかない場合は公開しない
- stableとcanaryは別パッケージとして扱い、追従するchannelと用意方法を混ぜない

## Release

- Releaseタグとassetはimmutableとし、同じ版のassetを上書きしない
- 配布ZIPはGitにcommitせず、manifestはRelease assetのURLとSHA256を固定して指す
- 過去のReleaseとZIPは削除・変更せず保持する
- 各Releaseには`provenance.json`、MITライセンス、第三者ライセンス通知、非公式・unsignedである旨を同梱する
- Release本文は利用者向けに、追従channel、インストール・更新方法、非公式であること、SHA256を示す

## 公開前の確認

共通として、公式配布元との対応、配布物のSHA256、ローカルagentが含まれないこと、ライセンス通知、配布物の構成を確認します。

- stable: exact sourceからのビルド、native起動確認、Scoopでの更新とremote gatewayの受入確認を行う
- canary: 公式ビルドのLight x64 MSIXの取得とSHA256照合、Scoopが更新を所有する設定への切り替え、ライセンス通知、再梱包物の静的チェックを行う。native起動やgateway受入は行わない

公開に必要な確認がすべて成功した場合だけReleaseを作成し、manifestとアプリ一覧を更新します。失敗・skip時は現在のmanifestを変更せず、同じ上流版をやり直す場合も公開済みassetを再利用または上書きしません。

## 公開後

公開後のmanifestも、汎用のBucket installで実際に`scoop install`/uninstallできること、Autoupdate validationで更新URLとSHA256が正しいことを確認します。

## 利用者向けの注意

- このbucketのHermes Desktop Lightは公式Hermes DesktopのReleaseではありません
- 配布物はunsignedで、公式の署名・配布チャネルとは別物です
- ローカルのPythonやagentは含まず、既存のHermes gatewayへ接続して使います
- 更新はScoopの`scoop update <アプリ名>`で行います
