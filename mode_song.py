from __future__ import annotations
import math
import time
import pygame
from typing import Optional, List, Dict, Set, Tuple, Any

import midi_loader

MIDI_MIN      = 36          # C2
MIDI_MAX      = 96          # C7
CHORD_WINDOW  = 0.055       # seconds — notes this close are one chord
AGREE_FRAMES  = 2           # consecutive matching frames to confirm a note
TOLERANCE     = 1           # ± semitones
COOLDOWN      = 0.25        # seconds after advancing before accepting next

LOOKAHEAD_S   = 5.0         # seconds of roll visible to the right of playhead
LOOKBACK_S    = 2.0         # seconds visible to the left (already played)
PLAYHEAD_FRAC = 0.30        # playhead sits at 30% from left of roll area

SCROLL_SPEED  = 220.0       # pixels per second of song time (computed from window)

# Colours
_BG      = (7,  7, 16)
_ROLL_BG = (10, 9, 20)
_PH_COL  = (130, 105, 240)   # playhead line
_GRID_LN = (22, 20, 36)
_T_PRI   = (228, 222, 255)
_T_SEC   = (140, 134, 164)
_T_DIM   = (60, 56, 88)
_SEP     = (34, 30, 58)
_AMBER   = (255, 200, 40)
_TEAL    = (35, 215, 200)
_LAVENDER= (155, 95, 235)
_GREEN   = (50, 220, 100)
_WHITE_K = (240, 236, 226)
_BLACK_K = (26, 24, 38)

_HAND_COL: Dict[str, tuple] = {
    "right": _AMBER,
    "left":  _TEAL,
    "other": _LAVENDER,
}

_NAMES = ['C','C#','D','D#','E','F','F#','G','G#','A','A#','B']
_BLACK_SEMI = frozenset({1, 3, 6, 8, 10})


def _note_name(midi: int) -> str:
    return f"{_NAMES[midi % 12]}{midi // 12 - 1}"


def _is_black(midi: int) -> bool:
    return (midi % 12) in _BLACK_SEMI


# ── Chord group ───────────────────────────────────────────────────────────────
class ChordGroup:
    """A group of notes that must all be played before advancing."""

    def __init__(self, notes: List[Dict]):
        self.notes     = notes
        self.start     = notes[0]["time"]   # earliest note time
        self.confirmed: Set[int] = set()    # midi values confirmed by detector
        # track consecutive frames per note candidate
        self._consec:  Dict[int, int]         = {}
        self._last:    Dict[int, Optional[int]]= {}

    @property
    def target_midis(self) -> Set[int]:
        return {n["note"] for n in self.notes}

    def all_done(self) -> bool:
        return self.confirmed >= self.target_midis

    def feed(self, detected_midi: Optional[int]) -> bool:
        """Feed one detector frame. Returns True if a NEW note was just confirmed."""
        if detected_midi is None:
            return False
        for target in self.target_midis:
            if target in self.confirmed:
                continue
            if abs(detected_midi - target) <= TOLERANCE:
                prev = self._last.get(target)
                if prev == detected_midi:
                    self._consec[target] = self._consec.get(target, 0) + 1
                else:
                    self._consec[target] = 1
                    self._last[target]   = detected_midi
                if self._consec[target] >= AGREE_FRAMES:
                    self.confirmed.add(target)
                    return True
        return False


