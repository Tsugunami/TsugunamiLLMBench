# 第三者ライセンスと出典

## TruthBenchmark

[yunjingyu/TruthBenchmark](https://github.com/yunjingyu/TruthBenchmark)（Copyright © 2026 BaireDon）が、比較画面の着想とTruth 200の問題パック・採点方式の出典です。参照している版は [v1.3.3](https://github.com/yunjingyu/TruthBenchmark/releases/tag/v1.3.3)（コミット `16de22460430601fcc7821d01cba828043f373a3`）です。

この版のソースコードはMITライセンスです。ソフトウェアの複製や実質的な部分に元の著作権表示と許諾文を含めることで、改変版を公開・再配布できます。 [元のLICENSE](https://github.com/yunjingyu/TruthBenchmark/blob/16de22460430601fcc7821d01cba828043f373a3/LICENSE) · [収録したライセンス全文](licenses/TruthBenchmark-MIT.txt)

- Windowsの計測は、利用者が準備したTruthBenchmarkの公式採点器を呼び出します。
- Linux向けの準備スクリプトは、固定版の公式スクリプトを取得して問題選択・照合に使用します。Linux用ホストランタイムとプロセス起動部を適応し、公式の採点ロジックとWASIゲストを利用します。

## 問題パックと実測結果

AIME、LiveCodeBench、GPQA Diamond、IFEvalの問題・参照解・採点テストには、各配布元の利用条件が適用されます。公式パックと採点資料は利用者の環境で用意します。同梱の参考実測には設問番号・分野・seed、判定、計測値、実行条件を収録しています。 [TruthBenchmarkのデータ配布条件](https://github.com/yunjingyu/TruthBenchmark/blob/16de22460430601fcc7821d01cba828043f373a3/docs/distribution.md) · [参考実測](examples/README.md)
