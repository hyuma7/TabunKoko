# Third-party notices / 同梱物のライセンス

TabunKoko is free and for **non-commercial use only**, because the gaze model below allows only that.
TabunKoko は無料で、**非商用でのみ**使えます（同梱の視線モデルの条件です）。

The authors of these works do not endorse TabunKoko and are not connected with it.
下記の作者は TabunKoko とは無関係で、推奨や保証をしているわけではありません。

## Models / モデル

### UniGaze — `models/unigaze_b16_joint_fp16.onnx`

- Authors: Jiawei Qin, Xucong Zhang, Yusuke Sugano
- Source: https://github.com/ut-vision/UniGaze (model `unigaze_b16_joint`)
- License: ModelGo Attribution-NonCommercial-ResponsibleAI License, Version 2.0 (MG-NC-RAI-2.0), see [UniGaze-LICENSE.txt](UniGaze-LICENSE.txt) (the May 2025 text from the UniGaze repository; its README links to https://github.com/Xtra-Computing/ModelGo/blob/main/MGL/V2/MG-BY-NC-RAI/LICENSE)
- **MODIFIED on 2026-12-21**: the original PyTorch weights were converted to ONNX and to 16-bit floating point (FP16) for TabunKoko. The model was not retrained.
  **2026-12-21 に改変**: 元の PyTorch 重みを ONNX 形式・16ビット浮動小数点 (FP16) に変換しました。再学習はしていません。
- `gaze.py` also uses six points of the 3D face model from the same project.
- The licence forbids commercial use and lists further prohibited uses in section 2.2(c). They apply to everyone who uses or passes on this model.
- Paper: Qin, Zhang, Sugano, "UniGaze: Towards Universal Gaze Estimation via Large-scale Pre-Training", WACV 2026, https://arxiv.org/abs/2502.02307

### AetherUI v6 Nano — `models/aether-v6-nano.onnx`

- Copyright 2026 minpeter
- Source: https://github.com/minpeter/aether, https://huggingface.co/minpeter/aether
- License: Apache License 2.0, see [AetherUI-LICENSE.txt](AetherUI-LICENSE.txt)
- Unmodified / 改変なし

### MediaPipe face and hand models — inside `python/Lib/site-packages/mediapipe`

- Copyright The MediaPipe Authors (Google), Apache License 2.0
- Unmodified / 改変なし

## Software / ソフトウェア

The Windows ZIP contains Python 3.11 (`python/LICENSE.txt`), Tcl/Tk (`python/tcl/tk8.6/license.terms`) and the
packages below, all unmodified. Their full licence texts are in each package's folder or `.dist-info` folder
under `python/Lib/site-packages`.

<!-- packages -->
