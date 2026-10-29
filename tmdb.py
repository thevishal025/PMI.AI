"""TMDB API integration for Latest and Upcoming movie releases."""
from __future__ import annotations

import datetime
import json
import math
import time
import urllib.parse
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from typing import Any

INDIAN_LANGUAGE_CODES: set[str] = {
    "hi", "te", "ta", "ml", "kn", "bn", "mr", "pa",
    "gu", "or", "as", "ur", "bho", "ne", "ks", "sa", "sd", "kok", "mai",
}

# Industry configurations for filtering and discovery
INDUSTRY_CONFIGS: dict[str, dict[str, Any]] = {
    "all": {
        "label": "All Industries",
    },
    "hollywood": {
        "label": "Hollywood / International",
        "without_origin_country": "IN",
    },
    "bollywood": {
        "label": "Bollywood / Hindi",
        "with_origin_country": "IN",
        "with_original_language": "hi",
    },
    "tollywood": {
        "label": "Tollywood / Telugu",
        "with_origin_country": "IN",
        "with_original_language": "te",
    },
    "kollywood": {
        "label": "Kollywood / Tamil",
        "with_origin_country": "IN",
        "with_original_language": "ta",
    },
    "mollywood": {
        "label": "Mollywood / Malayalam",
        "with_origin_country": "IN",
        "with_original_language": "ml",
    },
    "sandalwood": {
        "label": "Sandalwood / Kannada",
        "with_origin_country": "IN",
        "with_original_language": "kn",
    },
    "bengali": {
        "label": "Bengali Cinema",
        "with_origin_country": "IN",
        "with_original_language": "bn",
    },
    "marathi": {
        "label": "Marathi Cinema",
        "with_origin_country": "IN",
        "with_original_language": "mr",
    },
    "punjabi": {
        "label": "Punjabi Cinema",
        "with_origin_country": "IN",
        "with_original_language": "pa",
    },
    "other_indian": {
        "label": "Other Indian Cinema",
        "with_origin_country": "IN",
        "with_original_language": "gu|or|as|ur|bho|ne|ks|sa|sd|kok|mai",
    },
}

INDUSTRY_DISPLAY_NAMES: dict[str, str] = {
    "all": "All Industries",
    "hollywood": "Hollywood / International",
    "bollywood": "Bollywood / Hindi",
    "tollywood": "Telugu",
    "kollywood": "Tamil",
    "mollywood": "Malayalam",
    "sandalwood": "Kannada",
    "marathi": "Marathi",
    "bengali": "Bengali",
    "punjabi": "Punjabi",
    "other_indian": "Other Indian Cinema",
}


def normalize_industry(val: str) -> str:
    """Normalize industry names, aliases, and user-facing labels to canonical keys."""
    v = (val or "").strip().lower()
    mapping = {
        "all": "all",
        "all industries": "all",
        "hollywood": "hollywood",
        "hollywood / international": "hollywood",
        "hollywood/international": "hollywood",
        "international": "hollywood",
        "bollywood": "bollywood",
        "bollywood / hindi": "bollywood",
        "bollywood/hindi": "bollywood",
        "hindi": "bollywood",
        "telugu": "tollywood",
        "tollywood": "tollywood",
        "tollywood / telugu": "tollywood",
        "tollywood/telugu": "tollywood",
        "tamil": "kollywood",
        "kollywood": "kollywood",
        "kollywood / tamil": "kollywood",
        "kollywood/tamil": "kollywood",
        "malayalam": "mollywood",
        "mollywood": "mollywood",
        "mollywood / malayalam": "mollywood",
        "mollywood/malayalam": "mollywood",
        "kannada": "sandalwood",
        "sandalwood": "sandalwood",
        "sandalwood / kannada": "sandalwood",
        "sandalwood/kannada": "sandalwood",
        "marathi": "marathi",
        "marathi cinema": "marathi",
        "bengali": "bengali",
        "bengali cinema": "bengali",
        "punjabi": "punjabi",
        "punjabi cinema": "punjabi",
        "other_indian": "other_indian",
        "other indian": "other_indian",
        "other indian cinema": "other_indian",
    }
    return mapping.get(v, v if v in INDUSTRY_CONFIGS else "all")


def detect_movie_industry(item: dict[str, Any]) -> str:
    """Classify movie into industry based on origin country and language metadata."""
    lang = (item.get("original_language") or "").lower()
    origin = item.get("origin_country") or []
    if isinstance(origin, str):
        origin = [origin]
    is_in = "IN" in origin

    if lang == "hi" and (is_in or not origin):
        return "Bollywood / Hindi"
    if lang == "te" and (is_in or not origin):
        return "Telugu"
    if lang == "ta" and (is_in or not origin):
        return "Tamil"
    if lang == "ml" and (is_in or not origin):
        return "Malayalam"
    if lang == "kn" and (is_in or not origin):
        return "Kannada"
    if lang == "bn" and (is_in or not origin):
        return "Bengali"
    if lang == "mr" and (is_in or not origin):
        return "Marathi"
    if lang == "pa" and (is_in or not origin):
        return "Punjabi"
    if is_in or lang in INDIAN_LANGUAGE_CODES:
        return "Other Indian Cinema"
    return "Hollywood / International"


def matches_industry(raw_item: dict[str, Any], industry: str) -> bool:
    """Check if movie matches industry criteria using available metadata."""
    ind = normalize_industry(industry)
    if not ind or ind == "all":
        return True
    lang = (raw_item.get("original_language") or "").lower()
    origin = raw_item.get("origin_country") or []
    if isinstance(origin, str):
        origin = [origin]
    is_in = "IN" in origin

    if ind == "hollywood":
        # Prioritize international/American movies; exclude Indian origin and languages
        if is_in:
            return False
        if lang in INDIAN_LANGUAGE_CODES:
            return False
        return True
    elif ind == "bollywood":
        return lang == "hi" and (is_in or not origin)
    elif ind == "tollywood":
        return lang == "te" and (is_in or not origin)
    elif ind == "kollywood":
        return lang == "ta" and (is_in or not origin)
    elif ind == "mollywood":
        return lang == "ml" and (is_in or not origin)
    elif ind == "sandalwood":
        return lang == "kn" and (is_in or not origin)
    elif ind == "bengali":
        return lang == "bn" and (is_in or not origin)
    elif ind == "marathi":
        return lang == "mr" and (is_in or not origin)
    elif ind == "punjabi":
        return lang == "pa" and (is_in or not origin)
    elif ind == "other_indian":
        if lang in {"hi", "te", "ta", "ml", "kn", "bn", "mr", "pa"}:
            return False
        return is_in or lang in {"gu", "or", "as", "ur", "bho", "ne", "ks", "sa", "sd", "kok", "mai"}
    return True


# TMDB Genre ID to readable name mapping
TMDB_GENRES: dict[int, str] = {
    28: "Action",
    12: "Adventure",
    16: "Animation",
    35: "Comedy",
    80: "Crime",
    99: "Documentary",
    18: "Drama",
    10751: "Family",
    14: "Fantasy",
    36: "History",
    27: "Horror",
    10402: "Music",
    9648: "Mystery",
    10749: "Romance",
    878: "Sci-Fi",
    10770: "TV Movie",
    53: "Thriller",
    10752: "War",
    37: "Western",
}

