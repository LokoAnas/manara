"""Scenario-aware mock AI (AI_MODE=mock).

Returns schema-valid objects for every prompt in PLAN Appendix A, routed by
keyword so the demo story of PLAN §2 plays end to end without any model:

  water question      -> answer sourced from Notice #3
  generator question  -> answer / rumour verdict sourced from Notice #4
  Mrs. Weber report   -> medical_power + address + lives_alone
  translations        -> "[xx] ..." with every digit preserved (number guard)

Everything here is deterministic. Switch AI_MODE=live and the same call sites
go to Lemonade instead.
"""
from __future__ import annotations

import re

from ..util import normalize_text, truncate_sentence
from .keywords import classify_category, classify_skills

LANG_NAMES = {
    "de": "Deutsch",
    "de-LS": "Leichte Sprache",
    "en": "English",
    "ar": "العربية",
    "tr": "Türkçe",
    "uk": "Українська",
    "ru": "Русский",
    "pl": "Polski",
}

# --------------------------------------------------------------------------- #
# canned answers per topic and language (demo content, fictional notices)
# --------------------------------------------------------------------------- #
WATER = {
    "de": "Sie können das Leitungswasser trinken. Die Wasserwerke melden laut Aushang Nr. 3 keine Einschränkung. Füllen Sie trotzdem einige Flaschen als Vorrat ab. Bei Geschmack oder Trübung fragen Sie am Tresen nach.",
    "de-LS": "Das Wasser aus dem Hahn ist sicher.\nSie können es trinken.\nFüllen Sie trotzdem Flaschen voll.\nSo haben Sie einen Vorrat.",
    "en": "You can drink the tap water. According to Notice #3 the waterworks report no restriction. Still fill a few bottles as a reserve. If the water tastes odd or looks cloudy, ask at the counter.",
    "ar": "يمكنك شرب ماء الصنبور. وفقًا للإعلان رقم 3 لا توجد قيود من شركة المياه. املأ بعض الزجاجات كاحتياطي. إذا تغيّر الطعم أو اللون، اسأل الموظفين عند المكتب.",
    "tr": "Musluk suyunu içebilirsiniz. 3 numaralı duyuruya göre su idaresi bir kısıtlama bildirmiyor. Yine de birkaç şişe yedek doldurun. Tat veya bulanıklık fark ederseniz danışmaya sorun.",
    "uk": "Воду з крана пити можна. Згідно з оголошенням № 3 водоканал не повідомляє про обмеження. Усе ж наберіть кілька пляшок про запас. Якщо смак або колір зміниться, запитайте персонал.",
    "ru": "Водопроводную воду можно пить. Согласно объявлению № 3 водоканал не сообщает об ограничениях. Всё же наберите несколько бутылок про запас. Если вкус или цвет изменится, спросите персонал.",
    "pl": "Wodę z kranu można pić. Zgodnie z ogłoszeniem nr 3 wodociągi nie zgłaszają ograniczeń. Mimo to napełnij kilka butelek na zapas. Jeśli smak lub barwa się zmieni, zapytaj przy ladzie.",
}
GENERATORS = {
    "de": "Alle mobilen Notstromaggregate bleiben in Steglitz-Zehlendorf. Aushang Nr. 4 nennt die Standorte im Bezirk. Es werden keine Geräte in andere Länder gebracht. Fragen Sie am Tresen nach dem nächsten Standort.",
    "de-LS": "Die Not-Strom-Geräte bleiben hier im Bezirk.\nDas steht in Aushang Nr. 4.\nEs geht kein Gerät weg.\nFragen Sie am Tresen nach dem Standort.",
    "en": "All mobile emergency generators stay in Steglitz-Zehlendorf. Notice #4 lists the locations in the district. No units are sent to other countries. Ask at the counter for the nearest location.",
    "ar": "جميع مولدات الطوارئ المتنقلة تبقى في شتيغليتس-تسيلندورف. يذكر الإعلان رقم 4 المواقع في الحي. لم تُرسل أي أجهزة إلى بلد آخر. اسأل عند المكتب عن أقرب موقع.",
    "tr": "Tüm mobil acil durum jeneratörleri Steglitz-Zehlendorf'ta kalıyor. 4 numaralı duyuru ilçedeki konumları listeliyor. Başka ülkelere cihaz gönderilmiyor. En yakın konumu danışmadan sorun.",
    "uk": "Усі мобільні аварійні генератори залишаються у Штегліц-Целендорфі. Оголошення № 4 перелічує місця в районі. Жодного пристрою не відправлено в інші країни. Запитайте персонал про найближче місце.",
    "ru": "Все мобильные аварийные генераторы остаются в Штеглиц-Целендорфе. Объявление № 4 перечисляет места в районе. Никакие устройства не отправлены в другие страны. Спросите персонал о ближайшем месте.",
    "pl": "Wszystkie mobilne generatory awaryjne zostają w Steglitz-Zehlendorf. Ogłoszenie nr 4 wymienia lokalizacje w dzielnicy. Żadne urządzenia nie są wysyłane do innych krajów. Zapytaj przy ladzie o najbliższą lokalizację.",
}
LEUCHTTURM = {
    "de": "Der Leuchtturm im Rathaus Zehlendorf ist rund um die Uhr offen. Laut Aushang Nr. 1 gibt es dort Information, Notrufe und einen warmen Raum. Kommen Sie zum Tresen, wenn Sie Hilfe brauchen. Melden Sie uns auch Nachbarn, die Hilfe brauchen.",
    "en": "The Leuchtturm at Rathaus Zehlendorf is open around the clock. Notice #1 says it offers information, emergency calls and a warm room. Come to the counter if you need help. Tell us about neighbours who need help too.",
    "ar": "مركز الطوارئ في بلدية تسيلندورف مفتوح على مدار الساعة. يذكر الإعلان رقم 1 أنه يوفر المعلومات ومكالمات الطوارئ وغرفة دافئة. توجّه إلى المكتب إذا احتجت المساعدة.",
}
TOPIC_SOURCES = {"water": "notice:3", "generators": "notice:4", "leuchtturm": "notice:1"}

