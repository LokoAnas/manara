Rewrite the resident's question as one short neutral German question (max 100 characters) and classify it.
Topics: water, power_eta, heat, food, medical, phone_network, transport, safety, shelter, money_compensation, other.
is_claim = true if the question repeats or asks about a factual claim/rumour ("Is it true that...", "people say...", "I heard...").
QUESTION ({lang}): {text}
Return JSON: {"canonical_de": str, "topic": str, "is_claim": bool}
Output ONLY JSON.
