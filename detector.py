import threading
import queue
import math
import numpy as np
import sounddevice as sd
import librosa
from collections import deque, Counter
from typing import Optional, Tuple

SAMPLE_RATE  = 44100
FRAME_LENGTH = 2048   # YIN analysis window: 46 ms
#                       min detectable period = FRAME_LENGTH/sr ≈ 46 ms
#                       → covers down to ~22 Hz, well below C2 (65 Hz)
HOP_SIZE     = 512    # Audio callback block: 11.6 ms

RMS_DEFAULT  = 0.005  # Very permissive silence gate
SMOOTH_WIN   = 4      # Rolling vote window
SMOOTH_AGREE = 2      # Votes needed to commit (2/4 majority)

MIDI_MIN = 36   # C2
MIDI_MAX = 96   # C7

_FMIN = float(librosa.midi_to_hz(MIDI_MIN - 2))   # ≈ 58 Hz
_FMAX = float(librosa.midi_to_hz(MIDI_MAX + 2))   # ≈ 2350 Hz

NOTE_NAMES = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B']



def freq_to_midi(freq: float) -> Optional[int]:
    if freq <= 0:
        return None
    n = round(12.0 * math.log2(freq / 440.0) + 69)
    return n if MIDI_MIN <= n <= MIDI_MAX else None


def midi_to_name(midi: int) -> str:
    return f"{NOTE_NAMES[midi % 12]}{midi // 12 - 1}"


def midi_to_freq(midi: int) -> float:
    return 440.0 * (2.0 ** ((midi - 69) / 12.0))



class PitchDetector:
    def __init__(self) -> None:
        self.result_queue: "queue.Queue[Tuple]" = queue.Queue(maxsize=256)
        self.rms_threshold: float = RMS_DEFAULT

        self._audio_queue: "queue.Queue[np.ndarray]" = queue.Queue(maxsize=128)
        self._running: bool = False
        self._stream: Optional[sd.InputStream] = None
        self._worker_thread: Optional[threading.Thread] = None

    def _audio_callback(self, indata: np.ndarray, frames: int,
                        time, status) -> None:
        audio = np.ascontiguousarray(indata[:HOP_SIZE, 0], dtype=np.float32)
        try:
            self._audio_queue.put_nowait(audio.copy())
        except queue.Full:
            pass

    def _worker(self) -> None:
        accumulator: deque = deque(maxlen=FRAME_LENGTH)
        accumulator.extend(np.zeros(FRAME_LENGTH, dtype=np.float32))

        smooth:    deque         = deque(maxlen=SMOOTH_WIN)
        output:    Optional[int] = None
        silence_streak: int      = 0

        last_freq: float = 0.0
        last_rms:  float = 0.0

        while self._running:
            try:
                audio = self._audio_queue.get(timeout=0.1)
            except queue.Empty:
                continue

            accumulator.extend(audio)

            rms = float(np.sqrt(np.mean(audio ** 2)))
            last_rms = rms

            if rms < self.rms_threshold:
                smooth.append(None)
                silence_streak += 1
                if silence_streak >= SMOOTH_WIN:
                    output = None
                self.result_queue.put((output, last_freq, min(1.0, rms / 0.05), rms))
                continue

            silence_streak = 0

            buf = np.array(accumulator, dtype=np.float32)

            try:
                f0_arr = librosa.yin(
                    buf,
                    fmin=_FMIN,
                    fmax=_FMAX,
                    sr=SAMPLE_RATE,
                    frame_length=FRAME_LENGTH,
                    hop_length=FRAME_LENGTH,   
                    center=False,
                )
                freq = float(f0_arr[0]) if len(f0_arr) > 0 else 0.0
            except Exception:
                self.result_queue.put((output, last_freq, 0.0, rms))
                continue

            if freq > 0:
                last_freq = freq

            raw = freq_to_midi(freq)
            smooth.append(raw)

            valid = [n for n in smooth if n is not None]
            if len(valid) >= SMOOTH_AGREE:
                voted = Counter(valid).most_common(1)[0][0]
                output = voted
            elif len(valid) == 0:
                output = None

            conf = min(1.0, rms / 0.05)   
            self.result_queue.put((output, freq, conf, rms))

    def start(self, device=None) -> None:
        self._running = True
        self._worker_thread = threading.Thread(
            target=self._worker, daemon=True, name="PitchWorker"
        )
        self._worker_thread.start()

        self._stream = sd.InputStream(
            samplerate=SAMPLE_RATE,
            blocksize=HOP_SIZE,
            channels=1,
            dtype='float32',
            device=device,
            callback=self._audio_callback,
            latency='low',
        )
        self._stream.start()

    def stop(self) -> None:
        self._running = False
        if self._stream:
            self._stream.stop()
            self._stream.close()
            self._stream = None
        if self._worker_thread:
            self._worker_thread.join(timeout=2.0)
            self._worker_thread = None