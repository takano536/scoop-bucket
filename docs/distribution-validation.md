# bucket-built distributionの検証記録

この文書は、このbucket自身がビルドし、または公式配布物を展開・再梱包して配布する
アプリに共通する検証記録の形式と確認範囲を定める。通常の上流バイナリ参照manifestには、
bucket-built distribution向けの公開・成果物ゲートを適用しない。実行結果、上流commit、artifact、未確認
事項はアプリ固有の契約文書に記録し、この文書ではアプリのversion形式やstable/
admission条件を決めない。

## 共通の検証範囲

bucket-built distributionを変更する場合、アプリ固有の契約に従って次を確認する。

| 検証 | 記録する内容 |
| --- | --- |
| Python・静的回帰テスト | 実行したコマンド、件数、結果、対象アプリ固有の契約テスト |
| manifest・version | `<app>.json`のURL、SHA256、version、更新順、downgrade拒否 |
| Windows build/再梱包・受入 | 実行したworkflow/run、上流commit、起動・更新・runtime結果 |
| 公開安全性 | read-only検証、Draft/Releaseのimmutable扱い、公開URLの再検証 |
| README・main書き戻し | 書き戻しを行った場合のcommitとreadback、行わない場合の理由 |

Hermes Desktop Light resolves upstream canary claim/build tags in either the canonical
`canary.<YYYYMMDD>T<HHMMSS>Z-v<X.Y.Z>` or legacy
`v<X.Y.Z>+canary.<YYYYMMDD>T<HHMMSS>Z` form. Before deriving the Scoop version,
`hermes-desktop-light.py` normalizes the canonical form to the legacy version identity;
the `scripts/distribution.py` helper receives that identity. Scoop versions carry no
bucket revision suffix: canary stays
`v<X.Y.Z>+canary.<YYYYMMDD>T<HHMMSS>Z`, while stable reorders the official
`rc.<N>-v<X.Y.Z>` build tag into `v<X.Y.Z>-rc.<N>` so Scoop's Compare-Version compares
SemVer before the attempt number. Revisioned official-tag versions (`<official-tag>-r<N>`)
and the legacy product-version forms (`<desktop-version>-r<N>`,
`<desktop-version>-alpha.dev.1-r<N>`, `0.0.0-alpha.dev.1-r1`) remain recognized only so
existing Releases/pointers resolve and normal Scoop update ordering can move to the new
format. Other applications keep their own version parser and comparison tests.

## 成果物と上流commitの対応

アプリ固有文書には、少なくとも次を対応付けて記録する。

- 上流repository、tag/commit、アプリ固有のstable/admission判定結果。
- artifactまたはRelease assetの名前、サイズ、SHA256、provenance。
- `<app>.json`のversion、ダウンロードURL、hashと、上記assetが同じbytesである証拠。
- Actions artifactは一時検証用であり、Scoopの恒久的な配布先ではないこと。

## 未確認事項と阻害条件

PRのread-only CI成功だけでは、実Release公開、Windows上のScoop install/update、
外部サービス接続、認証移行、公開後のmain書き戻しを検証済みとしない。アプリ固有の
契約で未確認の項目、skipと失敗の区別、公開を停止する条件を、その文書に明記する。
公開ゲートを有効化していない場合は、その事実と実行しなかったpublish操作を記録する。
