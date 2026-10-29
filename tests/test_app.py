from pathlib import Path

import pytest

from app import create_app


@pytest.fixture()
def client():
    app = create_app({"TESTING": True})
    return app.test_client()


def test_homepage_and_static_assets_load(client):
    home = client.get("/")
    assert home.status_code == 200
    assert b"PMI.AI" in home.data
    assert client.get("/static/css/style.css").status_code == 200
    assert client.get("/static/js/main.js").status_code == 200


def test_health_and_metadata_endpoints(client):
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json["success"] is True
    assert health.json["catalogue_count"] == 36
    metadata = client.get("/api/metadata")
    assert metadata.status_code == 200
    assert metadata.json["data"]["catalogue_count"] == 36
    assert "Sci-Fi" in metadata.json["data"]["genres"]


def test_api_config_reports_secret_presence_without_exposing_the_key(client):
    response = client.get("/api/config")
    assert response.status_code == 200
    assert response.json["success"] is True
    assert isinstance(response.json["has_tmdb"], bool)
    assert "tmdb_api_key" not in response.json
    assert "TMDB_API_KEY" not in response.get_data(as_text=True)


def test_catalogue_pagination_and_filters(client):
    first = client.get("/api/catalogue?page=1&per_page=5")
    assert first.status_code == 200
    assert len(first.json["data"]) == 5
    assert first.json["pagination"]["total"] == 36
    filtered = client.get("/api/catalogue?genre=Sci-Fi&per_page=100")
    assert filtered.status_code == 200
    assert filtered.json["data"]
    assert all("sci-fi" in movie["genres"].lower() for movie in filtered.json["data"])
    assert client.get("/api/catalogue?page=x").status_code == 400


def test_search_and_movie_details(client):
    search = client.get("/api/search?q=interstellar")
    assert search.status_code == 200
    assert search.json["data"][0]["title"] == "Interstellar"
    details = client.get("/api/movie/1")
    assert details.status_code == 200
    assert details.json["data"]["title"] == "Interstellar"
    assert client.get("/api/movie/does-not-exist").status_code == 404
    assert client.get("/api/search?q=" + "x" * 121).status_code == 400


def test_recommendations_are_model_generated_and_invalid_titles_fail(client):
    response = client.get("/api/recommend?title=Interstellar&limit=6")
    assert response.status_code == 200
    assert response.json["success"] is True
    assert len(response.json["data"]) == 6
    assert all(movie["title"] != "Interstellar" for movie in response.json["data"])
    assert all("similarity" in movie and "explanation" in movie for movie in response.json["data"])
    empty_res = client.get("/api/recommend")
    assert empty_res.status_code == 200
    assert empty_res.json["success"] is True
    assert len(empty_res.json["data"]) > 0
    assert client.get("/api/recommend?title=Definitely%20Not%20Here").status_code == 404
    assert client.get("/api/recommend?title=Interstellar&limit=999").status_code == 400


def test_latest_and_upcoming_endpoints(client, monkeypatch):
    import datetime
    import app as app_module
    today_str = datetime.date.today().isoformat()
    tomorrow = (datetime.date.today() + datetime.timedelta(days=1)).isoformat()
    monkeypatch.setattr(app_module, "fetch_latest_movies", lambda **_kwargs: [{
        "movieId": "tmdb-1", "title": "Latest Fixture", "release_date": today_str,
        "poster_path": "https://image.tmdb.org/t/p/w500/latest.jpg",
    }])
    monkeypatch.setattr(app_module, "fetch_upcoming_movies", lambda **_kwargs: [{
        "movieId": "tmdb-2", "title": "Upcoming Fixture", "release_date": tomorrow,
        "poster_path": "https://image.tmdb.org/t/p/w500/upcoming.jpg",
        "countdown_label": "Releases tomorrow", "days_until_release": 1,
    }])

    latest = client.get("/api/movies/latest")
    assert latest.status_code == 200
    assert latest.json["success"] is True
    assert isinstance(latest.json["data"], list)
    if latest.json["data"]:
        # All latest movies must be released on or before today
        for m in latest.json["data"]:
            assert m["release_date"] <= today_str
            assert m["movieId"].startswith("tmdb-")
            assert "title" in m
            assert "poster_path" in m

    upcoming = client.get("/api/movies/upcoming")
    assert upcoming.status_code == 200
    assert upcoming.json["success"] is True
    assert isinstance(upcoming.json["data"], list)
    if upcoming.json["data"]:
        # Never classify an already released movie as upcoming
        for m in upcoming.json["data"]:
            assert m["release_date"] > today_str
            assert m["movieId"].startswith("tmdb-")
            assert "countdown_label" in m
            assert m["days_until_release"] > 0


