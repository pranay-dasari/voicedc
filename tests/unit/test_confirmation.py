"""The gate's language rules, without a database."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest

from app.services import phrases
from app.services.confirmation import (
    Conversation,
    Reason,
    Utterance,
    evaluate,
    is_negative,
)

DRAFT = uuid.uuid4()
READ_BACK = "Order 1024, ABC Traders. 40 of 60. 20 pending. Save?"
START = datetime(2026, 12, 3, 22, 14, 0, tzinfo=UTC)
END = START + timedelta(seconds=4)


def verdict(*heard: tuple[str, float], read_back: str = READ_BACK) -> Reason:
    """Each utterance is (text, seconds after playback ended; negative means overlapping)."""
    conversation = Conversation()
    conversation.mark_read_back(DRAFT, read_back, START, END)
    for words, offset in heard:
        begun = END + timedelta(seconds=offset)
        conversation.hear(Utterance(words, begun, begun + timedelta(seconds=0.6)))
    return evaluate(conversation, DRAFT, window_seconds=20).reason


@pytest.mark.parametrize(
    "reply",
    ["yes", "Yes.", "Yeah", "ok", "Okay, save", "yes please", "That's correct", "save it",
     "haan", "haan ji", "theek hai", "save karo", "sari madi", "avunu", "sare", "cheyyi",
     "हाँ जी", "सही", "सेव करो", "ಸರಿ ಮಾಡಿ", "అవును", "సరే"],
)  # fmt: skip
def test_affirmative_confirms(reply: str) -> None:
    assert verdict((reply, 2)) is Reason.CONFIRMED


@pytest.mark.parametrize(
    "reply",
    ["no", "No, make it 38", "don't save", "do not save", "not ok", "wait", "ruko",
     "theek nahi", "save mat karo", "beda", "vadhu", "no, cancel", "stop, ok",
     "नहीं", "ಬೇಡ", "వద్దు"],
)  # fmt: skip
def test_negative_refuses(reply: str) -> None:
    assert verdict((reply, 2)) is Reason.NEGATIVE


@pytest.mark.parametrize(
    "reply",
    ["make it 38", "yes but make it 38", "save?", "is it correct", "okay so thirty eight",
     "please", "hmm", "yes 38"],
)  # fmt: skip
def test_anything_else_does_not_confirm(reply: str) -> None:
    assert verdict((reply, 2)) is not Reason.CONFIRMED


@pytest.mark.parametrize(
    "echo",
    [("Save", -0.3), ("save", 0.4), ("20 pending. Save?", 0.2), (READ_BACK, -3.9), ("pending", -1)],
)
def test_echo_of_read_back_never_confirms(echo: tuple[str, float]) -> None:
    assert verdict(echo) is Reason.NO_REPLY


def test_echo_is_ignored_and_a_later_yes_counts() -> None:
    assert verdict(("20 pending. Save?", 0.2), ("yes", 3)) is Reason.CONFIRMED


def test_clerk_saying_save_after_the_echo_tail_counts() -> None:
    assert verdict(("save", 2.5)) is Reason.CONFIRMED


def test_yes_spoken_over_the_read_back_does_not_count() -> None:
    assert verdict(("yes", -2)) is Reason.NO_REPLY


def test_negative_spoken_over_the_read_back_still_refuses() -> None:
    assert verdict(("no wait", -2), ("yes", 3)) is Reason.NEGATIVE


@pytest.mark.parametrize("correction", [("make it 38", -2), ("38", -2), ("make it 38", 2)])
def test_unapplied_correction_blocks_a_following_yes(correction: tuple[str, float]) -> None:
    assert verdict(correction, ("yes", 5)) is Reason.NOT_AFFIRMATIVE


def test_negative_then_positive_requires_new_readback() -> None:
    assert verdict(("no", 2), ("yes", 4)) is Reason.NEGATIVE
    conversation = Conversation()
    conversation.mark_read_back(DRAFT, READ_BACK, START, END)
    conversation.hear(Utterance("no", END + timedelta(seconds=2), END + timedelta(seconds=3)))
    again = END + timedelta(seconds=5)
    conversation.mark_read_back(DRAFT, READ_BACK, again, again + timedelta(seconds=4))
    reply = again + timedelta(seconds=6)
    conversation.hear(Utterance("yes", reply, reply + timedelta(seconds=1)))
    assert evaluate(conversation, DRAFT, 20).reason is Reason.CONFIRMED


def test_reply_outside_the_window_does_not_count() -> None:
    assert verdict(("yes", 21)) is Reason.NO_REPLY


def test_yes_before_the_read_back_does_not_count() -> None:
    assert verdict(("yes", -10)) is Reason.NO_REPLY


def test_no_read_back_means_no_confirmation() -> None:
    conversation = Conversation()
    conversation.hear(Utterance("yes", END, END))
    assert evaluate(conversation, DRAFT, 20).reason is Reason.NO_READ_BACK


def test_unfinished_transcript_is_ignored() -> None:
    conversation = Conversation()
    conversation.mark_read_back(DRAFT, READ_BACK, START, END)
    begun = END + timedelta(seconds=2)
    conversation.hear(Utterance("yes", begun, begun, final=False))
    assert evaluate(conversation, DRAFT, 20).reason is Reason.NO_REPLY


@pytest.mark.parametrize("language", phrases.LANGUAGES)
@pytest.mark.parametrize("key", ["read_back", "read_back_partial", "similar"])
def test_read_back_templates_contain_no_negative_words(language: str, key: str) -> None:
    sentence = phrases.say(
        language, key, order="1024", customer="ABC Traders", qty="40", total="60", after="20"
    )
    assert not is_negative(sentence)


def test_every_language_has_every_phrase() -> None:
    keys = {language: set(phrases._TEXT[language]) for language in phrases.LANGUAGES}
    assert all(found == keys["en"] for found in keys.values())
