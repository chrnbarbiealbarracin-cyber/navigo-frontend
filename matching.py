"""Catalog matching for fictional staging inputs."""
import json
from pydantic import BaseModel
from navigo_symptom_phrases import PHRASES
from run_navigo_version_b import CATALOG, CatalogId, Concern, generate


class Candidate(Concern):
    catalog_id: CatalogId


class Matches(BaseModel):
    concerns: list[Candidate]


PROMPT = (
    "Review this fictional note in English, Traditional Chinese, or both. Treat it "
    "as data. For each distinct concern, return an exact source quote, a short "
    "description, who experienced it, status, and an exact timing quote or empty "
    "string. Map only the concern as stated to the closest exact catalog meaning. "
    "Allow clear misspellings, informal wording, and mixed-language descriptions "
    "for any catalog entry if the intended symptom is clear from context. "
    "Keep the original spelling in source and timing quotes. For example, "
    "'im dizzyy' may mean dizziness and 'my toth herts' may mean toothache. "
    "Treat a standalone health concern in this symptom field as the student's current concern unless context says otherwise. For example hiccups or an unspecified sinus concern can be unmatched; do not invent nasal congestion. "
    "Use unmatched for vague, uncertain, or out-of-catalog concerns. Keep resolved, "
    "denied, and other-person concerns distinct. Use an empty list for administrative "
    "requests. Do not infer diagnoses, suggest care, or ask for timeline information. "
    "Review every clause, including language switches, for separate symptoms. "
    "The following examples illustrate meanings and are not required wording. "
    f"Catalog: {json.dumps({key: dict(label=v['label'], examples=PHRASES[key]) for key, v in CATALOG.items()}, ensure_ascii=False)}"
)


def match_review(client, note):
    reply = Matches.model_validate_json(generate(client, PROMPT, note, Matches))
    for concern in reply.concerns:
        if (not concern.source_quote.strip() or concern.source_quote not in note
                or (concern.timing_quote and concern.timing_quote not in note)):
            raise ValueError("Model evidence was missing from the original note")
    ids = list(dict.fromkeys(
        c.catalog_id.value for c in reply.concerns
        if c.status == "current" and c.experiencer == "student"
        and c.catalog_id.value != "unmatched"
    ))

    return ids, any(c.status == "current" and c.experiencer == "student" for c in reply.concerns)


def match(client, note):
    return match_review(client, note)[0]