FALLBACK_POSTER = "/static/images/posters/interstellar.svg"
TMDB_IMAGE_BASE = "https://image.tmdb.org/t/p/w500"
TMDB_BACKDROP_BASE = "https://image.tmdb.org/t/p/w1280"

# In-memory cache: key -> (timestamp, data)
_CACHE: dict[str, tuple[float, Any]] = {}
CACHE_TTL_SECONDS = 600  # 10 minutes cache to prevent rate-limiting while keeping live data fresh


def _format_date(iso_date: str) -> str:
    """Format YYYY-MM-DD into readable date (e.g., Oct 23, 2026)."""
    if not iso_date:
        return ""
    try:
        dt = datetime.date.fromisoformat(iso_date)
        return dt.strftime("%b %d, %Y")
    except ValueError:
        return iso_date


def _get_countdown_label(days: int) -> str:
    """Format days until release into human countdown label (only for future dates)."""
    if days < 0:
        return ""
    if days == 0:
        return "Releasing today"
    if days == 1:
        return "Releases tomorrow"
    if days < 7:
        return f"In {days} days"
    if days < 14:
        return "In 1 week"
    if days < 30:
        weeks = days // 7
        return f"In {weeks} weeks"
    months = days // 30
    return f"In {months} month{'s' if months > 1 else ''}"


def _genres_from_ids(genre_ids: list[int] | None) -> str:
    if not genre_ids:
        return ""
    names = [TMDB_GENRES[gid] for gid in genre_ids if gid in TMDB_GENRES]
    return ", ".join(names) if names else ""


class TMDBRequestError(RuntimeError):
    """A safe-to-display TMDB failure with no request URL or credential data."""


class TMDBConfigurationError(TMDBRequestError):
    """The server is missing the TMDB credential required for live movie data."""


def _http_get(url: str, timeout: int = 8) -> dict[str, Any]:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "PMI.AI-Cinema-Intelligence/1.0",
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code in {401, 403}:
            message = f"TMDB rejected the server API key (HTTP {exc.code}); check TMDB_API_KEY."
        elif exc.code == 429:
            message = "TMDB rate limit reached (HTTP 429); retry after a short delay."
        else:
            message = f"TMDB returned HTTP {exc.code}."
        raise TMDBRequestError(message) from None
    except urllib.error.URLError:
        raise TMDBRequestError("Could not reach TMDB from the server; check outbound network access.") from None
    except (TimeoutError, json.JSONDecodeError, UnicodeDecodeError):
        raise TMDBRequestError("TMDB did not return a valid response; retry the request.") from None


def _normalize_tmdb_item(
    item: dict[str, Any],
    today_dt: datetime.date,
    category: str,
) -> dict[str, Any] | None:
    raw_id = item.get("id")
    title = (item.get("title") or item.get("original_title") or "").strip()
    if not raw_id or not title:
        return None

    rd_str = item.get("release_date") or ""
    rd_dt: datetime.date | None = None
    if rd_str:
        try:
            rd_dt = datetime.date.fromisoformat(rd_str)
        except ValueError:
            rd_dt = None

    # Genre names
    genres_str = ""
    if "genres" in item and isinstance(item["genres"], list):
        genres_str = ", ".join(g.get("name", "") for g in item["genres"] if g.get("name"))
    elif "genre_ids" in item and isinstance(item["genre_ids"], list):
        genres_str = _genres_from_ids(item["genre_ids"])

    # Poster & Backdrop
    poster_path = item.get("poster_path")
    full_poster = f"{TMDB_IMAGE_BASE}{poster_path}" if poster_path else FALLBACK_POSTER
    backdrop_path = item.get("backdrop_path")
    full_backdrop = f"{TMDB_BACKDROP_BASE}{backdrop_path}" if backdrop_path else (full_poster if poster_path else None)

    # Vote average
    vote_avg = item.get("vote_average")
    rating_val = round(float(vote_avg), 1) if vote_avg is not None and vote_avg > 0 else ""

    year_val = rd_dt.year if rd_dt else (int(rd_str[:4]) if len(rd_str) >= 4 and rd_str[:4].isdigit() else "")

    days_until: int | None = None
    countdown: str = ""
    if rd_dt:
        days_until = (rd_dt - today_dt).days
        if days_until >= 0:
            countdown = _get_countdown_label(days_until)

    return {
        "movieId": f"tmdb-{raw_id}",
        "tmdb_id": raw_id,
        "title": title,
        "year": year_val,
        "release_date": rd_str,
        "formatted_date": _format_date(rd_str),
        "days_until_release": days_until,
        "countdown_label": countdown,
        "rating": rating_val,
        "vote_average": rating_val,
        "genres": genres_str,
        "overview": item.get("overview") or "",
        "poster_path": full_poster,
        "backdrop_path": full_backdrop,
        "_tmdb_poster": full_poster,
        "_tmdb_overview": item.get("overview") or "",
        "_tmdb_rating": rating_val,
        "popularity": item.get("popularity", 0),
        "vote_count": item.get("vote_count", 0),
        "original_language": item.get("original_language") or "",
        "origin_country": item.get("origin_country") or [],
        "industry": detect_movie_industry(item),
        "category": category,
    }


def fetch_latest_movies(
    api_key: str,
    region: str = "IN",
    language: str = "en-US",
    page: int = 1,
    force_refresh: bool = False,
) -> list[dict[str, Any]]:
    """Fetch recently released movies up to today, sorted newest first."""
    if not api_key:
        raise TMDBConfigurationError("TMDB_API_KEY is not configured on the server.")

    cache_key = f"latest:{region}:{language}:{page}"
    now = time.time()
    if not force_refresh and cache_key in _CACHE:
        cached_time, cached_data = _CACHE[cache_key]
        if now - cached_time < CACHE_TTL_SECONDS:
            return cached_data

    today_dt = datetime.date.today()
    today_str = today_dt.isoformat()
    ninety_days_ago_str = (today_dt - datetime.timedelta(days=90)).isoformat()

    # Discover recently released movies
    query_params = {
        "api_key": api_key,
        "language": language,
        "region": region,
        "sort_by": "primary_release_date.desc",
        "primary_release_date.lte": today_str,
        "primary_release_date.gte": ninety_days_ago_str,
        "include_adult": "false",
        "page": str(page),
    }
    url_discover = f"https://api.themoviedb.org/3/discover/movie?{urllib.parse.urlencode(query_params)}"

    items: list[dict[str, Any]] = []
    seen_ids: set[int] = set()
    successful_requests = 0
    request_errors: list[TMDBRequestError] = []

    try:
        data = _http_get(url_discover)
        successful_requests += 1
        for raw in data.get("results", []):
            mid = raw.get("id")
            if mid and mid not in seen_ids:
                seen_ids.add(mid)
                items.append(raw)
    except TMDBRequestError as exc:
        request_errors.append(exc)

    # Also incorporate now_playing for popular current theatrical runs in the region
    try:
        url_now_playing = f"https://api.themoviedb.org/3/movie/now_playing?api_key={api_key}&language={language}&region={region}&page={page}"
        np_data = _http_get(url_now_playing)
        successful_requests += 1
        for raw in np_data.get("results", []):
            mid = raw.get("id")
            if mid and mid not in seen_ids:
                seen_ids.add(mid)
                items.append(raw)
    except TMDBRequestError as exc:
        request_errors.append(exc)

    if successful_requests == 0:
        detail = request_errors[0] if request_errors else "TMDB returned no response."
        raise TMDBRequestError(f"Latest movies are unavailable. {detail}")

    normalized: list[dict[str, Any]] = []
    for raw in items:
        norm = _normalize_tmdb_item(raw, today_dt, category="latest")
        if not norm:
            continue
        rd = norm["release_date"]
        # Must be released on or before today
        if rd and rd <= today_str:
            normalized.append(norm)

    # Sort strictly by release date descending (newest first)
    normalized.sort(key=lambda m: (m.get("release_date") or "", m.get("popularity") or 0), reverse=True)

    _CACHE[cache_key] = (now, normalized)
    return normalized