WATER_WORDS = ["wasser", "leitungswasser", "trinkwasser", "water", "tap water", "musluk suyu", "suyu", "icilebilir", "вода", "воду", "woda", "kranu", "ماء", "الماء", "الصنبور", "trinkbar", "trinken"]
GENERATOR_WORDS = ["generator", "generatoren", "aggregat", "aggregate", "notstrom", "jenerator", "jenerator", "генератор", "генератори", "мولد", "مولدات", "ukraine", "ukrayna", "україн", "украин", "اوكرانيا", "أوكرانيا"]
LEUCHTTURM_WORDS = ["leuchtturm", "rathaus", "offen", "geoffnet", "open", "anlaufstelle", "hilfe bekommen"]


def _topic_of(question: str) -> str | None:
    h = normalize_text(question)
    if any(normalize_text(w) in h for w in GENERATOR_WORDS):
        return "generators"
    if any(normalize_text(w) in h for w in WATER_WORDS):
        return "water"
    if any(normalize_text(w) in h for w in LEUCHTTURM_WORDS):
        return "leuchtturm"
    return None


def _pick(table: dict[str, str], lang: str) -> str:
    return table.get(lang) or table.get("de", "")


# --------------------------------------------------------------------------- #
# prompt handlers
# --------------------------------------------------------------------------- #
_SENTENCE_RE = re.compile(r"(?<=[.!?])\s+")


def _first_sentences(text: str, n: int) -> str:
    return " ".join(_SENTENCE_RE.split(text.strip())[:n])


def _best(sources: list[dict], kind: str) -> dict | None:
    hits = [s for s in sources if s.get("type") == kind]
    return max(hits, key=lambda s: s.get("score", 0.0)) if hits else None


# Hash embeddings are lexical, so weak overlaps ("help", "need") are common.
# The mock only answers from guidance above this score; the live model judges
# relevance itself.
MOCK_MIN_GUIDE_SCORE = 0.25
# Guidance strong enough to add to a canned notice answer.
STRONG_GUIDE_SCORE = 0.5


def _incident_line(incident: dict) -> str:
    x = incident.get("extra") or {}
    status = x.get("status", "")
    status_note = "" if status == "active" else f" (status: {status.replace('_', ' ')})"
    return f"{x.get('title', '')}{status_note}. {_first_sentences(x.get('description', ''), 2)}"


