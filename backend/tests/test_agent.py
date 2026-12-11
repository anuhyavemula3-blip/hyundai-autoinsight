import re


def ask(client, q, cid=None):
    cid = cid or client.post("/api/conversations").json()["id"]
    r = client.post(f"/api/conversations/{cid}/messages", json={"content": q})
    assert r.status_code == 200, r.text
    return r.json()["assistant_message"], cid


def test_alcazar_feature_list_is_structured_and_cited(authed, library):
    m, _ = ask(authed, "List the key features of the Hyundai Alcazar")
    assert m["mode"] == "extractive" and m["support"] in ("full", "partial")
    assert "### Safety" in m["content"] and "6 airbags" in m["content"]
    assert m["sources"] and all(s["model"] == "Alcazar" for s in m["sources"])


def test_alcazar_vs_creta_table(authed, library):
    m, _ = ask(authed, "Compare the Alcazar and Creta on engine, safety and technology")
    c = m["content"]
    assert re.search(r"\|\s*\|\s*Alcazar\s*\|\s*Creta\s*\|", c)
    assert "160 PS @ 5500 rpm" in c and "115 PS @ 6300 rpm" in c  # Creta MPi only exists in the Creta brochure
    assert {s["model"] for s in m["sources"]} == {"Alcazar", "Creta"}


def test_variant_comparison_uses_matrix(authed, library):
    m, _ = ask(authed, "What is the difference between the Alcazar variants?")
    assert "| Feature | Executive | Prestige | Platinum | Signature |" in m["content"]
    m, _ = ask(authed, "Which Alcazar variants have a sunroof?")
    row = [l for l in m["content"].splitlines() if "sunroof" in l.lower() and l.startswith("|")][0]
    assert row.count("Yes") == 2 and row.count("No") == 2


def test_text_only_matrix_is_recovered(authed, library):
    m, _ = ask(authed, "Which i20 variants have the electric sunroof?")
    row = [l for l in m["content"].splitlines() if "sunroof" in l.lower() and l.startswith("|")][0]
    assert "Magna" in m["content"] and row.count("Yes") == 2


def test_i20_vs_aura_recommendation(authed, library):
    m, _ = ask(authed, "Should I choose the i20 or the Aura? I want a bigger boot for my family")
    assert "| Your need | i20 | Aura |" in m["content"]
    assert "402 litres" in m["content"] and "311 litres" in m["content"]
    assert "price" in m["content"].lower()  # honest about what brochures omit


def test_unsupported_questions_are_refused_not_invented(authed, library):
    for q in ["What is the on-road price of the Alcazar in Mumbai?", "Does the Alcazar have a heads-up display?",
              "What is the 0-100 acceleration time of the Creta?"]:
        m, _ = ask(authed, q)
        assert m["support"] == "none", (q, m["content"])
        assert "can't find" in m["content"] and not m["sources"]


def test_model_without_brochure_is_called_out(authed, library):
    m, _ = ask(authed, "Compare the Alcazar and the Tucson")
    assert "No brochure uploaded for the Tucson" in m["content"]
    assert "Tucson" not in "".join(s["snippet"] for s in m["sources"])


def test_follow_up_keeps_context(authed, library):
    _, cid = ask(authed, "Tell me about the Alcazar safety features")
    m, _ = ask(authed, "and which variants have the 360 camera?", cid)
    assert "Signature" in m["content"] and "Alcazar" in m["content"]


def test_conversation_history_persisted(authed, library):
    _, cid = ask(authed, "List the Aura features")
    conv = authed.get(f"/api/conversations/{cid}").json()
    assert [m["role"] for m in conv["messages"]] == ["user", "assistant"]
    assert authed.delete(f"/api/conversations/{cid}").status_code == 204
