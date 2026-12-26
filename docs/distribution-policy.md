# 配布物のルール

[この変更の実行済み検証と未確認事項](distribution-validation.md)

この文書は、このbucket自身が上流ソースからビルドし、または公式のLight MSIXを展開・
再梱包してGitHub Releasesへ配布するbucket-built distributionに適用する。
`bucket/UDEVGothic-NF.json`のように上流が公開したバイナリを参照する通常のScoop
manifestには、この文書の公開ゲート・
provenance・ライセンス/著作権/第三者通知ゲートを一律には適用しない。通常のmanifestは
上流のversion、checkver、autoupdate、ライセンス表示に従う。

## 名前と正本

- アプリごとにReleaseタグを`<app>/<version>`とする。versionはcanaryではcanonical
  claim/build tagを正規化したidentity、stableでは公式Desktopのbuild tag
  （`rc.<N>-v<X.Y.Z>`）のSemVerと試行番号をScoopの比較順に並べ替えた
  `v<X.Y.Z>-rc.<N>`（下記「Scoop version」参照）で、`v`プレフィックスはversion自身が
  担うためタグ側で追加しない。
- Scoop versionとZIP名は同じversionを使う。bucket独自の改訂番号は付けない。
- 上流タグ・commitと配布版を区別する。Scoop versionは上流のclaim/build tagから
  導出するが、上流に存在しないタグを要求しない。
- 公開済みアセットは上書きしない。同じ上流版のまま配布内容を変える場合も、既存の
  版のタグ・assetを再利用せず新しい上流版を待つ。過去のZIP・provenance・版固定manifestは
  保持する。
- 各配布版の正本はそのReleaseのアセット。最新版の案内は`main`のアプリ別manifestで
  あり、リポジトリ全体のLatest Releaseは使用しない。
- ZIPはGitにcommitしない。Actions Artifactsは一時検証用で、Scoopの配布URLには使用
  しない。

## 上流版とアプリ固有契約

- ビルド前に、対象アプリの契約で定めた上流tag/commit、version形式、source/build条件、
  claimまたはadmission条件、外部サービスなどの実行条件を確認する。これらを他の
  アプリへ推測で適用しない。
- `hermes-desktop-light.py`は、upstream canaryのcanonical claim/build tag
  （`canary.<YYYYMMDD>T<HHMMSS>Z-v<X.Y.Z>`）を、Scoop versionのidentityである
  `v<X.Y.Z>+canary.<YYYYMMDD>T<HHMMSS>Z`へ正規化してから
  `scripts/distribution.py`のHermes Desktop Light helperへ渡す。旧形式のupstream tagも
  移行期間は解決対象に残す。helperはこのcanary identityとstableの公式build tag
  （`rc.<N>-v<X.Y.Z>`）を受け取り、canaryはidentityそのまま、stableはSemVerを先に
  した`v<X.Y.Z>-rc.<N>`を生成する。改訂番号は付けない。旧bucket改訂番号付き形式
  （`<official-tag>-r<N>`）と旧product version形式（`2026.6864.2132.0-r1`、
  `<desktop>-alpha.dev.1-r1`、`0.0.0-alpha.dev.1-r1`）も既存Release/pointerと移行比較の
  ためだけに比較でき、通常のScoop更新で新形式へ進める。他のアプリ・未知のtag形式を
  推測でこのhelperへ渡さない。

## 複数アプリ

`<app-a>/<version>`と`<app-b>/<version>`は別Releaseとして共存する。
各アプリは固有のビルド、ライセンス検査、受け入れ検証、公開ゲートを持ち、共通ルールは
それらの契約を置き換えない。

公開用workflowのconcurrencyはアプリ単位にする。`main`への書き戻しは最新`main`から
生成し、競合したら再試行する。force-pushしない。他アプリのmanifestを変更しない。
各アプリのcheckverは公開URL・SHA256検証後に書き戻された自身のmain manifestを参照する。
APIのRelease一覧のページ数・他アプリの公開順・未公開上流版には依存しない。

## Hermes Desktop LightのDesktop-release policy

Hermes Desktop Lightは、upstreamのGitHub `main` commitを追従する配布ではない。公式Desktop
channelごとに1パッケージを配布し、それぞれが対応する公式R2 AppInstaller feedを
Desktop-release detectorとして読む。

| パッケージ | feed |
| --- | --- |
| `hermes-desktop-light` | `https://hermes-assets.nousresearch.com/releases/win32/stable/stable.appinstaller` |
| `hermes-desktop-light-canary` | `https://hermes-assets.nousresearch.com/releases/win32/light/canary/canary.appinstaller` |

