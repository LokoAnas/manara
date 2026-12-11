"""WP6 - clustering, trending, spike. Pure code paths."""
from datetime import timedelta

from app import db
from app.ai import embed
from app.modules import radar
from app.util import iso, minutes_ago, now


def add_question(text: str, topic: str, cluster_id: int | None = None, minutes: int = 1) -> int:
    return db.insert(
        "questions",
        {
            "created_at": iso(now() - timedelta(minutes=minutes)), "lang": "de",
            "text_original": text, "topic": topic, "cluster_id": cluster_id,
            "is_simulated": 1, "confidence": 0.0,
        },
    )


def test_same_canonical_question_joins_one_cluster():
    vector = embed.embed_query(["Werden Notstromaggregate in die Ukraine gebracht?"])[0]
    first, created_a = radar.assign_cluster(vector, "Werden Aggregate abgezogen?", "power_eta", True)
    second, created_b = radar.assign_cluster(vector, "Werden Aggregate abgezogen?", "power_eta", True)
    assert created_a is True and created_b is False
    assert first == second
    assert db.q1("SELECT count_total FROM clusters WHERE id = ?", (first,))["count_total"] == 2


def test_unrelated_question_opens_a_new_cluster():
    a = embed.embed_query(["Werden Notstromaggregate in die Ukraine gebracht?"])[0]
    b = embed.embed_query(["Wo kann ich mein Baby wickeln?"])[0]
    first, _ = radar.assign_cluster(a, "Aggregate", "power_eta", True)
    second, created = radar.assign_cluster(b, "Wickeln", "other", False)
    assert created is True and first != second


def test_trending_needs_both_windows():
    vector = embed.embed_query(["Ist das Wasser trinkbar?"])[0]
    cluster_id, _ = radar.assign_cluster(vector, "Wasser trinkbar?", "water", False)
    for i in range(4):
        add_question("Wasser?", "water", cluster_id, minutes=40 + i)
    assert radar.is_trending(cluster_id) is False  # 4 in 60 min, 0 in 15 min
    add_question("Wasser?", "water", cluster_id, minutes=5)
    add_question("Wasser?", "water", cluster_id, minutes=2)
    assert radar.is_trending(cluster_id) is True


def test_spike_detection_needs_factor_and_volume():
    for i in range(10):
        add_question("Wasser?", "water", minutes=5 + i)
    for i in range(2):
        add_question("Wasser?", "water", minutes=70 + i)
    spike = [s for s in radar.spikes() if s["topic"] == "water"]
    assert spike and spike[0]["factor"] >= 3.0 and spike[0]["count"] >= 8


def test_small_topic_is_not_a_spike():
    for i in range(3):
        add_question("Kalt?", "heat", minutes=5 + i)
    assert not [s for s in radar.spikes() if s["topic"] == "heat"]


def test_sparkline_has_fixed_buckets():
    add_question("Wasser?", "water", minutes=5)
    data = radar.sparkline(60, 10)
    assert data["buckets"] == 6
    assert len(data["series"]["water"]) == 6
    assert data["series"]["water"][-1] == 1  # newest bucket last


async def test_rumour_wave_produces_one_contradicted_rumour():
    db.insert("notices", {
        "number": 4, "kind": "info",
        "text_de": "Alle mobilen Notstromaggregate bleiben in Steglitz-Zehlendorf.",
        "created_at": iso(), "is_active": 1, "origin_node": "test",
    })
    texts = [
        ("de", "Stimmt es, dass unsere Notstromaggregate in die Ukraine gebracht werden?"),
        ("en", "Is it true that the emergency generators were sent to Ukraine?"),
        ("tr", "Jeneratörlerin Ukrayna'ya gönderildiği doğru mu?"),
        ("ru", "Правда ли, что генераторы отправили в Украину?"),
        ("pl", "Czy to prawda, że generatory wysłano na Ukrainę?"),
        ("uk", "Чи правда, що генератори відправили в Україну?"),
    ]
    for lang, text in texts:
        qid = db.insert("questions", {
            "created_at": iso(), "lang": lang, "text_original": text,
            "is_simulated": 1, "confidence": 0.0,
        })
        await radar.process_question(qid)

    clusters = db.q("SELECT * FROM clusters")
    assert len(clusters) == 1, "all 6 languages must land in one cluster"
    rumors = radar.list_rumors()
    assert len(rumors) == 1
    assert rumors[0]["verdict"] == "contradicted"
    assert rumors[0]["evidence_notice_id"] == 4
    assert "Aushang Nr. 4" in rumors[0]["correction_de"]


async def test_unrelated_questions_do_not_join_the_rumour_cluster():
    for text in ["Ist das Leitungswasser trinkbar?", "Wo kann ich mein Handy laden?"]:
        qid = db.insert("questions", {
            "created_at": iso(), "lang": "de", "text_original": text,
            "is_simulated": 1, "confidence": 0.0,
        })
        await radar.process_question(qid)
    qid = db.insert("questions", {
        "created_at": iso(), "lang": "de",
        "text_original": "Werden die Generatoren in die Ukraine gebracht?",
        "is_simulated": 1, "confidence": 0.0,
    })
    await radar.process_question(qid)
    labels = {c["label_de"] for c in db.q("SELECT label_de FROM clusters")}
    assert len(labels) >= 2
