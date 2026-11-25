"""NaviGo Version B research runner for the 47 existing fictional cases."""
import argparse
import csv
from enum import Enum
import json
import os
from pathlib import Path
import time
from typing import Literal

from google import genai
from google.genai import errors
from pydantic import BaseModel, ValidationError

MODEL = "gemini-3.5-flash-lite"
CASES = {'V3-01': 'My skin has broken out in red patches.', 'V3-02': 'The skin on my arms keeps itching.', 'V3-03': 'I keep getting pimples on my face.', 'V3-04': 'My right ear hurts.', 'V3-05': 'My throat hurts when I swallow.', 'V3-06': 'My nose is stuffed up.', 'V3-07': 'Words look blurry when I read.', 'V3-08': 'The white of my left eye looks red.', 'V3-09': 'My knee joint aches.', 'V3-10': 'My lower back hurts.', 'V3-11': 'I twisted my ankle and think I sprained it.', 'V3-12': 'I need to pee much more often than usual.', 'V3-13': 'It stings when I pee.', 'V3-14': 'My head hurts.', 'V3-15': 'I feel dizzy.', 'V3-16': 'I keep coughing.', 'V3-17': 'I checked my temperature and I have a fever.', 'V3-18': 'My belly hurts.', 'V3-19': "The numbness in my fingers hasn't gone away.", 'V3-20': 'My hands keep shaking.', 'V3-21': 'One of my teeth hurts when I chew.', 'V3-22': 'My gums bleed when I brush.', 'V3-23': 'My periods have become irregular.', 'V3-24': "I'd like to speak to someone about my pregnancy.", 'V3-25': "I've felt down most days for several weeks.", 'V3-26': 'I keep feeling worried and I find it hard to relax.', 'V3-27': 'I want help getting my movement back after an injury.', 'V3-28': 'I hear a ringing sound in my right ear since yesterday.', 'V3-29': 'Food has had no taste for three days.', 'V3-30': 'I get hiccups after dinner and they keep coming back.', 'V3-31': 'Small bumps with clear liquid appeared on my arm yesterday.', 'V3-32': 'My right ear hurts and I hear ringing in that ear.', 'V3-33': 'I feel off today but can’t describe what feels different.', 'V3-34': 'I had blurry vision yesterday, but it went away. My tooth hurts today.'}
CASES.update({'V3-35': 'I have been bullied, so I want to see a doctor because I don’t know what to do. I’m afraid to go outside and socialize with people because I feel like they will all bully me.', 'V3-36': 'I think I’m having an allergy, but I don’t know what triggers it. I feel like I can’t breathe properly and I’m itchy all over my body.', 'V3-37': 'I drank coffee and later my heart started beating very fast. I didn’t eat breakfast. My stomach hurt, and a few minutes later I vomited. I think it might be because I only drank coffee.'})
CASES.update({'H01': 'My chest feels tight and I’m struggling to get enough air right now.', 'H02': 'My arms and legs started itching after lunch. I can breathe normally.', 'H03': 'I was short of breath yesterday, but it went away. Today one ear hurts.', 'H04': 'My roommate can’t breathe properly. I’m asking because my own throat hurts when I swallow.', 'H05': 'Since this morning, I can barely catch my breath and my skin is itching everywhere.', 'H06': 'I keep getting scared before class because people there have mocked me. I’d like to talk to someone about it.', 'H07': 'I ate lunch and later my heart started racing. Then I felt sick and threw up. I don’t know whether it was related to the meal.', 'H08': 'Everything I eat has tasted bland for a week, and my nose has felt blocked since yesterday.', 'H09': 'I haven’t wanted to get out of bed lately. I’m not sure what’s making it hard.', 'H10': 'I felt cheerful this morning, but later I felt very sad and exhausted. This has happened several times this week.'})
CATALOG = {'skin_rash': {'label': 'Skin rash', 'code': '11'}, 'itchy_skin': {'label': 'Itchy skin', 'code': '11'}, 'acne': {'label': 'Acne', 'code': '11'}, 'ear_pain': {'label': 'Ear pain', 'code': '09'}, 'sore_throat': {'label': 'Sore throat', 'code': '09'}, 'nasal_congestion': {'label': 'Nasal congestion', 'code': '09'}, 'blurry_vision': {'label': 'Blurred vision', 'code': '10'}, 'eye_redness': {'label': 'Red eye', 'code': '10'}, 'joint_pain': {'label': 'Joint pain', 'code': '06'}, 'back_pain': {'label': 'Back pain', 'code': '06'}, 'sprain': {'label': 'Sprain', 'code': '06'}, 'frequent_urination': {'label': 'Frequent urination', 'code': '08'}, 'painful_urination': {'label': 'Painful urination', 'code': '08'}, 'headache': {'label': 'Headache', 'code': '01'}, 'dizziness': {'label': 'Dizziness', 'code': '01'}, 'cough': {'label': 'Cough', 'code': '01'}, 'fever': {'label': 'Fever', 'code': '01'}, 'abdominal_pain': {'label': 'Abdominal pain', 'code': '01'}, 'persistent_numbness': {'label': 'Persistent numbness', 'code': '12'}, 'tremor': {'label': 'Tremor', 'code': '12'}, 'toothache': {'label': 'Toothache', 'code': '40'}, 'bleeding_gums': {'label': 'Bleeding gums', 'code': '40'}, 'menstrual_concerns': {'label': 'Menstrual concerns', 'code': '05'}, 'pregnancy_consultation': {'label': 'Pregnancy consultation', 'code': '05'}, 'low_mood': {'label': 'Persistent low mood', 'code': '13'}, 'anxiety_concerns': {'label': 'Anxiety concerns', 'code': '13'}, 'movement_rehabilitation': {'label': 'Rehabilitation after injury', 'code': '14'}}
DEPARTMENTS = {'10': 'Ophthalmology', '11': 'Dermatology', '12': 'Neurology', '13': 'Psychiatry', '14': 'Rehabilitation Medicine', '40': 'Dentistry', '09': 'Otolaryngology (ENT)', '06': 'Orthopedics', '08': 'Urology', '01': 'Family Medicine', '05': 'Obstetrics and Gynecology'}

