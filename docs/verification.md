# 検証内容

更新のたびに、次の点を自動で確認しています。

- manifestの形式・命名・バージョン比較・自動更新の回帰テスト
- 追加・変更されたmanifestをWindowsで実際に`scoop install`/uninstallできるか
- 次の版のURLとSHA256、展開先を正しく取得できるか
- アプリ一覧がmanifestから生成した結果と一致しているか

Hermes Desktop Lightの固有の確認内容は[個別の検証](hermes-desktop-light-verification.md)を参照してください。

インストールを伴わない更新確認では、アプリのGUI操作やインストール後にだけ働く処理までは保証しません。
