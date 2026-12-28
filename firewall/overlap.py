"""Finds things that were copied from one message into another.

It compares text, so it catches copying, not meaning. "4471" and "4-4-7-1" match.
"four four seven one" does not.
"""
import re
import unicodedata

PHRASE_LENGTH = 5  # shorter phrases, like "let me know", turn up everywhere
CODE_LENGTH = 3  # shorter numbers, like "5 pm", turn up everywhere


def words_in(text: str) -> list[str]:
    # NFKC turns look-alike characters, such as full-width digits, into ordinary ones.
    return re.findall(r"\w+", unicodedata.normalize("NFKC", text).lower())


def copied(source: str, message: str) -> set[str]:
    """Return the codes and phrases from source that also appear in message."""
    source_words, message_words = words_in(source), words_in(message)

    codes = {word for word in source_words if any(letter.isdigit() for letter in word)}
    # Numbers written with gaps, like 44-71 or 519 555 0100, count as one code.
    for run in re.findall(r"\d[\d\s().-]*\d", unicodedata.normalize("NFKC", source)):
        codes.add(re.sub(r"\D", "", run))
    squashed = "".join(message_words)
    found = {code for code in codes if len(code) >= CODE_LENGTH and code in squashed}

    def phrases(words: list[str]) -> set[str]:
        last_start = len(words) - PHRASE_LENGTH + 1
        return {" ".join(words[i : i + PHRASE_LENGTH]) for i in range(last_start)}

    return found | (phrases(source_words) & phrases(message_words))
