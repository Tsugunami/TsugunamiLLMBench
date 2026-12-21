# Tsugunami LLM Bench

ローカルLLMを、同じ200問で計測する比較ツールです。通過率とTG・プリフィル・TTFTに加え、完了時間とトークン効率を表示します。各構成の量子化と思考設定をモデル名の下に、詳細なパラメータをモデル名を押して開く画面に表示します。

## 結果を見る

Python 3.10以降で起動し、[比較画面](http://127.0.0.1:8793/)を開きます。参考実測を見るだけなら問題パックもモデルも不要です。

```powershell
python bench.py serve
```

[参考実測9構成](examples/README.md)には、Qwen3.8FN、Qwen4、Muse-Glimmerの速度・通過率・設定を掲載しています。比較画面では完走した記録を最大7構成選べます。再生は各問の実測時間の比率を維持し、ランキングは速度と通過数を切り替えられます。

## 計測する

1. Windowsで [TruthBenchmarkの公開版](https://github.com/yunjingyu/TruthBenchmark) を開き、**Prepare from sources** で公式200問と採点器を用意します。別の場所に準備した場合は `--truth-dir` で指定します。
2. [計測条件のひな型](profiles/example.json)をコピーし、量子化、ハードウェア、実際の思考予算、サンプリング、KV、ドラフターなどを記入します。
3. OpenAI互換の推論サーバーを起動して1モデルずつ実行します。初回は `--end 1` で接続と採点を確認できます。完走するときは `--end 1` を外し、`--resume` を追加します。

```powershell
Copy-Item profiles/example.json private-profile.json
# private-profile.json を編集して実際の値を記録
python bench.py run --base-url http://127.0.0.1:8080/v1 --model MODEL_ID --label "量子化と設定がわかる名前" --profile private-profile.json --output results/model-a.json
python bench.py serve --results-dir results
```

[計測手順と比較条件](docs/PROTOCOL.md)に固定パラメータ、モデルへ送るメッセージ、公式採点、速度と通過率の読み方を記載しています。[問題と参照解をローカルで確認する方法](docs/PROTOCOL.md#問題と参照解)も同じページにあります。

コードは [MIT](LICENSE) です。公式問題パック・採点データには各配布元の条件が適用されます。 [TruthBenchmarkの配布条件](https://github.com/yunjingyu/TruthBenchmark/blob/16de22460430601fcc7821d01cba828043f373a3/docs/distribution.md)
