# Truth 200 参考実測（2026-12-20〜21 JST）

手元のNASとWindowsで完走した9構成です。推論は各機器で行い、全構成の計測クライアントと公式採点器はWindowsで実行しました。公式200問を1問1回、共通のAPI既定値（temperature 1、top_p 0.95、max_tokens 32,768）で実施しました。思考モード・予算、サーバー既定値、ハードウェアは表と構成ごとの設定をご覧ください。Linux単体での計測・採点は今回未検証です。

## 通過率と速度

| 推論OS | 構成 | 量子化 | 通過 | 上限 | 実効TG tok/s | エンジンTG tok/s | TTFT ms | 初回本文 s | 完了時間 |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| Linux | Muse-Glimmer 1.5 30B · 思考上限なし | W4-g32 RTN + INT4 QAT overlay g256 | 173/200 (86.5%) | 11 | 109.0 | — | 213.0 | 34.9 | 4:15:28 |
| Linux | Muse-Glimmer 1.5 30B · 思考8192 | W4-g32 RTN + INT4 QAT overlay g256 | 170/200 (85.0%) | 2 | 110.0 | — | 214.0 | 35.1 | 2:43:27 |
| Linux | Qwen3.8FN 公式 | GSQ-RCO IQ3_S（公式版） | 167/200 (83.5%) | 2 | 66.1 | 65.9 | 885.2 | 25.6 | 3:46:40 |
| Linux | Qwen3.8FN Abliterated | SC117 Abliterated IQ3_S | 163/200 (81.5%) | 3 | 68.8 | 68.8 | 833.0 | 24.1 | 3:43:27 |
| Linux | Qwen4 35B-A3B 公式 | RTN int4 W4A16 bake | 155/200 (77.5%) | 26 | 274.3 | — | 68.0 | 3.6 | 1:48:12 |
| Win | Qwen4 Unbound IQR-V4 · 思考上限なし | IQR-V4 (.rad) | 153/200 (76.5%) | 22 | 157.7 | 157.6 | 388.9 | 5.0 | 2:15:46 |
| Linux | Qwen4 35B-A3B Unbound | RTN int4 W4A16 bake | 151/200 (75.5%) | 22 | 307.1 | — | 71.2 | 3.0 | 1:24:18 |
| Win | Qwen4 Unbound IQR-V4 · 思考8192 | IQR-V4 (.rad) | 143/200 (71.5%) | 0 | 158.7 | 158.4 | 388.7 | 6.0 | 1:11:07 |
| Win | Qwen4 Unbound IQR-V4 · 思考オフ | IQR-V4 (.rad) | 129/200 (64.5%) | 2 | 135.0 | 134.9 | 394.3 | 0.4 | 0:36:57 |

TG・TTFT・初回本文は設問別の中央値です。完了時間は各リクエストの所要時間の合計です。モデルのロードや採点器の実行時間は含みません。

同じWindowsのIQR-V4では、思考無効から無制限へ変えると実効TGが135.0から157.7 tok/sに上がりました。通過数は129から153に増えましたが、完了時間も約37分から約136分に延びました。NASのQwen4 Unboundは実効307.1 tok/sで151問通過し、22問が出力上限に達しました。

NASのQwen4公式／Unboundには並列枠と精度設定にも差があります。Muse-Glimmerの8,192構成では、B-Lineの `--thinking-budget 8192` に加え、`--thinking-end-str` に `<|eom|><|start|>assistant to=user<|message|>` を指定しています。いずれも各構成を1回ずつ計測しています。

## 構成ごとの設定

### Muse-Glimmer 1.5 30B · 思考上限なし

- **量子化** W4-g32 RTN + INT4 QAT overlay g256。モデルIDは `muse-glimmer-1.5-30b`。
- **実行環境** B-Line v1.4.1 (53869cd)、Intel Arc Pro B70 32 GB、Ryzen 5 3500、RAM 128 GB。
- **思考とサンプリング** オン。思考予算 上限なし、サーバーの top_k 64。
- **推論設定** コンテキスト 131072、KV int4、回転 g64 非対称、DBlaze-P7 / DFlash 2、tree width 15、並列枠 1、キャッシュ ホスト prefix cache 8スナップショット、copy lookup ON。
- **補足** GPU上限 150 W、SYCL step graph ON。

### Muse-Glimmer 1.5 30B · 思考8192

- **量子化** W4-g32 RTN + INT4 QAT overlay g256。モデルIDは `muse-glimmer-1.5-30b`。
- **実行環境** B-Line v1.4.1 (53869cd)、Intel Arc Pro B70 32 GB、Ryzen 5 3500、RAM 128 GB。
- **思考とサンプリング** オン。思考予算 8192、サーバーの top_k 64。
- **推論設定** コンテキスト 131072、KV int4、回転 g64 非対称、DBlaze-P7 / DFlash 2、tree width 15、並列枠 1、キャッシュ ホスト prefix cache 8スナップショット、copy lookup ON。
- **補足** Muse専用思考終了マーカー、GPU上限 150 W、SYCL step graph ON。

