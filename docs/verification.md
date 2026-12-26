# 検証手順

この手順は、リポジトリのルートで実行する共通の入口である。ローカルで実行できない
Windows専用処理は、対応するGitHub Actionsの項目として記載する。このbucket自身が
ビルドし、または公式配布物を展開・再梱包して配布する場合の詳細な受入条件、公開ゲート、
実行済み・未確認の状態は、それぞれのアプリ固有文書を参照する。

## ローカル検証

### Pythonテスト

`tests/` のPythonテストを標準ライブラリの`unittest`で実行する。

```bash
python3 -m unittest discover -s tests -v
```

PowerShellテストは含まれない。個別アプリのテストがある場合も、この共通コマンドで
実行される。追加の前提条件や受入条件はアプリ固有文書に記載する。

### README生成

READMEのアプリ一覧は`scripts/update-readme.py`がマーカー間を生成する。差分を作らずに
確認するには次を実行する。

```bash
python3 scripts/update-readme.py --check
```

生成自体を確認する場合は`python3 scripts/update-readme.py`を実行した後、もう一度
`--check`を実行する。

### GitHub Actions構文（インストール済みの場合）

`actionlint`が利用できる場合だけ実行する。未インストールならこの項目をスキップする。

```bash
if command -v actionlint >/dev/null 2>&1; then
  actionlint
else
  echo 'actionlint is not installed; skipped'
fi
```

### 空白エラー

作業ツリーと`origin/main`との差分を確認する。

```bash
git diff --check
git diff --check origin/main...
```

### Windows専用テスト

次のPowerShell処理はScoop、PowerShell、7-Zipなどを必要とするため、通常はWindows
runner上のworkflowで実行する。

```powershell
.\tests\distribution-versions.ps1 -ScoopHome (scoop prefix scoop)
.\tests\autoupdate-regression.ps1 -ScoopHome (Resolve-Path .\scoop_core)
.\bin\test-autoupdate.ps1 -ScoopHome (Resolve-Path .\scoop_core)
.\bin\test.ps1
.\scripts\verify-bucket-install.ps1 -OutputDirectory .\artifacts\bucket-install
```

`bin/test.ps1`はPesterとBuildHelpersを要求し、リポジトリのPesterテストを実行する。
`Scoop-Bucket.Tests.ps1`はScoop側の`Import-Bucket-Tests.ps1`を読み込む。

`scripts/verify-bucket-install.ps1`は、`bucket/`のmanifestをScoopの一時ローカルbucketへ
コピーし、各アプリを実際にinstallして`scoop prefix`で導入結果を確認した後にuninstallする。
結果はアプリごとのログと`summary.json`・`summary.md`に出力する。`-App`で対象を限定でき、
`-SkipApp`で環境依存のアプリを除ける。

### 作業ブランチのbucketを併設する

特定ブランチのmanifestを実機で確認するときは、ブランチを切り替える代わりにbucketのaliasを
分ける。`scoop bucket add`はブランチを指定できないが、Scoopは`buckets`配下のディレクトリを
すべてbucketとして扱い、manifestを再帰的に探索する。そのため、作業ツリーへのjunctionを
置けば、同じリポジトリの別ブランチを別bucketとして併設できる。

```powershell
$repo = Join-Path $env:USERPROFILE 'src\scoop-bucket'
$branch = 'feat/my-change'
$work = Join-Path $env:USERPROFILE 'src\scoop-bucket-work'
git -C $repo worktree add $work $branch
New-Item -ItemType Junction `
    -Path (Join-Path $env:USERPROFILE 'scoop\buckets\takano536-work') `
    -Target $work
scoop install takano536-work/<app>
```

worktreeはgit管理下なので、`scoop update`はjunction経由でそのworktreeのチェックアウト中
ブランチをpullする。ブランチごとにworktreeとaliasを作れば、切り替えずに`takano536`（main）と
`takano536-work`（作業ブランチ）を同時に使える。

## CI/CDワークフロー

ここでは共通workflowの役割と入口だけを示す。bucket-built distributionや個別アプリの
build・smoke・公開条件は、該当アプリの契約に従う。

### CI ([../.github/workflows/ci.yml](../.github/workflows/ci.yml))

`main`/`master`へのpush、Pull Request、`workflow_dispatch`で起動する。信頼できる同一
リポジトリのmain上のworkflow完了を起点にした検証も、元runの条件を確認して実行する。
Windowsの`powershell`と`pwsh`のmatrixで、Scoop標準テストと、このbucketが定める
共通回帰テストをread-onlyで実行する。`tests/distribution-versions.ps1`は、該当する
bucket-built manifestが独自のversion比較順を持つ場合だけ、その版の比較順を確認する。通常の
上流配布物manifestに独自の改訂番号を要求するものではない。

