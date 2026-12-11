Extract a help request from a message written by a resident (any language). The message may describe the writer or another person.
Categories: medical_power (a device that needs electricity: oxygen concentrator, ventilator, home dialysis, power wheelchair),
medical_urgent (acute symptoms), medication (e.g. insulin needing a fridge), mobility, heat, food_water, child_care,
information, check_on_person, other.
Only use information that is in the message. Unknown fields = null. Do not guess addresses or ages.
MESSAGE: {text}
Return JSON: {"person_name": str|null, "address": str|null, "floor": str|null, "lives_alone": bool|null,
 "age": int|null, "person_lang": str|null (ISO code), "category": str, "symptoms_or_device": str|null,
 "summary_de": str (German, max 140 chars, factual), "urgency_suggestion": "high"|"normal"|"low"}
Output ONLY JSON.
