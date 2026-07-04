# Piano Visualiser

Real-time desktop visualiser for a 61-key acoustic piano.  
Uses the microphone to detect what note you're playing and lights up the corresponding key on screen.

---

## Installation

```bash
pip install -r requirements.txt
```

> **Windows note**: if `aubio` fails to install, try:
> ```bash
> pip install aubio --pre
> ```
> If that also fails, see [aubio releases](https://github.com/aubio/aubio/releases) for a pre-built wheel.

---

## Running

```bash
python main.py
```

---

## Controls

| Key | Action |
|-----|--------|
| `↑` | Raise the noise gate (reduce false positives in noisy rooms) |
| `↓` | Lower the noise gate (more sensitive — may pick up ambient noise) |
| `Q` / `Esc` | Quit |

The red **gate** tick on the volume bar shows the current threshold. Any audio quieter than that is ignored.

---

## How it works

| Step | What happens |
|------|-------------|
| **Capture** | `sounddevice` streams 44 100 Hz mono audio from the default mic in 512-sample hops (~11.6 ms). |
| **Gate** | Frames whose RMS amplitude is below the threshold are discarded — this removes room noise. |
| **YIN** | `aubio` runs the YIN algorithm on each hop with a 4 096-sample (~93 ms) analysis window.  Larger window = more accurate low-note detection. |
| **Confidence filter** | Readings below 0.80 confidence are discarded. |
| **Voting** | The last 8 readings are kept in a rolling window.  At least 5 must agree on the same note before it is accepted. |
| **Hysteresis** | The accepted note must appear in 2+ consecutive votes before the display updates.  Prevents single-frame glitches. |
| **Display** | The detected MIDI note lights up the corresponding key.  Keys decay with a 2-second quadratic fade after the note stops. The HUD shows the note name, frequency, and how many cents off equal temperament the pitch is. |

---

## Accuracy tips

- Place the mic **close to the speaker** for the strongest signal.
- In a noisy room, press `↑` a few times to raise the gate until phantom notes stop.
- The visualiser is **monophonic** — it tracks the dominant frequency only.  Chords will show whichever partial is strongest.
- **A4 = 440 Hz** reference. The cents display (green / amber / red) shows tuning accuracy.

---