def test_live_movie_endpoints_handle_empty_results_and_upstream_failures(client, monkeypatch):
    import app as app_module

    monkeypatch.setattr(app_module, "fetch_latest_movies", lambda **_kwargs: [])
    monkeypatch.setattr(app_module, "fetch_upcoming_movies", lambda **_kwargs: [])
    for route in ("/api/movies/latest", "/api/movies/upcoming"):
        response = client.get(route)
        assert response.status_code == 200
        assert response.json["success"] is True
        assert response.json["data"] == []

    def fail_upstream(**_kwargs):
        raise RuntimeError("TMDB unavailable")

    monkeypatch.setattr(app_module, "fetch_latest_movies", fail_upstream)
    monkeypatch.setattr(app_module, "fetch_upcoming_movies", fail_upstream)
    for route in ("/api/movies/latest", "/api/movies/upcoming"):
        response = client.get(route)
        assert response.status_code == 500
        assert response.json["success"] is False
        assert response.json["data"] == []
        assert "TMDB unavailable" in response.json["error"]


def test_live_movie_endpoints_report_tmdb_upstream_failures(client, monkeypatch):
    import app as app_module
    from tmdb import TMDBRequestError

    def fail_upstream(**_kwargs):
        raise TMDBRequestError("Could not reach TMDB from the server.")

    monkeypatch.setattr(app_module, "fetch_latest_movies", fail_upstream)
    monkeypatch.setattr(app_module, "fetch_upcoming_movies", fail_upstream)
    for route in ("/api/movies/latest", "/api/movies/upcoming"):
        response = client.get(route)
        assert response.status_code == 502
        assert response.json["success"] is False
        assert response.json["data"] == []
        assert "Could not reach TMDB" in response.json["error"]


def test_live_movie_endpoints_report_missing_tmdb_key(monkeypatch):
    import app as app_module

    monkeypatch.delenv("TMDB_API_KEY", raising=False)
    client = app_module.create_app({"TESTING": True}).test_client()
    for route in ("/api/movies/latest", "/api/movies/upcoming"):
        response = client.get(route)
        assert response.status_code == 503
        assert response.json["success"] is False
        assert "TMDB_API_KEY is not configured" in response.json["error"]


def test_tmdb_movie_detail_reports_upstream_and_missing_key_errors(client, monkeypatch):
    import app as app_module
    from tmdb import TMDBRequestError

    def fail_upstream(_key, _movie_id):
        raise TMDBRequestError("Could not reach TMDB.")

    monkeypatch.setattr(app_module, "fetch_tmdb_movie_detail", fail_upstream)
    response = client.get("/api/movie/tmdb-999999")
    assert response.status_code == 502
    assert response.json["success"] is False
    assert "Could not reach TMDB" in response.json["error"]

    monkeypatch.undo()
    monkeypatch.delenv("TMDB_API_KEY", raising=False)
    no_key_client = app_module.create_app({"TESTING": True}).test_client()
    response = no_key_client.get("/api/movie/tmdb-999999")
    assert response.status_code == 503
    assert "TMDB_API_KEY is not configured" in response.json["error"]


def test_ai_picks_falls_back_to_local_model_when_tmdb_is_unavailable(client, monkeypatch):
    import tmdb

    def fail(_url):
        raise tmdb.TMDBRequestError("TMDB unavailable")

    monkeypatch.setattr(tmdb, "_http_get", fail)
    response = client.get("/api/recommend?title=Interstellar&limit=5")
    assert response.status_code == 200
    assert response.json["success"] is True
    assert len(response.json["data"]) == 5
    assert all(movie["title"] != "Interstellar" for movie in response.json["data"])

    unknown = client.get("/api/recommend?title=Definitely%20Not%20Here")
    assert unknown.status_code == 404
    assert unknown.json["success"] is False