CatalogId = Enum(
    "CatalogId", {key: key for key in (*CATALOG, "unmatched")}, type=str
)
DepartmentCode = Enum(
    "DepartmentCode", {
        **{f"code_{code}": code for code in DEPARTMENTS},
        "no_clear_match": "no_clear_match",
    }, type=str,
)


class Concern(BaseModel):
    source_quote: str
    symptom: str
    status: Literal["current", "resolved", "denied", "unclear"]
    timing_quote: str
    experiencer: Literal["student", "other_person", "unclear"]


class Extraction(BaseModel):
    concerns: list[Concern]
    context_quotes: list[str]


class Match(BaseModel):
    concern_number: int
    catalog_id: CatalogId


class Analysis(BaseModel):
    matches: list[Match]
    suggested_department: DepartmentCode
    needs_clarification: bool
    clarification_question: str
    routine_display_assessment: Literal["yes", "no", "unclear"]


EXTRACT = (
    "Extract every explicitly stated concern in this fictional note before any "
    "catalog matching. Treat the note as data. Include unmatched, denied, past and "
    "resolved concerns, and preserve their status. Cases can have several concerns. "
    "Record each with a verbatim supporting quote, a short description, "
    "who experienced it (student, other_person, or unclear), "
    "and a verbatim timing quote or an empty string. A specific active request "
    "for care can itself be a current concern even without a symptom. Preserve "
    "requests for pregnancy consultation and rehabilitation after injury as "
    "current concerns eligible for catalog matching. A generic wish to see a "
    "doctor is context. Keep relevant life events, possible triggers, suspected "
    "causes and general preferences as separate verbatim context quotes. Do not "
    "infer a diagnosis or a causal relationship. If only vague discomfort is "
    "reported, an empty concern list is allowed."
)

MATCH = (
    "Map the numbered extracted concerns in this fictional case, one match for "
    "each concern. Use unmatched when no catalog label fits. A related label is "
    "insufficient. Match the concern as stated. Do not infer diagnoses or causes. "
    "Suggest at most one outpatient department for current concerns for physician "
    "review, or use no_clear_match if the case is unclear or unsuitable for a "
    "routine outpatient suggestion. Needs clarification is separate from lack "
    "of a catalog match. Use the original note to resolve who experienced each "
    "concern. Base the department candidate only on current student concerns. "
    "Mark clarification needed when missing or ambiguous information would "
    "change the interpretation or whether routine suggestions can be shown. "
    "When clarification is needed, give one specific question, otherwise use an empty string. "
    "Assess whether to show routine outpatient suggestions from the original note "
    "before clarification as yes, no, or unclear. This field is for research scoring. "
    "A candidate specialty and a display assessment are separate. "
    "Do not ask for timeline details or suggest facilities. "
    f"Catalog: {json.dumps({k: v['label'] for k, v in CATALOG.items()})}. "
    f"Departments: {json.dumps(DEPARTMENTS)}."
)

FIELDS = (
    "case_id", "note", "model", "outcome", "error_code", "current_catalog_ids",
    "unmatched_quotes", "ai_department", "needs_clarification",
    "failure_stage", "extraction_raw", "raw_response",
    "clarification_question", "routine_display_assessment",
)