どちらもunofficial Lightパッケージ（ローカルのPython/agentを含まない）で、異なるのは
追従するupstream channelと用意方法である。stableはexact sourceからLightをビルドし、
canaryは公式Light x64 MSIXを展開して再梱包する。Release/tagは`hermes-desktop-light/`の
名前空間を共有し、version形式がchannelを表す。manifest file、pointer、shortcut名は
パッケージごとに分かれ、2つを同時にインストールできる。shortcutは
`<Start Menu>\Programs\Scoop Apps\<label>.lnk`へアプリ別フォルダなしで作られるため、
ラベルは stable=`Hermes Desktop Light (Unofficial)`、canary=
`Hermes Desktop Light Canary (Unofficial)`と必ず分ける。

feedの`MainBundle/@Version`とMSIX URLが同じ4要素product versionであることを確認し、
Windows packageのHEAD size/ETagを検証して、feedのETag/Last-Modifiedを記録する。
commit-onlyの`releases/commit/<sha>/`成果物、
agent-only GitHub Release、通常のmain進行、draftだけのタグ、同じfeedの再観測はDesktop
releaseではない。

channelごとにimmutableなbuild tagの求め方が違う。canary feedは公式Lightのmutableな
channelディレクトリから配信されるため、feed versionのcanary timestamp（例:
`26.1009.7.410`）をupstream tags APIでcanonicalな
`canary.20261009T070410Z-v0.21.6`または旧形式のtagのいずれかとして一意に検索する。
このcanonical tagを`hermes-desktop-light.py`がversion identity
`v0.21.6+canary.20261009T070410Z`へ正規化する。canary feedの`MainBundle/@Name`が
`NousResearch.HermesLightCanary`、MSIX URIが
`releases/win32/light/canary/HermesLight-<version>-win.msixbundle`であることを確認する。
R2のimmutableな`releases/tag/<tag>/handoff-light-windows-universal.json`はfeed bundle
だけを、`handoff-light-win32-x64.json`はx64 MSIXと`light-metadata-windows-x64.json`だけ
を列挙することを必須とし、サイズ・SHA256・metadataのcommit/tag/identity/publisher/
version/archをfeedと完全commitへ結び付ける。bucketが展開して使う実体はbundleではなく
x64 MSIXであり、x64 MSIXのreceiptを検証してそのURL/SHA256を記録する。

stable feedはMSIX URIが`releases/tag/<build tag>/HermesBundled-<version>-win.msixbundle`
を直接指すため、そのbuild tagを正本とする。stable build tag（`rc.<N>-vX.Y.Z`または
`vX.Y.Z`）と、そこから導くrelease tag（`vX.Y.Z`）はどちらもannotated tagとして同じ
完全commitへ解決することを必須とする。R2のimmutable
`releases/tag/<tag>/handoff-windows-universal.json`、`metadata-windows-x64.json`、
tag archive packageを読み、feedのversion/sizeとcommit、package identity
`NousResearch.HermesBundled`を突き合わせる。いずれかを一意に結び付けられない
API/metadataエラーは、unsupportedとは別の失敗（non-zero）である。stableのbuild tagは
upstreamのrelease claim ref（`rc.<N>-vX.Y.Z`）そのものであり、managed builderはclaim tagと
そのannotated tag objectを`RELEASE_CLAIM_TAG`/`RELEASE_CLAIM_OBJECT`として要求する。
そのためbuildはrelease tag（`vX.Y.Z`）を`--tag`に、claim tag/objectを環境変数に渡し、
bucket側でclaim refがadmitted tag objectへ解決することを確認する。claim refを持たない
archive tagは失敗させる。stableのhandoffはsideload bundle、Store提出用bundle、
per-architecture bundle、AutoUpdate manifestを持ち得るが、配布対象はuniversalな
sideload bundleだけであり、それを一意に選べないreceiptや未知のartifactを含むreceiptは
失敗とする。公式配布源URL、Desktop channel/version、build tag、
upstream commit、配布対象packageのURL/SHA256、feed ETag/Last-Modified、条件fingerprint、
license digest、bucket-side build commitを`provenance.json`へ記録し、公開Release本文にも
配布源URL、channel、build tag、commit、package/Light ZIPのSHA256を示す。

Desktop sourceが`apps/desktop/product-identity.cjs`のLight identityとmanaged builderの
Light contractを持つかは、Desktop-release detectionの後にexact commitで判定する。
対応しないsourceは理由付き`unsupported` skip（exit 0）とし、current manifestを変更せず、
mainへフォールバックしない。API障害、tag ambiguity、handoff不整合は必ず失敗させる。
upstream sourceのchannelと、bucketが配布する**unofficial Light build**であることは
別の属性である。