def test_discover_api_endpoints_and_filters(client):
    import datetime
    today_str = datetime.date.today().isoformat()

    # Discover default newest releases
    res = client.get("/api/discover?sort=newest")
    assert res.status_code == 200
    assert res.json["success"] is True
    assert isinstance(res.json["data"], list)

    # Discover upcoming releases (future dates only)
    upcoming_res = client.get("/api/discover?status=upcoming")
    assert upcoming_res.status_code == 200
    assert upcoming_res.json["success"] is True
    for m in upcoming_res.json["data"]:
        if m.get("release_date"):
            assert m["release_date"] > today_str

    # Discover released only (past/today only)
    released_res = client.get("/api/discover?status=released")
    assert released_res.status_code == 200
    assert released_res.json["success"] is True
    for m in released_res.json["data"]:
        if m.get("release_date"):
            assert m["release_date"] <= today_str

    # Discover with future year
    year_res = client.get("/api/discover?year=2027&status=upcoming")
    assert year_res.status_code == 200
    assert year_res.json["success"] is True


def test_recommendation_with_vibes_only(client):
    # Vibe-only recommendations
    res = client.get("/api/recommend?vibes=Sci-Fi,Mind-Bending&limit=6")
    assert res.status_code == 200
    assert res.json["success"] is True
    assert len(res.json["data"]) > 0
    assert any("Sci-Fi" in m.get("genres", "") or "Mystery" in m.get("genres", "") or "match" in m.get("explanation", "").lower() for m in res.json["data"])

    # Title + vibes
    res2 = client.get("/api/recommend?title=Inception&vibes=Sci-Fi,Thriller&limit=6")
    assert res2.status_code == 200
    assert res2.json["success"] is True
    assert len(res2.json["data"]) > 0


def test_discover_pagination_24_items(client):
    res_p1 = client.get("/api/discover?page=1&per_page=24&sort=newest")
    assert res_p1.status_code == 200
    assert res_p1.json["success"] is True
    assert len(res_p1.json["data"]) == 24
    assert res_p1.json["pagination"]["page"] == 1
    assert res_p1.json["pagination"]["per_page"] == 24

    res_p2 = client.get("/api/discover?page=2&per_page=24&sort=newest")
    assert res_p2.status_code == 200
    assert res_p2.json["success"] is True
    assert 0 < len(res_p2.json["data"]) <= 24
    assert res_p2.json["pagination"]["page"] == 2

    # Verify no duplicates across page 1 and page 2
    p1_ids = {m["movieId"] for m in res_p1.json["data"]}
    p2_ids = {m["movieId"] for m in res_p2.json["data"]}
    assert not (p1_ids & p2_ids), "Page 1 and Page 2 must not contain duplicate movies"


def test_industry_filters_and_classification(client):
    """Verify that each industry filter returns relevant cinema and isolates origins correctly."""
    # 1. Hollywood / International: Excludes Indian-origin and Indian-language titles
    res_hollywood = client.get("/api/discover?industry=hollywood&per_page=12")
    assert res_hollywood.status_code == 200
    assert res_hollywood.json["success"] is True
    assert len(res_hollywood.json["data"]) > 0
    from tmdb import INDIAN_LANGUAGE_CODES
    for m in res_hollywood.json["data"]:
        lang = m.get("original_language", "")
        origin = m.get("origin_country", [])
        assert "IN" not in origin, f"Hollywood/International should not contain Indian origin: {m['title']}"
        assert lang not in INDIAN_LANGUAGE_CODES, f"Hollywood should not contain Indian language '{lang}': {m['title']}"

    # 2. Bollywood / Hindi: returns Hindi titles
    res_bolly = client.get("/api/discover?industry=bollywood&per_page=10")
    assert res_bolly.status_code == 200
    assert res_bolly.json["success"] is True
    assert len(res_bolly.json["data"]) > 0
    for m in res_bolly.json["data"]:
        assert m.get("original_language") == "hi"

    # 3. Tollywood / Telugu: returns Telugu titles
    res_tolly = client.get("/api/discover?industry=tollywood&per_page=10")
    assert res_tolly.status_code == 200
    assert res_tolly.json["success"] is True
    from tmdb import INDUSTRY_CONFIGS
    assert INDUSTRY_CONFIGS["tollywood"]["with_original_language"] == "te"
    for m in res_tolly.json["data"]:
        assert m.get("original_language") == "te"

    # 4. Kollywood / Tamil: returns Tamil titles
    res_kolly = client.get("/api/discover?industry=kollywood&per_page=10")
    assert res_kolly.status_code == 200
    assert res_kolly.json["success"] is True
    assert INDUSTRY_CONFIGS["kollywood"]["with_original_language"] == "ta"
    for m in res_kolly.json["data"]:
        assert m.get("original_language") == "ta"

    # 5. Mollywood / Malayalam: returns Malayalam titles
    res_molly = client.get("/api/discover?industry=mollywood&per_page=10")
    assert res_molly.status_code == 200
    assert res_molly.json["success"] is True
    assert INDUSTRY_CONFIGS["mollywood"]["with_original_language"] == "ml"
    for m in res_molly.json["data"]:
        assert m.get("original_language") == "ml"

    # 6. Sandalwood / Kannada: returns Kannada titles
    res_sandal = client.get("/api/discover?industry=sandalwood&per_page=10")
    assert res_sandal.status_code == 200
    assert res_sandal.json["success"] is True
    assert INDUSTRY_CONFIGS["sandalwood"]["with_original_language"] == "kn"
    for m in res_sandal.json["data"]:
        assert m.get("original_language") == "kn"

    # 7. Regional cinema (Bengali, Marathi, Punjabi, Other Indian)
    res_bengali = client.get("/api/discover?industry=bengali&per_page=5")
    assert res_bengali.status_code == 200
    for m in res_bengali.json["data"]:
        assert m.get("original_language") == "bn"

    res_marathi = client.get("/api/discover?industry=marathi&per_page=5")
    assert res_marathi.status_code == 200
    for m in res_marathi.json["data"]:
        assert m.get("original_language") == "mr"

    res_punjabi = client.get("/api/discover?industry=punjabi&per_page=5")
    assert res_punjabi.status_code == 200
    for m in res_punjabi.json["data"]:
        assert m.get("original_language") == "pa"