### Qwen3.8FN 公式

- **量子化** GSQ-RCO IQ3_S（公式版）。モデルIDは `qwen3.8-flash-next-iq3_s`。
- **実行環境** XeStrata xe0.2.8-1、Intel Arc Pro B70 32 GB、Ryzen 5 3500、RAM 128 GB。
- **思考とサンプリング** medium。思考予算 8192、サーバーの top_k 未記録。
- **推論設定** コンテキスト 262144、KV int8、resident 32,768、MTP / spec 4（公式）、並列枠 1、キャッシュ 未記録。
- **補足** Vision有効。

### Qwen3.8FN Abliterated

- **量子化** SC117 Abliterated IQ3_S。モデルIDは `qwen3.8-flash-next-iq3_s`。
- **実行環境** XeStrata xe0.2.8-1、Intel Arc Pro B70 32 GB、Ryzen 5 3500、RAM 128 GB。
- **思考とサンプリング** medium。思考予算 8192、サーバーの top_k 未記録。
- **推論設定** コンテキスト 262144、KV int8、resident 32,768、MTP / spec 4（SC117）、並列枠 1、キャッシュ 未記録。
- **補足** Vision有効。

### Qwen4 35B-A3B 公式

- **量子化** RTN int4 W4A16 bake。モデルIDは `qwen4-b70-xenithium-trial`。
- **実行環境** Xenithium ef30542、Intel Arc Pro B70 32 GB、Ryzen 5 3500、RAM 128 GB。
- **思考とサンプリング** ネイティブ。思考予算 上限なし、サーバーの top_k 未記録。
- **推論設定** コンテキスト 262144、KV int8-v4、DFlash 2、並列枠 6、キャッシュ 未記録。
- **補足** 標準モデル、Vision有効、クライアントは1リクエストずつ送信。

### Qwen4 Unbound IQR-V4 · 思考上限なし

- **量子化** IQR-V4 (.rad)。モデルIDは `qwen4-35b-a3b-unbound-v10`。
- **実行環境** Brilliance 0.4.6 / Radiance、AMD Radeon RX 9070 XT 16 GB、Ryzen 7 7800X3D、RAM 63 GB。
- **思考とサンプリング** オン。思考予算 上限なし、サーバーの top_k 未記録。
- **推論設定** コンテキスト 262144、KV int8、DFlash 2、並列枠 1、キャッシュ prefix-cache 0。
- **補足** Qwen4 Unbound v1.0、expert_tiered、host-pool 14,336 MiB。

### Qwen4 35B-A3B Unbound

- **量子化** RTN int4 W4A16 bake。モデルIDは `qwen4-35b-a3b-unbound`。
- **実行環境** Xenithium ef30542、Intel Arc Pro B70 32 GB、Ryzen 5 3500、RAM 128 GB。
- **思考とサンプリング** ネイティブ。思考予算 上限なし、サーバーの top_k 未記録。
- **推論設定** コンテキスト 262144、KV int8-v4、DFlash 2、並列枠 1、キャッシュ 未記録。
- **補足** Unbound、Vision有効、prefill dense W8A16、wire FP32。

### Qwen4 Unbound IQR-V4 · 思考8192

- **量子化** IQR-V4 (.rad)。モデルIDは `qwen4-35b-a3b-unbound-v10`。
- **実行環境** Brilliance 0.4.6 / Radiance、AMD Radeon RX 9070 XT 16 GB、Ryzen 7 7800X3D、RAM 63 GB。
- **思考とサンプリング** オン。思考予算 8192、サーバーの top_k 未記録。
- **推論設定** コンテキスト 262144、KV int8、DFlash 2、並列枠 1、キャッシュ prefix-cache 0。
- **補足** Qwen4 Unbound v1.0、expert_tiered、host-pool 14,336 MiB。

### Qwen4 Unbound IQR-V4 · 思考オフ

- **量子化** IQR-V4 (.rad)。モデルIDは `qwen4-35b-a3b-unbound-v10`。
- **実行環境** Brilliance 0.4.6 / Radiance、AMD Radeon RX 9070 XT 16 GB、Ryzen 7 7800X3D、RAM 63 GB。
- **思考とサンプリング** オフ。思考予算 適用なし、サーバーの top_k 未記録。
- **推論設定** コンテキスト 262144、KV int8、DFlash 2、並列枠 1、キャッシュ prefix-cache 0。
- **補足** Qwen4 Unbound v1.0、expert_tiered、host-pool 14,336 MiB。

[比較用JSON](reference-results.json)には設問番号・分野、判定、数値指標、計測条件を収録しています。比較画面ではモデル名を押すと計測条件を確認できます。 [計測手順](../docs/PROTOCOL.md)
