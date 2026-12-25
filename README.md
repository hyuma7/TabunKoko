<div align="center">

<img src="assets/header.svg" alt="TabunKoko" width="820">

### Look, press Right Alt, press the letter. Clicked.

**TabunKoko** (多分ココ, "probably here") puts click hints only where you're looking.<br>It works with an ordinary webcam or your iPhone and saves you all those little trips to the mouse.

<a href="https://github.com/raspy135/TabunKoko/releases"><img alt="release: v0.1.1" src="https://img.shields.io/badge/release-v0.1.1-f5d758?style=flat-square&labelColor=14110a"></a> <a href="licenses/THIRD_PARTY_NOTICES.md"><img alt="license: non-commercial" src="https://img.shields.io/badge/license-non--commercial-f5d758?style=flat-square&labelColor=14110a"></a> <img alt="Windows: 10 / 11" src="https://img.shields.io/badge/Windows-10_%2F_11-f5d758?style=flat-square&labelColor=14110a"> <img alt="Python: 3.11" src="https://img.shields.io/badge/Python-3.11-f5d758?style=flat-square&labelColor=14110a&logo=python&logoColor=f5d758"> <img alt="camera: webcam or iPhone" src="https://img.shields.io/badge/camera-webcam_or_iPhone-f5d758?style=flat-square&labelColor=14110a"> <a href="https://github.com/ut-vision/UniGaze"><img alt="eye tracking: UniGaze" src="https://img.shields.io/badge/eye_tracking-UniGaze-f5d758?style=flat-square&labelColor=14110a"></a> <img alt="runs: 100% on your PC" src="https://img.shields.io/badge/runs-100%25_on_your_PC-f5d758?style=flat-square&labelColor=14110a">

