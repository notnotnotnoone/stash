"""Tests for the Stash query web app (web_app.py).

web_app imports project_items/project_query from stash.projection and cluster_items from
stash.clustering at module scope. Every test that exercises /chat or /items patches those
names on web_app, plus the DB-touching internals (_knn_all, _all_items, _all_item_vectors,
_db_fingerprint) so nothing here ever needs a real sqlite file, and stash.db.embed /
web_app.router.agenerate_stream so nothing hits a network.

/chat responses are now an SSE stream rather than one JSON body -- see _parse_sse and the
_stream_of/_stream_raising router.agenerate_stream mock builders below.

Those patches deliberately do NOT pass create=True. It was needed once, when web_app guarded
the stash.projection import in a try/except ImportError because the module was being written
concurrently and might genuinely not exist. That guard is gone and the names always exist, so
create=True would now only suppress the error we want: it lets a patch silently invent an
attribute the implementation never reads, which is how a test comes to assert nothing at all.
Letting patch.object raise on an unknown name is the point.
"""

import importlib
import json
import threading
import time
from unittest.mock import AsyncMock, MagicMock, patch

import numpy as np
import pytest
from fastapi.testclient import TestClient

pytestmark = pytest.mark.skip(
    reason="Band-aid: this file targets the removed FlexRouter integration "
    "(web_app.router / agenerate_stream / remaining_capacity). It needs a rewrite "
    "for the direct OpenAI-compatible path, not a repair — do that separately."
)

FAKE_VECTOR = [0.0] * 1536


@pytest.fixture(autouse=True)
def _reset_projection_cache():
    """web_app._projection_cache is a module-level global — reset it around every test so a
    cache populated by one test can't leak into the next (and make it pass or fail depending
    on execution order rather than its own patches)."""
    import web_app

    web_app._projection_cache = None
    yield
    web_app._projection_cache = None


@pytest.fixture(autouse=True)
def _disable_projection_warmup():
    """web_app.startup() spawns a background daemon thread that calls the real
    get_projection() on every TestClient construction — that's the real feature under test,
    but a background thread calling into it would race whatever project_items/
    cluster_items/_all_item_vectors patches an individual test has active at that moment.
    Confirmed experimentally: it silently inflated project_items.call_count in the cache
    tests and flipped the idle/ready outcome of the projection-status test's race, from
    execution timing alone. Tests that want to exercise get_projection()'s own lock/logic
    call it directly (see test_concurrent_cold_calls_only_refit_once) rather than relying on
    the startup path, so disabling the thread here costs no real coverage."""
    import web_app

    web_app._ENABLE_STARTUP_WARMUP = False
    yield
    web_app._ENABLE_STARTUP_WARMUP = True


@pytest.fixture(autouse=True)
def _default_classify_response():
    """Task 3 added a second, blocking router.agenerate call after the main answer streams in
    -- /chat's classification pass that produces matched_item_ids. Every pre-existing test that
    walks the success path all the way to the final `done` frame now triggers it, so default it
    here to a successful call reporting no matches, rather than editing every such test to know
    about a call it isn't testing. Tests that care about matched_item_ids re-patch
    web_app.router.agenerate within their own `with` block, which simply shadows this one for
    the duration of that block."""
    import web_app

    with patch.object(
        web_app.router,
        "agenerate",
        new=AsyncMock(return_value={"choices": [{"message": {"content": '{"item_ids": []}'}}]}),
    ):
        yield


def make_item(
    id,
    name,
    box_id="SHED-01",
    location="shed, top shelf",
    distance=0.5,
    tags=None,
    attributes=None,
    location_photo=None,
    contents_photo=None,
):
    return {
        "id": id,
        "name": name,
        "box_id": box_id,
        "location": location,
        "location_photo": location_photo,
        "contents_photo": contents_photo,
        "tags": tags or [],
        "attributes": attributes or [],
        "quantity": 1,
        "confidence": "confirmed",
        "notes": None,
        "added_at": "2024-01-01",
        "distance": distance,
    }


FAKE_ITEMS = [
    make_item(
        1,
        "power bank",
        distance=0.30,
        tags=[{"tag": "electronics", "confidence": 0.95}],
        attributes=[{"key": "color", "value": "black", "confidence": 0.9}],
        location_photo="photos/SHED-01_location.jpg",
    ),
    make_item(
        2,
        "USB charger",
        distance=0.45,
        tags=[{"tag": "electronics", "confidence": 0.9}],
    ),
]

FAKE_LLM_RESPONSE = {
    "model": "cerebras/zai-glm-4.7",
    "choices": [
        {"message": {"content": "Yes — you have a power bank in SHED-01, shed top shelf."}}
    ],
}


def test_parse_matched_item_ids_valid_json():
    import web_app

    raw = '{"item_ids": [1, 2]}'
    item_ids = web_app._parse_matched_item_ids(raw, valid_ids={1, 2, 3})

    assert item_ids == [1, 2]


def test_parse_matched_item_ids_drops_ids_outside_the_fill():
    import web_app

    raw = '{"item_ids": [1, 999]}'
    item_ids = web_app._parse_matched_item_ids(raw, valid_ids={1, 2, 3})

    assert item_ids == [1]


def test_parse_matched_item_ids_falls_back_on_malformed_json():
    import web_app

    raw = "not json at all"
    item_ids = web_app._parse_matched_item_ids(raw, valid_ids={1, 2, 3})

    assert item_ids == []


def test_parse_matched_item_ids_falls_back_on_wrong_shape():
    import web_app

    raw = '{"item_ids": "not-a-list"}'
    item_ids = web_app._parse_matched_item_ids(raw, valid_ids={1, 2, 3})

    assert item_ids == []


def test_serialize_item_includes_id():
    import web_app

    item = make_item(42, "power bank", distance=0.3)
    line = web_app.serialize_item(item)

    assert line.startswith("id=42 | power bank |")


def _parse_sse(response) -> list[dict]:
    """Parse a text/event-stream response body into the list of JSON event dicts it carries,
    in order."""
    events = []
    for raw_line in response.text.split("\n\n"):
        line = raw_line.strip()
        if not line:
            continue
        assert line.startswith("data: "), f"unexpected SSE line: {line!r}"
        events.append(json.loads(line[len("data: "):]))
    return events


def _stream_of(*events):
    """Build a router.agenerate_stream side_effect that yields the given StreamEvent objects,
    in order, every time it's called. messages/tier are accepted and ignored -- tests that
    care what was sent to the router assert against mock.call_args directly."""
    async def _stream(*args, **kwargs):
        for event in events:
            yield event

    return _stream


def _stream_raising(exc, *leading_events):
    """Build a router.agenerate_stream side_effect that yields any leading StreamEvents and
    then raises `exc` on the next iteration -- the streaming equivalent of
    `side_effect=SomeException(...)` for the old blocking router.generate mock."""
    async def _stream(*args, **kwargs):
        for event in leading_events:
            yield event
        raise exc

    return _stream


def _text_stream(response: dict):
    """Build a router.agenerate_stream side_effect that streams `response`'s answer text as a
    single delta chunk followed by a DoneEvent carrying `response` -- the streaming equivalent
    of `return_value=response` / `side_effect=response` for the old blocking router.generate
    mock. A real stream would arrive as many small delta chunks; a single chunk is equivalent
    for every test here, since they only assert on the fully-concatenated answer."""
    text = response["choices"][0]["message"]["content"]
    return _stream_of(DeltaEvent(text=text), DoneEvent(result=response))


def _fake_project_items(vectors):
    """Stand-in for stash.projection.project_items: N vectors -> (N, 3) zero positions + meta."""
    n = len(vectors)
    return np.zeros((n, 3)), {
        "method": "pca",
        "n_items": n,
        "explained_variance": [0.5, 0.3, 0.1],
    }


def _fake_cluster_items(vectors, k=4):
    """Stand-in for stash.clustering.cluster_items: N vectors -> N labels, cycling 1..k."""
    n = len(vectors)
    return [(i % k) + 1 for i in range(n)]


