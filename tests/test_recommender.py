import pandas as pd

from recommender import MovieRecommender


def small_catalogue():
    return pd.DataFrame([
        {"movieId": 1, "title": "Interstellar", "genres": "Sci-Fi, Adventure", "overview": "Astronauts explore space, time, and a wormhole to save humanity.", "keywords": "space time survival", "year": 2014},
        {"movieId": 2, "title": "The Martian", "genres": "Sci-Fi, Adventure", "overview": "An astronaut survives alone on Mars using science and engineering.", "keywords": "space astronaut survival", "year": 2015},
        {"movieId": 3, "title": "Knives Out", "genres": "Mystery, Comedy", "overview": "A detective investigates a mysterious death in a wealthy family.", "keywords": "detective murder mystery", "year": 2019},
    ])


def test_recommender_excludes_selected_movie_and_returns_scores():
    engine = MovieRecommender(small_catalogue())
    recommendations, error = engine.recommend("Interstellar", limit=5)
    assert error is None
    assert recommendations
    assert all(movie["title"] != "Interstellar" for movie in recommendations)
    assert all(0 <= movie["similarity"] <= 1 for movie in recommendations)
    assert all("explanation" in movie for movie in recommendations)


def test_recommender_accepts_movie_id_and_genre_preferences():
    engine = MovieRecommender(small_catalogue())
    recommendations, error = engine.recommend("1", limit=2, preferred_genres="Mystery")
    assert error is None
    assert len(recommendations) == 2
    assert recommendations[0]["title"] == "Knives Out"
    assert "matches your Mystery preference" in recommendations[0]["explanation"]


def test_unknown_title_returns_helpful_error():
    engine = MovieRecommender(small_catalogue())
    recommendations, error = engine.recommend("This Movie Does Not Exist")
    assert recommendations == []
    assert "No movie found" in error


def test_empty_catalogue_is_handled():
    engine = MovieRecommender(pd.DataFrame(columns=["movieId", "title", "genres", "overview"]))
    assert engine.count == 0
    recommendations, error = engine.recommend("Unknown")
    assert recommendations == []
    assert "catalogue is empty" in error.lower()


def test_invalid_catalogue_schema_is_rejected():
    try:
        MovieRecommender(pd.DataFrame([{"title": "Missing required fields"}]))
    except ValueError as exc:
        assert "missing required column" in str(exc).lower()
    else:
        raise AssertionError("Invalid catalogue should be rejected")