def fetch_upcoming_movies(
    api_key: str,
    region: str = "IN",
    language: str = "en-US",
    page: int = 1,
    force_refresh: bool = False,
) -> list[dict[str, Any]]:
    """Fetch genuinely upcoming movies scheduled for future release, sorted nearest first."""
    if not api_key:
        raise TMDBConfigurationError("TMDB_API_KEY is not configured on the server.")

    cache_key = f"upcoming:{region}:{language}:{page}"
    now = time.time()
    if not force_refresh and cache_key in _CACHE:
        cached_time, cached_data = _CACHE[cache_key]
        if now - cached_time < CACHE_TTL_SECONDS:
            return cached_data

    today_dt = datetime.date.today()
    today_str = today_dt.isoformat()

    items: list[dict[str, Any]] = []
    seen_ids: set[int] = set()
    successful_requests = 0
    request_errors: list[TMDBRequestError] = []

    # Query upcoming endpoint
    for p in (page, page + 1):
        try:
            url = f"https://api.themoviedb.org/3/movie/upcoming?api_key={api_key}&language={language}&region={region}&page={p}"
            data = _http_get(url)
            successful_requests += 1
            for raw in data.get("results", []):
                mid = raw.get("id")
                if mid and mid not in seen_ids:
                    seen_ids.add(mid)
                    items.append(raw)
        except TMDBRequestError as exc:
            request_errors.append(exc)

    if successful_requests == 0:
        detail = request_errors[0] if request_errors else "TMDB returned no response."
        raise TMDBRequestError(f"Upcoming movies are unavailable. {detail}")

    normalized: list[dict[str, Any]] = []
    for raw in items:
        norm = _normalize_tmdb_item(raw, today_dt, category="upcoming")
        if not norm:
            continue
        rd = norm["release_date"]
        # CRITICAL: Never classify an already released movie as upcoming
        if rd and rd > today_str:
            normalized.append(norm)

    # Sort by release date ascending (nearest upcoming release first)
    normalized.sort(key=lambda m: (m.get("release_date") or "9999-99-99", -(m.get("popularity") or 0)))

    _CACHE[cache_key] = (now, normalized)
    return normalized


def fetch_tmdb_movie_detail(api_key: str, movie_id: str | int) -> dict[str, Any] | None:
    """Fetch full movie details and credits from TMDB for a specific movie ID."""
    if not api_key:
        raise TMDBConfigurationError("TMDB_API_KEY is not configured on the server.")

    raw_id = str(movie_id)
    if raw_id.startswith("tmdb-"):
        raw_id = raw_id[5:]
    if not raw_id.isdigit():
        return None

    cache_key = f"detail:{raw_id}"
    now = time.time()
    if cache_key in _CACHE:
        cached_time, cached_data = _CACHE[cache_key]
        if now - cached_time < CACHE_TTL_SECONDS:
            return cached_data

    url = f"https://api.themoviedb.org/3/movie/{raw_id}?api_key={api_key}&language=en-US&append_to_response=credits"
    data = _http_get(url)

    today_dt = datetime.date.today()
    norm = _normalize_tmdb_item(data, today_dt, category="detail")
    if not norm:
        return None

    # Extract runtime, director, cast
    credits_data = data.get("credits", {})
    crew = credits_data.get("crew", [])
    directors = [c.get("name", "") for c in crew if c.get("job") == "Director" and c.get("name")]
    cast = [c.get("name", "") for c in credits_data.get("cast", [])[:6] if c.get("name")]

    norm["runtime"] = data.get("runtime") or ""
    norm["director"] = ", ".join(directors)
    norm["cast"] = "; ".join(cast)
    norm["tagline"] = data.get("tagline") or ""

    _CACHE[cache_key] = (now, norm)
    return norm


# Genre name to TMDB ID mapping (case-insensitive)
GENRE_NAME_TO_ID: dict[str, int] = {
    "action": 28,
    "adventure": 12,
    "animation": 16,
    "comedy": 35,
    "crime": 80,
    "documentary": 99,
    "drama": 18,
    "family": 10751,
    "fantasy": 14,
    "history": 36,
    "horror": 27,
    "music": 10402,
    "mystery": 9648,
    "romance": 10749,
    "sci-fi": 878,
    "science fiction": 878,
    "tv movie": 10770,
    "thriller": 53,
    "war": 10752,
    "western": 37,
}

VIBE_TO_GENRES: dict[str, list[str]] = {
    "Sci-Fi": ["Sci-Fi"],
    "Adventure": ["Adventure"],
    "Comedy": ["Comedy"],
    "Drama": ["Drama"],
    "Action": ["Action"],
    "Thriller": ["Thriller"],
    "Mystery": ["Mystery"],
    "Romance": ["Romance"],
    "Fantasy": ["Fantasy"],
    "Horror": ["Horror"],
    "Crime": ["Crime"],
    "Animation": ["Animation"],
    "Family": ["Family"],
    "Emotional": ["Drama", "Romance"],
    "Mind-Bending": ["Mystery", "Sci-Fi", "Thriller"],
    "Feel-Good": ["Comedy", "Family", "Animation"],
    "Dark & Intense": ["Thriller", "Crime", "Horror"],
    "Inspiring": ["Drama", "History"],
}


def map_vibes_to_genre_ids(vibes: list[str]) -> list[int]:
    """Map vibe and genre labels to their corresponding TMDB genre IDs."""
    ids: set[int] = set()
    for v in vibes:
        v_clean = v.strip()
        v_lower = v_clean.lower()
        if v_clean in VIBE_TO_GENRES:
            for g_name in VIBE_TO_GENRES[v_clean]:
                gid = GENRE_NAME_TO_ID.get(g_name.lower())
                if gid:
                    ids.add(gid)
        elif v_lower in GENRE_NAME_TO_ID:
            ids.add(GENRE_NAME_TO_ID[v_lower])
    return sorted(ids)


