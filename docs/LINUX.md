# Linuxで計測する

| 構成 | 推論 | 計測・採点 | 今回の検証状況 |
|---|---|---|---|
| 別PC構成 | Linux／NAS | Windowsの公式採点器 | NASの参考実測に使用 |
| Linux単体 | Linux | Linux向け実行アダプター | **作者の今回の計測では未使用。全200問の完走と対Windowsの採点一致は未検証** |

## Linuxで推論しWindows側で計測する

LinuxでOpenAI互換サーバーを起動し、Windows側に[公式パックと採点器](WINDOWS.md#準備)を準備します。例はLinuxサーバーがローカルの `127.0.0.1:8080` で待ち受ける場合です。認証が必要なら通常使っている方法でモデルIDを確認します。

```bash
# Linuxで確認
curl --fail --silent --show-error http://127.0.0.1:8080/v1/models
```

管理下のサーバーにSSHで接続できる場合は、Windowsのターミナルでポートを転送できます。制御済みのLANから直接接続する場合は、以下の `$baseUrl` にそのAPIのURLを指定します。

```powershell
# Windowsのターミナル。トンネルを計測終了まで開いておく
ssh -N -L 127.0.0.1:18080:127.0.0.1:8080 USER@LINUX_HOST
```

```powershell
# 別のWindowsターミナル
$baseUrl = 'http://127.0.0.1:18080/v1'
New-Item -ItemType Directory -Force private | Out-Null
Copy-Item profiles/example.json private/nas-profile.json
# private/nas-profile.json の os を Linux に変更し、Linuxサーバーの構成を記入
python bench.py run --base-url $baseUrl --model MODEL_ID --label "Linux NAS - 構成A" --profile private/nas-profile.json --output results/nas-a.json --end 1
python bench.py run --base-url $baseUrl --model MODEL_ID --label "Linux NAS - 構成A" --profile private/nas-profile.json --output results/nas-a.json --resume
```

結果JSONの作成先はWindowsです。[結果の取り込み](IMPORT.md)に従い、WindowsとLinuxの計測結果を同じ画面で開けます。TTFTと実効速度にはクライアントからの接続経路が影響するので、比較報告には接続方式も記録します。

## Linux単体で計測する（未検証）

この手順はLinux x86_64向けです。Windowsを介さず、公式リリースと同じ版の問題パック、採点ロジック、CPython WASIゲスト、Wasmtimeを使う構成です。Linuxの子プロセスと制限には専用アダプターを使います。**作者の今回の計測はWindowsの公式採点器を使用しました。Linux単体のセットアップから全問採点までの実機試験と、同一回答によるWindowsとの一致試験は未実施です。**

1. glibc 2.26以降のLinux x86_64で、GitとCPython 3.13.17を用意します。例ではuvでバージョンを固定します。 [uvのPython準備手順](https://docs.astral.sh/uv/guides/install-python/)
2. リポジトリのルートでLinux向けの準備スクリプトを実行します。固定したTruthBenchmark 1.3.3のソース、元データ、採点ランタイムを取得し、問題パックの内容を照合します。既定の保存先はGit管理外の `private/linux-truth200/` です。準備にはインターネット接続が必要です。
3. Linux上でOpenAI互換サーバーを起動します。プロフィールを編集して先頭1問で動作を確認し、本計測へ進みます。

```bash
uv python install 3.13.17
uv run --no-project --python 3.13.17 python tools/prepare_linux.py
cp profiles/example.json private/linux-profile.json
# private/linux-profile.json の os を Linux に変更し、量子化・思考予算・KVなどを記入
python3 bench.py run --base-url http://127.0.0.1:8080/v1 --model MODEL_ID --label "Linux - 構成A" --profile private/linux-profile.json --output results/linux-a.json --end 1
python3 bench.py run --base-url http://127.0.0.1:8080/v1 --model MODEL_ID --label "Linux - 構成A" --profile private/linux-profile.json --output results/linux-a.json --resume
python3 bench.py serve --results-dir results
```

Linux向けの準備版は、問題データ、判定ルール、テスト入力、WASI側のメモリ・出力上限を固定しています。採点結果の比較には、同じ問題に対する**同じ最終回答**を両環境で使う必要があります。タイムアウト境界や実行環境差を含めた一致はまだ確認していません。各結果のプロフィールに採点ランタイムが記録されます。 [元の採点器ソース](https://github.com/yunjingyu/TruthBenchmark/tree/16de22460430601fcc7821d01cba828043f373a3/grader)

## Linuxで結果を表示する

取得済みJSONの表示だけなら、WASIや公式問題パックは不要です。Python 3.10以降で `python3 bench.py serve --results-dir results` を実行します。別のPCから見るときは、JSONを手元へコピーしてビューワーで開けます。 [結果の取り込み](IMPORT.md)