def test_default_discover_balanced_collection(client):
    """Verify that Discover defaults to a balanced 24-movie cross-industry collection prioritizing released films."""
    import datetime
    today_str = datetime.date.today().isoformat()

    res = client.get("/api/discover")
    assert res.status_code == 200
    assert res.json["success"] is True
    movies = res.json["data"]
    assert len(movies) == 24, "Default discover must return exactly 24 movies"

    # Must prioritize released movies (no distant future releases in default view)
    for m in movies:
        rd = m.get("release_date")
        if rd:
            assert rd <= today_str, f"Default discover must prioritize released movies, got {rd} for {m['title']}"

    # Verify cross-industry diversity: must contain multiple languages/industries
    languages = {m.get("original_language") for m in movies if m.get("original_language")}
    assert len(languages) >= 3, f"Default discover must include multiple languages, found: {languages}"

    # Must contain both Indian and international films
    from tmdb import INDIAN_LANGUAGE_CODES
    has_indian = any(m.get("original_language") in INDIAN_LANGUAGE_CODES for m in movies)
    has_intl = any(m.get("original_language") not in INDIAN_LANGUAGE_CODES for m in movies)
    assert has_indian, "Default discover must include Indian cinema"
    assert has_intl, "Default discover must include International cinema"

    # Verify no duplicates within page
    ids = [m["movieId"] for m in movies]
    assert len(ids) == len(set(ids)), "Default discover must contain no duplicate movie IDs"


def test_dynamic_years_and_future_release_logic(client):
    """Verify dynamic year generation, future upcoming years, and empty states."""
    import datetime
    current_year = datetime.date.today().year

    # Metadata dynamic years check
    meta = client.get("/api/metadata")
    assert meta.status_code == 200
    years = meta.json["data"]["years"]
    assert current_year in years, f"Years must include current year {current_year}"
    assert (current_year - 1) in years, "Years must include previous year"
    assert (current_year - 2) in years, "Years must include 2 years ago"
    assert (current_year + 1) in years, "Years must include next year"
    assert (current_year + 2) in years, "Years must include 2 years ahead"
    assert 1970 in years, "Years must extend back to historical start 1970"

    # Future year with upcoming filter should return upcoming movies
    future_year = current_year + 1
    res_future = client.get(f"/api/discover?year={future_year}&status=upcoming")
    assert res_future.status_code == 200
    assert res_future.json["success"] is True

    # Future year with released filter should return 0 results (friendly empty state)
    res_released_future = client.get(f"/api/discover?year={future_year + 1}&status=released")
    assert res_released_future.status_code == 200
    assert res_released_future.json["success"] is True
    assert len(res_released_future.json["data"]) == 0, "No movie in a distant future year can be already released"


