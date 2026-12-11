import numpy as np

from app.ai import embed


def test_hash_backend_active_in_mock():
    assert embed.backend() == "hash"


def test_vectors_are_normalized_and_deterministic():
    a = embed.embed_query(["Ist das Leitungswasser trinkbar?"])
    b = embed.embed_query(["Ist das Leitungswasser trinkbar?"])
    assert a.shape == (1, embed.HASH_DIM)
    assert np.allclose(a, b)
    assert abs(float(np.linalg.norm(a[0])) - 1.0) < 1e-5


def test_similar_text_scores_higher_than_unrelated():
    v = embed.embed_query([
        "Wann kommt der Strom wieder?",
        "Wie lange dauert der Stromausfall noch?",
        "Wo kann ich mein Baby wickeln?",
    ])
    assert float(v[0] @ v[1]) > float(v[0] @ v[2])


def test_blob_roundtrip():
    v = embed.embed_query(["test"])[0]
    assert np.allclose(embed.from_blob(embed.to_blob(v)), v)