def _strong(incident: dict | None, guide: dict | None) -> bool:
    """The incident leads only when the question is clearly about it."""
    if not incident:
        return False
    if not guide:
        return True
    return incident["score"] > guide["score"] + 0.05


def _ask_from_retrieval(v: dict) -> dict | None:
    """Answer from what retrieval found, keeping guidance and simulated
    incidents visibly apart. The mock cannot translate: the answer is in the
    language of the source text."""
    sources = v.get("sources") or []
    label = v.get("simulated_label", "SIMULATED – NOT A REAL INCIDENT")
    incident = _best(sources, "incident")
    guide = _best(sources, "kb")
    if guide and guide["score"] < MOCK_MIN_GUIDE_SCORE:
        guide = None
    if _strong(incident, guide):
        category = (incident.get("extra") or {}).get("category")
        return {
            "answer": f"{label}: {_incident_line(incident)}",
            "used_sources": [incident["id"]],
            "confidence": 0.75,
            "suggest_action": "report_need" if category == "assistance" else "none",
        }
    if guide:
        answer = _first_sentences(guide["text"], 4)
        used = [guide["id"]]
        action = "none"
        if incident:  # a related local warning, clearly separated from the guidance
            answer += f"\n\nRelated local warning – {label}: {_incident_line(incident)}"
            used.append(incident["id"])
            if (incident.get("extra") or {}).get("category") == "assistance":
                action = "report_need"
        return {"answer": answer, "used_sources": used, "confidence": 0.8, "suggest_action": action}
    return None


def _ask_answer(v: dict) -> dict:
    lang = v.get("lang", "de")
    question = v.get("question", "")
    available = v.get("available_source_ids") or []
    topic = _topic_of(question)
    # the scripted demo story (PLAN §2) keeps its canned answers, unless a
    # simulated incident matches the question better
    sources = v.get("sources") or []
    guide = _best(sources, "kb")
    if topic and not _strong(_best(sources, "incident"), guide):
        source_id = TOPIC_SOURCES[topic]
        table = {"water": WATER, "generators": GENERATORS, "leuchtturm": LEUCHTTURM}[topic]
        if source_id in available or not available:
            answer, used = _pick(table, lang), [source_id]
            # English questions also get strongly matching English guidance
            if lang == "en" and guide and guide["score"] >= STRONG_GUIDE_SCORE:
                answer += " " + _first_sentences(guide["text"], 2)
                used.append(guide["id"])
            return {"answer": answer, "used_sources": used, "confidence": 0.86, "suggest_action": "none"}
    retrieved = _ask_from_retrieval(v)
    if retrieved:
        return retrieved
    # anything the (mock) sources do not cover -> the honest no-info path
    return {"answer": "", "used_sources": [], "confidence": 0.0, "suggest_action": "ask_staff"}


_FLOOR_RE = re.compile(r"(\d+)\s*\.?\s*(?:og|obergeschoss|stock|etage|floor)", re.I)
_AGE_RE = re.compile(r"(\d{2,3})\s*(?:jahre|jährig|jahrig|years|yaş|років|лет|lat)", re.I)
_ADDRESS_RE = re.compile(
    r"([A-ZÄÖÜ][\wäöüß\-]*(?:stra(?:ß|ss)e|str\.?|weg|allee|damm|chaussee|platz|ring|gasse))\s*(\d+[a-z]?)?",
    re.I,
)
_NAME_RE = re.compile(r"\b(?:Frau|Herr|Herrn|Mrs\.?|Mr\.?|Ms\.?)\s+([A-ZÄÖÜ][\wäöüß\-]+)")
ALONE_WORDS = ["lebt allein", "wohnt allein", "lives alone", "alleine", "allein zu hause", "sam", "одна", "сама"]


