"""Flask entry point for Personalized Movie Intelligence (PMI.AI)."""
from __future__ import annotations

import datetime
import os
from pathlib import Path
from typing import Any

# Load environment variables from .env file (TMDB_API_KEY etc.)
try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parent / ".env")
except ImportError:
    pass  # python-dotenv not installed; rely on system environment


import pandas as pd
from flask import Flask, jsonify, render_template, request

from recommender import MovieRecommender, normalize_movies
from tmdb import (
    TMDBConfigurationError,
    TMDBRequestError,
    fetch_latest_movies,
    fetch_upcoming_movies,
    fetch_tmdb_movie_detail,
    discover_tmdb_movies,
    recommend_tmdb_movies,
    VIBE_TO_GENRES,
    INDUSTRY_DISPLAY_NAMES,
)

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DATA = BASE_DIR / "data" / "movies.csv"


def load_catalogue(path: Path = DEFAULT_DATA) -> pd.DataFrame:
    """Load and validate a catalogue CSV. Empty/missing custom files fail clearly."""
    if not path.is_file():
        raise FileNotFoundError(f"Movie catalogue not found: {path}")
    try:
        raw = pd.read_csv(path, keep_default_na=False, encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError, pd.errors.ParserError) as exc:
        raise ValueError(f"Could not read the movie catalogue CSV: {exc}") from exc
    return normalize_movies(raw)


