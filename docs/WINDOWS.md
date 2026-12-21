# Windowsで計測する

Windows x64で推論、計測クライアント、公式採点器を動かします。参考実測のWindows構成はこの方法です。[Linux／NASを推論先にする場合](LINUX.md#linuxで推論しwindows側で計測する)も、採点には同じWindowsランタイムを使います。

## 準備

1. Python 3.10以降を用意し、[TruthBenchmark 1.3.3のWindows版](https://github.com/yunjingyu/TruthBenchmark/releases/tag/v1.3.3)で **Prepare from sources** を実行します。
2. 推論サーバーで対象モデルを1つ起動します。OpenAI互換のURLは `http://127.0.0.1:8080/v1` の形式です。以下のホスト、ポート、モデルIDは実際のサーバーに合わせます。
3. リポジトリのルートで、プロフィールのひな型をコピーします。推論サーバーの `os` は `Windows` とし、量子化、思考設定、推論エンジンの版、KV、ドラフター、キャッシュなどを実際の値に置き換えます。

```powershell
New-Item -ItemType Directory -Force private | Out-Null
Copy-Item profiles/example.json private/windows-profile.json
$baseUrl = 'http://127.0.0.1:8080/v1'
(Invoke-RestMethod "$baseUrl/models").data | Select-Object id
```

認証付きのサーバーでは、モデル一覧にもサーバーが要求する認証ヘッダーを使います。計測CLIは環境変数 `LOCAL_LLM_BENCH_API_KEY` を読みます。問題パックを自動検出できない場合は、`truth200.json.gz` と `grader/` があるフォルダーを `--truth-dir` で指定します。

## 試走と本計測

先頭1問で、応答のストリーミングと公式採点を確認します。本計測は同じ引数に `--resume` を付け、`--end 1` を外します。

```powershell
python bench.py run --base-url $baseUrl --model MODEL_ID --label "Windows - 構成A" --profile private/windows-profile.json --output results/windows-a.json --end 1
python bench.py run --base-url $baseUrl --model MODEL_ID --label "Windows - 構成A" --profile private/windows-profile.json --output results/windows-a.json --resume
```

別の構成を測るときは、モデルや設定を切り替え、別の表示名と出力先を使います。同じ設定を繰り返し計測する場合も、表示名に計測回を付けます。クライアントの標準は1問1回、逐次、temperature 1、top_p 0.95、max_tokens 32768です。 [比較条件と指標](PROTOCOL.md)

```powershell
python bench.py serve --results-dir results
```

[比較画面](http://127.0.0.1:8793/)に登録されます。複数ファイルを直接選ぶ方法や、従来のLocalLLMの結果の変換は [結果の取り込み](IMPORT.md)を参照してください。
