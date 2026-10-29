import datetime
import io
import urllib.error

import pytest

import tmdb


def _movie(movie_id, title, release_date, popularity=1):
    return {
        "id": movie_id,
        "title": title,
        "release_date": release_date,
        "poster_path": f"/{movie_id}.jpg",
        "genre_ids": [878],
        "popularity": popularity,
        "vote_average": 7.2,
        "original_language": "en",
        "origin_country": ["US"],
    }


def test_latest_movies_filters_future_records_and_sorts_newest_first(monkeypatch):
    today = datetime.date.today()
    movies = [
        _movie(1, "Older", (today - datetime.timedelta(days=10)).isoformat()),
        _movie(2, "Newest", today.isoformat()),
        _movie(3, "Future", (today + datetime.timedelta(days=2)).isoformat()),
    ]
    responses = iter([{"results": movies}, {"results": []}])
    monkeypatch.setattr(tmdb, "_http_get", lambda _url: next(responses))

    result = tmdb.fetch_latest_movies("test-key", region="ZZ", force_refresh=True)

    assert [movie["title"] for movie in result] == ["Newest", "Older"]
    assert all(movie["poster_path"].startswith(tmdb.TMDB_IMAGE_BASE) for movie in result)


def test_upcoming_movies_filters_past_records_and_sorts_nearest_first(monkeypatch):
    today = datetime.date.today()
    movies = [
        _movie(1, "Later", (today + datetime.timedelta(days=30)).isoformat()),
        _movie(2, "Past", (today - datetime.timedelta(days=1)).isoformat()),
        _movie(3, "Soon", (today + datetime.timedelta(days=5)).isoformat()),
    ]
    responses = iter([{"results": movies}, {"results": []}])
    monkeypatch.setattr(tmdb, "_http_get", lambda _url: next(responses))

    result = tmdb.fetch_upcoming_movies("test-key", region="ZZ", force_refresh=True)

    assert [movie["title"] for movie in result] == ["Soon", "Later"]
    assert all(movie["days_until_release"] > 0 for movie in result)


@pytest.mark.parametrize("fetch", [tmdb.fetch_latest_movies, tmdb.fetch_upcoming_movies])
def test_live_feeds_raise_safe_error_when_all_tmdb_requests_fail(monkeypatch, fetch):
    def fail(_url):
        raise tmdb.TMDBRequestError("TMDB unreachable")

    monkeypatch.setattr(tmdb, "_http_get", fail)
    with pytest.raises(tmdb.TMDBRequestError, match="unavailable"):
        fetch("test-key", region="ZZ", force_refresh=True)


def test_missing_key_is_reported_as_configuration_error():
    with pytest.raises(tmdb.TMDBConfigurationError, match="TMDB_API_KEY"):
        tmdb.fetch_latest_movies("", region="ZZ", force_refresh=True)


def test_http_errors_never_echo_the_api_key(monkeypatch):
    secret = "test-secret-value"

    def unauthorized(request, timeout):
        raise urllib.error.HTTPError(
            request.full_url,
            401,
            "Unauthorized",
            hdrs=None,
            fp=io.BytesIO(b"{}"),
        )

    monkeypatch.setattr(tmdb.urllib.request, "urlopen", unauthorized)
    with pytest.raises(tmdb.TMDBRequestError) as error:
        tmdb._http_get(f"https://api.themoviedb.org/3/movie/1?api_key={secret}")
    assert "401" in str(error.value)
    assert secret not in str(error.value)