def test_combined_discover_filters(client):
    """Verify that industry, genre, year, status, and sort work together seamlessly."""
    # Hindi + Action + 2024
    res = client.get("/api/discover?industry=bollywood&genre=Action&year=2024&status=released")
    assert res.status_code == 200
    assert res.json["success"] is True
    for m in res.json["data"]:
        assert m.get("original_language") == "hi"
        if m.get("year"):
            assert str(m["year"]) == "2024"
        if m.get("genres"):
            assert "action" in m["genres"].lower()

    # Search query + Industry filter
    res_search = client.get("/api/discover?q=RRR&industry=tollywood")
    assert res_search.status_code == 200
    assert res_search.json["success"] is True
    if res_search.json["data"]:
        assert all(m.get("original_language") == "te" for m in res_search.json["data"])


def test_ai_picks_all_input_combinations(client):
    """Test all 8 combinations of (Vibe, Movie Title, Industry)."""
    import datetime
    today_str = datetime.date.today().isoformat()

    # 1. Vibe only (No title, No industry)
    res_vibe = client.get("/api/recommend?vibes=Sci-Fi,Action&limit=6")
    assert res_vibe.status_code == 200
    assert res_vibe.json["success"] is True
    assert len(res_vibe.json["data"]) > 0
    assert all(m.get("release_date", "1900-01-01") <= today_str for m in res_vibe.json["data"])

    # 2. Movie only (No vibes, No industry)
    res_movie = client.get("/api/recommend?title=Interstellar&limit=6")
    assert res_movie.status_code == 200
    assert res_movie.json["success"] is True
    assert len(res_movie.json["data"]) == 6

    # 3. Industry only (No title, No vibes)
    res_ind = client.get("/api/recommend?industry=marathi&limit=6")
    assert res_ind.status_code == 200
    assert res_ind.json["success"] is True
    assert len(res_ind.json["data"]) > 0
    for m in res_ind.json["data"]:
        if m.get("original_language"):
            assert m["original_language"] == "mr"

    # 4. Vibe + Movie (No industry)
    res_vm = client.get("/api/recommend?title=Inception&vibes=Mind-Bending,Thriller&limit=6")
    assert res_vm.status_code == 200
    assert res_vm.json["success"] is True
    assert len(res_vm.json["data"]) > 0

    # 5. Vibe + Industry (No movie)
    res_vi = client.get("/api/recommend?vibes=Action&industry=tollywood&limit=6")
    assert res_vi.status_code == 200
    assert res_vi.json["success"] is True
    assert len(res_vi.json["data"]) > 0
    for m in res_vi.json["data"]:
        if m.get("original_language"):
            assert m["original_language"] == "te"

    # 6. Movie + Industry (No vibes)
    res_mi = client.get("/api/recommend?title=Interstellar&industry=hollywood&limit=6")
    assert res_mi.status_code == 200
    assert res_mi.json["success"] is True
    assert len(res_mi.json["data"]) > 0

    # 7. Vibe + Movie + Industry (All 3 supplied)
    res_all3 = client.get("/api/recommend?title=Interstellar&vibes=Sci-Fi&industry=hollywood&limit=6")
    assert res_all3.status_code == 200
    assert res_all3.json["success"] is True
    assert len(res_all3.json["data"]) > 0

    # 8. Empty input (None of the 3 supplied)
    res_none = client.get("/api/recommend")
    assert res_none.status_code == 200
    assert res_none.json["success"] is True
    assert len(res_none.json["data"]) > 0
    assert all(m.get("release_date", "1900-01-01") <= today_str for m in res_none.json["data"])


def test_ai_picks_unknown_title_fallback(client):
    """If title is unknown but vibe or industry is selected, never fail with 404."""
    # Unknown title + Vibes -> 200 with movie_not_found=True
    res_fallback_vibe = client.get("/api/recommend?title=NonExistentMovie999xyz&vibes=Comedy&limit=6")
    assert res_fallback_vibe.status_code == 200
    assert res_fallback_vibe.json["success"] is True
    assert res_fallback_vibe.json["movie_not_found"] is True
    assert res_fallback_vibe.json["searched_title"] == "NonExistentMovie999xyz"
    assert len(res_fallback_vibe.json["data"]) > 0

    # Unknown title + Industry -> 200 with movie_not_found=True
    res_fallback_ind = client.get("/api/recommend?title=NonExistentMovie999xyz&industry=tollywood&limit=6")
    assert res_fallback_ind.status_code == 200
    assert res_fallback_ind.json["success"] is True
    assert res_fallback_ind.json["movie_not_found"] is True
    assert len(res_fallback_ind.json["data"]) > 0

    # Unknown title ONLY (no vibes, no industry) -> 404
    res_fail = client.get("/api/recommend?title=NonExistentMovie999xyz")
    assert res_fail.status_code == 404
    assert res_fail.json["success"] is False