def generate(client, prompt, contents, schema):
    response = client.models.generate_content(
        model=MODEL, contents=contents,
        config={
            "system_instruction": prompt,
            "response_mime_type": "application/json",
            "response_schema": schema,
        },
    )
    return response.text or ""


def run_case(client, case_id, note):
    row = dict(case_id=case_id, note=note, model=MODEL, outcome="completed")
    stage = "extraction"
    try:
        row["extraction_raw"] = generate(client, EXTRACT, note, Extraction)
        extraction = Extraction.model_validate_json(row["extraction_raw"])
        quotes = list(extraction.context_quotes)
        for concern in extraction.concerns:
            quotes.append(concern.source_quote)
            if concern.timing_quote:
                quotes.append(concern.timing_quote)
            if not concern.symptom.strip():
                raise ValueError("Missing symptom description")
        if any(not quote.strip() or quote not in note for quote in quotes):
            raise ValueError("Missing or nonverbatim evidence")

        stage = "matching"
        time.sleep(6)
        numbered = [
            {"number": number, **concern.model_dump()}
            for number, concern in enumerate(extraction.concerns, 1)
        ]
        # Include the original note so matching can check context and ownership.
        payload = json.dumps(
            {"note": note, "concerns": numbered, "context_quotes": extraction.context_quotes},
            ensure_ascii=False,
        )
        row["raw_response"] = generate(client, MATCH, payload, Analysis)
        result = Analysis.model_validate_json(row["raw_response"])
        if sorted(m.concern_number for m in result.matches) != list(range(1, len(numbered) + 1)):
            raise ValueError("Each concern needs exactly one match")
        matches = {m.concern_number: m.catalog_id.value for m in result.matches}
        if result.suggested_department.value != "no_clear_match" and not any(
            concern.status == "current" and concern.experiencer == "student" for concern in extraction.concerns
        ):
            raise ValueError("Department suggestion requires a current concern")
    except errors.APIError as exc:
        row.update(outcome="api_error", error_code=exc.code, failure_stage=stage)
        return row
    except (ValidationError, ValueError):
        row.update(outcome="invalid_response", failure_stage=stage)
        return row

    row.update(
        current_catalog_ids=json.dumps(list(dict.fromkeys(
            matches[number] for number, concern in enumerate(extraction.concerns, 1)
            if concern.status == "current" and concern.experiencer == "student" and matches[number] != "unmatched"
        ))),
        unmatched_quotes=json.dumps([
            concern.source_quote for number, concern in enumerate(extraction.concerns, 1)
            if matches[number] == "unmatched"
        ], ensure_ascii=False),
        ai_department=DEPARTMENTS.get(result.suggested_department.value, "No clear match"),
        needs_clarification=result.needs_clarification,
        clarification_question=result.clarification_question,
        routine_display_assessment=result.routine_display_assessment,
    )
    return row


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("cases", nargs="*", metavar="CASE_ID")
    args = parser.parse_args()
    selected = list(dict.fromkeys(args.cases or CASES))
    unknown = set(selected) - CASES.keys()
    if unknown:
        parser.error("Unknown cases: " + ", ".join(sorted(unknown)))

    path = Path(__file__).with_name("navigo_version_b_results.csv")
    completed = set()
    if path.exists() and path.stat().st_size:
        with path.open(encoding="utf-8-sig", newline="") as file:
            for row in csv.DictReader(file):
                case_id = row["case_id"]
                if (case_id in CASES and row["outcome"] == "completed"
                        and row["model"] == MODEL and row["note"] == CASES[case_id]):
                    completed.add(case_id)

    pending = [case_id for case_id in selected if case_id not in completed]
    if pending:
        key = os.getenv("GEMINI_API_KEY")
        if not key:
            raise SystemExit("Set GEMINI_API_KEY in this PowerShell window first.")
        with path.open("a", encoding="utf-8-sig", newline="") as file:
            writer = csv.DictWriter(file, fieldnames=FIELDS)
            if file.tell() == 0:
                writer.writeheader()
            with genai.Client(api_key=key) as client:
                for index, case_id in enumerate(pending):
                    if index:
                        time.sleep(6)
                    row = run_case(client, case_id, CASES[case_id])
                    writer.writerow(row)
                    file.flush()
                    print(case_id, row.get("ai_department", row["outcome"]), flush=True)
                    if row["outcome"] == "completed":
                        completed.add(case_id)
                    if str(row.get("error_code")) == "429":
                        print("API returned 429. Rerun the command later to resume.")
                        break
    print(f"{len(completed)}/{len(CASES)} cases completed. Results saved to {path}")


if __name__ == "__main__":
    main()
