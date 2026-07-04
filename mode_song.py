from __future__ import annotations
import math
import time
import pygame
from typing import Optional, List, Dict, Any

import midi_loader

_BG         = (6,  6, 14)
_PANEL      = (12, 10, 24)
_HIGHWAY    = (11, 11, 22)
_GRID       = (22, 20, 38)
_T_PRI      = (228, 222, 255)
_T_SEC      = (140, 134, 164)
_SEP        = (34, 30, 58)
_AMBER      = (255, 200, 40)
_TEAL       = (35, 215, 200)
_LAVENDER   = (160, 100, 240)
_GREEN      = (50, 220, 100)
_HIT_LINE   = (80, 60, 140)

_HAND_COLOR = {
    "right": _AMBER,
    "left":  _TEAL,
    "other": _LAVENDER,
    "drums": (80, 80, 80),
}

_SCROLL_DEFAULT = 220   # pixels per second
_SCROLL_MIN     = 80
_SCROLL_MAX     = 600
_SCROLL_STEP    = 0.10  # ± 10%


def _midi_name(midi: int) -> str:
    NAMES = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B']
    return f"{NAMES[midi % 12]}{midi // 12 - 1}"


class SongMode:
    def __init__(self):
        self._song: Optional[Dict[str, Any]] = None
        self._notes: List[Dict]  = []
        self._playing   = False
        self._play_start_wall = 0.0   # wall clock when play started
        self._play_offset     = 0.0   # song-time when play was last paused
        self._scroll    = _SCROLL_DEFAULT
        self._state     = "empty"     # "empty" | "loaded" | "playing" | "paused"
        self._det_midi: Optional[int] = None
        self._det_now   = 0.0

    def _current_song_time(self, now: float) -> float:
        if not self._playing:
            return self._play_offset
        return self._play_offset + (now - self._play_start_wall)

    def _play(self, now: float):
        self._play_start_wall = now
        self._playing = True
        self._state   = "playing"

    def _pause(self, now: float):
        self._play_offset = self._current_song_time(now)
        self._playing = False
        self._state   = "paused"

    def _seek(self, delta: float, now: float):
        cur = self._current_song_time(now)
        new = max(0.0, min(self._song["duration"] if self._song else 1e9,
                           cur + delta))
        self._play_offset = new
        if self._playing:
            self._play_start_wall = now

    def update(self, events, dt: float,
               detection: Optional[tuple], now: float) -> Optional[str]:
        # Sync detector
        if detection:
            self._det_midi, _, _, _ = detection
            self._det_now = now

        for e in events:
            if e.type == pygame.KEYDOWN:
                k = e.key
                if k == pygame.K_ESCAPE:
                    return "menu"
                elif k == pygame.K_o:
                    self._open_file()
                elif k == pygame.K_SPACE:
                    if self._state in ("playing",):
                        self._pause(now)
                    elif self._state in ("paused", "loaded"):
                        self._play(now)
                    elif self._state == "empty":
                        self._open_file()
                elif k == pygame.K_LEFT and self._song:
                    self._seek(-5.0, now)
                elif k == pygame.K_RIGHT and self._song:
                    self._seek(5.0, now)
                elif k == pygame.K_UP:
                    self._scroll = min(_SCROLL_MAX,
                                       self._scroll * (1 + _SCROLL_STEP))
                elif k == pygame.K_DOWN:
                    self._scroll = max(_SCROLL_MIN,
                                       self._scroll * (1 - _SCROLL_STEP))
            elif e.type == pygame.MOUSEBUTTONDOWN:
                # Click the "Load MIDI" button
                if self._state == "empty":
                    self._open_file()

        # Auto-stop at end
        if self._playing and self._song:
            if self._current_song_time(now) >= self._song["duration"] + 2:
                self._pause(now)

        return None

    def _open_file(self):
        path = midi_loader.open_file_dialog()
        if not path:
            return
        try:
            self._song  = midi_loader.load(path)
            self._notes = self._song["notes"]
            self._play_offset = 0.0
            self._playing     = False
            self._state       = "loaded"
        except Exception as ex:
            print(f"[MIDI error] {ex}")

    def draw(self, surf: pygame.Surface, fonts: dict,
             layout, piano, now: float) -> None:
        w, h = surf.get_size()
        song_t = self._current_song_time(now)

        # Background
        surf.fill(_BG)

        if self._state == "empty":
            self._draw_empty(surf, fonts, w, h)
            return

        # Top HUD
        hud_h = max(44, int(h * 0.06))
        self._draw_hud(surf, fonts, w, hud_h, song_t)

        # Highway (falling notes)
        hw_top    = hud_h
        hw_bottom = layout.kb_y - 4
        hw_h      = hw_bottom - hw_top
        self._draw_highway(surf, fonts, layout, piano, w, hw_top, hw_h, song_t)

        # Keyboard
        piano.resize(layout.kb_x, layout.kb_y, layout.kb_w, layout.wk_h, layout.bk_h)
        det_midi = self._det_midi if (now - self._det_now) < 0.8 else None
        piano.update(det_midi, now)
        piano.draw(surf, fonts["tiny"], now)

        # Next-note boxes (above keyboard)
        self._draw_next_notes(surf, fonts, layout, song_t, w, layout.kb_y)

        # Controls footer
        ctrl = fonts["tiny"].render(
            "Space  Play/Pause   ← →  Seek ±5s   ↑ ↓  Speed   O  Open file   Esc  Menu",
            True, _T_SEC)
        surf.blit(ctrl, (w // 2 - ctrl.get_width() // 2, h - ctrl.get_height() - 4))

    def _draw_hud(self, surf, fonts, w, hud_h, song_t):
        pygame.draw.rect(surf, _PANEL, (0, 0, w, hud_h))
        pygame.draw.line(surf, _SEP, (0, hud_h), (w, hud_h), 1)

        title = fonts["small"].render(
            self._song.get("title", "—") if self._song else "—", True, _T_PRI)
        surf.blit(title, (12, (hud_h - title.get_height()) // 2))

        state_txt = {
            "playing": "▶ Playing",
            "paused":  "⏸ Paused",
            "loaded":  "Ready — press Space",
        }.get(self._state, "")
        st = fonts["small"].render(state_txt, True, _AMBER)
        surf.blit(st, (w - st.get_width() - 12, (hud_h - st.get_height()) // 2))

        # Speed indicator
        sp = fonts["tiny"].render(f"{self._scroll:.0f} px/s", True, _T_SEC)
        surf.blit(sp, (w // 2 - sp.get_width() // 2, (hud_h - sp.get_height()) // 2))

        # Progress bar (just below HUD)
        dur = self._song["duration"] if self._song else 1
        frac = max(0.0, min(1.0, song_t / dur))
        bar_y = hud_h - 4
        pygame.draw.rect(surf, _GRID, (0, bar_y, w, 4))
        pygame.draw.rect(surf, _AMBER, (0, bar_y, int(w * frac), 4))

    def _draw_highway(self, surf, fonts, layout, piano, w,
                      hw_top, hw_h, song_t):
        # Fill highway background
        pygame.draw.rect(surf, _HIGHWAY, (layout.kb_x, hw_top,
                                          layout.kb_w, hw_h))

        # Vertical grid lines (one per white key group / octave)
        piano.resize(layout.kb_x, layout.kb_y, layout.kb_w, layout.wk_h, layout.bk_h)
        for midi in range(36, 97, 12):     # C per octave
            rect = piano.key_rect(midi)
            if rect:
                pygame.draw.line(surf, _GRID,
                                 (rect.x, hw_top), (rect.x, hw_top + hw_h), 1)

        # Hit-zone line (at keyboard top)
        hit_y = hw_top + hw_h
        pygame.draw.line(surf, (100, 80, 180), (layout.kb_x, hit_y),
                         (layout.kb_x + layout.kb_w, hit_y), 2)

        # Lookahead window in seconds
        lookahead = hw_h / self._scroll

        # Draw notes in the window
        for note in self._notes:
            n_start = note["time"]
            n_end   = note["end_time"]

            # Only draw notes visible in the window
            if n_end < song_t - 0.1:         # already past the hit line
                continue
            if n_start > song_t + lookahead:  # not in view yet
                break                          # notes are sorted by time

            rect = piano.key_rect(note["note"])
            if not rect:
                continue

            color = _HAND_COLOR.get(note["hand"], _LAVENDER)

            # y positions (top of note = farther from hit line = earlier arrival)
            y_start = hit_y - (n_start - song_t) * self._scroll
            y_end   = hit_y - (n_end   - song_t) * self._scroll
            note_h  = max(6, int(y_start - y_end))
            note_y  = int(y_end)

            # Clamp to highway area
            draw_y = max(hw_top, note_y)
            draw_h = min(note_h, note_y + note_h - hw_top)
            if draw_h <= 0:
                continue

            nr = pygame.Rect(rect.x + 1, draw_y, rect.width - 2, draw_h)

            # Semi-transparent body
            ns = pygame.Surface((nr.width, nr.height), pygame.SRCALPHA)
            alpha = 210 if n_start > song_t else 140  # dim if in the past
            ns.fill((*color, alpha))
            surf.blit(ns, nr.topleft)
            pygame.draw.rect(surf, color, nr, 2, border_radius=3)

    def _draw_next_notes(self, surf, fonts, layout, song_t, w, kb_y):
        """Show next note per hand above the keyboard."""
        next_notes: Dict[str, Dict] = {}
        for note in self._notes:
            if note["time"] < song_t - 0.05:
                continue
            hand = note["hand"]
            if hand in ("drums",):
                continue
            if hand not in next_notes:
                next_notes[hand] = note

        box_h  = max(36, int((kb_y - 4) * 0.25))
        box_w  = max(90, int(w * 0.10))
        box_y  = kb_y - box_h - 6
        gap    = 10

        positions = {"right": layout.kb_x,
                     "left":  layout.kb_x + layout.kb_w - box_w,
                     "other": w // 2 - box_w // 2}

        for hand, note in next_notes.items():
            if hand not in positions:
                continue
            bx = positions[hand]
            color = _HAND_COLOR.get(hand, _LAVENDER)
            br = pygame.Rect(bx, box_y, box_w, box_h)

            pygame.draw.rect(surf, _PANEL, br, border_radius=8)
            pygame.draw.rect(surf, color,  br, 2,  border_radius=8)

            hand_lbl = fonts["tiny"].render(
                "RIGHT" if hand == "right" else ("LEFT" if hand == "left" else "—"),
                True, color)
            note_lbl = fonts["med"].render(_midi_name(note["note"]), True, _T_PRI)
            gy = br.y + 4
            surf.blit(hand_lbl, (br.x + br.width // 2 - hand_lbl.get_width() // 2, gy))
            gy += hand_lbl.get_height() + 2
            surf.blit(note_lbl, (br.x + br.width // 2 - note_lbl.get_width() // 2, gy))

    def _draw_empty(self, surf, fonts, w, h):
        surf.fill(_BG)
        t = fonts["large"].render("Song Learning", True, _T_PRI)
        surf.blit(t, (w // 2 - t.get_width() // 2, h // 3))

        b = fonts["med"].render("Press  Space  or  O  to load a MIDI file", True, _AMBER)
        surf.blit(b, (w // 2 - b.get_width() // 2, h // 3 + t.get_height() + 20))

        hint = fonts["small"].render(
            "Supports  .mid  and  .midi  files from any piano software", True, _T_SEC)
        surf.blit(hint, (w // 2 - hint.get_width() // 2,
                         h // 3 + t.get_height() + 20 + b.get_height() + 14))

        esc = fonts["tiny"].render("Esc  →  Main menu", True, _T_SEC)
        surf.blit(esc, (w // 2 - esc.get_width() // 2, h - 50))