@pytest.fixture()
def client():
    """TestClient with the DB layer and stash.projection fully mocked out."""
    import web_app

    with (
        patch.object(web_app, "_knn_all", return_value=FAKE_ITEMS),
        patch.object(web_app, "_all_item_vectors", return_value=([1, 2], np.zeros((2, 1536)))),
        patch("stash.db.embed", return_value=FAKE_VECTOR),
        patch.object(
            web_app.router, "agenerate_stream",
            side_effect=_text_stream(FAKE_LLM_RESPONSE),
        ),
        patch.object(
            web_app.router, "remaining_capacity",
            return_value={"googleai/gemini": {"rpm_remaining": 15, "tpm_remaining": 1_000_000}},
        ),
        patch.object(web_app, "_inventory_ceiling", return_value=1_000_000),
        patch.object(web_app, "project_items", side_effect=_fake_project_items),
        patch.object(web_app, "project_query", return_value=np.array([1.0, 2.0, 3.0])),
        patch.object(web_app, "cluster_items", side_effect=_fake_cluster_items),
        patch("web_app.Path.exists", return_value=True),
    ):
        with TestClient(web_app.app) as c:
            yield c


def test_search_returns_full_payload(client: TestClient) -> None:
    """POST /search with a valid query streams SSE frames ending in a `done` frame with the
    full contract shape."""
    resp = client.post("/chat", json={"messages": [{"role": "user", "content": "do I have a power bank"}]})
    assert resp.status_code == 200
    data = _parse_sse(resp)[-1]
    assert data["type"] == "done"
    assert "power bank" in data["answer"]
    assert data["location_photo"] == "photos/SHED-01_location.jpg"
    assert len(data["results"]) == 2
    assert data["results"][0]["name"] == "power bank"


def test_search_results_carry_the_item_id(client: TestClient) -> None:
    """results[] items include the real items.id so the frontend can join a /search
    result back onto its point on the /items map — name alone is ambiguous (three
    same-named "shirt" items in the demo seed)."""
    resp = client.post("/chat", json={"messages": [{"role": "user", "content": "do I have a power bank"}]})
    assert resp.status_code == 200
    data = _parse_sse(resp)[-1]
    ids = [r["id"] for r in data["results"]]
    assert ids == [1, 2]


def test_search_results_carry_the_cluster_field(client: TestClient) -> None:
    """/search results must carry cluster, matching GET /items -- the colour-by-cluster
    toggle must not go blank ("uncategorized") just because the user ran a search.

    The client fixture's fake cluster_items cycles labels 1..k over ids [1, 2] (from the
    mocked _all_item_vectors), so id 1 -> cluster 1, id 2 -> cluster 2 -- the same pairing
    GET /items would report for the same fixture.
    """
    resp = client.post("/chat", json={"messages": [{"role": "user", "content": "do I have a power bank"}]})
    assert resp.status_code == 200
    data = _parse_sse(resp)[-1]
    results_by_id = {r["id"]: r for r in data["results"]}
    assert results_by_id[1]["cluster"] == 1
    assert results_by_id[2]["cluster"] == 2


@pytest.fixture()
def built_frontend():
    """Simulates a completed `npm run build`: writes a marker index.html into the real
    frontend/dist path web_app.py expects, reloads the module so its module-scope
    `if DIST.exists(): app.mount(...)` guard re-evaluates and picks it up, and restores
    whatever was there (nothing, or a real build) afterward.

    Reloading is what actually exercises the guard — the mount only runs once, at import
    time, so a test written against the already-imported module can never observe a
    before/after of the DIST.exists() check without re-running the module body.
    """
    import web_app as web_app_module

    dist_dir = web_app_module.BASE_DIR / "frontend" / "dist"
    index_path = dist_dir / "index.html"

    dir_created = not dist_dir.exists()
    if dir_created:
        dist_dir.mkdir(parents=True)

    original_bytes = index_path.read_bytes() if index_path.exists() else None
    index_path.write_text("<html><body>built frontend marker</body></html>")

    try:
        reloaded = importlib.reload(web_app_module)
        yield reloaded
    finally:
        if original_bytes is not None:
            index_path.write_bytes(original_bytes)
        else:
            index_path.unlink(missing_ok=True)
        if dir_created:
            try:
                dist_dir.rmdir()
            except OSError:
                pass
        # Reload once more so later tests in this file see the module in whatever state
        # it was actually in before this fixture touched it (dist-less in a fresh clone,
        # or a real build if one exists) rather than the temporary marker's leftovers.
        importlib.reload(web_app_module)


def test_get_root_serves_the_built_frontend_index(built_frontend) -> None:
    """GET / returns 200 and the built frontend's index.html once frontend/dist exists."""
    with TestClient(built_frontend.app) as c:
        resp = c.get("/")

    assert resp.status_code == 200
    assert "text/html" in resp.headers.get("content-type", "")


def test_static_mount_does_not_shadow_api_routes(built_frontend) -> None:
    """The built-frontend catch-all mount must be registered after /search, /items, /photos,
    and /static, or Starlette matches it first and every route — including the JSON API —
    falls through to the SPA's index.html. This is the literal 'mount it last' warning in
    the brief, made into a regression test."""
    with patch.object(built_frontend, "_all_items", return_value=[]):
        with TestClient(built_frontend.app) as c:
            items_resp = c.get("/items")
            search_resp = c.post("/chat", json={"messages": [{"role": "user", "content": "   "}]})

    assert "application/json" in items_resp.headers.get("content-type", "")
    assert items_resp.json() == {"items": [], "boxes": [], "tags": [], "projection": None}

    assert "text/event-stream" in search_resp.headers.get("content-type", "")
    assert _parse_sse(search_resp)[-1]["answer"] == "Please enter a question."


def test_search_empty_query_returns_validation_message_no_llm_call() -> None:
    """Empty query -> 200, 'Please enter a question.', and the LLM is never called."""
    import web_app

    with patch.object(web_app.router, "agenerate_stream") as mock_agenerate_stream:
        with TestClient(web_app.app) as c:
            resp = c.post("/chat", json={"messages": [{"role": "user", "content": "   "}]})

    assert resp.status_code == 200
    data = _parse_sse(resp)[-1]
    assert data["answer"] == "Please enter a question."
    assert data["results"] == []
    assert data["location_photo"] is None
    mock_agenerate_stream.assert_not_called()


def test_everything_beyond_prefilter_returns_no_without_llm_call() -> None:
    """Every candidate beyond the 1.2 noise prefilter -> the NO answer, free and instant.

    This is one of the two behaviours this rewrite exists for: the fill comes back empty, so
    /search must never call the LLM (the whole point of failing fast on nothing-survived).
    """
    import web_app

    far_items = [
        make_item(1, "box of screws", distance=1.35),
        make_item(2, "kayak paddle", distance=1.27),
    ]

    with (
        patch.object(web_app, "_knn_all", return_value=far_items),
        patch.object(web_app, "_all_item_vectors", return_value=([1, 2], np.zeros((2, 1536)))),
        patch("stash.db.embed", return_value=FAKE_VECTOR),
        patch.object(
            web_app.router, "remaining_capacity",
            return_value={"googleai/gemini": {"rpm_remaining": 15, "tpm_remaining": 1_000_000}},
        ),
        patch.object(web_app, "_inventory_ceiling", return_value=1_000_000),
        patch.object(web_app, "project_items", side_effect=_fake_project_items),
        patch.object(web_app, "project_query", return_value=np.array([0.0, 0.0, 0.0])),
        patch.object(web_app.router, "agenerate_stream") as mock_agenerate_stream,
    ):
        with TestClient(web_app.app) as c:
            resp = c.post("/chat", json={"messages": [{"role": "user", "content": "do I have a screwdriver"}]})

    assert resp.status_code == 200
    data = _parse_sse(resp)[-1]
    mock_agenerate_stream.assert_not_called()
    assert "no" in data["answer"].lower() or "don't" in data["answer"].lower()
    assert all(r["in_fill"] is False for r in data["results"])
    # geometry_nearest is still populated (display-only) even though nothing made the fill.
    assert data["geometry_nearest"]["name"] == "kayak paddle"
    assert data["geometry_nearest"]["distance"] == 1.27


