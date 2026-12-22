from home_search.models import BriefForm, ListingDraft


def test_brief_goes_from_description_through_edits_to_confirmation(api):
    brief = api.post("/api/briefs", json={"description": "Bliźniak z ogrodem do 1,2 mln"}).json()
    assert brief["form"]["max_price_pln"] == 1_200_000 and brief["confirmed"] is False

    form = {**brief["form"], "max_price_pln": 1_000_000}
    assert api.put(f"/api/briefs/{brief['id']}", json=form).json()["form"]["max_price_pln"] == 1_000_000
    assert api.post(f"/api/briefs/{brief['id']}/confirm").json()["confirmed"] is True
    assert api.put(f"/api/briefs/{brief['id']}", json=form).json()["confirmed"] is False


def test_search_needs_a_confirmed_brief(api):
    brief = api.post("/api/briefs", json={"description": "Bliźniak z ogrodem"}).json()
    assert api.post(f"/api/briefs/{brief['id']}/search").status_code == 409


def test_listings_are_ranked_with_reasons(listings):
    by_place = {x["location"]: x for x in listings}
    assert by_place["Szczecin, Warszewo"]["verdict"] == "call"
    assert by_place["Szczecin, Pogodno"]["verdict"] == "maybe"  # fits, but over budget and expensive
    assert by_place["Dobra"]["verdict"] == "maybe"  # fits, but 71 days old
    assert by_place["Szczecin, Bukowo"]["verdict"] == "skip"
    assert listings[0]["verdict"] == "call" and listings[-1]["verdict"] == "skip"
    assert all(x["reason"] for x in listings)


def test_great_home_outside_the_area_still_passes(listings):
    assert next(x for x in listings if x["location"] == "Kobylanka")["verdict"] == "call"


def test_price_is_judged_only_against_enough_similar_listings(listings):
    signals = {x["location"]: x["price_signal"] for x in listings}
    assert signals["Szczecin, Warszewo"] == "attractive"
    assert signals["Szczecin, Pogodno"] == "expensive"
    assert signals["Kobylanka"] == "unknown"  # the only detached house


def test_searching_again_does_not_duplicate(api, brief):
    assert api.post(f"/api/briefs/{brief['id']}/search").json() == {"found": 7, "added": 0}


def test_changed_price_is_scored_again(api, brief, claude):
    scored = []
    original = claude.score
    claude.score = lambda form, items: scored.extend(items) or original(form, items)
    changed = claude.find_listings(BriefForm(**brief["form"]))[:1]
    claude.find_listings = lambda _: [changed[0].model_copy(update={"price_pln": 900_000})]
    api.post(f"/api/briefs/{brief['id']}/search")
    assert [x["price_pln"] for x in scored] == [900_000]


def test_pasted_listing_joins_the_list(api, brief, claude):
    claude.read_listings = lambda text: [ListingDraft(
        url=None, title="Dom z portalu", property_type="detached", price_pln=700_000, area_m2=120, rooms=5,
        location="Police", description="Z maila", advertiser=None, phone=None, published_on=None)]
    result = api.post(f"/api/briefs/{brief['id']}/import", json={"text": "Dom z portalu, Police, 120 m2, 700 000 zł"})
    assert result.json() == {"found": 1, "added": 1}
    assert "Dom z portalu" in [x["title"] for x in api.get(f"/api/briefs/{brief['id']}/listings").json()]
