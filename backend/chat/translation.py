import json
import urllib.error
import urllib.parse
import urllib.request

MYMEMORY_URL = "https://api.mymemory.translated.net/get"

SUPPORTED_LANGUAGES = {
    "en": "English",
    "sw": "Kiswahili",
    "fr": "French",
    "es": "Spanish",
    "de": "German",
    "ar": "Arabic",
    "pt": "Portuguese",
    "it": "Italian",
    "hi": "Hindi",
    "zh": "Chinese",
    "ja": "Japanese",
}

class TranslationError(Exception):
    """
    Raised when the translation provider
    cannot translate text.
    """

def split_text(text, max_bytes=450):
    """
    Split text into chunks that fit within the provider's
    500-byte request limit.

    Chunks are split at word boundaries
    where possible.
    """

    words = text.split()
    chunks = []

    current_chunk = ""

    for word in words:
        if len(word.encode("utf-8")) > max_bytes:
            raise TranslationError(
                "A word in this message is too long to translate."
            )

        candidate = f"{current_chunk}{word}".strip()

        if len(candidate.encode("utf-8")) <= max_bytes:
            current_chunk = candidate
        else:
            if current_chunk:
                chunks.append(current_chunk)
                current_chunk = word

    if current_chunk:
        chunks.append(current_chunk)

    return chunks

def translate_text(text, source_language, target_language):
    """
    Translate text using the MyMemory translation API.
    The API is called separately for each chunk to respect
    its request-size limit.
    """

    if not text or not text.strip():
        raise TranslationError("There is no text to translate.")

    if source_language not in SUPPORTED_LANGUAGES:
        raise TranslationError(
            "Unsupported source language."
        )

    if target_language not in SUPPORTED_LANGUAGES:
        raise TranslationError("Unsupported target language.")

    if source_language == target_language:
        return text

    chunks = split_text(text)
    translated_chunks = []

    for chunk in chunks:
        parameters = urllib.parse.urlencode({
            "q": chunk,
            "langpair": f"{source_language}|{target_language}",
        })

        request = urllib.request.Request(
            f"{MYMEMORY_URL}?{parameters}",
            headers={
                "User-Agent": "TealTieChat/1.0",
            }
        )

        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                data = json.loads(response.read().decode("utf-8"))

        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
            raise TranslationError(
                "The translation service is temporarily unavailable."
            )

        if data.get("responseStatus") != 200:
            raise TranslationError(
                "The translation provider could not translate this message."
            )

        translated = (
            data.get("responseData", {})
            .get("translatedText", "")
            .strip()
        )

        if not translated:
            raise TranslationError(
                "The translation provider returned an empty result."
            )

        translated_chunks.append(translated)

    return " ".join(translated_chunks)