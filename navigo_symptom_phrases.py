"""Conservative bilingual phrases keyed by the reviewed backend symptom IDs."""
from difflib import SequenceMatcher
import re
import unicodedata

PHRASES = {
    "skin_rash": ("I have a rash", "My skin broke out in a rash", "我皮膚起疹子", "我身上有紅疹"),
    "itchy_skin": ("My skin is itchy", "My skin keeps itching", "我皮膚很癢", "我皮膚一直癢"),
    "acne": ("I keep getting pimples", "I have pimples on my face", "我一直長痘痘", "我臉上長痘痘"),
    "ear_pain": ("My ear hurts", "I have an earache", "我耳朵痛", "我的耳朵很痛"),
    "sore_throat": ("My throat hurts", "My throat hurts when I swallow", "我喉嚨痛", "我吞口水時喉嚨痛"),
    "nasal_congestion": ("My nose feels blocked", "My nose is stuffed up", "我鼻子塞住了", "我鼻塞"),
    "blurry_vision": ("My eyes are blurry", "My vision is blurry", "Blurry vision", "我看東西很模糊", "我的視力很模糊"),
    "eye_redness": ("My eye looks red", "My eyes are red", "我眼睛紅紅的", "我的眼睛發紅"),
    "joint_pain": ("My joints hurt", "My joints are aching", "我的關節很痛", "我關節痛"),
    "back_pain": ("My back hurts", "My back aches", "我的背很痛", "我背痛"),
    "sprain": ("I twisted my ankle", "I sprained my ankle", "我扭到腳踝", "我腳踝扭傷了"),
    "frequent_urination": ("I keep needing to pee", "I pee more often than usual", "我一直想尿尿", "我最近一直跑廁所尿尿"),
    "painful_urination": ("It hurts when I pee", "It burns when I pee", "我尿尿會痛", "我小便時會痛"),
    "headache": ("My head hurts", "I have a headache", "我頭很痛", "我頭痛"),
    "dizziness": ("I feel dizzy", "Im dizzy", "I'm dizzy", "我覺得頭暈", "我頭暈"),
    "cough": ("I keep coughing", "I have a cough", "我一直咳嗽", "我在咳嗽"),
    "fever": ("I have a fever", "I'm running a fever", "我發燒了", "我在發燒"),
    "abdominal_pain": ("My stomach hurts", "My belly hurts", "我肚子痛", "我的肚子很痛"),
    "persistent_numbness": ("My hand stays numb", "My foot has been numb for days", "我的手一直麻", "我的腳麻了好幾天"),
    "tremor": ("My hands keep shaking", "My hands are trembling", "我的手一直抖", "我手一直顫抖"),
    "toothache": ("My tooth hurts", "I have a toothache", "我牙齒痛", "我牙痛"),
    "bleeding_gums": ("My gums bleed", "My gums bleed when I brush", "我牙齦流血", "我刷牙時牙齦會流血"),
    "menstrual_concerns": ("My periods are irregular", "I have period cramps", "我月經不規律", "我有經痛"),
    "pregnancy_consultation": ("I want advice about my pregnancy", "I want a pregnancy checkup", "我想諮詢懷孕相關問題", "我想做產檢"),
    "low_mood": ("I've been feeling down for weeks", "I have felt low for weeks", "我情緒低落好幾週了", "我一直覺得心情低落"),
    "anxiety_concerns": ("I've been feeling very anxious", "I keep feeling anxious", "我一直覺得很焦慮", "我最近一直很焦慮"),
    "movement_rehabilitation": ("I need rehab after my injury", "I want physical therapy after my injury", "我受傷後想做復健", "我想做受傷後的復健"),
}


def normalize(text):
    return " ".join(unicodedata.normalize("NFKC", text).casefold().replace("’", "'").split())


def symptom_phrase(text):
    phrase = re.sub(r" (?:today|right now|now)$", "", normalize(text))
    phrase = re.sub(r"^i have\s+(?:(?:a|an)\s+)?", "", phrase)
    return re.sub(r"\b(?:blur|blurred) vision\b", "blurry vision", phrase)


def phrase_symptom_ids(note, labels=None):
    """Match complete clauses and uniquely close English phrases for confirmation."""
    clauses = re.split(r"[.!?。！？,，、;；\n]|\band\b|而且|以及", normalize(note.replace("\n", "。")))
    vocabulary = {
        sid: {symptom_phrase(variant) for variant in (*variants, *(labels or {}).get(sid, ()))}
        for sid, variants in PHRASES.items()
    }
    found = set()
    for raw in clauses:
        clause = symptom_phrase(raw)
        exact = {sid for sid, variants in vocabulary.items() if clause in variants}
        if exact:
            found.update(exact)
            continue
        if not re.fullmatch(r"[a-z' ]{8,45}", clause):
            continue
        # Keep subjects and ordinary context words exact. A misspelled
        # symptom phrase can vary in one word only.
        words = clause.split()
        if re.search(r"\b(?:no|not|never|without|might|maybe|used|had|was|were)\b", clause):
            continue
        candidates = set()
        for sid, variants in vocabulary.items():
            for variant in variants:
                other = variant.split()
                if len(words) != len(other):
                    continue
                differences = [(index, actual, expected)
                               for index, (actual, expected) in enumerate(zip(words, other))
                               if actual != expected]
                if len(differences) == 1:
                    index, actual, expected = differences[0]
                    if index and min(len(actual), len(expected)) >= 4 and SequenceMatcher(
                        None, actual, expected, autojunk=False
                    ).ratio() >= .85:
                        candidates.add(sid)
        if len(candidates) == 1:
            found.update(candidates)
    return found