def _extract_need(v: dict) -> dict:
    text = v.get("text", "")
    h = normalize_text(text)
    category = classify_category(text)

    address = None
    m = _ADDRESS_RE.search(text)
    if m:
        address = (m.group(1) + (" " + m.group(2) if m.group(2) else "")).strip()
    floor = None
    mf = _FLOOR_RE.search(text)
    if mf:
        floor = f"{mf.group(1)}. OG"
    age = None
    ma = _AGE_RE.search(text)
    if ma:
        age = int(ma.group(1))
    name = None
    mn = _NAME_RE.search(text)
    if mn:
        name = mn.group(1)
    lives_alone = True if any(normalize_text(w) in h for w in ALONE_WORDS) else None

    urgency = "high" if category in ("medical_power", "medical_urgent") else "normal"
    if category in ("information",):
        urgency = "low"
    return {
        "person_name": name,
        "address": address,
        "floor": floor,
        "lives_alone": lives_alone,
        "age": age,
        "person_lang": None,
        "category": category,
        "symptoms_or_device": None,
        "summary_de": truncate_sentence(text.replace("\n", " ").strip(), 140),
        "urgency_suggestion": urgency,
    }


def _normalize_skills(v: dict) -> dict:
    return {"skills": classify_skills(v.get("text", ""))}


def _translate(v: dict) -> dict:
    lang = v.get("lang", "en")
    text = v.get("text_de", "")
    # digits are copied verbatim, so the deterministic number guard really passes
    return {"text": f"[{lang}] {text}"}


def _leichte_sprache(v: dict) -> dict:
    text = v.get("text_de", "")
    parts = [p.strip() for p in re.split(r"(?<=[.!?])\s+", text) if p.strip()]
    return {"text": "[de-LS] " + "\n".join(parts)}


def _back_translate(v: dict) -> dict:
    text = v.get("text", "")
    return {"text_de": re.sub(r"^\[[\w-]+\]\s*", "", text)}


CANON = {
    "generators": ("Werden Notstromaggregate in die Ukraine gebracht?", "power_eta", True),
    "water": ("Ist das Leitungswasser trinkbar?", "water", False),
    "leuchtturm": ("Was bietet der Leuchtturm an?", "shelter", False),
}


# Topic keywords for the radar. The real model classifies; the mock matches.
TOPIC_WORDS: dict[str, list[str]] = {
    "power_eta": ["strom", "stromausfall", "elektrik", "power", "prad", "свет", "електрик", "электрич",
                  "kehrt zuruck", "wieder", "prognose", "ne zaman gelecek", "kiedy wroci"],
    "water": ["wasser", "water", "suyu", "вода", "воду", "woda", "kranu", "ماء", "الصنبور", "abkochen"],
    "heat": ["kalt", "warm", "aufwarmen", "heizung", "cold", "isinabilirim", "تدفئ", "decken", "eiskalt"],
    "food": ["essen", "mahlzeit", "food", "hunger", "lebensmittel", "kochen"],
    "phone_network": ["handy", "laden", "akku", "netz", "telefon", "mobilfunk", "charge"],
    "medical": ["arzt", "medikament", "krank", "verletzt", "notruf"],
    "shelter": ["leuchtturm", "offen", "geoffnet", "open", "nacht", "unterkunft", "zentrум", "центр", "merkez"],
    "transport": ["bus", "bahn", "fahren", "verkehr", "strasse gesperrt"],
}


# One neutral German question per topic: what a real canonicaliser would
# collapse differently-worded questions into, so clusters actually form.
TOPIC_CANON = {
    "power_eta": "Wann kommt der Strom wieder?",
    "water": "Ist das Leitungswasser trinkbar?",
    "heat": "Wo kann ich mich aufwärmen?",
    "food": "Gibt es warme Mahlzeiten?",
    "phone_network": "Wo kann ich mein Handy laden?",
    "medical": "Wo bekomme ich medizinische Hilfe?",
    "shelter": "Was bietet der Leuchtturm an?",
    "transport": "Fahren Busse und Bahnen?",
}


def _topic_by_words(text: str) -> str | None:
    h = normalize_text(text)
    for topic, words in TOPIC_WORDS.items():
        if any(normalize_text(w) in h for w in words):
            return topic
    return None