Scoop versionは、canaryではupstreamのcanonical claim/build tagを
`hermes-desktop-light.py`が`v<X.Y.Z>+canary.<YYYYMMDD>T<HHMMSS>Z` identityへ
正規化した値（旧形式のupstream tagはそのidentityをそのまま使用）、stableでは公式
Desktopのbuild tag（`rc.<N>-v<X.Y.Z>`）のSemVerと試行番号をScoopの比較順に
並べ替えた`v<X.Y.Z>-rc.<N>`を使う。改訂番号は付けない。canaryは
`v<X.Y.Z>+canary.<YYYYMMDD>T<HHMMSS>Z`（例
`v0.22.5+canary.20261023T070057Z`）、stableは`v<X.Y.Z>-rc.<N>`（例
`v0.22.0-rc.3`）。旧bucket改訂番号付き形式（`<official-tag>-r<N>`）と旧product version
形式（`<desktop-version>-r<N>`、`<desktop-version>-alpha.dev.1-r<N>`、
`0.0.0-alpha.dev.1-r1`）は既存Release/pointerの解決と移行比較のためだけに許容し、
いずれも新形式より小さいため、通常のScoop更新で新形式へ進める。同じpublished Desktop
buildと同じbuild conditionsの再実行は同じversion/tag/assetsを再利用してno-opにする。
build conditionsが変わった場合は同じversionを再配布できないため、新しい上流Desktop
releaseを待つ。canaryとstableは別のパッケージであり、互いの大小は順序の根拠にしない。
公開済みassetは上書きしない。

canaryのWindows buildは上流Electronをコンパイルせず、公式feedが指すx64 MSIXを
immutable handoffのSHA256で検証して展開し、`app/`をScoop payloadとして再梱包する。
Scoopが更新を所有するため、`resources/install-stamp.json`とElectron main chunkへ
コンパイル済みの`updateMechanism`を`app-installer`から`external`へ書き換える
（他フィールドとチャンクのバイト長は維持し、receipt/metadataとruntimeを一致させる）。
stableは従来どおりexact sourceからLightをビルドする。どちらの成果物もbucketの
unofficial unsigned ZIPであり、公式MSIXそのものではない。

保持する条件は既存と同じである。exact upstream package/source、Light payload、MIT license、
third-party notices、native launch/remote gateway acceptance、artifactと公開URLのSHA256
検証を行う。上流`LICENSE`はexact commitの本文が、レビュー済みのMIT本文と既知の追記notice
の完全一致であることを検証する。GitHubのlicense classifierが追記noticeで`NOASSERTION`を
返しても、本文がレビュー済みなら受け入れる。未レビューの追記やMIT本文の変更はfail closedとし、
メンテナの確認を要求する。
Windows buildは`product-identity.cjs`から実行ファイル名を解決し、channel固有の
identity（stable=`Hermes Light.exe`、canary=`hermes-light-canary.exe`）と一致しない場合は
失敗する。失敗・unsupported skipでは現在のinstallable versionを保持する。
Releaseはchannel由来のunofficial prereleaseとして別tagに作成し、既存Release/past versionを
変更しない。公開gateは既存の`HERMES_DESKTOP_LIGHT_DEV_RELEASE_ENABLED`で制御し、このポリシー
では設定値を変更しない。

checkver/autoupdateはパッケージが実際に公開したLight versionのpointer
（stable=`metadata/hermes-desktop-light-stable-release.json`、
canary=`metadata/hermes-desktop-light-release.json`。canaryは分割前の名前を
公開済みmanifestのcheckver互換のため維持する）とimmutable Release URL/SHA256を参照する。
公開前のbuild/acceptanceと公開/writebackは分離し、公開後にのみmain manifestとREADMEを
更新する。

## 公開と過去版

read-onlyのビルド・検証と、上流コードを実行しない公開ジョブを分離する。
DraftにZIP・provenance・その版の`<app>.json`を揃え、公開後の実URLからZIPのSHA256を
確認してから最新版manifestとREADMEを更新する。
失敗時は最後の正常なmanifestを維持する。公開済みReleaseへの再実行は既存の検証済み
バイト列を再利用する。
過去版ZIPはReleaseから直接ダウンロードできる。添付manifestはURLとSHA256を固定するが、
checkverは最新版の案内を参照する。Scoopでの過去版導入・固定・ダウングレードは別途
実Windows検証が必要で、今回完了とは扱わない。
重大な安全上・権利上の問題では配布停止を優先する。通常の保持方針は危険な成果物を
永久に配布する約束ではない。

## 公開前の条件

対象tagと同梱物のライセンス・著作権表示・第三者通知、名称と非公式配布表示を確認する。
各アプリのWindows実行・必要ランタイム・更新移行・外部サービス接続などの条件を、
アプリ固有の契約に従って検証する。
Hermes Desktop Lightのgateway接続・認証移行などの既存阻害条件は、このルール変更で解消したとは扱わない。
マージ・公開有効化・実Release作成は別途承認する。