def test_ai_picks_multi_industry_coverage_and_deduplication(client):
    """Verify various industries, deduplication by ID, and metadata."""
    import datetime
    today_str = datetime.date.today().isoformat()

    industries_to_test = [
        ("bollywood", "hi"),
        ("tollywood", "te"),
        ("kollywood", "ta"),
        ("mollywood", "ml"),
        ("sandalwood", "kn"),
        ("marathi", "mr"),
        ("bengali", "bn"),
        ("punjabi", "pa"),
    ]

    for ind, expected_lang in industries_to_test:
        res = client.get(f"/api/recommend?industry={ind}&limit=8")
        assert res.status_code == 200
        assert res.json["success"] is True
        movies = res.json["data"]
        assert len(movies) > 0
        # Deduplication check
        ids = [m["movieId"] for m in movies]
        assert len(ids) == len(set(ids)), f"Duplicate movie IDs found for industry {ind}"
        # Language check
        for m in movies:
            if m.get("original_language"):
                assert m["original_language"] == expected_lang
            if m.get("release_date"):
                assert m["release_date"] <= today_str

    # Test 'all' industry returns mixed languages and no duplicates
    res_all = client.get("/api/recommend?industry=all&limit=12")
    assert res_all.status_code == 200
    movies_all = res_all.json["data"]
    ids_all = [m["movieId"] for m in movies_all]
    assert len(ids_all) == len(set(ids_all))


def test_frontend_optional_inputs_contract(client):
    """Verify that index.html contains Section A, B, and C in order and no field is required."""
    res = client.get("/")
    assert res.status_code == 200
    html = res.data.decode("utf-8")

    # Verify order: Vibe section -> Movie name section -> Industry section
    vibe_pos = html.find("Fine-Tune Your Vibe")
    title_pos = html.find("Movie name (optional)")
    ind_pos = html.find("Choose Your Industry (Optional)")

    assert vibe_pos != -1, "Vibe section missing"
    assert title_pos != -1, "Movie name section missing"
    assert ind_pos != -1, "Industry section missing"
    assert vibe_pos < title_pos < ind_pos, "Sections must appear in order A, B, C"

    # Verify input is NOT required
    assert 'required' not in html[title_pos:ind_pos], "Movie name input must not be marked required"
    assert 'recommend-industry-options' in html, "Industry options container must exist"


def test_initial_movie_loading_handles_missing_optional_elements_and_is_independent(client):
    html = client.get("/").data.decode("utf-8")
    script = client.get("/static/js/main.js").data.decode("utf-8")

    # The retired statistic is absent from the template and must stay optional.
    assert 'id="stat-movies"' not in html
    assert "#stat-movies" not in script
    assert 'id="catalogue-count"' in html
    assert "Required page element #catalogue-count is missing." in script

    # Live carousels start independently of the metadata/catalogue requests.
    assert "const latestTask = loadLatestMovies()" in script
    assert "const upcomingTask = loadUpcomingMovies()" in script
    assert script.index("const latestTask = loadLatestMovies()") < script.index("api('/api/metadata')")
    assert "Promise.allSettled([" in script

    # Empty API responses render as an empty state; successful cards keep the
    # existing poster fallback behavior.
    assert "Array.isArray(res.data) ? res.data : []" in script
    assert "renderCards(carousel, state.latestMovies, { latest: true })" in script
    assert "renderCards(carousel, state.upcomingMovies, { upcoming: true })" in script
    assert "function safePoster(movie)" in script
    assert "data-fallback=\"${FALLBACK_POSTER}\"" in script


def test_metadata_includes_industries_list(client):
    """Verify that /api/metadata includes the 11 industries."""
    res = client.get("/api/metadata")
    assert res.status_code == 200
    data = res.json["data"]
    assert "industries" in data
    ind_ids = [i["id"] for i in data["industries"]]
    assert "all" in ind_ids
    assert "hollywood" in ind_ids
    assert "bollywood" in ind_ids
    assert "tollywood" in ind_ids
    assert "kollywood" in ind_ids
    assert "mollywood" in ind_ids
    assert "sandalwood" in ind_ids
    assert "marathi" in ind_ids
    assert "bengali" in ind_ids
    assert "punjabi" in ind_ids
    assert "other_indian" in ind_ids


