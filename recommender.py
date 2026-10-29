"""Content-based movie recommendation engine and data normalization for PMI.AI.

This module combines movie dataset normalization (formerly models.py) with
TF-IDF vector space modeling and cosine similarity ranking.
"""
from __future__ import annotations

import math
import re
from typing import Any, Iterable

import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

# ─────────────────────────────────────────────────────────────────────────────
# Dataset Schema & Data Normalization Helpers
# ─────────────────────────────────────────────────────────────────────────────

REQUIRED_COLUMNS = ("movieId", "title", "genres", "overview")
OPTIONAL_COLUMNS = (
    "year", "rating", "poster_path", "runtime", "director", "cast", "keywords"
)
TEXT_COLUMNS = ("title", "genres", "overview", "keywords", "director", "cast")


def _clean_string(value: Any) -> str:
    """Strip whitespace and convert common null representations to empty string."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return ""
    text = str(value).strip()
    return "" if text.lower() in {"nan", "none", "null", "n/a", "na"} else text


def _clean_id(value: Any, fallback: int) -> str:
    """Clean movie ID strings, handling float formatting (e.g. '1.0' -> '1')."""
    cleaned = _clean_string(value)
    if not cleaned:
        return str(fallback)
    # CSV readers sometimes parse integer IDs as floats like `1.0`
    if re.fullmatch(r"\d+\.0", cleaned):
        cleaned = cleaned[:-2]
    return cleaned


def normalize_movies(data: pd.DataFrame) -> pd.DataFrame:
    """Validate and normalize a movie DataFrame into the standard schema.
    
    Accepts common CSV header aliases (e.g. movie_id, release_year, plot).
    Raises ValueError if any required column is missing.
    """
    if data is None or data.empty:
        return pd.DataFrame(columns=[*REQUIRED_COLUMNS, *OPTIONAL_COLUMNS])

    frame = data.copy()
    # Normalize common CSV header aliases
    rename_map = {
        "movie_id": "movieId",
        "id": "movieId",
        "name": "title",
        "genre": "genres",
        "plot": "overview",
        "description": "overview",
        "release_year": "year",
        "vote_average": "rating",
        "poster": "poster_path",
    }
    frame = frame.rename(
        columns={c: rename_map[c.strip().lower()] for c in frame.columns if c.strip().lower() in rename_map}
    )

    missing = [column for column in REQUIRED_COLUMNS if column not in frame.columns]
    if missing:
        raise ValueError("CSV is missing required column(s): " + ", ".join(missing))

    for column in OPTIONAL_COLUMNS:
        if column not in frame.columns:
            frame[column] = ""

    frame = frame[[*REQUIRED_COLUMNS, *OPTIONAL_COLUMNS]].copy()
    normalized_rows: list[dict[str, Any]] = []
    seen_ids: set[str] = set()

    for index, row in frame.iterrows():
        title = _clean_string(row.get("title"))
        if not title:
            continue
        movie_id = _clean_id(row.get("movieId"), len(normalized_rows) + 1)
        if movie_id in seen_ids:
            movie_id = f"{movie_id}-{index}"
        seen_ids.add(movie_id)

        item: dict[str, Any] = {
            "movieId": movie_id,
            "title": title,
            "genres": _clean_string(row.get("genres")),
            "overview": _clean_string(row.get("overview")),
            "year": "",
            "rating": "",
            "poster_path": _clean_string(row.get("poster_path")),
            "runtime": "",
            "director": _clean_string(row.get("director")),
            "cast": _clean_string(row.get("cast")),
            "keywords": _clean_string(row.get("keywords")),
        }
        for numeric_field in ("year", "rating", "runtime"):
            raw = _clean_string(row.get(numeric_field))
            if raw:
                try:
                    number = float(raw)
                    if math.isfinite(number):
                        item[numeric_field] = int(number) if numeric_field in {"year", "runtime"} else round(number, 2)
                except (TypeError, ValueError):
                    pass
        normalized_rows.append(item)

    return pd.DataFrame(normalized_rows, columns=[*REQUIRED_COLUMNS, *OPTIONAL_COLUMNS])


def movie_to_dict(row: Any) -> dict[str, Any]:
    """Convert a normalized Pandas row into JSON-safe movie metadata."""
    result: dict[str, Any] = {}
    for field in [*REQUIRED_COLUMNS, *OPTIONAL_COLUMNS]:
        value = row.get(field, "") if hasattr(row, "get") else ""
        if value is None or (isinstance(value, float) and (math.isnan(value) or not math.isfinite(value))):
            value = ""
        if field == "rating" and value != "":
            value = float(value)
        elif field in {"year", "runtime"} and value != "":
            value = int(value)
        else:
            value = str(value) if value != "" else ""
        result[field] = value
    return result


def _tokens(value: Any) -> list[str]:
    """Split comma-, semicolon-, or pipe-separated genre strings into tokens."""
    return [part.strip().lower() for part in re.split(r"[,;|/]", str(value or "")) if part.strip()]


# ─────────────────────────────────────────────────────────────────────────────
# Recommendation Engine Class
# ─────────────────────────────────────────────────────────────────────────────

class MovieRecommender:
    """Fit a TF-IDF vector space from movie metadata, then rank by cosine similarity."""

    def __init__(self, movies: pd.DataFrame):
        self.movies = normalize_movies(movies).reset_index(drop=True)
        self.vectorizer: TfidfVectorizer | None = None
        self.matrix = None
        self.similarity_matrix = None
        self._id_to_index: dict[str, int] = {}
        self._title_to_indices: dict[str, list[int]] = {}
        self._fit()

    def _fit(self) -> None:
        self._id_to_index.clear()
        self._title_to_indices.clear()
        for index, row in self.movies.iterrows():
            self._id_to_index[str(row["movieId"])] = index
            self._title_to_indices.setdefault(str(row["title"]).casefold(), []).append(index)

        if self.movies.empty:
            self.vectorizer = None
            self.matrix = None
            self.similarity_matrix = None
            return

        def combine(row: pd.Series) -> str:
            # Repeat genres to give them a modest, intentional weight in the content profile.
            genres = str(row.get("genres", "") or "").replace(",", " ").replace("|", " ")
            parts = [str(row.get(field, "") or "") for field in TEXT_COLUMNS if field != "genres"]
            return " ".join(([genres, genres] + parts)).strip()

        corpus = self.movies.apply(combine, axis=1).tolist()
        self.vectorizer = TfidfVectorizer(
            stop_words="english", ngram_range=(1, 2), min_df=1, max_features=30000,
            strip_accents="unicode", sublinear_tf=True,
        )
        try:
            self.matrix = self.vectorizer.fit_transform(corpus)
            self.similarity_matrix = cosine_similarity(self.matrix, dense_output=True)
        except ValueError:
            # Empty or punctuation-only descriptions are a valid, recoverable dataset edge case.
            self.vectorizer = None
            self.matrix = None
            self.similarity_matrix = None

    @property
    def count(self) -> int:
        return len(self.movies)

    def genres(self) -> list[str]:
        found: dict[str, str] = {}
        for raw in self.movies.get("genres", []):
            for part in re.split(r"[,;|/]", str(raw or "")):
                cleaned = part.strip()
                if cleaned and cleaned.casefold() not in found:
                    found[cleaned.casefold()] = cleaned
        return sorted(found.values(), key=str.casefold)

    def all_movies(self) -> list[dict[str, Any]]:
        return [movie_to_dict(row) for _, row in self.movies.iterrows()]

    def find_movie(self, query: str) -> tuple[int | None, str | None]:
        query = (query or "").strip()
        if not query:
            return None, "Please enter a movie title or ID."
        if query in self._id_to_index:
            return self._id_to_index[query], None
        matches = self._title_to_indices.get(query.casefold())
        if matches:
            return matches[0], None
        # A gentle partial title match is accepted only when it is unambiguous.
        partial = [i for title, indices in self._title_to_indices.items() if query.casefold() in title for i in indices]
        if len(partial) == 1:
            return partial[0], None
        return None, f'No movie found for "{query}". Try searching by its exact catalogue title.'

    def movie_by_id(self, movie_id: str) -> dict[str, Any] | None:
        index = self._id_to_index.get(str(movie_id))
        return movie_to_dict(self.movies.iloc[index]) if index is not None else None

    def search(self, query: str = "", genre: str = "", year: str = "") -> list[dict[str, Any]]:
        q = (query or "").casefold().strip()
        genre_q = (genre or "").casefold().strip()
        year_q = str(year or "").strip()
        results = []
        for _, row in self.movies.iterrows():
            movie = movie_to_dict(row)
            if q and q not in " ".join(str(movie.get(k, "")) for k in ("title", "overview", "genres", "keywords", "director", "cast")).casefold():
                continue
            if genre_q and genre_q not in str(movie.get("genres", "")).casefold():
                continue
            if year_q and str(movie.get("year", "")) != year_q:
                continue
            results.append(movie)
        return results

    def recommend(
        self, query: str, limit: int = 6, preferred_genres: Iterable[str] | str | None = None
    ) -> tuple[list[dict[str, Any]], str | None]:
        if self.count == 0:
            return [], "The movie catalogue is empty. Add movies to data/movies.csv and restart the app."
        index, error = self.find_movie(query)
        if error:
            return [], error
        assert index is not None
        if self.count <= 1:
            return [], "Add at least two movies to the catalogue to generate recommendations."

        if isinstance(preferred_genres, str):
            preferences = {g.strip().casefold() for g in preferred_genres.split(",") if g.strip()}
        else:
            preferences = {str(g).strip().casefold() for g in (preferred_genres or []) if str(g).strip()}

        candidates: list[tuple[float, int, float, list[str]]] = []
        if self.similarity_matrix is None:
            base_scores = [0.0] * self.count
        else:
            base_scores = self.similarity_matrix[index].tolist()
        selected_genres = set(_tokens(self.movies.iloc[index].get("genres", "")))

        for candidate_index, base_score in enumerate(base_scores):
            if candidate_index == index:
                continue
            candidate = self.movies.iloc[candidate_index]
            candidate_genres = set(_tokens(candidate.get("genres", "")))
            shared_genres = sorted(selected_genres & candidate_genres)
            preferred_overlap = bool(candidate_genres & preferences) if preferences else False
            # Genre preferences influence ranking without replacing the underlying content score.
            # With preferences supplied, 70% of the rank score comes from cosine similarity and
            # 30% from whether the candidate matches at least one selected genre.
            base_score = float(base_score)
            score = (0.70 * base_score + 0.30 * float(preferred_overlap)) if preferences else base_score
            candidates.append((score, candidate_index, base_score, shared_genres))

        candidates.sort(key=lambda item: (-item[0], str(self.movies.iloc[item[1]]["title"]).casefold()))
        picked = []
        for adjusted_score, candidate_index, base_score, shared_genres in candidates[:max(1, min(int(limit), 20))]:
            movie = movie_to_dict(self.movies.iloc[candidate_index])
            movie["similarity"] = round(base_score, 4)
            movie["similarity_percent"] = round(base_score * 100)
            movie["match_score"] = round(adjusted_score, 4)
            movie["match_percent"] = round(adjusted_score * 100)
            parts = []
            if shared_genres:
                parts.append("Shares " + ", ".join(shared_genres[:3]) + " themes")
            if preferences and set(_tokens(movie.get("genres", ""))) & preferences:
                matched = sorted(set(_tokens(movie.get("genres", ""))) & preferences)
                parts.append("matches your " + ", ".join(item.title() for item in matched[:2]) + " preference")
            if base_score > 0.02:
                parts.append("has a related plot, keywords, or creative team in the catalogue")
            movie["explanation"] = "; ".join(parts) + "." if parts else "Ranked by the model's closest available content features."
            picked.append(movie)
        return picked, None

    def recommend_by_vibes(
        self, vibes: Iterable[str] | str | None = None, limit: int = 8
    ) -> tuple[list[dict[str, Any]], str | None]:
        if self.count == 0:
            return [], "The movie catalogue is empty."
        if isinstance(vibes, str):
            vibe_set = {v.strip().casefold() for v in vibes.split(",") if v.strip()}
        else:
            vibe_set = {str(v).strip().casefold() for v in (vibes or []) if str(v).strip()}

        candidates: list[tuple[float, int, list[str]]] = []
        for index, row in self.movies.iterrows():
            movie = movie_to_dict(row)
            candidate_genres = set(_tokens(movie.get("genres", "")))
            shared = sorted(candidate_genres & vibe_set) if vibe_set else []
            rating = float(movie.get("rating") or 0.0)
            score = (len(shared) * 2.0) + (rating / 10.0)
            candidates.append((score, index, shared))

        candidates.sort(key=lambda item: (-item[0], str(self.movies.iloc[item[1]]["title"]).casefold()))
        picked = []
        for score, candidate_index, shared in candidates[:max(1, min(int(limit), 20))]:
            movie = movie_to_dict(self.movies.iloc[candidate_index])
            match_pct = min(99, max(50, int(score * 25))) if shared else 60
            movie["match_percent"] = match_pct
            movie["similarity_percent"] = match_pct
            if shared:
                movie["explanation"] = f"Curated match for your {', '.join(g.title() for g in shared[:2])} vibe (Rating: ★ {movie.get('rating', 'N/A')})."
            else:
                movie["explanation"] = f"Top-rated selection from the catalogue (Rating: ★ {movie.get('rating', 'N/A')})."
            picked.append(movie)
        return picked, None

    def recommend_by_industry(
        self, industry: str = "all", limit: int = 8
    ) -> tuple[list[dict[str, Any]], str | None]:
        if self.count == 0:
            return [], "The movie catalogue is empty."
        ind_clean = (industry or "all").strip().lower()
        INDIAN_TITLES = {"3 Idiots", "Zindagi Na Milegi Dobara", "Drishyam"}
        candidates: list[dict[str, Any]] = []
        for _, row in self.movies.iterrows():
            movie = movie_to_dict(row)
            title = movie.get("title", "")
            if ind_clean == "bollywood":
                if title in INDIAN_TITLES:
                    candidates.append(movie)
            elif ind_clean == "hollywood":
                if title not in INDIAN_TITLES:
                    candidates.append(movie)
            elif ind_clean == "all":
                candidates.append(movie)
            else:
                # If specific regional industry not in local small catalog, keep catalog item
                candidates.append(movie)
        if not candidates and ind_clean != "all":
            candidates = self.all_movies()
        return candidates[:max(1, min(int(limit), 20))], None

    def recommend_combined(
        self,
        title: str = "",
        vibes: Iterable[str] | str | None = None,
        industry: str = "all",
        limit: int = 8,
    ) -> tuple[dict[str, Any] | None, list[dict[str, Any]], bool]:
        title = (title or "").strip()
        ind_clean = (industry or "all").strip().lower()
        selected = None
        not_found = False
        INDIAN_TITLES = {"3 Idiots", "Zindagi Na Milegi Dobara", "Drishyam"}

        def _filter_ind(recs: list[dict[str, Any]]) -> list[dict[str, Any]]:
            if ind_clean == "all":
                return recs
            if ind_clean == "bollywood":
                filtered = [m for m in recs if m.get("title") in INDIAN_TITLES]
                return filtered if filtered else recs
            if ind_clean == "hollywood":
                filtered = [m for m in recs if m.get("title") not in INDIAN_TITLES]
                return filtered if filtered else recs
            return recs

        if title:
            idx, err = self.find_movie(title)
            if not err and idx is not None:
                selected = self.movie_by_id(str(self.movies.iloc[idx]["movieId"]))
                recs, _ = self.recommend(title, limit=max(limit * 2, 12), preferred_genres=vibes)
                recs = _filter_ind(recs)
                if recs:
                    return selected, recs[:limit], False
            else:
                not_found = True

        if vibes:
            recs, _ = self.recommend_by_vibes(vibes=vibes, limit=max(limit * 2, 12))
            recs = _filter_ind(recs)
            if recs:
                return None, recs[:limit], not_found

        if ind_clean != "all":
            recs, _ = self.recommend_by_industry(industry=ind_clean, limit=limit)
            return None, recs, not_found

        if title and not_found:
            return None, [], True

        return None, self.all_movies()[:limit], not_found

    def reload(self, movies: pd.DataFrame) -> None:
        self.movies = normalize_movies(movies).reset_index(drop=True)
        self._fit()