### Autoupdate validation ([../.github/workflows/autoupdate.yml](../.github/workflows/autoupdate.yml))

`main`/`master`へのpush、Pull Request、`workflow_dispatch`、信頼できるworkflow完了、
UTC 06:43のdaily schedule（`43 6 * * *`）で起動する。Windows PowerShellで、一時fixture
を使ったcheckver/autoupdate回帰と、manifestのコピーに対するlive URL・hash・
`extract_dir`検証をread-onlyで行う。アプリのinstallやhookは実行しない。

### Bucket install ([../.github/workflows/bucket-install.yml](../.github/workflows/bucket-install.yml))

`bucket/**`、`scripts/verify-bucket-install.ps1`、このworkflowを変更したPull Request、
`bucket/**`を変更した`main`/`master`へのpush、`workflow_dispatch`で起動する。Windows runnerで
対象のmanifestを実際に`scoop install`し、`scoop prefix`で導入結果を確認してからuninstallする。
URL・hash・`extract_dir`・installerが実環境で通るかを確認するread-only検証であり、
manifestは変更しない。アプリごとのログと集計はActions Artifactsに残す。

Pull Requestとpushでは、その変更で追加・更新・renameされたmanifestだけを対象にする。
削除だけの変更はinstallする対象がないため、削除されたアプリ名をジョブサマリに残す。
`workflow_dispatch`は`scope`で`changed`と`all`を選べ、既定は`bucket/`全体。

### README ([../.github/workflows/readme.yml](../.github/workflows/readme.yml))

`bucket/**`、`README.md`、README生成スクリプト・テスト・workflowを変更したpush/PR、
`workflow_dispatch`、Excavatorのworkflow完了で検証を起動する。Pythonテスト、README
生成、`--check`を実行する。READMEの書き戻しはPull Requestでは行わず、条件を満たす
main上のpush・手動実行・workflow完了だけで行う。

### Excavator ([../.github/workflows/excavator.yml](../.github/workflows/excavator.yml))

手動実行と、UTCの4時間ごとのcron（`20 */4 * * *`）で起動する。Windows runnerで
Scoopの自動更新処理を実行し、必要な書き戻し権限を持つ。
### bucket-built distribution

bucket-built distributionのbuild、smoke、受入条件、公開ゲート、成果物対応、実行済み・
未確認事項は各アプリ固有の検証文書にまとめる。この共通手順では、個別アプリのトリガーや
一時的な検証状態を重複して記載しない。

### その他の自動化

- [Pull Requests](../.github/workflows/pull_request.yml): Pull Requestのopenedと、
  `/verify`を含むissue commentのcreatedを受け、WindowsでScoopのGitHub Actionを実行する。
- [Issues](../.github/workflows/issues.yml): issueのopenedまたは`verify` label付きlabeledを
  受け、WindowsでScoopのGitHub Actionを実行する。

## CIで検証される範囲

| 項目 | workflow | 条件・内容 |
| --- | --- | --- |
| Scoopのmanifestテスト | CI | WindowsのPowerShell / pwsh matrixでPesterを実行する。 |
| bucket-built distributionの更新順 | CI | 該当アプリの契約が定める版形式だけを`Compare-Version`で確認する。 |
| autoupdate回帰 | Autoupdate validation | 一時fixtureでPowerShellの回帰ケースを実行する。 |
| live autoupdate | Autoupdate validation | 実URLを取得し、hashと`extract_dir`を確認する。 |
| `scoop install`による実install | Bucket install | PR・pushでは変更されたmanifest、手動では`scope`に従い対象を`bucket/`から選び、Windows runnerで`scoop install`して結果を確認する。 |
| READMEテスト・生成 | README | Python unittest、生成、`--check`を実行する。 |
| アプリ固有のbuild・受入・公開 | 各アプリのworkflow | アプリ固有文書の契約とゲートに従う。 |

## PRマージ前後の扱い

Pull Requestでは、変更されたpathに対応するread-only検証workflowを実行する。README生成や
自動更新の書き戻しなど、write権限を持つjobはPull Requestでは実行しない。このbucket自身が
ビルドし、または公式配布物を展開・再梱包して配布する場合は、受入条件、公開ゲート、
成果物と上流commitの対応、未確認事項をアプリ固有文書に記録する。

Windows上のScoop実インストール、実Release公開、外部サービス接続、認証移行などは、
共通のローカル手順やPull Requestだけでは検証済みとしない。実行範囲と阻害条件を各
アプリの文書に明記する。

## 関連リンク

- [配布ルール](distribution-policy.md)
- [AGENTS.md](../AGENTS.md)
