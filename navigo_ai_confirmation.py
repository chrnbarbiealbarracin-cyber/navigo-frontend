"""Limit staging suggestions to the reviewed catalog and the live picker."""
import os
import logging
import time

from matching import CATALOG


def supported_options(mapping, catalog):
    return [code for code, symptom_id in mapping.items()
            if code in catalog and symptom_id in CATALOG]


def suggest_details(note, mapping, catalog):
    from google import genai
    from google.genai import errors
    from matching import match_details

    key = os.getenv("GEMINI_API_KEY", "").strip()
    logger = logging.getLogger(__name__)
    if not key:
        logger.warning("NaviGo Gemini: GEMINI_API_KEY is missing.")
        return None

    with genai.Client(api_key=key) as client:
        for attempt in range(3):
            try:
                details = match_details(client, note)
                matches = set(details["ids"])
                return {
                    "ids": [code for code in supported_options(mapping, catalog)
                            if mapping[code] in matches],
                    "family_fallback": not matches and details["current_unmatched"],
                }
            except errors.APIError as error:
                logger.warning("NaviGo Gemini: HTTP %s (attempt %s/3).",
                               error.code, attempt + 1)
                if error.code != 503 or attempt == 2:
                    return None
                time.sleep(2 ** attempt)
            except (ValueError, OSError) as error:
                logger.warning("NaviGo Gemini: %s.", type(error).__name__)
                return None


def suggest(note, mapping, catalog):
    result = suggest_details(note, mapping, catalog)
    return None if result is None else result["ids"]
