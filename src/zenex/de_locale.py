"""German language support for ZENEX AGENT (STT, TTS, voice confirmation)."""

from __future__ import annotations

import os
import re

DEFAULT_GERMAN_VOICE = os.environ.get("ZENEX_GERMAN_VOICE", "de-DE-ConradNeural")
DEFAULT_GERMAN_STT_LANG = os.environ.get("ZENEX_LANG", "de-DE")
GERMAN_STT_HINTS = (
    "ZENEX, Ultron, Projekt, Datei, Ordner, Terminal, PowerShell, Git, Python, "
    "Node, Gradle, Android, Test, Build, Fehler, Erinnerung, Kalender, Wetter, E-Mail."
)

# Common German stopwords/markers for lightweight zero-RAM language detection.
_DE_WORDS = frozenset(
    {
        "der",
        "die",
        "das",
        "und",
        "ist",
        "sind",
        "nicht",
        "ich",
        "du",
        "wir",
        "sie",
        "es",
        "ein",
        "eine",
        "einen",
        "einem",
        "einer",
        "mit",
        "für",
        "auf",
        "von",
        "zu",
        "in",
        "im",
        "den",
        "dem",
        "des",
        "wie",
        "was",
        "wer",
        "wo",
        "wann",
        "warum",
        "bitte",
        "danke",
        "kannst",
        "kann",
        "habe",
        "hab",
        "hast",
        "hat",
        "wird",
        "werden",
        "wurde",
        "über",
        "unter",
        "aber",
        "oder",
        "auch",
        "noch",
        "schon",
        "hier",
        "dort",
        "jetzt",
        "heute",
        "morgen",
        "datei",
        "ordner",
        "projekt",
        "fehler",
        "zeigen",
        "öffne",
        "starte",
        "erstelle",
        "prüfe",
    }
)

_UMLAUT_RE = re.compile(r"[äöüßÄÖÜ]")

# Unified German + English + Hindi confirmation/rejection/stop patterns.
YES_RE = re.compile(
    r"^\s*(ja|jawohl|klar|genau|einverstanden|mach(e)?\s*das|weiter|los|ausführen|"
    r"bestätig(e|t|en)?|yes|yeah|yep|yup|ok(ay)?|sure|send( it| now)?|go ahead|"
    r"confirm(ed)?|do it|haan?|ha|ji|bhej( do|o)?)\b[\s.!,]*((bitte|please|sir|ultron|zenex)[\s.!,]*){0,2}$",
    re.I,
)

NO_RE = re.compile(
    r"^\s*(nein|nee|nicht|abbrechen|abbruch|stopp?|lass(\s+es)?|vergiss(\s+es)?|"
    r"no|nope|nah|cancel|stop|don'?t|mat|nahi|rehne do)\b",
    re.I,
)

STOP_RE = re.compile(
    r"^\W*(stopp?|warte|genug|ruhe|still|leise|abbrechen|halt|"
    r"wait|enough|quiet|shut up|cancel|ruko|bas|chup)\b\W*$",
    re.I,
)


def is_german(text: str) -> bool:
    """Lightweight heuristic: returns True if text is likely German."""
    if not text:
        return False
    if _UMLAUT_RE.search(text):
        return True
    words = re.findall(r"[a-zäöüß]+", text.lower())
    if not words:
        return False
    hits = sum(1 for w in words if w in _DE_WORDS)
    return hits >= 2 or (len(words) <= 4 and hits >= 1)
