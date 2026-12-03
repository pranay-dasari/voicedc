"""Voice confirmation: decides, from the clerk's input transcript, whether a draft was approved.

Decision D1 (stricter than spec 4.3, approved):

* an utterance approves only if it consists entirely of approval phrases and fillers;
* it must start after the agent finished speaking the read-back, inside the window;
* echo of the read-back never approves;
* any negative word since the read-back started refuses;
* any other speech since the read-back started (a correction, a question) also refuses.

A refusal is cleared only by speaking a fresh read-back. The transcript comes from the
server-side relay; nothing here is reachable from an HTTP request body.
"""

import unicodedata
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import StrEnum

# A lone trailing word of the read-back ("save") heard this soon after playback is echo.
ECHO_TAIL = timedelta(seconds=1.5)

# Spec 4.3 list. "ravuru" and "aagidhe" are left out until a speaker confirms them (D5).
# Native-script forms still need checking against real transcription output in Phase 5.
AFFIRMATIVES = (
    "yes", "yeah", "yep", "ok", "okay", "correct", "that is correct", "thats correct",
    "save", "save it", "done",
    "haan", "haan ji", "sahi", "theek hai", "thik hai", "save karo",
    "sari", "sari madi", "avunu", "sare", "cheyyi",
    "हाँ", "हां", "हाँ जी", "हां जी", "सही", "ठीक है", "सेव करो",
    "ಸರಿ", "ಸರಿ ಮಾಡಿ",
    "అవును", "సరే", "చెయ్యి",
)  # fmt: skip
FILLERS = ("please", "ji", "जी")
NEGATIVES = (
    "no", "nope", "nahi", "nahin", "beda", "vadhu", "vaddu", "wait", "ruko", "stop",
    "cancel", "dont", "not", "never", "mat", "illa", "kaadu",
    "नहीं", "नही", "रुको", "मत",
    "ಬೇಡ", "ಇಲ್ಲ",
    "వద్దు", "కాదు", "ఆగు",
)  # fmt: skip


def tokens(text: str) -> list[str]:
    """Lower-case words. Combining marks are kept, so Indic words stay whole."""
    cleaned = unicodedata.normalize("NFC", text).casefold()
    for drop in ("'", "’", "‌", "‍"):
        cleaned = cleaned.replace(drop, "")
    return "".join(c if unicodedata.category(c)[0] in "LMN" else " " for c in cleaned).split()


_PHRASES = sorted((tokens(p) for p in AFFIRMATIVES), key=len, reverse=True)
_FILLER_TOKENS = {t for f in FILLERS for t in tokens(f)}
_NEGATIVE_TOKENS = {t for n in NEGATIVES for t in tokens(n)}


def is_negative(text: str) -> bool:
    return any(t in _NEGATIVE_TOKENS for t in tokens(text))


def is_affirmative(text: str) -> bool:
    if text.rstrip().endswith("?"):
        return False
    words = tokens(text)
    position, affirmed = 0, False
    while position < len(words):
        for phrase in _PHRASES:
            if words[position : position + len(phrase)] == phrase:
                position += len(phrase)
                affirmed = True
                break
        else:
            if words[position] not in _FILLER_TOKENS:
                return False
            position += 1
    return affirmed


@dataclass(frozen=True)
class Utterance:
    """One finished piece of the clerk's input transcript."""

    text: str
    started_at: datetime
    ended_at: datetime
    final: bool = True


@dataclass(frozen=True)
class ReadBack:
    text: str
    started_at: datetime
    ended_at: datetime  # when playback finished on the clerk's device


@dataclass
class Conversation:
    """Server-held transcript of one voice session."""

    utterances: list[Utterance] = field(default_factory=list)
    read_backs: dict[uuid.UUID, ReadBack] = field(default_factory=dict)

    def mark_read_back(
        self, draft_id: uuid.UUID, text: str, started_at: datetime, ended_at: datetime
    ) -> None:
        """Speaking a read-back again starts a fresh confirmation attempt."""
        self.read_backs[draft_id] = ReadBack(text, started_at, ended_at)

    def hear(self, utterance: Utterance) -> None:
        self.utterances.append(utterance)


class Reason(StrEnum):
    CONFIRMED = "confirmed"
    NO_READ_BACK = "no_read_back"
    NO_REPLY = "no_reply"
    NEGATIVE = "negative"
    NOT_AFFIRMATIVE = "not_affirmative"


@dataclass(frozen=True)
class Verdict:
    reason: Reason
    heard: str | None = None

    @property
    def confirmed(self) -> bool:
        return self.reason is Reason.CONFIRMED


def _is_echo(utterance: Utterance, read_back: ReadBack) -> bool:
    words, spoken = tokens(utterance.text), tokens(read_back.text)
    size = len(words)
    if not size or all(w in _FILLER_TOKENS for w in words):
        return False
    if not any(spoken[i : i + size] == words for i in range(len(spoken) - size + 1)):
        return False
    if size > 1:
        return True
    if utterance.started_at < read_back.ended_at:
        # A bare number over the read-back may be a correction, so it is not discarded.
        return not words[0].isdigit()
    return spoken[-1:] == words and utterance.started_at - read_back.ended_at < ECHO_TAIL


def evaluate(conversation: Conversation, draft_id: uuid.UUID, window_seconds: int) -> Verdict:
    read_back = conversation.read_backs.get(draft_id)
    if read_back is None:
        return Verdict(Reason.NO_READ_BACK)
    heard = sorted(
        (
            u
            for u in conversation.utterances
            if u.final and tokens(u.text) and u.ended_at > read_back.started_at
        ),
        key=lambda u: u.started_at,
    )
    heard = [u for u in heard if not _is_echo(u, read_back)]
    for utterance in heard:
        if is_negative(utterance.text):
            return Verdict(Reason.NEGATIVE, utterance.text)
    for utterance in heard:
        if not is_affirmative(utterance.text):
            return Verdict(Reason.NOT_AFFIRMATIVE, utterance.text)
    deadline = read_back.ended_at + timedelta(seconds=window_seconds)
    for utterance in heard:
        if read_back.ended_at <= utterance.started_at <= deadline:
            return Verdict(Reason.CONFIRMED, utterance.text)
    return Verdict(Reason.NO_REPLY)


def negative_since(conversation: Conversation, draft_id: uuid.UUID, moment: datetime) -> bool:
    """Whether the clerk objected after `moment` (used after a tap confirmation)."""
    return any(
        u.final and u.started_at >= moment and is_negative(u.text) for u in conversation.utterances
    )