def create_app(test_config: dict[str, Any] | None = None) -> Flask:
    # Vercel serves files from public/ through its CDN. Keep Flask's local
    # development static route pointed at the same files and URL prefix.
    app = Flask(
        __name__,
        template_folder="templates",
        static_folder=str(BASE_DIR / "public" / "static"),
        static_url_path="/static",
    )
    app.config.update(JSON_SORT_KEYS=False, MAX_CONTENT_LENGTH=2 * 1024 * 1024)
    if test_config:
        app.config.update(test_config)

    # Load TMDB API key from environment (set TMDB_API_KEY in .env)
    tmdb_api_key = os.environ.get("TMDB_API_KEY", "")

    data_path = Path(app.config.get("MOVIES_CSV") or os.environ.get("MOVIES_CSV") or DEFAULT_DATA)
    if not data_path.is_absolute():
        data_path = BASE_DIR / data_path
    try:
        table = load_catalogue(data_path)
    except Exception as exc:
        # A broken custom path should be explicit rather than silently substituting unrelated data.
        raise RuntimeError(f"Unable to initialize PMI.AI catalogue. {exc}") from exc
    engine = MovieRecommender(table)
    app.extensions["pmi_recommender"] = engine

    @app.after_request
    def add_security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        return response

    @app.get("/")
    def home():
        return render_template("index.html")

    @app.get("/health")
    def health():
        return jsonify({"success": True, "status": "ok", "catalogue_count": engine.count, "model_ready": engine.similarity_matrix is not None})

    @app.get("/api/config")
    def config():
        """Expose non-secret runtime config to the frontend."""
        return jsonify({
            "success": True,
            "has_tmdb": bool(tmdb_api_key),
            "tmdb_image_base": "https://image.tmdb.org/t/p/w500",
        })

    @app.get("/api/metadata")
    def metadata():
        current_year = datetime.date.today().year
        # Generate dynamic year range: from current_year + 2 down to 1970
        years = list(range(current_year + 2, 1969, -1))
        return jsonify({
            "success": True,
            "data": {
                "catalogue_count": engine.count,
                "genres": engine.genres(),
                "years": years,
                "current_year": current_year,
                "vibes": list(VIBE_TO_GENRES.keys()),
                "industries": [
                    {"id": k, "label": v} for k, v in INDUSTRY_DISPLAY_NAMES.items()
                ],
                "engine": "TF-IDF + cosine similarity",
                "rating_note": "Ratings are shown only when present in the loaded dataset.",
            },
        })

    @app.get("/api/catalogue")
    def catalogue():
        try:
            page = max(1, int(request.args.get("page", "1")))
            per_page = max(1, min(100, int(request.args.get("per_page", "24"))))
        except (TypeError, ValueError):
            return jsonify({"success": False, "error": "page and per_page must be integers."}), 400

        results = engine.search(
            query=request.args.get("q", ""),
            genre=request.args.get("genre", ""),
            year=request.args.get("year", ""),
        )
        sort_by = request.args.get("sort", "title").lower()
        if sort_by in {"newest", "year_desc"}:
            results.sort(key=lambda m: (m.get("year") == "", -(m.get("year") or 0), m["title"].casefold()))
        elif sort_by == "year_asc":
            results.sort(key=lambda m: (m.get("year") == "", m.get("year") or 9999, m["title"].casefold()))
        elif sort_by == "rating":
            results.sort(key=lambda m: (m.get("rating") == "", -(m.get("rating") or 0), m["title"].casefold()))
        else:
            results.sort(key=lambda m: m["title"].casefold())

        total = len(results)
        start = (page - 1) * per_page
        page_items = results[start:start + per_page]
        return jsonify({
            "success": True,
            "data": page_items,
            "pagination": {"page": page, "per_page": per_page, "total": total, "pages": (total + per_page - 1) // per_page},
        })

    @app.get("/api/discover")
    def api_discover():
        try:
            page = max(1, int(request.args.get("page", "1")))
            per_page = max(1, min(100, int(request.args.get("per_page", "24"))))
        except (TypeError, ValueError):
            return jsonify({"success": False, "error": "page and per_page must be integers."}), 400

        q = request.args.get("q", "").strip()
        industry = request.args.get("industry", "all").strip().lower() or "all"
        genre = request.args.get("genre", "").strip()
        year = request.args.get("year", "").strip()
        status = request.args.get("status", "all").strip().lower()
        sort_by = request.args.get("sort", "recommended").strip().lower() or "recommended"
        region = request.args.get("region", "IN").strip() or "IN"
        language = request.args.get("language", "en-US").strip() or "en-US"

        try:
            movies, total, pages = discover_tmdb_movies(
                api_key=tmdb_api_key,
                query=q,
                genre=genre,
                year=year,
                status=status,
                industry=industry,
                sort_by=sort_by,
                region=region,
                language=language,
                page=page,
                per_page=per_page,
                engine=engine,
            )
            return jsonify({
                "success": True,
                "data": movies,
                "count": len(movies),
                "pagination": {
                    "page": page,
                    "per_page": per_page,
                    "total": total,
                    "pages": pages,
                },
                "filters": {
                    "q": q,
                    "industry": industry,
                    "genre": genre,
                    "year": year,
                    "status": status,
                    "sort": sort_by,
                },
            })
        except Exception as exc:
            return jsonify({"success": False, "error": f"Failed to discover movies: {exc}", "data": []}), 500

    @app.get("/api/search")
    def search():
        query = request.args.get("q", "").strip()
        if len(query) > 120:
            return jsonify({"success": False, "error": "Search query must be 120 characters or fewer."}), 400
        results = engine.search(query=query)[:15] if query else []
        return jsonify({"success": True, "data": results, "count": len(results)})

    @app.get("/api/movies/latest")
    def api_latest_movies():
        try:
            page = max(1, int(request.args.get("page", "1")))
        except (TypeError, ValueError):
            return jsonify({"success": False, "error": "page must be a positive integer."}), 400
        region = request.args.get("region", "IN").strip() or "IN"
        language = request.args.get("language", "en-US").strip() or "en-US"
        refresh = request.args.get("refresh", "0").strip().lower() in {"1", "true", "yes"}

        try:
            movies = fetch_latest_movies(
                api_key=tmdb_api_key,
                region=region,
                language=language,
                page=page,
                force_refresh=refresh,
            )
            return jsonify({
                "success": True,
                "data": movies,
                "count": len(movies),
                "category": "latest",
                "region": region,
            })
        except TMDBConfigurationError as exc:
            return jsonify({"success": False, "error": str(exc), "data": []}), 503
        except TMDBRequestError as exc:
            return jsonify({"success": False, "error": str(exc), "data": []}), 502
        except Exception as exc:
            return jsonify({"success": False, "error": f"Failed to fetch latest movies: {exc}", "data": []}), 500

    @app.get("/api/movies/upcoming")
    def api_upcoming_movies():
        try:
            page = max(1, int(request.args.get("page", "1")))
        except (TypeError, ValueError):
            return jsonify({"success": False, "error": "page must be a positive integer."}), 400
        region = request.args.get("region", "IN").strip() or "IN"
        language = request.args.get("language", "en-US").strip() or "en-US"
        refresh = request.args.get("refresh", "0").strip().lower() in {"1", "true", "yes"}

        try:
            movies = fetch_upcoming_movies(
                api_key=tmdb_api_key,
                region=region,
                language=language,
                page=page,
                force_refresh=refresh,
            )
            return jsonify({
                "success": True,
                "data": movies,
                "count": len(movies),
                "category": "upcoming",
                "region": region,
            })
        except TMDBConfigurationError as exc:
            return jsonify({"success": False, "error": str(exc), "data": []}), 503
        except TMDBRequestError as exc:
            return jsonify({"success": False, "error": str(exc), "data": []}), 502
        except Exception as exc:
            return jsonify({"success": False, "error": f"Failed to fetch upcoming movies: {exc}", "data": []}), 500

    @app.get("/api/movie/<movie_id>")
    def movie_detail(movie_id: str):
        found = engine.movie_by_id(movie_id)
        if found is not None:
            return jsonify({"success": True, "data": found})
        # If not in local catalogue, check TMDB if key is available
        if movie_id.startswith("tmdb-") or movie_id.isdigit():
            try:
                tmdb_movie = fetch_tmdb_movie_detail(tmdb_api_key, movie_id)
            except TMDBConfigurationError as exc:
                return jsonify({"success": False, "error": str(exc)}), 503
            except TMDBRequestError as exc:
                return jsonify({"success": False, "error": str(exc)}), 502
            if tmdb_movie is not None:
                return jsonify({"success": True, "data": tmdb_movie})
        return jsonify({"success": False, "error": f'Movie ID "{movie_id}" was not found.'}), 404

    @app.get("/api/recommend")
    def recommend():
        title = request.args.get("title", "").strip()
        vibes_raw = request.args.get("vibes", "") or request.args.get("genres", "")
        vibes = [v.strip() for v in vibes_raw.split(",") if v.strip()]
        industry = request.args.get("industry", "all").strip().lower()

        if title and len(title) > 160:
            return jsonify({"success": False, "error": "Movie title must be 160 characters or fewer."}), 400
        try:
            limit = int(request.args.get("limit", "8"))
        except (TypeError, ValueError):
            return jsonify({"success": False, "error": "limit must be an integer between 1 and 20."}), 400
        if not 1 <= limit <= 20:
            return jsonify({"success": False, "error": "limit must be between 1 and 20."}), 400

        # Unified recommendation pipeline (TMDB API when key is configured, fallback/engine otherwise)
        sel, recs, not_found = recommend_tmdb_movies(
            api_key=tmdb_api_key,
            title=title,
            vibes=vibes,
            industry=industry,
            limit=limit,
            engine=engine,
        )

        is_industry_selected = bool(industry and industry != "all")
        # If ONLY a title was supplied and it could not be found anywhere (and no vibes/industry to fall back to):
        if title and not vibes and not is_industry_selected and not_found and not recs:
            status = 503 if engine.count < 2 and not tmdb_api_key else 404
            return jsonify({
                "success": False,
                "error": f'No movie found for "{title}". Try selecting a vibe, choosing an industry, or checking the movie title.',
                "movie_not_found": True,
                "searched_title": title,
            }), status

        return jsonify({
            "success": True,
            "selected": sel,
            "data": recs,
            "count": len(recs),
            "vibes": vibes,
            "industry": industry,
            "movie_not_found": not_found if title else False,
            "searched_title": title if (title and not_found) else "",
        })

    @app.errorhandler(404)
    def not_found(_error):
        if request.path.startswith("/api/") or request.path == "/health":
            return jsonify({"success": False, "error": "The requested endpoint or resource was not found."}), 404
        return render_template("index.html"), 404

    @app.errorhandler(500)
    def internal_error(_error):
        return jsonify({"success": False, "error": "An unexpected server error occurred. Please try again."}), 500

    return app


app = create_app()

if __name__ == "__main__":
    debug = os.environ.get("FLASK_DEBUG", "0").strip().lower() in {"1", "true", "yes"}
    port = int(os.environ.get("PORT", "5000"))
    app.run(host="0.0.0.0", port=port, debug=debug)
