from __future__ import annotations
import mido
from typing import List, Dict, Any, Optional

def channel_to_hand(ch: int) -> str:
    if ch == 0:   return "right"
    if ch == 1:   return "left"
    if ch == 9:   return "drums"  
    return "other"


def load(filepath: str) -> Dict[str, Any]:
    mid = mido.MidiFile(filepath)
    tpb = mid.ticks_per_beat  # ticks per beat

    raw_tempo: list[tuple[int, int]] = []
    for track in mid.tracks:
        abs_tick = 0
        for msg in track:
            abs_tick += msg.time
            if msg.type == "set_tempo":
                raw_tempo.append((abs_tick, msg.tempo))
    raw_tempo.sort(key=lambda x: x[0])
    if not raw_tempo or raw_tempo[0][0] > 0:
        raw_tempo.insert(0, (0, 500_000))  # default 120 BPM

    def tick_to_sec(abs_tick: int) -> float:
        s = 0.0
        prev_tick, prev_tempo = 0, 500_000
        for t, tempo in raw_tempo:
            if t >= abs_tick:
                break
            delta = t - prev_tick
            s += delta / tpb * (prev_tempo / 1_000_000)
            prev_tick, prev_tempo = t, tempo
        delta = abs_tick - prev_tick
        s += delta / tpb * (prev_tempo / 1_000_000)
        return s

    notes: List[Dict[str, Any]] = []
    title = ""

    for track_idx, track in enumerate(mid.tracks):
        if track.name and not title:
            title = track.name

        abs_tick = 0
        pending: Dict[tuple, tuple] = {}   # (note, ch) -> (start_tick, velocity)

        for msg in track:
            abs_tick += msg.time

            if msg.type == "note_on" and msg.velocity > 0:
                key = (msg.note, msg.channel)
                pending[key] = (abs_tick, msg.velocity)

            elif msg.type == "note_off" or (
                msg.type == "note_on" and msg.velocity == 0
            ):
                key = (msg.note, msg.channel)
                if key in pending:
                    start_tick, velocity = pending.pop(key)
                    start_s = tick_to_sec(start_tick)
                    end_s   = tick_to_sec(abs_tick)
                    ch      = msg.channel
                    if ch == 9:         # skip percussion
                        continue
                    notes.append({
                        "time":     start_s,
                        "end_time": end_s,
                        "duration": max(0.05, end_s - start_s),
                        "note":     msg.note,
                        "channel":  ch,
                        "track":    track_idx,
                        "velocity": velocity,
                        "hand":     channel_to_hand(ch),
                    })

    notes.sort(key=lambda n: n["time"])
    duration = max((n["end_time"] for n in notes), default=0.0)
    return {"notes": notes, "duration": duration,
            "title": title or filepath.rsplit("\\", 1)[-1].rsplit("/", 1)[-1]}


def open_file_dialog() -> Optional[str]:
    try:
        import tkinter as tk
        from tkinter import filedialog
        root = tk.Tk()
        root.withdraw()
        root.lift()
        path = filedialog.askopenfilename(
            title="Select MIDI file",
            filetypes=[("MIDI files", "*.mid *.midi"), ("All files", "*.*")],
        )
        root.destroy()
        return path if path else None
    except Exception:
        return None