# ── Main mode class ───────────────────────────────────────────────────────────
class SongMode:

    def __init__(self):
        self._song:   Optional[Dict[str, Any]] = None
        self._chords: List[ChordGroup]         = []
        self._idx     = 0          # current chord index
        self._state   = "empty"    # "empty" | "loaded"
        self._cooldown_until = 0.0
        # Smooth scroll: playhead target song-time
        self._song_time       = 0.0    # current displayed song time
        self._song_time_target= 0.0    # target (we lerp towards this)
        # Live detector note for keyboard illumination
        self._det_midi: Optional[int] = None
        self._det_wall = 0.0

    # ── Helpers ───────────────────────────────────────────────────────────────
    @property
    def _current(self) -> Optional[ChordGroup]:
        if 0 <= self._idx < len(self._chords):
            return self._chords[self._idx]
        return None

    def _build_chords(self, notes: List[Dict]) -> List[ChordGroup]:
        if not notes:
            return []
        groups: List[ChordGroup] = []
        buf:    List[Dict]       = [notes[0]]
        for n in notes[1:]:
            if n["time"] - buf[0]["time"] <= CHORD_WINDOW:
                buf.append(n)
            else:
                groups.append(ChordGroup(sorted(buf, key=lambda x: x["note"])))
                buf = [n]
        if buf:
            groups.append(ChordGroup(sorted(buf, key=lambda x: x["note"])))
        return groups

    def _advance(self, now: float):
        if self._idx < len(self._chords) - 1:
            self._idx += 1
        self._song_time_target = self._chords[self._idx].start
        self._cooldown_until   = now + COOLDOWN

    def _go_back(self, now: float):
        self._idx              = max(0, self._idx - 1)
        self._song_time_target = self._chords[self._idx].start
        self._cooldown_until   = now + COOLDOWN * 0.5

    # ── Update ────────────────────────────────────────────────────────────────
    def update(self, events, dt: float,
               detection: Optional[tuple], now: float) -> Optional[str]:

        for e in events:
            if e.type == pygame.KEYDOWN:
                k = e.key
                if k == pygame.K_ESCAPE:
                    return "menu"
                elif k == pygame.K_o:
                    self._open_file()
                elif k in (pygame.K_RIGHT, pygame.K_d):
                    self._advance(now)
                elif k in (pygame.K_LEFT, pygame.K_a):
                    self._go_back(now)

        # Smooth scroll: lerp song_time → target
        diff = self._song_time_target - self._song_time
        self._song_time += diff * min(1.0, dt * 8.0)

        if self._state == "empty":
            return None

        # Feed detector to current chord
        chord = self._current
        if chord and now >= self._cooldown_until and detection:
            midi_det, *_ = detection
            self._det_midi = midi_det
            self._det_wall = now
            new_confirm = chord.feed(midi_det)
            if chord.all_done():
                self._advance(now)

        return None

    def _open_file(self):
        path = midi_loader.open_file_dialog()
        if not path:
            return
        try:
            song        = midi_loader.load(path)
            self._song  = song
            notes       = song["notes"]
            self._chords = self._build_chords(notes)
            self._idx    = 0
            self._song_time        = 0.0
            self._song_time_target = 0.0
            self._state  = "loaded"
        except Exception as ex:
            print(f"[MIDI error] {ex}")

    # ── Draw ──────────────────────────────────────────────────────────────────
    def draw(self, surf: pygame.Surface, fonts: dict,
             layout, piano, now: float) -> None:
        w, h = surf.get_size()
        surf.fill(_BG)

        if self._state == "empty":
            self._draw_empty(surf, fonts, w, h)
            return

        hud_h  = max(46, int(h * 0.062))
        self._draw_hud(surf, fonts, w, hud_h)

        roll_top = hud_h + 2
        roll_bot = layout.kb_y - 36        # leave room for controls hint
        roll_h   = max(60, roll_bot - roll_top)
        roll_w   = layout.kb_w
        roll_x   = layout.kb_x

        self._draw_roll(surf, roll_x, roll_top, roll_w, roll_h, now)

        # Keyboard
        det_midi = self._det_midi if (now - self._det_wall) < 0.8 else None
        piano.resize(layout.kb_x, layout.kb_y, layout.kb_w, layout.wk_h, layout.bk_h)
        piano.update(det_midi, now)
        # Highlight ALL notes in the current chord
        chord = self._current
        target_midi = None
        if chord:
            remaining = chord.target_midis - chord.confirmed
            if remaining:
                target_midi = min(remaining)   # highlight the lowest unplayed note
        piano.draw(surf, fonts["tiny"], now, target_midi=target_midi)

        # Controls hint
        ctrl = fonts["tiny"].render(
            "→ / D  Skip chord     ← / A  Rewind     O  Open file     Esc  Menu",
            True, _T_DIM)
        surf.blit(ctrl, (w // 2 - ctrl.get_width() // 2,
                         layout.kb_y - ctrl.get_height() - 4))

    # ── HUD ───────────────────────────────────────────────────────────────────
    def _draw_hud(self, surf, fonts, w, hud_h):
        pygame.draw.rect(surf, (12, 10, 24), (0, 0, w, hud_h))
        pygame.draw.line(surf, _SEP, (0, hud_h), (w, hud_h), 1)

        title = (self._song or {}).get("title", "Song")
        t_lbl = fonts["small"].render(title, True, _T_PRI)
        surf.blit(t_lbl, (14, (hud_h - t_lbl.get_height()) // 2))

        total  = len(self._chords)
        grp    = fonts["small"].render(
            f"Group  {min(self._idx + 1, total)}  /  {total}", True, _T_SEC)
        surf.blit(grp, (w - grp.get_width() - 14, (hud_h - grp.get_height()) // 2))

        frac = self._idx / max(1, total - 1)
        pb_y = hud_h - 4
        pygame.draw.rect(surf, (28, 24, 48), (0, pb_y, w, 4))
        pygame.draw.rect(surf, _AMBER, (0, pb_y, int(w * frac), 4))

    # ── Piano Roll ────────────────────────────────────────────────────────────
    def _draw_roll(self, surf: pygame.Surface,
                   rx: int, ry: int, rw: int, rh: int, now: float):
        """Render the horizontal piano-roll into the given rectangle."""
        # Background + clip
        roll_rect = pygame.Rect(rx, ry, rw, rh)
        pygame.draw.rect(surf, _ROLL_BG, roll_rect)
        surf.set_clip(roll_rect)

        n_rows   = MIDI_MAX - MIDI_MIN + 1    # 61
        row_h    = max(1, rh / n_rows)

        # How many pixels = 1 second
        visible_t = LOOKAHEAD_S + LOOKBACK_S
        pps       = rw / visible_t             # pixels per second

        # Playhead x position
        ph_x      = rx + int(rw * PLAYHEAD_FRAC)
        cur_t     = self._song_time

        # ── Background pitch rows (subtle key colouring) ──────────────────
        for midi in range(MIDI_MIN, MIDI_MAX + 1):
            row_y = ry + rh - (midi - MIDI_MIN + 1) * row_h
            bg    = (14, 12, 26) if _is_black(midi) else (18, 16, 32)
            pygame.draw.rect(surf, bg,
                             (rx, int(row_y), rw, max(1, int(row_h))))
            # C marker (octave line)
            if midi % 12 == 0:
                pygame.draw.line(surf, (35, 30, 58),
                                 (rx, int(row_y)), (rx + rw, int(row_y)), 1)

        # ── Note blocks ───────────────────────────────────────────────────
        chord = self._current
        active_targets = chord.target_midis if chord else set()
        confirmed      = chord.confirmed    if chord else set()

        for cg in self._chords:
            t_start = cg.start
            # Time relative to current playhead position
            dt_start = t_start - cur_t
            # Only draw notes in the visible window
            if dt_start < -LOOKBACK_S - 2:
                continue
            if dt_start > LOOKAHEAD_S + 2:
                break

            is_active  = (cg is chord)
            is_past    = (cg is not chord and t_start < cur_t - 0.05)

            for note in cg.notes:
                midi     = note["note"]
                dur      = max(0.08, note["duration"])
                hand     = note.get("hand", "other")
                base_col = _HAND_COL.get(hand, _LAVENDER)

                # x coords
                note_x = ph_x + int(dt_start * pps)
                note_w = max(4, int(dur * pps))
                # y coords (higher pitch = higher on screen)
                note_y = ry + rh - (midi - MIDI_MIN + 1) * row_h
                note_h = max(3, int(row_h) - 1)

                nr = pygame.Rect(note_x, int(note_y), note_w, note_h)

                if is_past:
                    # Dimmed
                    s = pygame.Surface((note_w, note_h), pygame.SRCALPHA)
                    s.fill((*base_col, 55))
                    surf.blit(s, nr.topleft)
                elif is_active:
                    is_confirmed = midi in confirmed
                    alpha = 255 if not is_confirmed else 120
                    s = pygame.Surface((note_w, note_h), pygame.SRCALPHA)
                    s.fill((*base_col, alpha))
                    surf.blit(s, nr.topleft)
                    # Border
                    bw  = 2
                    bcol= (255, 255, 255) if not is_confirmed else (*_GREEN, 255)
                    pygame.draw.rect(surf, bcol[:3], nr, bw, border_radius=2)
                    # Glow for active un-confirmed notes
                    if not is_confirmed:
                        pulse = 0.5 + 0.5 * math.sin(now * 5 * math.pi)
                        gs = pygame.Surface((note_w + 12, note_h + 12),
                                            pygame.SRCALPHA)
                        pygame.draw.rect(gs,
                            (*base_col, int(50 + 60 * pulse)),
                            (0, 0, note_w + 12, note_h + 12), border_radius=5)
                        surf.blit(gs, (nr.x - 6, nr.y - 6))
                else:
                    # Future
                    s = pygame.Surface((note_w, note_h), pygame.SRCALPHA)
                    s.fill((*base_col, 190))
                    surf.blit(s, nr.topleft)
                    pygame.draw.rect(surf, base_col, nr, 1, border_radius=2)

        # ── Playhead ──────────────────────────────────────────────────────
        ph_pulse = 0.55 + 0.45 * math.sin(now * 2.2 * math.pi)
        ph_surf  = pygame.Surface((3, rh), pygame.SRCALPHA)
        ph_surf.fill((*_PH_COL, int(200 * ph_pulse)))
        surf.blit(ph_surf, (ph_x - 1, ry))

        # Playhead glow
        pg = pygame.Surface((18, rh), pygame.SRCALPHA)
        pg.fill((*_PH_COL, int(30 * ph_pulse)))
        surf.blit(pg, (ph_x - 9, ry))

        # ── "Play these notes" label above active chord ───────────────────
        if chord:
            names = " + ".join(_note_name(m) for m in sorted(chord.target_midis))
            done  = len(chord.confirmed)
            total_n = len(chord.target_midis)
            label_col = _GREEN if done == total_n else _T_PRI
            lbl  = pygame.font.SysFont("segoeui", max(13, int(rh * 0.085))).render(
                f"{names}   ({done}/{total_n})", True, label_col)
            lx   = ph_x + 8
            ly   = ry + 6
            if lx + lbl.get_width() > rx + rw - 4:
                lx = ph_x - lbl.get_width() - 8
            surf.blit(lbl, (lx, ly))

        # Legend (top-right corner)
        lg_x = rx + rw - 130
        for hand, col, txt in [("right", _AMBER, "Right"), ("left", _TEAL, "Left"), ("other", _LAVENDER, "Other")]:
            pygame.draw.rect(surf, col, (lg_x, ry + 6, 14, 10), border_radius=3)
            ll = pygame.font.SysFont("segoeui", 13).render(txt, True, _T_SEC)
            surf.blit(ll, (lg_x + 18, ry + 5))
            lg_x += 70

        surf.set_clip(None)

    def _draw_empty(self, surf, fonts, w, h):
        t   = fonts["large"].render("Song Learning", True, _T_PRI)
        sub = fonts["med"].render("Press  O  to load a MIDI file", True, _AMBER)
        h1  = [
            "Works with .mid and .midi files from any DAW or notation software.",
            "Channel 0 = Right hand (amber)   •   Channel 1 = Left hand (teal)",
            "The roll pauses until you play each note or chord.",
        ]
        cy = h // 3
        surf.blit(t, (w // 2 - t.get_width() // 2, cy))
        cy += t.get_height() + 18
        surf.blit(sub, (w // 2 - sub.get_width() // 2, cy))
        cy += sub.get_height() + 24
        for line in h1:
            l = fonts["small"].render(line, True, _T_SEC)
            surf.blit(l, (w // 2 - l.get_width() // 2, cy))
            cy += l.get_height() + 8
        esc = fonts["tiny"].render("Esc  →  Main menu", True, _T_DIM)
        surf.blit(esc, (w // 2 - esc.get_width() // 2, h - 50))