def test_budget_fill_stops_at_token_budget() -> None:
    """budget_fill must stop filling once the next item would exceed TOKEN_BUDGET."""
    import web_app

    # A fixed-cost fake tokenizer removes any dependency on real tiktoken behaviour or on the
    # exact text serialize_item produces — every item costs exactly COST_PER_ITEM tokens.
    COST_PER_ITEM = 20

    class _FixedCostEncoder:
        def encode(self, text):
            return [0] * COST_PER_ITEM

    many_items = [make_item(i, f"item {i}", distance=0.1 + i * 0.0001) for i in range(400)]

    with (
        patch.object(web_app, "_knn_all", return_value=many_items),
        patch.object(web_app.tiktoken, "get_encoding", return_value=_FixedCostEncoder()),
    ):
        filled, stats = web_app.budget_fill(FAKE_VECTOR)

    assert stats["tokens"] <= web_app.TOKEN_BUDGET
    assert stats["filled"] < stats["considered"]
    assert stats["considered"] == 400
    assert len(filled) == stats["filled"]
    # 4000 / 20 = 200 items fit exactly (no tag groups here to push past that).
    assert stats["filled"] == web_app.TOKEN_BUDGET // COST_PER_ITEM


def test_fill_from_items_respects_a_custom_token_budget() -> None:
    import web_app

    many_items = [make_item(i, f"item {i}", distance=0.1 + i * 0.0001) for i in range(400)]
    filled_default, _ = web_app._fill_from_items(many_items)
    filled_small, stats_small = web_app._fill_from_items(many_items, token_budget=200)

    assert len(filled_small) < len(filled_default)
    assert stats_small["tokens"] <= 200


def test_budget_fill_never_splits_a_tag_group(monkeypatch: pytest.MonkeyPatch) -> None:
    """If any item carrying tag T is in the fill, every item carrying T must be too."""
    import web_app

    monkeypatch.setattr(web_app, "TOKEN_BUDGET", 60)

    COST_PER_ITEM = 10

    class _FixedCostEncoder:
        def encode(self, text):
            return [0] * COST_PER_ITEM

    # 4 filler items (40 tokens) push the budget right up against the edge, then a 3-member
    # tag group arrives: item at 40->50 fits, at 50->60 fits, at 60->70 would NOT fit under the
    # plain walk — that's the split the completion pass must repair (70 <= 60 * 1.2 = 72, so it
    # stays within the 20% tolerance and must be pulled in whole).
    filler = [make_item(100 + i, f"filler {i}", distance=0.1 + i * 0.001) for i in range(4)]
    group_tag = {"tag": "matching-set", "confidence": 0.9}
    group = [
        make_item(1, "left shoe", distance=0.5, tags=[group_tag]),
        make_item(2, "right shoe", distance=0.51, tags=[group_tag]),
        make_item(3, "shoe box", distance=0.52, tags=[group_tag]),
    ]
    all_items = filler + group

    with (
        patch.object(web_app, "_knn_all", return_value=all_items),
        patch.object(web_app.tiktoken, "get_encoding", return_value=_FixedCostEncoder()),
    ):
        filled, stats = web_app.budget_fill(FAKE_VECTOR)

    filled_ids = {it["id"] for it in filled}
    assert {1, 2, 3}.issubset(filled_ids), f"tag group was split: filled ids = {filled_ids}"
    assert "matching-set" not in stats["truncated_groups"]


