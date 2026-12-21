# 結果を比較画面に取り込む

WindowsとLinuxの結果は同じTruth 200のJSON形式です。全200問の判定が保存された構成が比較候補になり、同時に最大7構成を表示できます。試走を続行した場合は、計測が完了してから再読み込みします。

## フォルダーまたはファイルを指定して起動する

フォルダー指定では直下の `.json` をまとめて読み込みます。新しい結果を追加したら、ブラウザーを再読み込みします。

```powershell
# Windows
python bench.py serve --results-dir results
```

```bash
# Linux
python3 bench.py serve --results-dir results
```

必要なファイルだけ指定する場合は次の形を使います。Linuxでは `python3` に読み替えます。

```text
python bench.py serve --results results/windows-a.json results/linux-a.json
```

[比較画面](http://127.0.0.1:8793/)で「Truth 200 · 計測結果」を選びます。個別ファイルに不備があれば、画面上部にファイル名と理由が出ます。有効な結果や同梱の参考実測は引き続き開けます。

## ブラウザーから取り込む

1. [比較画面](http://127.0.0.1:8793/)を開き、「結果を読み込む」で結果JSONを選びます。
2. 追加したいJSONを複数選択できます。別のOSで計測した結果も、手元にコピーして同じ操作で開けます。
3. 「Truth 200 · 取り込んだ記録」で構成を選び、モデル名を押すと量子化、思考設定、推論・採点ランタイムを確認できます。

ブラウザーから選んだファイルは、そのタブ内で処理します。再読み込み後も使う結果には `--results-dir` か `--results` を使います。同じ表示名で設定や測定値が食い違う場合は警告が出ます。構成名と測定回が区別できる表示名を付けます。内容が同じファイルや、同一計測の中断版と完走版は1件にまとめます。

## 従来のLocalLLMランナーから移す

古いLocalLLMのTruth 200 JSONには設問本文と生成本文が含まれます。`convert-local` は公式の設問・順序・seedを確認し、判定と数値だけを新形式に転記します。[プロフィールのひな型](../profiles/example.json)には元の計測条件を記入します。変換に使う公式パックが自動検出できない場合は `--truth-dir` で指定します。

```text
python bench.py convert-local --input private/old-run.json --profile private/original-profile.json --output results/converted.json
```

変換後のJSONを前述の方法で開きます。旧記録にない採点ランタイムや測定値は、元の記録を確認できた範囲で扱います。200問パックの版が異なるデータ、他ツールのプロジェクトやCSVは、形式を確認してから別の記録として扱ってください。