def test_home_video_introduction(client):
    """Verify that the Home introduction video is correctly configured in the hero section and obsolete meet-pmi section is removed."""
    res = client.get("/")
    assert res.status_code == 200
    html = res.data.decode("utf-8")

    # Video URL check
    expected_url = "https://res.cloudinary.com/btcndakj/video/upload/v1792777322/WhatsApp_Video_2026-10-23_at_11.04.32_PM.mp4"
    assert expected_url in html, "Exact Cloudinary video URL must be present in index.html"

    # The redundant meet-pmi section has been removed from the page
    assert 'id="meet-pmi"' not in html, "Meet PMI.AI section must be removed from the page"

    # Placement check: hero -> latest releases
    hero_pos = html.find('id="home"')
    latest_pos = html.find('id="latest"')
    assert hero_pos != -1, "Home hero section missing"
    assert latest_pos != -1, "Latest releases section missing"
    assert hero_pos < latest_pos, "Hero must precede latest releases"

    # Video element attributes check in hero
    assert 'id="hero-intro-video"' in html
    assert 'autoplay' in html
    assert 'muted' in html
    assert 'loop' in html
    assert 'playsinline' in html
    assert 'preload="metadata"' in html

    # Custom controls check
    assert 'id="hero-video-play-btn"' in html
    assert 'id="hero-video-mute-btn"' in html
    assert 'id="hero-video-volume-slider"' in html
    assert 'id="hero-video-overlay-play"' in html

    # Attribution check
    assert "Vishal Maurya" in html
    assert "PERSONAL INTRODUCTION" in html


def test_ai_picks_redesign_structure(client):
    """Verify that the AI Picks redesign includes cinematic hero, autocomplete, and radiant CTA."""
    res = client.get("/")
    assert res.status_code == 200
    html = res.data.decode("utf-8")

    # Main heading and description
    assert "Find your <span>next favorite.</span>" in html or "Find your next favorite." in html
    assert "Tell us your vibe. We'll look beyond the obvious" in html


    # Optional reference movie field with live autocomplete
    assert "Fine-tune your vibe (optional)" in html
    assert "Enter a movie you love, or leave this blank" in html
    assert 'id="movie-autocomplete-dropdown"' in html

    # CTA button
    assert "Find My Movie" in html
    assert 'id="find-movies"' in html

    # Collapsible preferences refinement
    assert 'id="refinement-panel"' in html
    assert 'id="refinement-toggle"' in html


def test_hero_personal_introduction_video(client):
    """Verify that the hero section features the personal introduction video and no featured movie card."""
    res = client.get("/")
    assert res.status_code == 200
    html = res.data.decode("utf-8")

    # Hero section check
    hero_pos = html.find('id="home"')
    latest_pos = html.find('id="latest"')
    assert hero_pos != -1
    hero_html = html[hero_pos:latest_pos]

    # Obsolete movie card elements must NOT exist in the hero section
    assert 'id="featured-film"' not in hero_html
    assert 'id="featured-poster"' not in hero_html
    assert 'id="featured-title"' not in hero_html
    assert 'id="featured-meta"' not in hero_html
    assert 'id="featured-overview"' not in hero_html
    assert 'id="featured-similar"' not in hero_html
    assert "FEATURED PICK" not in hero_html

    # Hero personal introduction video must exist in the hero section
    assert 'id="hero-video-card"' in hero_html
    assert 'id="hero-intro-video"' in hero_html
    assert 'https://res.cloudinary.com/btcndakj/video/upload/v1792777322/WhatsApp_Video_2026-10-23_at_11.04.32_PM.mp4' in hero_html
    assert 'id="hero-video-overlay-play"' in hero_html
    assert 'id="hero-video-play-btn"' in hero_html
    assert 'id="hero-video-mute-btn"' in hero_html
    assert 'id="hero-video-volume-slider"' in hero_html
    assert "PERSONAL INTRODUCTION" in hero_html
    assert "Vishal Maurya" in hero_html

    # Interstellar must still be present in the catalogue API
    catalogue = client.get("/api/catalogue?page=1&per_page=50")
    assert catalogue.status_code == 200
    titles = [m["title"].lower() for m in catalogue.json["data"]]
    assert "interstellar" in titles
