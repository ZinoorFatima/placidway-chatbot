from app.guards import clean_citations, money_amounts, unsupported_amounts
from app.ingest.build import load_kb_file
from app.retrieval import BM25Index


def test_money_amounts_in_several_formats_and_languages():
    text = "Desde $18,995 USD; 30.000 dólares; ١٨٬٩٩٥ دولار; US$ 64; 2 600 USD"
    assert money_amounts(text) == {18995.0, 30000.0, 64.0, 2600.0}


def test_invented_price_is_caught():
    cited = ["Program Type: Out-Patient Program | Duration: 3 Weeks | Total Cost (USD): $18,995"]
    assert unsupported_amounts("It costs $18,995 USD.", cited, "how much?") == set()
    assert unsupported_amounts("It costs about $15,000.", cited, "how much?") == {15000.0}


def test_users_own_wrong_figure_may_be_quoted_back():
    cited = ["Total Cost (USD): $18,995"]
    answer = "That doesn't match the page: it lists $18,995, not $50."
    assert unsupported_amounts(answer, cited, "I heard it costs $50. Confirm that.") == set()


def test_citations_must_exist():
    answer, cites = clean_citations("Price is $18,995 [2]. Also [9].", [2, 7], valid={1, 2, 3})
    assert cites == [2]
    assert "[9]" not in answer and "[2]" in answer


def test_grouped_citation_markers_are_split():
    answer, cites = clean_citations("Costs vary [1, 3].", [], valid={1, 2, 3})
    assert answer == "Costs vary [1][3]." and cites == [1, 3]


def _index():
    kb = load_kb_file()
    assert kb, "data/kb.json missing: run python -m app.ingest"
    return BM25Index(kb["chunks"])


def test_retrieval_finds_the_right_package_page():
    hits = _index().search(["adrenal cancer package included", "adrenal in-patient program includes"], k=3)
    assert hits[0].chunk["page_title"].startswith("Alternative Adrenal")
    assert "Included" in hits[0].chunk["heading"]


def test_generic_subquery_does_not_pull_in_other_pages():
    # Regression: "inclusions" must match "Included", and a generic sub-query
    # must not crowd out the package the user named.
    hits = _index().search(
        ["anal cancer package inclusions", "what is included in ITC cancer packages"], k=6
    )
    anal = "Alternative Anal Cancer Treatment in Tijuana"
    assert all(h.chunk["page_title"] == anal for h in hits[:3])
    assert any(h.chunk["page_title"] == anal and h.chunk["heading"].startswith("Included in the") for h in hits)


def test_retrieval_finds_country_prices_for_comparison():
    hits = _index().search(["ozone therapy price Turkey", "ozone therapy price Mexico"], k=3)
    top = hits[0].chunk["text"]
    assert "Turkey" in top and "Mexico" in top and "Ozone Therapy" in top