[Get started](#get-started) · [Troubleshooting](#troubleshooting) · [Hand gestures](#bonus-hand-gestures)

</div>

> [!NOTE]
> This is a fork of [raspy135/TabunKoko](https://github.com/raspy135/TabunKoko). It adds **[iPhone as the camera](#iphone-as-the-camera)** over your local network and **[full multi-monitor support](#several-monitors)**.
> The idea and the app are the original author's work.

### 日本語

見て、右Alt、出てきた文字を押すだけでクリックできる Windows アプリ [TabunKoko](https://github.com/raspy135/TabunKoko) のフォークです。追加したのは次の2つだけです。

- **iPhone をカメラにできる** — 同じ Wi-Fi で QR コードを読むだけ。アプリもケーブルも Web カメラも不要
- **複数モニター対応** — 画面ごとに視線を合わせるので、横の画面でも使える

**始め方**（64ビットの Windows 10 / 11）

```
winget install Python.Python.3.11
git clone https://github.com/hyuma7/TabunKoko.git
cd TabunKoko
.\Start.cmd
```

初回だけ、必要なライブラリと認識モデルを自動でダウンロードします（数分かかります）。起動したら「カメラ」で iPhone を選び、QR コードを読み取って、キャリブレーションをしてください。

ライセンスは[本家](https://github.com/raspy135/TabunKoko)の条件に従います（**非商用のみ**）。

---

## How it works

| 1. Look | 2. Right Alt | 3. Press the letter |
|:---:|:---:|:---:|
| at the thing you<br>want to click | letters appear only<br>around your gaze | always just one letter,<br>and it clicks |

A webcam can't tell exactly which button you're looking at, so TabunKoko doesn't pretend to know. **Your eyes narrow it down to "probably around here", and one key picks the target.**

Press <kbd>Right Alt</kbd> again to rescan, or <kbd>Esc</kbd> to cancel. It works across Windows, not only in the browser.

## Get started

1. Install 64-bit Python 3.11, get the code and start it:

   ```
   winget install Python.Python.3.11
   git clone https://github.com/hyuma7/TabunKoko.git
   cd TabunKoko
   .\Start.cmd
   ```

2. The first start downloads the required packages and the two models, which takes a few minutes. After that, double-click **Start.cmd**
3. Choose **Webcam** or **iPhone** next to "Camera"
4. Press **Calibrate** and follow the dots, about 55 seconds per monitor. When the header says "Ready", you're set

> [!TIP]
> Hints may land a little off right after calibration. TabunKoko learns from where you click and corrects itself as you use it.

You need 64-bit Windows 10 or 11 and a webcam or an iPhone. The hotkey, GPU use and gaze settings are all in the main window.

## iPhone as the camera

No app and no cable: the iPhone opens a web page from your PC and sends its camera image over your own Wi-Fi.

1. Connect the iPhone to the same network as the PC and choose **iPhone** next to "Camera"
2. Scan the QR code with the Camera app
3. Safari warns that the connection is not private, because your PC made the certificate itself. Choose **Show Details**, **visit this website** and confirm
4. Tap **Start camera** and allow it
5. Fix the iPhone sideways in front of you at about eye level, then calibrate

- Keep the page open; the screen stays awake. **Dim the screen** turns it black while it keeps sending. A charger is a good idea.
- After a restart of TabunKoko or a short disconnect, an open page reconnects by itself.
- The webcam and the iPhone have separate calibrations. Calibrate again when you place the iPhone somewhere else.
- It sends 30 images a second while your eyes or hands are needed and 10 while idle.
- Android phones with a current browser should work too, but this is untested.

## Several monitors

- **Calibrate** visits every monitor in turn, the main one first. <kbd>Esc</kbd> on a further monitor skips just that one.
- Turn monitors on or off under "Monitors to use". Point at a number to see which monitor it is.
- Each monitor has its own gaze model, so side monitors may be turned towards you and have another size, resolution or scaling.
- If you rearrange the monitors in Windows or change their resolution, the calibration moves along. If you move them on your desk, calibrate again.
- Put the camera where it sees your face while you look at any of the monitors.

## Troubleshooting

| What you see | What to do |
|---|---|
| The page doesn't open on the iPhone | Check that both are in the same Wi-Fi (not a guest network), and allow Python in the Windows firewall for the current network type. With several networks, press "Try another network" |
| "iPhone: not connected" | Unlock the iPhone and return to the page in Safari |
| "Windows protected your PC" | Choose "More info", then "Run anyway". It appears because the app isn't signed |
| "Can't see your face" | Check where your camera is pointing |
| Letters show up in the wrong place | Keep using it for a bit, or calibrate again |

## Privacy

Camera video and screen images are **processed only on your PC and are never saved or sent to anyone**. With a webcam, the app makes no network connections while it runs.

With **iPhone** as the camera, the images travel from the iPhone straight to your PC, encrypted, inside your local network. While this is on, the PC listens on one private address (port 8443), never on a public one, and accepts images only with the random key in the QR code. The key and certificate are in the `phone_link` folder; delete it to make a new QR code. Don't share the QR code: whoever has it and is in your network could send images to the app.

To uninstall, delete the folder. If its path contains non-English characters, TabunKoko also copies about 16 MB of recognition files to `C:\ProgramData\TabunKoko`, so delete that too.

## Bonus: hand gestures

You can also switch windows by swiping your hand in front of the camera. Gestures are off until you turn them on.

<details>
<summary><b>Show the details</b></summary>

<br>

Turn gestures on or off with the button at the top right of the main window or <kbd>F8</kbd> (the button is yellow while they're on). <kbd>F9</kbd> pauses them. In the settings (the gear icon), choose your hand in the Gestures tab, and set up the preview and ignore zones in the Camera tab. "Test switch" tries a window switch without using your hand.

**Switch windows.** Relax your fingers, then swipe left or right with your index finger extended or your hand open.

- Windows come in Alt+Tab order: most recently used first, minimized ones included. The first swipe goes to the same window as a single Alt+Tab, whichever way you swipe.
- The order stays fixed while you keep swiping, and swiping back returns you to where you came from. After A→B→C→D, swiping back gives D→A→B→C.
- After about 5 seconds without a swipe, the next one starts again from the current Alt+Tab order, as if you had released Alt.

**Jump to a text field.** Hold up only your index and middle fingers for about 0.36 seconds to focus an editable field in the current app. Relax your fingers and repeat for the next field. The app has to expose its fields through Windows UI Automation.

**Gaze pointer.** Open your other hand (the left one by default) and hold it still for about 0.3 seconds.

- The cursor jumps to where you're looking. Move your open hand to fine-tune it like a touchpad: slow for precision, fast for distance.
- The clickable item under or next to the cursor gets a blue outline. Pinch your thumb and index finger to click it.
- Look clearly somewhere else for 0.5 seconds and the cursor jumps again, but not while your hand is moving.
- Close or lower your hand to stop. Without calibration, it still works as a hand-only pointer.

**Calibration.** On each monitor you look at 25 points in random order, plus up to 4 extra checks around any that were off. Then you look at and click a few points on your normal screens. You can move your head naturally.

- Only numbers are saved, in `gaze_unigaze.json` (`gaze_unigaze_phone.json` for the iPhone). No images.
- When your posture changes, the app corrects the shift using your normal mouse clicks and hint clicks, stored as numbers in `gaze_unigaze_drift.json` or `gaze_unigaze_phone_drift.json`.
- To fix a shift right away, look at the cursor during "Test gaze" and press <kbd>Space</kbd>.

**Good to know**

- Gestures are ignored while you type and for about 0.5 seconds after the last key. Relax your hand once and they work again.
- After a window switch or field jump, a small message appears at the bottom of the screen and the target flashes with a blue outline. It never takes focus or blocks clicks.
- Either side of your hand works. Left and right are judged from the mirrored preview.
- Results depend on how windows overlap and how well each app supports accessibility.

</details>

## License

TabunKoko is free for **non-commercial use only**. The gaze model, [UniGaze](https://github.com/ut-vision/UniGaze), doesn't allow commercial use, so you can't use TabunKoko commercially or sell it. Buttons are detected with [AetherUI](https://github.com/minpeter/aether) (Apache-2.0). Terms and authors are in [THIRD_PARTY_NOTICES.md](licenses/THIRD_PARTY_NOTICES.md).

This fork adds no terms of its own: the terms of the [original project](https://github.com/raspy135/TabunKoko) apply to everything here.

<details>
<summary><b>Run from source</b></summary>

<br>

To run the code you need 64-bit Windows and Python 3.11.

Run `Start.cmd`. The first run installs the required packages and gets the two models from the [original release](https://github.com/raspy135/TabunKoko/releases), because they are too large for Git. That is the only time it goes online.

The app starts from `shortcuts.py`. To run the tests and build the ZIP:

```
.venv\Scripts\python.exe -m unittest
.venv\Scripts\python.exe build_portable.py --zip
```

</details>