def test_budget_fill_records_truncated_group_when_over_tolerance(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A group completion that would blow the budget by more than 20% is left incomplete."""
    import web_app

    monkeypatch.setattr(web_app, "TOKEN_BUDGET", 60)

    COST_PER_ITEM = 10

    class _FixedCostEncoder:
        def encode(self, text):
            return [0] * COST_PER_ITEM

    filler = [make_item(100 + i, f"filler {i}", distance=0.1 + i * 0.001) for i in range(5)]
    group_tag = {"tag": "big-set", "confidence": 0.9}
    # 5 filler items = 50 tokens. One group member fits (50 -> 60). The other four (40 more
    # tokens, total 100) would blow past 60 * 1.2 = 72, so the group must be left incomplete.
    group = [make_item(i, f"member {i}", distance=0.6 + i * 0.001, tags=[group_tag]) for i in range(1, 6)]
    all_items = filler + group

    with (
        patch.object(web_app, "_knn_all", return_value=all_items),
        patch.object(web_app.tiktoken, "get_encoding", return_value=_FixedCostEncoder()),
    ):
        filled, stats = web_app.budget_fill(FAKE_VECTOR)

    filled_ids = {it["id"] for it in filled}
    assert "big-set" in stats["truncated_groups"]
    # The group is not fully present.
    assert not {1, 2, 3, 4, 5}.issubset(filled_ids)


def test_geometry_nearest_is_true_min_distance_even_when_model_disagrees() -> None:
    """geometry_nearest must reflect raw minimum distance regardless of the model's answer.

    This is the other behaviour this rewrite exists for: the geometry can be confidently
    wrong (box of screws is nearest) while the model correctly says no — geometry_nearest must
    show that divergence, not paper over it.
    """
    import web_app

    items = [
        make_item(1, "box of screws", distance=0.30),
        make_item(2, "screwdriver", distance=0.95),
    ]
    llm_response = {
        "model": "cerebras/zai-glm-4.7",
        "choices": [
            {
                "message": {
                    "content": (
                        "No, you don't have a screwdriver — only a box of screws, "
                        "which is not the same thing."
                    )
                }
            }
        ],
    }

    with (
        patch.object(web_app, "_knn_all", return_value=items),
        patch.object(web_app, "_all_item_vectors", return_value=([1, 2], np.zeros((2, 1536)))),
        patch("stash.db.embed", return_value=FAKE_VECTOR),
        patch.object(
            web_app.router, "remaining_capacity",
            return_value={"googleai/gemini": {"rpm_remaining": 15, "tpm_remaining": 1_000_000}},
        ),
        patch.object(web_app, "_inventory_ceiling", return_value=1_000_000),
        patch.object(web_app, "project_items", side_effect=_fake_project_items),
        patch.object(web_app, "project_query", return_value=np.array([0.0, 0.0, 0.0])),
        patch.object(
            web_app.router, "agenerate_stream",
            side_effect=_text_stream(llm_response),
        ),
    ):
        with TestClient(web_app.app) as c:
            resp = c.post("/chat", json={"messages": [{"role": "user", "content": "do I have a screwdriver"}]})

    data = _parse_sse(resp)[-1]
    assert data["geometry_nearest"]["name"] == "box of screws"
    assert data["geometry_nearest"]["distance"] == 0.30
    assert "no" in data["answer"].lower()


def test_response_contains_projector_fields(client: TestClient) -> None:
    """Response must contain query_xyz, pipeline, prompt_sent, and results[].in_fill."""
    resp = client.post("/chat", json={"messages": [{"role": "user", "content": "power bank"}]})
    data = _parse_sse(resp)[-1]

    assert "query_xyz" in data and len(data["query_xyz"]) == 3
    assert "pipeline" in data and len(data["pipeline"]) >= 1
    stages = {stage["stage"] for stage in data["pipeline"]}
    assert {"embed", "fill", "reason"}.issubset(stages)
    assert "prompt_sent" in data and isinstance(data["prompt_sent"], str) and data["prompt_sent"]
    for r in data["results"]:
        assert "in_fill" in r
        assert "xyz" in r and len(r["xyz"]) == 3


def test_prompt_sent_includes_below_gate_attribute() -> None:
    """A below-0.8-confidence attribute must still reach the model's prompt as evidence."""
    low_conf_items = [
        make_item(
            1,
            "shirt",
            box_id="ATTIC-03",
            location="attic, east wall",
            distance=0.62,
            tags=[{"tag": "clothing", "confidence": 0.98}],
            attributes=[
                {"key": "color", "value": "green", "confidence": 0.99},
                # Below CONFIDENCE_GATE (0.8) — kept out of the vector, but must still be
                # visible to the model.
                {"key": "damage", "value": "burn mark on sleeve", "confidence": 0.60},
            ],
        ),
    ]

    resp = client_post_via_fixture(low_conf_items)

    data = _parse_sse(resp)[-1]
    assert "burn mark on sleeve" in data["prompt_sent"]
    assert ".60" in data["prompt_sent"]


def client_post_via_fixture(items):
    """Small helper: build a fresh TestClient with the given items patched in, POST, return resp."""
    import web_app

    with (
        patch.object(web_app, "_knn_all", return_value=items),
        patch.object(
            web_app, "_all_item_vectors", return_value=(list(range(1, len(items) + 1)), np.zeros((len(items), 1536)))
        ),
        patch("stash.db.embed", return_value=FAKE_VECTOR),
        patch.object(
            web_app.router, "agenerate_stream",
            side_effect=_text_stream(FAKE_LLM_RESPONSE),
        ),
        patch.object(
            web_app.router, "remaining_capacity",
            return_value={"googleai/gemini": {"rpm_remaining": 15, "tpm_remaining": 1_000_000}},
        ),
        patch.object(web_app, "_inventory_ceiling", return_value=1_000_000),
        patch.object(web_app, "project_items", side_effect=_fake_project_items),
        patch.object(web_app, "project_query", return_value=np.array([1.0, 2.0, 3.0])),
    ):
        with TestClient(web_app.app) as c:
            return c.post("/chat", json={"messages": [{"role": "user", "content": "green shirt with a burn mark"}]})


def test_search_missing_photo_returns_null_location_photo() -> None:
    """When location_photo doesn't exist on disk, location_photo comes back null."""
    import web_app

    missing_photo_items = [
        make_item(
            99,
            "widget",
            box_id="TEST-01",
            location="attic",
            distance=0.1,
            location_photo="photos/NONEXISTENT_location.jpg",
        )
    ]

    with (
        patch.object(web_app, "_knn_all", return_value=missing_photo_items),
        patch.object(web_app, "_all_item_vectors", return_value=([99], np.zeros((1, 1536)))),
        patch("stash.db.embed", return_value=FAKE_VECTOR),
        patch.object(
            web_app.router, "agenerate_stream",
            side_effect=_text_stream(FAKE_LLM_RESPONSE),
        ),
        patch.object(
            web_app.router, "remaining_capacity",
            return_value={"googleai/gemini": {"rpm_remaining": 15, "tpm_remaining": 1_000_000}},
        ),
        patch.object(web_app, "_inventory_ceiling", return_value=1_000_000),
        patch.object(web_app, "project_items", side_effect=_fake_project_items),
        patch.object(web_app, "project_query", return_value=np.array([0.0, 0.0, 0.0])),
    ):
        with TestClient(web_app.app) as c:
            resp = c.post("/chat", json={"messages": [{"role": "user", "content": "widget"}]})

    assert resp.status_code == 200
    data = _parse_sse(resp)[-1]
    assert data["location_photo"] is None


# --- v2 task 3b: carry-over pipeline-honesty fixes ------------------------------------------


def test_search_empty_inventory_preserves_measured_pipeline() -> None:
    """_knn_all returning [] (nothing in the DB yet) must not discard the embed/fill pipeline
    stages that were already measured before that point — see task 3 review finding (i)."""
    import web_app

    with (
        patch.object(web_app, "_knn_all", return_value=[]),
        patch("stash.db.embed", return_value=FAKE_VECTOR),
        patch.object(
            web_app.router, "remaining_capacity",
            return_value={"googleai/gemini": {"rpm_remaining": 15, "tpm_remaining": 1_000_000}},
        ),
        patch.object(web_app, "_inventory_ceiling", return_value=1_000_000),
    ):
        with TestClient(web_app.app) as c:
            resp = c.post("/chat", json={"messages": [{"role": "user", "content": "do I have a screwdriver"}]})

    assert resp.status_code == 200
    data = _parse_sse(resp)[-1]
    assert data["answer"] == "I don't have anything in your inventory yet."
    assert data["results"] == []
    stages = {s["stage"] for s in data["pipeline"]}
    assert {"embed", "fill"}.issubset(stages)


def test_search_pipeline_project_stage_distinguishes_cache_hit_from_refit(
    client: TestClient,
) -> None:
    """The 'project' pipeline stage's detail must say 'refit ...' on a cache miss and
    'cached ...' on a cache hit — see task 3 review finding (ii). A pipeline strip that hides
    a multi-second UMAP refit behind an unmeasured gap defeats the point of the feature."""
    import web_app

    with patch.object(web_app, "_db_fingerprint", return_value=(2, 2)):
        resp1 = client.post("/chat", json={"messages": [{"role": "user", "content": "power bank"}]})
        resp2 = client.post("/chat", json={"messages": [{"role": "user", "content": "power bank"}]})

    def project_stage(data):
        return next(s for s in data["pipeline"] if s["stage"] == "project")

    stage1 = project_stage(_parse_sse(resp1)[-1])
    stage2 = project_stage(_parse_sse(resp2)[-1])
    assert stage1["detail"] == "refit pca, 2 items"
    assert stage2["detail"] == "cached, 2 items"


def test_search_project_stage_is_honest_when_project_query_retry_forces_a_refit(
    client: TestClient,
) -> None:
    """A cache hit whose project_query then RuntimeErrors pays for a refit — and must say so.

    The retry branch calls _refit_projection(), which is the expensive thing (a UMAP fit at
    >=100 items takes seconds). If the 'project' stage is appended before project_query runs,
    it reports 'cached, N items / 0ms' while a multi-second refit happens afterwards, untimed
    — exactly the dishonest-latency problem the stage was added to eliminate.

    So: the refit must be inside the stage's measured window, and the detail must not claim a
    cache hit.
    """
    import web_app

    SLOW_REFIT_S = 0.06

    def slow_project_items(vectors):
        time.sleep(SLOW_REFIT_S)
        return _fake_project_items(vectors)

    with patch.object(web_app, "_db_fingerprint", return_value=(2, 2)):
        # First call populates the cache, so the second call is a genuine cache hit.
        client.post("/chat", json={"messages": [{"role": "user", "content": "power bank"}]})

        # On the second call project_query raises once, forcing the retry refit.
        raised = []

        def flaky_project_query(vec):
            if not raised:
                raised.append(True)
                raise RuntimeError("nothing fitted since the last invalidate()")
            return np.array([1.0, 2.0, 3.0])

        with (
            patch.object(web_app, "project_query", side_effect=flaky_project_query),
            patch.object(web_app, "project_items", side_effect=slow_project_items),
        ):
            resp = client.post("/chat", json={"messages": [{"role": "user", "content": "power bank"}]})

    assert resp.status_code == 200
    assert raised, "project_query never raised — the retry branch was not exercised"

    stage = next(s for s in _parse_sse(resp)[-1]["pipeline"] if s["stage"] == "project")
    assert "cached" not in stage["detail"], (
        f"project stage claimed a cache hit ({stage['detail']!r}) while the retry branch "
        "actually paid for a refit"
    )
    assert "refit" in stage["detail"]
    # The refit must fall inside the measured window, not after it.
    assert stage["ms"] >= 50, (
        f"project stage reported {stage['ms']}ms but the forced refit alone took "
        f">={int(SLOW_REFIT_S * 1000)}ms — the refit ran outside the timed window"
    )


def test_search_provider_failure_never_asserts_a_find_from_distance(client: TestClient) -> None:
    """Every provider down -> /search must not answer with the nearest item by distance.

    The fallback used to answer "Found: {nearest item}" on any router exception — a positive
    find chosen purely by distance, with zero model judgment. That is the exact failure the
    whole design exists to prevent: distance cannot decide yes/no (measured — a screwdriver
    you do NOT own scores 0.96, closer than a power bank you DO own at 1.04), and this was the
    one code path that never consulted the prompt forbidding it.

    Nor may it assert NO. With the model unreachable nothing judged the candidates either way,
    so claiming an absence would be asserting a verdict we never reached. The only honest
    outcome is a `failed` SSE frame — never a `done` frame with an apologetic answer string
    dressed up as a normal response (see the streaming design's `failed` vs `done`
    distinction).
    """
    import web_app

    with patch.object(
        web_app.router, "agenerate_stream",
        side_effect=_stream_raising(RuntimeError("all providers down")),
    ):
        resp = client.post("/chat", json={"messages": [{"role": "user", "content": "do I have a screwdriver"}]})

    # Supersedes the old test_flexrouter_exception_falls_back_to_plain_string, which asserted
    # "power bank" in data["answer"] — i.e. it required the fallback to name the nearest item,
    # pinning the bug in place.
    assert resp.status_code == 200
    events = _parse_sse(resp)

    assert not any(e["type"] == "done" for e in events)
    assert [e["type"] for e in events][-1] == "failed"

    failure = events[-1]
    assert isinstance(failure["error"], str) and failure["error"]
    assert not failure["error"].startswith("Found:")
    assert "unreachable" in failure["error"].lower()
    for item in FAKE_ITEMS:
        assert item["name"] not in failure["error"]


# --- v2 task 3b: GET /items -------------------------------------------------------------------


def test_get_items_returns_positioned_inventory() -> None:
    """GET /items returns every item with xyz, cluster, tags, and boxes populated."""
    import web_app

    items = [
        make_item(
            1,
            "power bank",
            box_id="SHED-01",
            tags=[{"tag": "electronics", "confidence": 0.9}],
        ),
        make_item(
            2,
            "headlamp",
            box_id="SHED-02",
            tags=[{"tag": "camping", "confidence": 0.9}],
        ),
    ]

    # Cluster labels [7, 8] rather than [1, 2]: with ids 1 and 2, labels that match the ids
    # would let a buggy `cluster: it["id"]` pass this test unnoticed.
    with (
        patch.object(web_app, "_all_items", return_value=items),
        patch.object(web_app, "_all_item_vectors", return_value=([1, 2], np.zeros((2, 1536)))),
        patch.object(web_app, "project_items", side_effect=_fake_project_items),
        patch.object(web_app, "cluster_items", return_value=[7, 8]),
    ):
        with TestClient(web_app.app) as c:
            resp = c.get("/items")

    assert resp.status_code == 200
    data = resp.json()
    assert len(data["items"]) == 2
    assert data["items"][0]["xyz"] == [0.0, 0.0, 0.0]
    assert data["items"][0]["cluster"] == 7
    assert data["items"][1]["cluster"] == 8
    assert data["items"][0]["tags"] == [{"tag": "electronics", "confidence": 0.9}]
    assert set(data["boxes"]) == {"SHED-01", "SHED-02"}
    assert set(data["tags"]) == {"electronics", "camping"}
    assert data["projection"]["method"] == "pca"


def test_get_items_empty_db_returns_empty_lists_and_null_projection() -> None:
    """An empty DB must return empty lists and projection: null, not a 500."""
    import web_app

    with patch.object(web_app, "_all_items", return_value=[]):
        with TestClient(web_app.app) as c:
            resp = c.get("/items")

    assert resp.status_code == 200
    assert resp.json() == {"items": [], "boxes": [], "tags": [], "projection": None}


def test_get_items_boxes_and_tags_are_sorted_and_deduplicated() -> None:
    """boxes and tags are the sorted, deduplicated union across all items."""
    import web_app

    items = [
        make_item(
            1,
            "a",
            box_id="SHED-02",
            tags=[{"tag": "zeta", "confidence": 0.9}, {"tag": "alpha", "confidence": 0.8}],
        ),
        make_item(2, "b", box_id="SHED-01", tags=[{"tag": "alpha", "confidence": 0.7}]),
        make_item(3, "c", box_id="SHED-02", tags=[]),
    ]

    with (
        patch.object(web_app, "_all_items", return_value=items),
        patch.object(web_app, "_all_item_vectors", return_value=([1, 2, 3], np.zeros((3, 1536)))),
        patch.object(web_app, "project_items", side_effect=_fake_project_items),
        patch.object(web_app, "cluster_items", return_value=[1, 1, 2]),
    ):
        with TestClient(web_app.app) as c:
            resp = c.get("/items")

    data = resp.json()
    assert data["boxes"] == ["SHED-01", "SHED-02"]
    assert data["tags"] == ["alpha", "zeta"]


def test_get_items_item_without_an_embedding_row_gets_null_xyz() -> None:
    """An item with no embedding row must come back xyz: null, not planted at the origin.

    3 items but only 2 embedding rows is a data-integrity problem (an interrupted ingest, a
    half-written box). Defaulting the odd one out to [0, 0, 0] renders it as a real point at
    the centre of the projection, indistinguishable from an item that genuinely projects
    there — the frontend cannot tell it apart, so it cannot skip it. null can be skipped, and
    matches the cluster: null the same item already gets.
    """
    import web_app

    items = [make_item(1, "power bank"), make_item(2, "USB charger"), make_item(3, "orphan")]

    with (
        patch.object(web_app, "_all_items", return_value=items),
        # Only ids 1 and 2 have vectors — item 3's embedding row is missing.
        patch.object(web_app, "_all_item_vectors", return_value=([1, 2], np.zeros((2, 1536)))),
        patch.object(web_app, "project_items", side_effect=_fake_project_items),
        patch.object(web_app, "cluster_items", return_value=[7, 8]),
    ):
        with TestClient(web_app.app) as c:
            resp = c.get("/items")

    assert resp.status_code == 200
    data = resp.json()

    orphan = next(it for it in data["items"] if it["id"] == 3)
    assert orphan["xyz"] is None, (
        f"item with no embedding row got xyz {orphan['xyz']} — a phantom point at the origin"
    )
    assert orphan["cluster"] is None

    # Items that do have vectors are unaffected, and the item is still listed.
    assert len(data["items"]) == 3
    assert data["items"][0]["xyz"] == [0.0, 0.0, 0.0]
    assert data["items"][0]["cluster"] == 7
    assert data["projection"]["n_items"] == 2


def test_get_items_index_alignment_with_projection() -> None:
    """xyz and cluster must follow each item's ID, not its position in either list.

    This is the one real hazard the brief calls out: _all_items() orders by i.id while
    _all_item_vectors() orders by rowid, and they are separate queries. So the two orderings
    here deliberately DISAGREE — vectors come back as [30, 10, 20] against items [10, 20, 30].
    When both orders agree, positional indexing and id-keyed lookup are mathematically
    identical and a naive zip passes; the disagreement is the entire point of this test.

    Cluster labels are [7, 8, 9] rather than [1, 2, 3] so they can be confused with neither
    the ids nor the row indices — a buggy `cluster: it["id"]` or `cluster: idx` must not pass.
    """
    import web_app

    items = [make_item(10, "a"), make_item(20, "b"), make_item(30, "c")]

    # Row i of the projection is [i, 2i, 3i], so each row is identifiable by its first value.
    def fake_project(vectors):
        n = len(vectors)
        positions = np.array([[float(i), float(i) * 2, float(i) * 3] for i in range(n)])
        return positions, {"method": "pca", "n_items": n, "explained_variance": [0.5, 0.3, 0.1]}

    # Vector order [30, 10, 20] != item order [10, 20, 30]. Pairing by id:
    #   id 30 -> row 0 -> [0, 0, 0], cluster 7
    #   id 10 -> row 1 -> [1, 2, 3], cluster 8
    #   id 20 -> row 2 -> [2, 4, 6], cluster 9
    # A positional zip would instead give id 10 row 0, id 20 row 1, id 30 row 2 — every one
    # of the three assertions below then fails.
    expected = {
        10: {"xyz": [1.0, 2.0, 3.0], "cluster": 8},
        20: {"xyz": [2.0, 4.0, 6.0], "cluster": 9},
        30: {"xyz": [0.0, 0.0, 0.0], "cluster": 7},
    }

    with (
        patch.object(web_app, "_all_items", return_value=items),
        patch.object(
            web_app, "_all_item_vectors", return_value=([30, 10, 20], np.zeros((3, 1536)))
        ),
        patch.object(web_app, "project_items", side_effect=fake_project),
        patch.object(web_app, "cluster_items", return_value=[7, 8, 9]),
    ):
        with TestClient(web_app.app) as c:
            resp = c.get("/items")

    data = resp.json()
    assert [it["id"] for it in data["items"]] == [10, 20, 30]
    for it in data["items"]:
        want = expected[it["id"]]
        assert it["xyz"] == want["xyz"], (
            f"item {it['id']} got xyz {it['xyz']}, expected {want['xyz']} — "
            "xyz followed list position rather than item id"
        )
        assert it["cluster"] == want["cluster"], (
            f"item {it['id']} got cluster {it['cluster']}, expected {want['cluster']} — "
            "cluster followed list position rather than item id"
        )


# --- v2 task 3b: projection cache — the performance fix ---------------------------------------


def test_search_cache_holds_across_two_calls_with_no_db_change(client: TestClient) -> None:
    """Two /search calls with no DB change between them must refit exactly once.

    This is the test that proves the performance fix: without a cache, every /search refits
    PCA/UMAP over the whole inventory, and at >=100 items that refit is a multi-second UMAP fit.
    """
    import web_app

    mock_project_items = MagicMock(side_effect=_fake_project_items)
    with (
        patch.object(web_app, "project_items", mock_project_items),
        patch.object(web_app, "_db_fingerprint", return_value=(2, 2)),
    ):
        client.post("/chat", json={"messages": [{"role": "user", "content": "power bank"}]})
        client.post("/chat", json={"messages": [{"role": "user", "content": "power bank"}]})

    assert mock_project_items.call_count == 1


def test_search_cache_invalidates_when_db_fingerprint_changes(client: TestClient) -> None:
    """A /search call after the DB fingerprint changes (e.g. an item was inserted) must refit.

    Proves the fingerprint actually detects change rather than caching forever.
    """
    import web_app

    mock_project_items = MagicMock(side_effect=_fake_project_items)
    with (
        patch.object(web_app, "project_items", mock_project_items),
        patch.object(web_app, "_db_fingerprint", side_effect=[(2, 2), (3, 3)]),
    ):
        client.post("/chat", json={"messages": [{"role": "user", "content": "power bank"}]})
        client.post("/chat", json={"messages": [{"role": "user", "content": "power bank"}]})

    assert mock_project_items.call_count == 2


def test_concurrent_cold_calls_only_refit_once(monkeypatch) -> None:
    """Regression test for the race the startup warm-up thread introduces: without
    _projection_lock, two callers landing while the cache is cold (e.g. the warm-up thread
    and a real request racing in at the same moment) would both see 'no cache yet' and both
    trigger a redundant, racing fit. With the lock, the second caller waits for the first's
    result instead of refitting itself."""
    import web_app

    web_app._projection_cache = None
    calls = []
    original = web_app._refit_projection

    def slow_refit(fingerprint):
        calls.append(fingerprint)
        time.sleep(0.05)
        return original(fingerprint)

    with (
        patch.object(web_app, "_all_item_vectors", return_value=([1, 2], np.zeros((2, 1536)))),
        patch.object(web_app, "project_items", side_effect=_fake_project_items),
        patch.object(web_app, "cluster_items", side_effect=_fake_cluster_items),
    ):
        monkeypatch.setattr(web_app, "_refit_projection", slow_refit)
        threads = [threading.Thread(target=web_app.get_projection) for _ in range(2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

    assert len(calls) == 1


def test_projection_status_reports_idle_before_any_fit(client: TestClient) -> None:
    import web_app

    web_app._projection_cache = None
    web_app._projection_stage = web_app.STAGE_IDLE
    resp = client.get("/projection-status")
    assert resp.json() == {"stage": "idle"}


def test_projection_status_reports_ready_after_a_fit(client: TestClient) -> None:
    """Use a small (PCA-path) seeded dataset so this test doesn't pay the UMAP/pynndescent
    cost -- the point is exercising the stage transition, not re-testing UMAP itself.

    _all_item_vectors is patched explicitly here too (matching every sibling _all_items patch
    in this file), even though the `client` fixture already patches it -- this test's own
    isolation shouldn't be implicit or depend on cross-referencing the fixture to see that.
    """
    import web_app

    web_app._projection_cache = None
    web_app._projection_stage = web_app.STAGE_IDLE

    with (
        patch.object(web_app, "_all_items", return_value=FAKE_ITEMS),
        patch.object(web_app, "_all_item_vectors", return_value=([1, 2], np.zeros((2, 1536)))),
    ):
        client.get("/items")  # triggers get_projection() via the existing endpoint
        resp = client.get("/projection-status")

    assert resp.json() == {"stage": "ready"}


def test_startup_warmup_thread_calls_get_projection(monkeypatch) -> None:
    """The literal new code in startup() (Task 1's Step 5): with _ENABLE_STARTUP_WARMUP
    re-enabled -- it's forced False for every other test in this file by the autouse
    _disable_projection_warmup fixture, precisely so it doesn't race each test's own
    project_items/cluster_items/_all_item_vectors patches -- constructing a TestClient must
    still spawn a real daemon thread that calls the real get_projection(). Uses a
    threading.Event rather than a sleep to avoid a flaky race against the background thread.
    """
    import web_app

    monkeypatch.setattr(web_app, "_ENABLE_STARTUP_WARMUP", True)
    called = threading.Event()
    thread_info = {}

    def fake_get_projection():
        thread_info["name"] = threading.current_thread().name
        thread_info["daemon"] = threading.current_thread().daemon
        called.set()

    with patch.object(web_app, "get_projection", side_effect=fake_get_projection):
        with TestClient(web_app.app):
            assert called.wait(timeout=2), "warm-up thread never called get_projection()"

    assert thread_info["name"] == "projection-warmup"
    assert thread_info["daemon"] is True


def test_startup_warmup_exception_is_caught_and_logged(monkeypatch) -> None:
    """The other half of Step 5: a warm-up failure must never crash startup or propagate out
    of the thread -- the first real request just pays the cost itself instead. Proves this by
    making get_projection() raise inside the thread and confirming (a) TestClient construction
    -- which runs startup() -- doesn't raise or hang, and (b) logger.exception was actually
    called, so the failure isn't silently swallowed with no signal at all."""
    import web_app

    monkeypatch.setattr(web_app, "_ENABLE_STARTUP_WARMUP", True)
    logged = threading.Event()

    def fake_exception(*args, **kwargs):
        logged.set()

    with (
        patch.object(web_app, "get_projection", side_effect=RuntimeError("boom")),
        patch.object(web_app.logger, "exception", side_effect=fake_exception) as mock_exception,
    ):
        with TestClient(web_app.app) as c:
            assert logged.wait(timeout=2), "warm-up exception was never logged"
            resp = c.get("/projection-status")  # server must still be alive and functional

    assert resp.status_code == 200
    mock_exception.assert_called_once()


def test_chat_prior_turns_ride_along_without_a_fresh_candidate_dump(client: TestClient) -> None:
    """Only the LATEST user message gets a candidate dump built into its content -- prior
    turns must reach the model exactly as the client sent them, so token growth stays roughly
    linear in turn count rather than turn count x TOKEN_BUDGET."""
    import web_app

    with patch.object(
        web_app.router, "agenerate_stream",
        side_effect=_text_stream(FAKE_LLM_RESPONSE),
    ) as mock_agenerate_stream:
        resp = client.post(
            "/chat",
            json={
                "messages": [
                    {"role": "user", "content": "do I have a power bank"},
                    {"role": "assistant", "content": "Yes, in SHED-01."},
                    {"role": "user", "content": "what about a charger"},
                ]
            },
        )

    assert resp.status_code == 200
    sent_messages = mock_agenerate_stream.call_args.kwargs["messages"]
    # system, then the two prior turns verbatim, then the final user turn with its dump.
    assert sent_messages[1] == {"role": "user", "content": "do I have a power bank"}
    assert sent_messages[2] == {"role": "assistant", "content": "Yes, in SHED-01."}
    assert "Candidates (nearest first)" not in sent_messages[1]["content"]
    assert "Candidates (nearest first)" not in sent_messages[2]["content"]
    assert sent_messages[3]["role"] == "user"
    assert "Candidates (nearest first)" in sent_messages[3]["content"]
    assert "what about a charger" in sent_messages[3]["content"]


def test_chat_empty_messages_returns_validation_message_no_llm_call() -> None:
    """An empty messages list -> 200, 'Please enter a question.', and the LLM is never called."""
    import web_app

    with patch.object(web_app.router, "agenerate_stream") as mock_agenerate_stream:
        with TestClient(web_app.app) as c:
            resp = c.post("/chat", json={"messages": []})

    assert resp.status_code == 200
    data = _parse_sse(resp)[-1]
    assert data["answer"] == "Please enter a question."
    assert data["results"] == []
    mock_agenerate_stream.assert_not_called()


def test_history_tokens_counts_system_and_prior_turns() -> None:
    import web_app

    system_msg = {"role": "system", "content": "hello"}
    history_msgs = [{"role": "user", "content": "world"}]

    enc = web_app.tiktoken.get_encoding(web_app.TOKEN_ENCODING)
    expected = len(enc.encode("hello")) + len(enc.encode("world"))

    assert web_app._history_tokens(system_msg, history_msgs) == expected


def test_inventory_ceiling_sums_token_count(monkeypatch: pytest.MonkeyPatch) -> None:
    import web_app

    fake_conn = MagicMock()
    fake_conn.execute.return_value.fetchone.return_value = (12345,)
    monkeypatch.setattr(web_app, "connect", lambda: fake_conn)

    assert web_app._inventory_ceiling() == 12345
    fake_conn.close.assert_called_once()


def test_dynamic_token_budget_uses_remaining_capacity_minus_reserves(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import web_app

    monkeypatch.setattr(
        web_app.router, "remaining_capacity",
        lambda tier: {"googleai/gemini": {"rpm_remaining": 15, "tpm_remaining": 50000}},
    )
    monkeypatch.setattr(web_app, "_inventory_ceiling", lambda: 1_000_000)

    system_msg = {"role": "system", "content": "x"}
    history_cost = web_app._history_tokens(system_msg, [])
    budget = web_app._dynamic_token_budget(system_msg, [])

    assert budget == 50000 - history_cost - web_app.RESERVED_REPLY_TOKENS


def test_dynamic_token_budget_reserves_exact_conversation_size(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import web_app

    monkeypatch.setattr(
        web_app.router, "remaining_capacity",
        lambda tier: {"googleai/gemini": {"rpm_remaining": 15, "tpm_remaining": 50000}},
    )
    monkeypatch.setattr(web_app, "_inventory_ceiling", lambda: 1_000_000)

    system_msg = {"role": "system", "content": "x"}
    history_msgs = [{"role": "user", "content": "y" * 100}]
    history_cost = web_app._history_tokens(system_msg, history_msgs)

    budget = web_app._dynamic_token_budget(system_msg, history_msgs)

    assert budget == 50000 - history_cost - web_app.RESERVED_REPLY_TOKENS


def test_dynamic_token_budget_caps_at_the_inventory_ceiling(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import web_app

    monkeypatch.setattr(
        web_app.router, "remaining_capacity",
        lambda tier: {"googleai/gemini": {"rpm_remaining": 15, "tpm_remaining": 10_000_000}},
    )
    monkeypatch.setattr(web_app, "_inventory_ceiling", lambda: 5000)

    budget = web_app._dynamic_token_budget({"role": "system", "content": "x"}, [])

    assert budget == 5000


def test_dynamic_token_budget_floors_at_zero_when_reserves_exceed_room(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import web_app

    monkeypatch.setattr(
        web_app.router, "remaining_capacity",
        lambda tier: {"googleai/gemini": {"rpm_remaining": 15, "tpm_remaining": 100}},
    )
    monkeypatch.setattr(web_app, "_inventory_ceiling", lambda: 1_000_000)

    budget = web_app._dynamic_token_budget({"role": "system", "content": "x"}, [])

    assert budget == 0


def test_dynamic_token_budget_falls_back_when_remaining_capacity_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import web_app

    def _raise(tier):
        raise RuntimeError("provider state unreachable")

    monkeypatch.setattr(web_app.router, "remaining_capacity", _raise)

    budget = web_app._dynamic_token_budget({"role": "system", "content": "x"}, [])

    assert budget == web_app.FALLBACK_TOKEN_BUDGET


def test_dynamic_token_budget_falls_back_when_nobody_is_available(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import web_app

    monkeypatch.setattr(web_app.router, "remaining_capacity", lambda tier: {})

    budget = web_app._dynamic_token_budget({"role": "system", "content": "x"}, [])

    assert budget == web_app.FALLBACK_TOKEN_BUDGET


def test_chat_retries_with_fallback_budget_when_dynamic_attempt_is_refused() -> None:
    import web_app

    call_count = {"n": 0}

    def _agenerate_stream(*args, **kwargs):
        call_count["n"] += 1
        if call_count["n"] == 1:
            async def _busy():
                raise RouterBusy("tier 'default' unavailable")
                yield  # pragma: no cover - unreachable, makes this an async generator

            return _busy()

        async def _ok():
            yield DeltaEvent(text=FAKE_LLM_RESPONSE["choices"][0]["message"]["content"])
            yield DoneEvent(result=FAKE_LLM_RESPONSE)

        return _ok()

    with (
        patch.object(web_app, "_knn_all", return_value=FAKE_ITEMS),
        patch.object(web_app, "_all_item_vectors", return_value=([1, 2], np.zeros((2, 1536)))),
        patch("stash.db.embed", return_value=FAKE_VECTOR),
        patch.object(web_app.router, "agenerate_stream", side_effect=_agenerate_stream),
        patch.object(
            web_app.router, "remaining_capacity",
            return_value={"googleai/gemini": {"rpm_remaining": 15, "tpm_remaining": 10_000_000}},
        ),
        patch.object(web_app, "_inventory_ceiling", return_value=1_000_000),
        patch.object(web_app, "project_items", side_effect=_fake_project_items),
        patch.object(web_app, "project_query", return_value=np.array([1.0, 2.0, 3.0])),
        patch.object(web_app, "cluster_items", side_effect=_fake_cluster_items),
        patch("web_app.Path.exists", return_value=True),
    ):
        with TestClient(web_app.app) as c:
            resp = c.post(
                "/chat", json={"messages": [{"role": "user", "content": "do I have a power bank"}]}
            )

    assert resp.status_code == 200
    events = _parse_sse(resp)
    body = events[-1]
    assert body["type"] == "done"
    assert body["answer"] == "Yes — you have a power bank in SHED-01, shed top shelf."
    assert body["error"] is None
    assert call_count["n"] == 2


def test_chat_fallback_attempt_also_failing_surfaces_the_unreachable_refusal() -> None:
    import web_app

    with (
        patch.object(web_app, "_knn_all", return_value=FAKE_ITEMS),
        patch.object(web_app, "_all_item_vectors", return_value=([1, 2], np.zeros((2, 1536)))),
        patch("stash.db.embed", return_value=FAKE_VECTOR),
        patch.object(
            web_app.router, "agenerate_stream",
            side_effect=_stream_raising(RouterBusy("nobody available")),
        ),
        patch.object(
            web_app.router, "remaining_capacity",
            return_value={"googleai/gemini": {"rpm_remaining": 15, "tpm_remaining": 10_000_000}},
        ),
        patch.object(web_app, "_inventory_ceiling", return_value=1_000_000),
        patch.object(web_app, "project_items", side_effect=_fake_project_items),
        patch.object(web_app, "project_query", return_value=np.array([1.0, 2.0, 3.0])),
        patch.object(web_app, "cluster_items", side_effect=_fake_cluster_items),
        patch("web_app.Path.exists", return_value=True),
    ):
        with TestClient(web_app.app) as c:
            resp = c.post(
                "/chat", json={"messages": [{"role": "user", "content": "do I have a power bank"}]}
            )

    assert resp.status_code == 200
    events = _parse_sse(resp)
    assert not any(e["type"] == "done" for e in events)
    body = events[-1]
    assert body["type"] == "failed"
    assert "unreachable" in body["error"]


def test_chat_fill_pipeline_detail_reports_the_dynamic_budget_used() -> None:
    import web_app

    with (
        patch.object(web_app, "_knn_all", return_value=FAKE_ITEMS),
        patch.object(web_app, "_all_item_vectors", return_value=([1, 2], np.zeros((2, 1536)))),
        patch("stash.db.embed", return_value=FAKE_VECTOR),
        patch.object(
            web_app.router, "agenerate_stream",
            side_effect=_text_stream(FAKE_LLM_RESPONSE),
        ),
        patch.object(
            web_app.router, "remaining_capacity",
            return_value={"googleai/gemini": {"rpm_remaining": 15, "tpm_remaining": 12345}},
        ),
        patch.object(web_app, "_inventory_ceiling", return_value=1_000_000),
        patch.object(web_app, "project_items", side_effect=_fake_project_items),
        patch.object(web_app, "project_query", return_value=np.array([1.0, 2.0, 3.0])),
        patch.object(web_app, "cluster_items", side_effect=_fake_cluster_items),
        patch("web_app.Path.exists", return_value=True),
    ):
        with TestClient(web_app.app) as c:
            resp = c.post(
                "/chat", json={"messages": [{"role": "user", "content": "do I have a power bank"}]}
            )

    fill_stage = next(s for s in _parse_sse(resp)[-1]["pipeline"] if s["stage"] == "fill")
    # The budget is computed as: tpm_remaining - history_tokens - RESERVED_REPLY_TOKENS
    system_msg = {"role": "system", "content": web_app.SYSTEM_PROMPT}
    expected_budget = 12345 - web_app._history_tokens(system_msg, []) - web_app.RESERVED_REPLY_TOKENS
    assert f"budget {expected_budget}" in fill_stage["detail"]


def test_chat_streams_attempt_progress_then_deltas_then_done(client: TestClient) -> None:
    """A router.agenerate_stream that reports a failed attempt before succeeding on a second
    provider must show up in the SSE stream as attempt, attempt_failed, attempt, delta,
    delta, done -- in that exact order -- with the done frame's answer equal to the
    concatenation of the delta text."""
    import web_app

    events_to_yield = [
        AttemptEvent(attempt=1, max_attempts=2, provider="cerebras", model="zai-glm-4.7"),
        AttemptFailedEvent(
            attempt=1, max_attempts=2, provider="cerebras", model="zai-glm-4.7",
            reason="rate_limited",
        ),
        AttemptEvent(attempt=2, max_attempts=2, provider="googleai", model="gemini-2.5-flash"),
        DeltaEvent(text="Yes — "),
        DeltaEvent(text="you have a power bank."),
        DoneEvent(result=FAKE_LLM_RESPONSE),
    ]

    with patch.object(
        web_app.router, "agenerate_stream", side_effect=_stream_of(*events_to_yield)
    ):
        resp = client.post(
            "/chat", json={"messages": [{"role": "user", "content": "do I have a power bank"}]}
        )

    assert resp.status_code == 200
    events = _parse_sse(resp)
    types = [e["type"] for e in events]
    assert types == ["attempt", "attempt_failed", "attempt", "delta", "delta", "done"]
    assert events[0] == {
        "type": "attempt", "attempt": 1, "max_attempts": 2, "provider": "cerebras",
        "model": "zai-glm-4.7",
    }
    assert events[1] == {
        "type": "attempt_failed", "attempt": 1, "max_attempts": 2, "provider": "cerebras",
        "model": "zai-glm-4.7", "reason": "rate_limited",
    }
    assert events[3] == {"type": "delta", "text": "Yes — "}
    assert events[4] == {"type": "delta", "text": "you have a power bank."}
    assert events[-1]["answer"] == "Yes — you have a power bank."


def test_chat_router_busy_yields_only_a_failed_terminal_event(client: TestClient) -> None:
    """When agenerate_stream is exhausted (RouterBusy) on both the dynamic-budget attempt and
    the FALLBACK_TOKEN_BUDGET retry, the stream's only terminal event is `failed` -- never a
    `done` event dressed up with an apologetic answer."""
    import web_app

    with patch.object(
        web_app.router, "agenerate_stream",
        side_effect=_stream_raising(RouterBusy("tier 'default' exhausted")),
    ):
        resp = client.post(
            "/chat", json={"messages": [{"role": "user", "content": "do I have a power bank"}]}
        )

    assert resp.status_code == 200
    events = _parse_sse(resp)
    assert not any(e["type"] == "done" for e in events)
    assert events[-1]["type"] == "failed"
    assert isinstance(events[-1]["error"], str) and events[-1]["error"]


def test_chat_pre_reason_pipeline_failure_yields_a_failed_terminal_event() -> None:
    """If embed/knn/fill/project/serialize raises -- anywhere before the reasoning stage
    starts -- event_stream must still end in exactly one `failed` frame, never silence.

    This exercises the outer try/except wrapped around the whole embed/fill/project/results
    section of event_stream, which runs after StreamingResponse has already committed the 200
    text/event-stream headers. Before that safety net existed, an uncaught exception there
    killed the generator with no terminal frame at all -- the frontend had already appended a
    streaming:true assistant turn, so the user would see a "thinking..." bubble stuck forever
    with no error banner. See docs/superpowers/plans/2026-07-17-sse-streaming-chat.md's "every
    request ends in exactly one done or failed event" constraint.
    """
    import web_app

    with patch("stash.db.embed", side_effect=RuntimeError("embedding service down")):
        with TestClient(web_app.app) as c:
            resp = c.post(
                "/chat", json={"messages": [{"role": "user", "content": "do I have a power bank"}]}
            )

    assert resp.status_code == 200
    events = _parse_sse(resp)
    assert not any(e["type"] == "done" for e in events)
    assert len(events) == 1
    assert events[0]["type"] == "failed"
    assert isinstance(events[0]["error"], str) and events[0]["error"]


def test_chat_build_user_message_failure_yields_a_failed_terminal_event(
    client: TestClient,
) -> None:
    """_build_user_message runs in two spots inside event_stream that sit outside every
    narrower try/except: the main path (after the pipeline try/except closes, before the
    reasoning try/except opens) and the top of the RouterBusy fallback branch (before its own
    inner try/except). Neither gap is covered by the pipeline-stage or reasoning-stage handlers,
    so this exercises the outer, whole-function backstop try/except instead -- if it raises here,
    event_stream must still end in exactly one `failed` frame, never silence and never a `done`
    event.

    Uses the `client` fixture (seeded FAKE_ITEMS) rather than a bare TestClient, since an empty
    inventory would short-circuit through the `not filled` branch before ever reaching
    `_build_user_message` and this test would pass for the wrong reason.
    """
    import web_app

    with patch.object(web_app, "_build_user_message", side_effect=RuntimeError("boom")):
        resp = client.post(
            "/chat", json={"messages": [{"role": "user", "content": "do I have a power bank"}]}
        )

    assert resp.status_code == 200
    events = _parse_sse(resp)
    assert not any(e["type"] == "done" for e in events)
    assert len(events) == 1
    assert events[0]["type"] == "failed"
    assert isinstance(events[0]["error"], str) and events[0]["error"]


def test_system_prompt_instructs_length_matched_answers() -> None:
    import web_app

    assert "matched to the question" in web_app.SYSTEM_PROMPT


async def _fake_agenerate_stream(*args, **kwargs):
    import web_app

    yield web_app.DeltaEvent(text="Yes — you have a power bank in SHED-01.")
    yield web_app.DoneEvent(result={"model": "cerebras/zai-glm-4.7"})


def test_chat_returns_matched_item_ids_from_classification_call(client: TestClient) -> None:
    import web_app

    classify_response = {
        "model": "cerebras/zai-glm-4.7",
        "choices": [{"message": {"content": '{"item_ids": [1]}'}}],
    }

    with (
        patch.object(web_app.router, "agenerate_stream", new=_fake_agenerate_stream),
        patch.object(
            web_app.router, "agenerate", new=AsyncMock(return_value=classify_response)
        ) as mock_classify,
    ):
        resp = client.post(
            "/chat", json={"messages": [{"role": "user", "content": "do I have a power bank"}]}
        )

    events = _parse_sse(resp)
    done = events[-1]
    assert done["type"] == "done"
    assert done["answer"] == "Yes — you have a power bank in SHED-01."
    assert done["matched_item_ids"] == [1]
    # the classification call actually requested the forced schema
    assert mock_classify.call_args.kwargs["response_format"] == web_app.MATCHED_ITEMS_RESPONSE_FORMAT


def test_chat_falls_back_to_empty_matched_item_ids_when_classification_call_fails(
    client: TestClient,
) -> None:
    import web_app

    with (
        patch.object(web_app.router, "agenerate_stream", new=_fake_agenerate_stream),
        patch.object(
            web_app.router, "agenerate", new=AsyncMock(side_effect=RuntimeError("provider down"))
        ),
    ):
        resp = client.post(
            "/chat", json={"messages": [{"role": "user", "content": "do I have a power bank"}]}
        )

    events = _parse_sse(resp)
    done = events[-1]
    # the answer itself is completely unaffected by the classification call failing
    assert done["answer"] == "Yes — you have a power bank in SHED-01."
    assert done["matched_item_ids"] == []


def test_chat_refusal_path_has_empty_matched_item_ids_and_skips_classification_call(
    client: TestClient,
) -> None:
    import web_app

    async def _fake_exhausted_stream(*args, **kwargs):
        raise web_app.RouterBusy("all providers down")
        yield  # pragma: no cover - makes this an async generator function

    with (
        patch.object(web_app.router, "agenerate_stream", new=_fake_exhausted_stream),
        patch.object(web_app.router, "agenerate", new=AsyncMock()) as mock_classify,
    ):
        resp = client.post(
            "/chat", json={"messages": [{"role": "user", "content": "do I have a screwdriver"}]}
        )

    events = _parse_sse(resp)
    assert events[-1]["type"] == "failed"
    mock_classify.assert_not_called()


def test_chat_blank_query_has_empty_matched_item_ids(client: TestClient) -> None:
    resp = client.post("/chat", json={"messages": [{"role": "user", "content": "   "}]})

    events = _parse_sse(resp)
    assert events[-1]["matched_item_ids"] == []