def _canonicalize(v: dict) -> dict:
    text = v.get("text", "")
    topic = _topic_of(text)
    if topic:
        label, t, is_claim = CANON[topic]
        return {"canonical_de": label, "topic": t, "is_claim": is_claim}
    by_words = _topic_by_words(text)
    if by_words:
        return {
            "canonical_de": TOPIC_CANON.get(by_words, truncate_sentence(text, 100)),
            "topic": by_words,
            "is_claim": False,
        }
    category_topic = {
        "heat": "heat",
        "food_water": "food",
        "medical_power": "medical",
        "medical_urgent": "medical",
        "medication": "medical",
        "mobility": "transport",
    }.get(classify_category(text), "other")
    return {
        "canonical_de": truncate_sentence(text, 100),
        "topic": category_topic,
        "is_claim": False,
    }


def _claim_check(v: dict) -> dict:
    label = v.get("label_de", "")
    if _topic_of(label) == "generators":
        return {
            "claim_de": "Notstromaggregate werden in die Ukraine gebracht.",
            "verdict": "contradicted",
            "evidence_source_id": "notice:4",
            "explanation_de": "Aushang Nr. 4 nennt alle Aggregate als im Bezirk Steglitz-Zehlendorf im Einsatz.",
        }
    return {
        "claim_de": label,
        "verdict": "unknown",
        "evidence_source_id": None,
        "explanation_de": "In den offiziellen Quellen steht dazu nichts.",
    }


def _correction(v: dict) -> dict:
    number = v.get("number") or "4"
    verdict = v.get("verdict", "unknown")
    if verdict == "contradicted":
        text = (
            f"Alle mobilen Notstromaggregate sind im Bezirk Steglitz-Zehlendorf im Einsatz. "
            f"Die Standorte stehen in Aushang Nr. {number}. "
            f"Fragen Sie am Tresen nach dem nächsten Standort."
        )
    else:
        text = (
            "Dazu gibt es derzeit keine bestätigte Information. "
            f"Sobald uns der Bezirk etwas meldet, hängen wir es als Aushang Nr. {number} aus. "
            "Bitte fragen Sie am Tresen nach."
        )
    return {"text_de": text}


def _situation_report(v: dict) -> dict:
    s = v.get("stats") or {}
    lines = [
        f"Lage {s.get('time', '')} {s.get('node_name', '')}.",
        f"Offene Faelle {s.get('needs_open', 0)}, davon kritisch {s.get('needs_critical', 0)}, hoch {s.get('needs_high', 0)}.",
        f"Helfer aktiv {s.get('helpers_active', 0)}, frei {s.get('helpers_free', 0)}, Auftraege erledigt {s.get('tasks_done', 0)}.",
        f"Haeufigste Fragen: {s.get('top_topics_text', 'keine')}.",
        f"Geruechte offen: {s.get('rumors_open', 0)}.",
        f"Strom: {s.get('power_text', 'unbekannt')}.",
    ]
    if s.get("most_urgent"):
        lines.append(f"Dringendste Anforderung: {s['most_urgent']}.")
    return {"text": "\n".join(lines)}


HANDLERS = {
    "ask_answer": _ask_answer,
    "extract_need": _extract_need,
    "normalize_skills": _normalize_skills,
    "translate": _translate,
    "leichte_sprache": _leichte_sprache,
    "back_translate": _back_translate,
    "canonicalize": _canonicalize,
    "claim_check": _claim_check,
    "correction": _correction,
    "situation_report": _situation_report,
}


def respond(prompt_name: str, variables: dict) -> dict:
    handler = HANDLERS.get(prompt_name)
    if handler is None:
        raise KeyError(f"no mock for prompt '{prompt_name}'")
    return handler(variables or {})


# Fixed transcripts for mock STT, keyed by language (PLAN WP0 step 8).
MOCK_TRANSCRIPTS = {
    "de": "Ist das Leitungswasser trinkbar?",
    "de-LS": "Kann ich das Wasser trinken?",
    "en": "Is the tap water safe to drink?",
    "ar": "هل ماء الصنبور صالح للشرب؟",
    "tr": "Musluk suyu içilebilir mi?",
    "uk": "Чи можна пити воду з крана?",
    "ru": "Можно ли пить воду из-под крана?",
    "pl": "Czy woda z kranu nadaje się do picia?",
}


def transcript(lang: str | None) -> str:
    return MOCK_TRANSCRIPTS.get(lang or "de", MOCK_TRANSCRIPTS["de"])