def discover_tmdb_movies(
    api_key: str,
    query: str = "",
    genre: str = "",
    year: str = "",
    status: str = "all",
    industry: str = "all",
    sort_by: str = "recommended",
    region: str = "IN",
    language: str = "en-US",
    page: int = 1,
    per_page: int = 24,
    engine: Any = None,
) -> tuple[list[dict[str, Any]], int, int]:
    """
    Discover movies using TMDB API with filters for search, industry, genre, year, status and sort.
    Features:
    - Balanced multi-industry discovery for "All Industries" across Hollywood, Bollywood, Tollywood,
      Kollywood, Mollywood, Sandalwood, and Regional Indian cinema.
    - Prioritizes released movies for the default discovery collection.
    - Industry-specific filtering for Hollywood/International, Bollywood, Tollywood, Kollywood,
      Mollywood, Sandalwood, Bengali, Marathi, Punjabi, and Other Indian cinema.
    - True dynamic release-date filtering across calendar years and upcoming years.
    - Seamless deduplicated pagination with Load More support.
    """
    today_dt = datetime.date.today()
    today_str = today_dt.isoformat()
    sort_by = (sort_by or "recommended").strip().lower()
    industry = (industry or "all").strip().lower()
    status = (status or "all").strip().lower()

    def _fallback_local():
        if engine is not None:
            raw_items = engine.search(query=query, genre=genre, year=year)
            if status == "upcoming":
                raw_items = [m for m in raw_items if (m.get("year") or 0) > today_dt.year]
            elif status == "released":
                raw_items = [m for m in raw_items if (m.get("year") or 0) <= today_dt.year]

            # Industry filtering for local catalogue
            INDIAN_TITLES = {"3 Idiots", "Zindagi Na Milegi Dobara", "Drishyam"}
            local_origin = {
                "3 idiots": ("hi", ["IN"]),
                "zindagi na milegi dobara": ("hi", ["IN"]),
                "drishyam": ("hi", ["IN"]),
                "parasite": ("ko", ["KR"]),
                "interstellar": ("en", ["US"]),
            }
            for movie in raw_items:
                language, countries = local_origin.get(movie.get("title", "").casefold(), ("", []))
                if language:
                    movie.setdefault("original_language", language)
                    movie.setdefault("origin_country", countries)
            if industry == "bollywood":
                raw_items = [m for m in raw_items if m.get("title") in INDIAN_TITLES]
            elif industry == "hollywood":
                raw_items = [m for m in raw_items if m.get("title") not in INDIAN_TITLES]
            elif industry != "all":
                raw_items = []

            if sort_by in {"newest", "year_desc"}:
                raw_items.sort(key=lambda m: (m.get("year") == "", -(m.get("year") or 0), m["title"].casefold()))
            elif sort_by == "year_asc":
                raw_items.sort(key=lambda m: (m.get("year") == "", m.get("year") or 9999, m["title"].casefold()))
            elif sort_by in {"rating", "recommended"}:
                raw_items.sort(key=lambda m: (m.get("rating") == "", -(m.get("rating") or 0), m["title"].casefold()))
            elif sort_by == "popularity":
                raw_items.sort(key=lambda m: (m.get("rating") == "", -(m.get("rating") or 0), m["title"].casefold()))
            else:
                raw_items.sort(key=lambda m: m["title"].casefold())

            total = len(raw_items)
            start = (page - 1) * per_page
            total_pages = max(1, (total + per_page - 1) // per_page)
            return raw_items[start : start + per_page], total, total_pages
        return [], 0, 0

    if not api_key:
        return _fallback_local()

    cache_key = f"discover:{industry}:{query}:{genre}:{year}:{status}:{sort_by}:{region}:{language}:{page}:{per_page}"
    now = time.time()
    if cache_key in _CACHE:
        cached_time, cached_data = _CACHE[cache_key]
        if now - cached_time < CACHE_TTL_SECONDS:
            return cached_data

    # Helper to fetch and cache raw TMDB pages
    def _fetch_tmdb_page(endpoint: str, params: dict[str, str], p: int) -> tuple[list[dict[str, Any]], int, int]:
        p_params = {**params, "page": str(p)}
        p_cache_key = f"tmdb_page:{endpoint}:{urllib.parse.urlencode(sorted(p_params.items()))}"
        if p_cache_key in _CACHE:
            ct, cval = _CACHE[p_cache_key]
            if now - ct < CACHE_TTL_SECONDS:
                return cval
        p_url = f"{endpoint}?{urllib.parse.urlencode(p_params)}"
        p_data = _http_get(p_url)
        res = p_data.get("results", [])
        tot_r = int(p_data.get("total_results", len(res)))
        tot_p = int(p_data.get("total_pages", 1))
        val = (res, tot_r, tot_p)
        _CACHE[p_cache_key] = (now, val)
        return val

    try:
        # ──────────────────────────────────────────────────────────────────────────
        # SCENARIO 1: Balanced Multi-Industry Discover (industry == "all", no search query)
        # ──────────────────────────────────────────────────────────────────────────
        if not query and industry == "all":
            pool_cache_key = f"multi_pool:{genre}:{year}:{status}:{sort_by}:{language}"
            pool: list[dict[str, Any]] = []
            total_est = 0

            if pool_cache_key in _CACHE:
                ct, (c_pool, c_tot) = _CACHE[pool_cache_key]
                if now - ct < CACHE_TTL_SECONDS:
                    pool = c_pool
                    total_est = c_tot

            if not pool:
                gid = GENRE_NAME_TO_ID.get(genre.lower()) if genre else None

                bucket_definitions = [
                    {"name": "hollywood", "params": {"without_origin_country": "IN"}, "min_votes": 60},
                    {"name": "bollywood", "params": {"with_origin_country": "IN", "with_original_language": "hi"}, "min_votes": 20},
                    {"name": "tollywood", "params": {"with_origin_country": "IN", "with_original_language": "te"}, "min_votes": 10},
                    {"name": "kollywood", "params": {"with_origin_country": "IN", "with_original_language": "ta"}, "min_votes": 10},
                    {"name": "mollywood", "params": {"with_origin_country": "IN", "with_original_language": "ml"}, "min_votes": 0},
                    {"name": "sandalwood", "params": {"with_origin_country": "IN", "with_original_language": "kn"}, "min_votes": 0},
                    {"name": "regional_indian", "params": {"with_origin_country": "IN", "with_original_language": "bn|mr|pa|gu|or"}, "min_votes": 0},
                ]

                req_tasks: list[tuple[str, dict[str, str], int]] = []
                endpoint_url = "https://api.themoviedb.org/3/discover/movie"

                for b in bucket_definitions:
                    p: dict[str, str] = {
                        "api_key": api_key,
                        "language": language,
                        "include_adult": "false",
                        **b["params"],
                    }
                    if gid:
                        p["with_genres"] = str(gid)

                    if status == "upcoming":
                        p["primary_release_date.gte"] = today_str
                        if year and year.isdigit():
                            p["primary_release_date.gte"] = max(today_str, f"{year}-01-01")
                            p["primary_release_date.lte"] = f"{year}-12-31"
                        p["sort_by"] = "popularity.desc" if sort_by in {"recommended", "popularity"} else "primary_release_date.asc"
                    elif status == "released":
                        if year and year.isdigit():
                            if int(year) > today_dt.year:
                                # Future year cannot have released movies
                                result_tuple = ([], 0, 1)
                                _CACHE[cache_key] = (now, result_tuple)
                                return result_tuple
                            p["primary_release_date.gte"] = f"{year}-01-01"
                            p["primary_release_date.lte"] = min(today_str, f"{year}-12-31")
                        else:
                            p["primary_release_date.lte"] = today_str

                        if sort_by in {"newest", "year_desc"}:
                            p["sort_by"] = "primary_release_date.desc"
                        elif sort_by == "year_asc":
                            p["sort_by"] = "primary_release_date.asc"
                        elif sort_by == "rating":
                            p["sort_by"] = "vote_average.desc"
                            p["vote_count.gte"] = "25"
                        else:
                            p["sort_by"] = "popularity.desc"
                            if b["min_votes"] > 0:
                                p["vote_count.gte"] = str(b["min_votes"])
                    else:  # status == "all"
                        if year and year.isdigit():
                            p["primary_release_year"] = year
                            if sort_by in {"newest", "year_desc"}:
                                p["sort_by"] = "primary_release_date.desc"
                            elif sort_by == "year_asc":
                                p["sort_by"] = "primary_release_date.asc"
                            elif sort_by == "rating":
                                p["sort_by"] = "vote_average.desc"
                                p["vote_count.gte"] = "25"
                            else:
                                p["sort_by"] = "popularity.desc"
                        else:
                            # Default discover: prioritize released movies
                            if sort_by in {"recommended", "popularity"}:
                                p["primary_release_date.lte"] = today_str
                                p["sort_by"] = "popularity.desc"
                                if b["min_votes"] > 0:
                                    p["vote_count.gte"] = str(b["min_votes"])
                            elif sort_by in {"newest", "year_desc"}:
                                p["primary_release_date.lte"] = today_str
                                p["sort_by"] = "primary_release_date.desc"
                            elif sort_by == "year_asc":
                                p["sort_by"] = "primary_release_date.asc"
                            elif sort_by == "rating":
                                p["primary_release_date.lte"] = today_str
                                p["sort_by"] = "vote_average.desc"
                                p["vote_count.gte"] = "25"
                            else:
                                p["primary_release_date.lte"] = today_str
                                p["sort_by"] = "popularity.desc"

                    for pg in (1, 2):
                        req_tasks.append((b["name"], p, pg))

                # Fetch in parallel
                def _exec_task(task: tuple[str, dict[str, str], int]):
                    b_name, b_params, b_pg = task
                    try:
                        results, tot_r, _ = _fetch_tmdb_page(endpoint_url, b_params, b_pg)
                        return b_name, results, tot_r, False
                    except Exception:
                        return b_name, [], 0, True

                by_bucket: dict[str, list[dict[str, Any]]] = {b["name"]: [] for b in bucket_definitions}
                bucket_totals: dict[str, int] = {}
                successful_requests = 0

                with ThreadPoolExecutor(max_workers=min(8, len(req_tasks))) as executor:
                    for b_name, res_items, tot_r, failed in executor.map(_exec_task, req_tasks):
                        if not failed:
                            successful_requests += 1
                        if b_name not in bucket_totals:
                            bucket_totals[b_name] = tot_r
                        for raw in res_items:
                            norm = _normalize_tmdb_item(raw, today_dt, category=status)
                            if not norm:
                                continue
                            rd = norm.get("release_date") or ""
                            if status == "upcoming" and rd and rd <= today_str:
                                continue
                            if status == "released" and rd and rd > today_str:
                                continue
                            # If status is all and no future year requested, exclude distant future releases from default view
                            if status == "all" and (not year or int(year) <= today_dt.year) and sort_by in {"recommended", "popularity"} and rd and rd > today_str:
                                continue
                            if gid and gid not in raw.get("genre_ids", []):
                                continue
                            by_bucket[b_name].append(norm)

                if successful_requests == 0:
                    return _fallback_local()

                # Interleave candidates across industry buckets to create balanced collection
                seen_pool_ids: set[str] = set()
                max_bucket_len = max((len(lst) for lst in by_bucket.values()), default=0)
                for idx in range(max_bucket_len):
                    for b in bucket_definitions:
                        b_items = by_bucket[b["name"]]
                        if idx < len(b_items):
                            m = b_items[idx]
                            mid = m["movieId"]
                            if mid not in seen_pool_ids:
                                seen_pool_ids.add(mid)
                                pool.append(m)

                total_est = sum(bucket_totals.values()) if bucket_totals else len(pool)
                _CACHE[pool_cache_key] = (now, (pool, total_est))

            start_idx = (page - 1) * per_page
            batch = pool[start_idx : start_idx + per_page]
            total_pages = max(1, math.ceil(total_est / per_page)) if total_est else 1

            result_tuple = (batch, total_est, total_pages)
            _CACHE[cache_key] = (now, result_tuple)
            return result_tuple

        # ──────────────────────────────────────────────────────────────────────────
        # SCENARIO 2: Specific Industry or Text Query Search
        # ──────────────────────────────────────────────────────────────────────────
        if query:
            endpoint_url = "https://api.themoviedb.org/3/search/movie"
            base_params = {
                "api_key": api_key,
                "query": query,
                "language": language,
                "include_adult": "false",
            }
            if year and year.isdigit():
                base_params["primary_release_year"] = year
        else:
            endpoint_url = "https://api.themoviedb.org/3/discover/movie"
            base_params = {
                "api_key": api_key,
                "language": language,
                "include_adult": "false",
            }
            if region:
                base_params["region"] = region
            if genre:
                gid = GENRE_NAME_TO_ID.get(genre.lower())
                if gid:
                    base_params["with_genres"] = str(gid)
            if year and year.isdigit():
                base_params["primary_release_year"] = year

            # Industry-specific parameters
            if industry != "all" and industry in INDUSTRY_CONFIGS:
                cfg = INDUSTRY_CONFIGS[industry]
                if "without_origin_country" in cfg:
                    base_params["without_origin_country"] = cfg["without_origin_country"]
                if "with_origin_country" in cfg:
                    base_params["with_origin_country"] = cfg["with_origin_country"]
                if "with_original_language" in cfg:
                    base_params["with_original_language"] = cfg["with_original_language"]

            if status == "upcoming":
                base_params["primary_release_date.gte"] = today_str
                if year and year.isdigit():
                    base_params["primary_release_date.gte"] = max(today_str, f"{year}-01-01")
                    base_params["primary_release_date.lte"] = f"{year}-12-31"
                if sort_by in {"newest", "upcoming_nearest"}:
                    base_params["sort_by"] = "primary_release_date.asc"
                elif sort_by == "popularity":
                    base_params["sort_by"] = "popularity.desc"
                elif sort_by == "rating":
                    base_params["sort_by"] = "vote_average.desc"
                    base_params["vote_count.gte"] = "10"
                elif sort_by == "title":
                    base_params["sort_by"] = "original_title.asc"
                else:
                    base_params["sort_by"] = "primary_release_date.asc"
            elif status == "released":
                if year and year.isdigit():
                    if int(year) > today_dt.year:
                        result_tuple = ([], 0, 1)
                        _CACHE[cache_key] = (now, result_tuple)
                        return result_tuple
                    base_params["primary_release_date.gte"] = f"{year}-01-01"
                    base_params["primary_release_date.lte"] = min(today_str, f"{year}-12-31")
                else:
                    base_params["primary_release_date.lte"] = today_str

                if sort_by in {"newest", "year_desc"}:
                    base_params["sort_by"] = "primary_release_date.desc"
                elif sort_by == "year_asc":
                    base_params["sort_by"] = "primary_release_date.asc"
                elif sort_by == "rating":
                    base_params["sort_by"] = "vote_average.desc"
                    base_params["vote_count.gte"] = "30"
                elif sort_by == "popularity":
                    base_params["sort_by"] = "popularity.desc"
                elif sort_by == "title":
                    base_params["sort_by"] = "original_title.asc"
                else:
                    base_params["sort_by"] = "popularity.desc"
            else:  # status == "all"
                if sort_by in {"newest", "year_desc"}:
                    base_params["sort_by"] = "primary_release_date.desc"
                elif sort_by == "year_asc":
                    base_params["sort_by"] = "primary_release_date.asc"
                elif sort_by == "rating":
                    base_params["sort_by"] = "vote_average.desc"
                    base_params["vote_count.gte"] = "30"
                elif sort_by == "popularity":
                    base_params["sort_by"] = "popularity.desc"
                elif sort_by == "title":
                    base_params["sort_by"] = "original_title.asc"
                else:
                    # Default recommended: prioritize popular released titles
                    if not year:
                        base_params["primary_release_date.lte"] = today_str
                    base_params["sort_by"] = "popularity.desc"

        # Calculate TMDB page offsets: TMDB returns 20 items per page
        start_idx = (page - 1) * per_page
        start_tmdb_page = (start_idx // 20) + 1
        offset_in_first_page = start_idx % 20

        if start_tmdb_page > 500:
            return [], 0, 0

        collected: list[dict[str, Any]] = []
        seen_ids: set[str] = set()
        curr_page = start_tmdb_page
        total_results = 0
        max_tmdb_pages = 500
        requests_count = 0

        while (len(collected) - offset_in_first_page < per_page) and curr_page <= max_tmdb_pages and requests_count < 5:
            raw_results, tot_res, tot_pgs = _fetch_tmdb_page(endpoint_url, base_params, curr_page)
            requests_count += 1
            total_results = tot_res
            max_tmdb_pages = min(500, tot_pgs)

            for raw in raw_results:
                norm = _normalize_tmdb_item(raw, today_dt, category=status)
                if not norm:
                    continue
                rd = norm.get("release_date") or ""
                if status == "upcoming" and rd and rd <= today_str:
                    continue
                if status == "released" and rd and rd > today_str:
                    continue
                if genre:
                    gid = GENRE_NAME_TO_ID.get(genre.lower())
                    if gid and gid not in raw.get("genre_ids", []):
                        continue
                if industry and industry != "all":
                    if not matches_industry(raw, industry):
                        continue

                mid = norm["movieId"]
                if mid not in seen_ids:
                    seen_ids.add(mid)
                    collected.append(norm)

            if curr_page >= max_tmdb_pages:
                break
            curr_page += 1

        batch = collected[offset_in_first_page : offset_in_first_page + per_page]

        app_total_pages = max(1, math.ceil(total_results / per_page)) if total_results else 1
        max_app_pages = (max_tmdb_pages * 20) // per_page
        if max_app_pages > 0 and app_total_pages > max_app_pages:
            app_total_pages = max_app_pages

        result_tuple = (batch, total_results, app_total_pages)
        _CACHE[cache_key] = (now, result_tuple)
        return result_tuple

    except Exception:
        return _fallback_local()


def recommend_tmdb_movies(
    api_key: str,
    title: str = "",
    vibes: list[str] | None = None,
    industry: str = "all",
    limit: int = 8,
    engine: Any = None,
) -> tuple[dict[str, Any] | None, list[dict[str, Any]], bool]:
    """
    Intelligent movie recommendation engine matching any combination of:
    1. Fine-Tune Your Vibe (optional)
    2. Movie Name (optional)
    3. Choose Your Industry (optional)
    
    Features:
    - Supports all industries (Hollywood, Bollywood, Telugu, Tamil, Malayalam, Kannada, Marathi, Bengali, Punjabi, Other Indian, All).
    - Released movies through today's date dynamically (2026).
    - Balanced multi-industry discovery for 'All Industries'.
    - Pagination, deduplication, error resilience, and graceful fallback.
    Returns: (selected_movie_dict_or_None, recommendations_list, movie_not_found_bool)
    """
    industry_norm = normalize_industry(industry)
    industry_label = INDUSTRY_DISPLAY_NAMES.get(industry_norm, "All Industries")
    today_dt = datetime.date.today()
    today_str = today_dt.isoformat()
    vibes = [v.strip() for v in (vibes or []) if v.strip()]
    target_genre_ids = set(map_vibes_to_genre_ids(vibes))
    title_clean = (title or "").strip()
    limit = max(1, min(int(limit), 20))

    cache_key = f"rec_v4:{title_clean.lower()}:{','.join(sorted(vibes))}:{industry_norm}:{limit}"
    now = time.time()
    if cache_key in _CACHE:
        ts, cached_res = _CACHE[cache_key]
        if now - ts < CACHE_TTL_SECONDS:
            return cached_res

    def _fallback_local():
        if engine is not None:
            return engine.recommend_combined(
                title=title_clean, vibes=vibes, industry=industry_norm, limit=limit
            )
        return None, [], False

    if not api_key:
        return _fallback_local()

    def _is_released(item_dict: dict[str, Any]) -> bool:
        rd = item_dict.get("release_date") or ""
        return not rd or rd <= today_str

    def _discover_candidates_for_industry(
        ind_key: str,
        genre_ids: set[int] | None = None,
        sort_mode: str = "popularity.desc",
        vote_gte: int = 15,
        pages: tuple[int, ...] = (1, 2),
    ) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        cfg = INDUSTRY_CONFIGS.get(ind_key, {})
        base_query: dict[str, Any] = {
            "api_key": api_key,
            "language": "en-US",
            "sort_by": sort_mode,
            "include_adult": "false",
            "primary_release_date.lte": today_str,
            "vote_count.gte": str(vote_gte),
        }
        if "without_origin_country" in cfg:
            base_query["without_origin_country"] = cfg["without_origin_country"]
        if "with_origin_country" in cfg:
            base_query["with_origin_country"] = cfg["with_origin_country"]
        if "with_original_language" in cfg:
            base_query["with_original_language"] = cfg["with_original_language"]

        if genre_ids:
            base_query["with_genres"] = "|".join(str(gid) for gid in genre_ids)

        for p in pages:
            base_query["page"] = str(p)
            try:
                url = f"https://api.themoviedb.org/3/discover/movie?{urllib.parse.urlencode(base_query)}"
                data = _http_get(url)
                for item in data.get("results", []):
                    results.append(item)
            except Exception:
                pass
        return results

    def _multi_industry_pool(genre_ids: set[int] | None = None) -> list[dict[str, Any]]:
        buckets = [
            ("hollywood", {"without_origin_country": "IN", "with_original_language": "en", "vote_gte": 60}),
            ("bollywood", {"with_origin_country": "IN", "with_original_language": "hi", "vote_gte": 20}),
            ("tollywood", {"with_origin_country": "IN", "with_original_language": "te", "vote_gte": 15}),
            ("kollywood", {"with_origin_country": "IN", "with_original_language": "ta", "vote_gte": 15}),
            ("mollywood", {"with_origin_country": "IN", "with_original_language": "ml", "vote_gte": 15}),
            ("sandalwood", {"with_origin_country": "IN", "with_original_language": "kn", "vote_gte": 10}),
            ("marathi", {"with_origin_country": "IN", "with_original_language": "mr", "vote_gte": 10}),
            ("bengali", {"with_origin_country": "IN", "with_original_language": "bn", "vote_gte": 10}),
            ("punjabi", {"with_origin_country": "IN", "with_original_language": "pa", "vote_gte": 10}),
            ("international", {"without_origin_country": "IN", "without_original_language": "en|hi", "vote_gte": 30}),
        ]

        by_b: dict[str, list[dict[str, Any]]] = {b[0]: [] for b in buckets}

        def fetch_b(b_tuple):
            b_name, b_cfg = b_tuple
            q_dict = {
                "api_key": api_key,
                "language": "en-US",
                "sort_by": "popularity.desc",
                "include_adult": "false",
                "primary_release_date.lte": today_str,
                "vote_count.gte": str(b_cfg.get("vote_gte", 15)),
                "page": "1",
            }
            if "without_origin_country" in b_cfg:
                q_dict["without_origin_country"] = b_cfg["without_origin_country"]
            if "with_origin_country" in b_cfg:
                q_dict["with_origin_country"] = b_cfg["with_origin_country"]
            if "with_original_language" in b_cfg:
                q_dict["with_original_language"] = b_cfg["with_original_language"]
            if "without_original_language" in b_cfg:
                q_dict["without_original_language"] = b_cfg["without_original_language"]
            if genre_ids:
                q_dict["with_genres"] = "|".join(str(gid) for gid in genre_ids)

            try:
                url = f"https://api.themoviedb.org/3/discover/movie?{urllib.parse.urlencode(q_dict)}"
                data = _http_get(url)
                return b_name, data.get("results", [])
            except Exception:
                return b_name, []

        with ThreadPoolExecutor(max_workers=6) as executor:
            for b_name, items in executor.map(fetch_b, buckets):
                by_b[b_name] = items

        # Interleave
        interleaved: list[dict[str, Any]] = []
        max_len = max((len(items) for items in by_b.values()), default=0)
        for i in range(max_len):
            for b in buckets:
                items = by_b[b[0]]
                if i < len(items):
                    interleaved.append(items[i])
        return interleaved

    try:
        # ──────────────────────────────────────────────────────────────────────
        # SCENARIO 1: Movie Title Supplied (Section B, optional A & C)
        # ──────────────────────────────────────────────────────────────────────
        if title_clean:
            tmdb_movie = None
            candidates_raw: list[dict[str, Any]] = []
            seen_ids: set[int] = set()

            search_url = f"https://api.themoviedb.org/3/search/movie?{urllib.parse.urlencode({'api_key': api_key, 'query': title_clean, 'language': 'en-US', 'page': '1'})}"
            try:
                search_data = _http_get(search_url)
            except TMDBRequestError:
                # Keep the local recommendation engine usable when TMDB is
                # temporarily unavailable or its deployment key is invalid.
                search_data = {"results": []}
            hits = search_data.get("results", [])
            if hits:
                tmdb_movie = _normalize_tmdb_item(hits[0], today_dt, category="selected")
                mid = hits[0].get("id")
                seen_ids.add(mid)
                movie_genre_ids = set(hits[0].get("genre_ids") or [])

                # Fetch TMDB recommendations and similar
                for endpoint in ("recommendations", "similar"):
                    for p in (1, 2):
                        try:
                            rec_url = f"https://api.themoviedb.org/3/movie/{mid}/{endpoint}?api_key={api_key}&language=en-US&page={p}"
                            rec_data = _http_get(rec_url)
                            for item in rec_data.get("results", []):
                                cid = item.get("id")
                                if cid and cid not in seen_ids:
                                    seen_ids.add(cid)
                                    candidates_raw.append(item)
                        except Exception:
                            pass

                # If specific industry requested or if candidates are sparse, discover in that industry with movie's genres
                if industry_norm != "all":
                    more_ind = _discover_candidates_for_industry(
                        industry_norm,
                        genre_ids=target_genre_ids or movie_genre_ids,
                        sort_mode="popularity.desc",
                        vote_gte=10,
                        pages=(1, 2),
                    )
                    for item in more_ind:
                        cid = item.get("id")
                        if cid and cid not in seen_ids:
                            seen_ids.add(cid)
                            candidates_raw.append(item)
                elif vibes:
                    # Also discover with target vibes across industries
                    more_vibe = _multi_industry_pool(genre_ids=target_genre_ids)
                    for item in more_vibe:
                        cid = item.get("id")
                        if cid and cid not in seen_ids:
                            seen_ids.add(cid)
                            candidates_raw.append(item)

            if tmdb_movie and candidates_raw:
                scored: list[tuple[float, dict[str, Any]]] = []
                for item in candidates_raw:
                    cid = item.get("id")
                    if cid == tmdb_movie.get("tmdb_id"):
                        continue
                    if industry_norm != "all" and not matches_industry(item, industry_norm):
                        continue

                    norm = _normalize_tmdb_item(item, today_dt, category="recommendation")
                    if not norm or not _is_released(norm):
                        continue

                    item_gids = set(item.get("genre_ids") or [])
                    vibe_overlap = len(item_gids & target_genre_ids) if target_genre_ids else 0
                    movie_genre_overlap = len(item_gids & movie_genre_ids) if movie_genre_ids else 0
                    vote_avg = float(item.get("vote_average") or 0.0)
                    pop = float(item.get("popularity") or 0.0)
                    year = norm.get("year") or 2000

                    # Composite scoring
                    score = (
                        (vibe_overlap * 3.5)
                        + (movie_genre_overlap * 2.5)
                        + (vote_avg * 1.5)
                        + (min(pop, 100) * 0.02)
                    )
                    if year >= 2018:
                        score += 1.0

                    # Human-friendly explanation
                    matched_vibes = [v for v in vibes if any(gid in target_genre_ids for gid in item_gids)]
                    if matched_vibes and industry_norm != "all":
                        norm["explanation"] = (
                            f"Shares themes with {tmdb_movie['title']} · Curated for your {', '.join(matched_vibes[:2])} vibe in {industry_label}."
                        )
                    elif industry_norm != "all":
                        norm["explanation"] = (
                            f"Recommended for fans of {tmdb_movie['title']} in {industry_label} (Rating: ★ {norm.get('rating', 'N/A')})."
                        )
                    elif matched_vibes:
                        norm["explanation"] = (
                            f"Shares themes with {tmdb_movie['title']} · Matches your {', '.join(matched_vibes[:2])} vibe."
                        )
                    else:
                        norm["explanation"] = (
                            f"Shares narrative themes and creative DNA with {tmdb_movie['title']} (Rating: ★ {norm.get('rating', 'N/A')})."
                        )

                    norm["match_percent"] = min(99, max(60, int(score * 7.5)))
                    norm["similarity_percent"] = norm["match_percent"]
                    norm["similarity"] = round(norm["similarity_percent"] / 100.0, 3)
                    scored.append((score, norm))

                scored.sort(key=lambda x: -x[0])
                if scored:
                    res_tuple = (tmdb_movie, [m for _, m in scored[:limit]], False)
                    _CACHE[cache_key] = (now, res_tuple)
                    return res_tuple

            # If TMDB search failed for title, check local catalogue
            if engine is not None:
                local_sel, local_recs, not_found_local = engine.recommend_combined(
                    title=title_clean, vibes=vibes, industry=industry_norm, limit=limit
                )
                if not not_found_local and local_sel:
                    res_tuple = (local_sel, local_recs, False)
                    _CACHE[cache_key] = (now, res_tuple)
                    return res_tuple

            # Title not found anywhere: Fallback gracefully to vibes and/or industry
            if vibes or industry_norm != "all":
                _, fallback_recs, _ = recommend_tmdb_movies(
                    api_key, title="", vibes=vibes, industry=industry_norm, limit=limit, engine=engine
                )
                res_tuple = (None, fallback_recs, True)
                _CACHE[cache_key] = (now, res_tuple)
                return res_tuple

            # Title was the only input and was not found
            res_tuple = (None, [], True)
            _CACHE[cache_key] = (now, res_tuple)
            return res_tuple

        # ──────────────────────────────────────────────────────────────────────
        # SCENARIO 2: No Title, Vibes Provided (Section A, optional Section C)
        # ──────────────────────────────────────────────────────────────────────
        if vibes:
            candidates_raw: list[dict[str, Any]] = []
            seen_ids: set[int] = set()

            if industry_norm != "all":
                candidates_raw = _discover_candidates_for_industry(
                    industry_norm,
                    genre_ids=target_genre_ids,
                    sort_mode="popularity.desc",
                    vote_gte=10,
                    pages=(1, 2),
                )
                # Also include top rated in this industry
                vote_candidates = _discover_candidates_for_industry(
                    industry_norm,
                    genre_ids=target_genre_ids,
                    sort_mode="vote_average.desc",
                    vote_gte=10,
                    pages=(1,),
                )
                candidates_raw.extend(vote_candidates)
            else:
                candidates_raw = _multi_industry_pool(genre_ids=target_genre_ids)

            scored: list[tuple[float, dict[str, Any]]] = []
            for item in candidates_raw:
                cid = item.get("id")
                if not cid or cid in seen_ids:
                    continue
                if industry_norm != "all" and not matches_industry(item, industry_norm):
                    continue

                norm = _normalize_tmdb_item(item, today_dt, category="vibe")
                if not norm or not _is_released(norm):
                    continue
                seen_ids.add(cid)

                item_gids = set(item.get("genre_ids") or [])
                overlap_count = len(item_gids & target_genre_ids)
                vote_avg = float(item.get("vote_average") or 0.0)
                year = norm.get("year") or 2000

                score = (overlap_count * 3.5) + (vote_avg * 1.5)
                if year >= 2020:
                    score += 1.0

                matched = [v for v in vibes if any(gid in target_genre_ids for gid in item_gids)]
                vibe_label = " & ".join(matched[:2]) if matched else " & ".join(vibes[:2])
                if industry_norm != "all":
                    norm["explanation"] = f"Curated match for your {vibe_label} vibe in {industry_label} (Rating: ★ {norm.get('rating', 'N/A')})."
                else:
                    norm["explanation"] = f"Curated match for your {vibe_label} vibe across global cinema (Rating: ★ {norm.get('rating', 'N/A')})."

                norm["match_percent"] = min(99, max(60, int(score * 8)))
                norm["similarity_percent"] = norm["match_percent"]
                norm["similarity"] = round(norm["similarity_percent"] / 100.0, 3)
                scored.append((score, norm))

            scored.sort(key=lambda x: -x[0])
            if scored:
                res_tuple = (None, [m for _, m in scored[:limit]], False)
                _CACHE[cache_key] = (now, res_tuple)
                return res_tuple

            return _fallback_local()

        # ──────────────────────────────────────────────────────────────────────
        # SCENARIO 3: Industry Only (No Title, No Vibes)
        # ──────────────────────────────────────────────────────────────────────
        if industry_norm != "all":
            candidates_raw = _discover_candidates_for_industry(
                industry_norm,
                genre_ids=None,
                sort_mode="popularity.desc",
                vote_gte=15,
                pages=(1, 2),
            )
            vote_candidates = _discover_candidates_for_industry(
                industry_norm,
                genre_ids=None,
                sort_mode="vote_average.desc",
                vote_gte=15,
                pages=(1,),
            )
            candidates_raw.extend(vote_candidates)

            scored = []
            seen_ids = set()
            for item in candidates_raw:
                cid = item.get("id")
                if not cid or cid in seen_ids:
                    continue
                if not matches_industry(item, industry_norm):
                    continue

                norm = _normalize_tmdb_item(item, today_dt, category="industry")
                if not norm or not _is_released(norm):
                    continue
                seen_ids.add(cid)

                vote_avg = float(item.get("vote_average") or 0.0)
                pop = float(item.get("popularity") or 0.0)
                score = (vote_avg * 2.0) + (min(pop, 100) * 0.03)

                norm["explanation"] = f"Top acclaimed selection from {industry_label} (Rating: ★ {norm.get('rating', 'N/A')})."
                norm["match_percent"] = min(99, max(65, int(score * 5)))
                norm["similarity_percent"] = norm["match_percent"]
                norm["similarity"] = round(norm["similarity_percent"] / 100.0, 3)
                scored.append((score, norm))

            scored.sort(key=lambda x: -x[0])
            if scored:
                res_tuple = (None, [m for _, m in scored[:limit]], False)
                _CACHE[cache_key] = (now, res_tuple)
                return res_tuple

            return _fallback_local()

        # ──────────────────────────────────────────────────────────────────────
        # SCENARIO 4: None (No Title, No Vibes, All Industries)
        # ──────────────────────────────────────────────────────────────────────
        candidates_raw = _multi_industry_pool(genre_ids=None)
        scored = []
        seen_ids = set()
        for item in candidates_raw:
            cid = item.get("id")
            if not cid or cid in seen_ids:
                continue
            norm = _normalize_tmdb_item(item, today_dt, category="general")
            if not norm or not _is_released(norm):
                continue
            seen_ids.add(cid)

            vote_avg = float(item.get("vote_average") or 0.0)
            pop = float(item.get("popularity") or 0.0)
            score = (vote_avg * 2.0) + (min(pop, 100) * 0.03)

            norm["explanation"] = f"Critically acclaimed film from global cinema (Rating: ★ {norm.get('rating', 'N/A')})."
            norm["match_percent"] = min(98, max(70, int(score * 5)))
            norm["similarity_percent"] = norm["match_percent"]
            norm["similarity"] = round(norm["similarity_percent"] / 100.0, 3)
            scored.append((score, norm))

        scored.sort(key=lambda x: -x[0])
        if scored:
            res_tuple = (None, [m for _, m in scored[:limit]], False)
            _CACHE[cache_key] = (now, res_tuple)
            return res_tuple

        return _fallback_local()

    except Exception:
        return _fallback_local()
