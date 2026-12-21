# Tsugunami LLM Bench

ローカルLLMを、同じ200問で計測する比較ツールです。通過率とTG・プリフィル・TTFTに加え、完了時間とトークン効率を表示します。上段とランキングに推論サーバーのOSを色別に表示します。各構成の量子化と思考設定はモデル名の下にあり、モデル名を押すと詳細なパラメータを確認できます。

比較画面の着想とTruth 200の問題パック・採点器は、BaireDonの [TruthBenchmark（yunjingyu/TruthBenchmark）](https://github.com/yunjingyu/TruthBenchmark) に由来します。本ツールで参照する版は [TruthBenchmark 1.3.3](https://github.com/yunjingyu/TruthBenchmark/releases/tag/v1.3.3) です。

## 結果を見る

Windows・LinuxともPython 3.10以降で起動し、[比較画面](http://127.0.0.1:8793/)を開きます。参考実測を見るだけなら問題パックもモデルも不要です。LinuxでPythonの実行名が `python3` の場合は、下記の `python` を `python3` に読み替えます。

```powershell
python bench.py serve
```

[参考実測9構成](examples/README.md)には、Qwen3.8FN、Qwen4、Muse-Glimmerの速度・通過率・設定を掲載しています。比較画面では完走した記録を最大7構成選べます。再生は各問の実測時間の比率を維持し、ランキングは速度と通過数を切り替えられます。

## 計測する

| 推論サーバー | 計測・採点 | 手順と検証状況 |
|---|---|---|
| Windows | Windowsの公式採点器 | [Windows手順](docs/WINDOWS.md) · 参考実測に使用 |
| Linux／NAS | Windowsの公式採点器 | [Linux手順の別PC構成](docs/LINUX.md#linuxで推論しwindows側で計測する) · NASの参考実測に使用 |
| Linux | Linuxのみ | [Linux単体手順](docs/LINUX.md#linux単体で計測する未検証) · **今回の全200問計測とWindowsとの判定一致は未検証** |

[計測手順と比較条件](docs/PROTOCOL.md)に固定パラメータ、モデルへ送るメッセージ、公式採点、速度と通過率の読み方を記載しています。[問題と参照解をローカルで確認する方法](docs/PROTOCOL.md#問題と参照解)も同じページにあります。

## 結果を取り込む

WindowsとLinuxで出力形式は共通です。`results/` に計測結果を集めて `python bench.py serve --results-dir results` を実行するか、画面の「結果を読み込む」で複数のJSONを選びます。以前のLocalLLMランナーのJSONは変換して取り込めます。 [取り込み手順](docs/IMPORT.md)

## ライセンスと出典

本ツールのコードは [MIT](LICENSE) です。TruthBenchmark由来のコードについては、BaireDonの著作権表示とMITライセンス全文を保存しています。公式問題パックと採点データは各配布元の条件に従い、利用者の環境で準備します。 [第三者ライセンスと利用範囲](THIRD_PARTY_NOTICES.md)
