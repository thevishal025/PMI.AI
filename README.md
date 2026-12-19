# PMI.AI — Personalized Movie Intelligence

A modern, cinematic movie discovery and recommendation web application built with **Flask, Python, Pandas, scikit-learn, HTML5, CSS3, and Vanilla JavaScript**.

PMI.AI provides content-based movie recommendations using TF-IDF vectorization and cosine similarity, alongside live theatrical and streaming releases via The Movie Database (TMDB) API.

---

## Features

- **Personalized Recommendations (AI Movie Picker):** Content-based recommendation model using TF-IDF and cosine similarity with customizable vibe and genre preference weighting.
- **Discover:** Filter movies by search term, genre, release year, status (All, In Theaters/Released, Upcoming), and sorting options (Newest, Highest Rated, Most Popular, Title).
- **Latest Movies:** Live feed of recently released films with direct metadata.
- **Upcoming Movies:** Real-time countdowns and release dates for upcoming theatrical releases.
- **Movie Details Modal:** Detailed synopses, cast, director, runtime, genres, and ratings.
- **Offline / Local Fallback:** Self-contained 36-movie local starter catalogue with custom SVG posters and full offline functionality when no internet or API key is present.
- **Watchlist:** Client-side watchlist persisted across sessions via browser `localStorage`.

---

## Project Structure

```text
personalized-movie-intelligence/
├── app.py                  # Flask application factory, routing, and API endpoints
├── recommender.py          # TF-IDF engine, similarity ranking, and dataset normalization
├── tmdb.py                 # TMDB API integration, live discovery, and caching
├── requirements.txt        # Python package dependencies
├── Procfile                # Gunicorn deployment configuration (Render/Heroku)
├── runtime.txt             # Pinned Python version for deployment
├── .env.example            # Example configuration template with placeholders
├── .gitignore              # Git ignore rules for virtualenvs, caches, and secrets
├── README.md               # Project documentation and setup guide
├── data/
│   └── movies.csv          # Starter catalogue with movie metadata
├── public/
│   └── static/
│       ├── css/
│       │   └── style.css       # Responsive dark-theme cinematic styles
│       ├── js/
│       │   └── main.js         # Frontend application logic, DOM binding, and API client
│       └── images/
│           ├── hero-cosmos.svg # Hero header graphic
│           └── posters/        # Local SVG artwork fallbacks for catalogue movies
├── templates/
│   └── index.html          # Single-page application HTML template
└── tests/
    ├── test_app.py         # Integration tests for routes, TMDB, and endpoints
    └── test_recommender.py # Unit tests for the recommendation engine
```

---

## Getting Started

### 1. Create a Virtual Environment

Open a terminal or PowerShell in the `personalized-movie-intelligence` directory:

**Windows (PowerShell):**
```powershell
python -m venv .venv
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

**macOS / Linux:**
```bash
python3 -m venv .venv
source .venv/bin/activate
```

---

### 2. Install Dependencies

Install the required packages using `pip`:

```powershell
pip install -r requirements.txt
```

---

### 3. Configure Environment Variables

Create a `.env` file in the project root by copying the template:

**Windows (PowerShell):**
```powershell
Copy-Item .env.example .env
```

**macOS / Linux:**
```bash
cp .env.example .env
```

Edit `.env` to customize your configuration:

```ini
FLASK_DEBUG=1
PORT=5000
MOVIES_CSV=data/movies.csv

# Optional: Add your TMDB API key for live movies, posters, and upcoming releases
# Get a free key at https://www.themoviedb.org/settings/api
TMDB_API_KEY=your_tmdb_api_key_here
```

> **Note:** The application will work completely offline using the bundled `data/movies.csv` even without a `TMDB_API_KEY`. Providing a key enriches the app with live movie discovery, posters, and upcoming releases.

---

### 4. Run the Application

Start the Flask development server:

```powershell
python app.py
```

Open your browser and navigate to:
**[http://127.0.0.1:5000](http://127.0.0.1:5000)**

Press `Ctrl+C` in your terminal to stop the server.

---

### 5. Run the Test Suite

Run the automated test suite with `pytest`:

```powershell
pytest
```

To run with verbose output:
```powershell
pytest -v
```

All 13 integration and unit tests will execute to verify routes, API contracts, filtering, date boundaries, and recommendation scoring.

---

### 6. Deployment Guide

The project is pre-configured for one-click deployment on platforms like **Render**, **Heroku**, or **Railway**.

#### Configuration Files Included:
- **`Procfile`**: Specifies the production WSGI command:
  ```text
  web: gunicorn app:app --bind 0.0.0.0:$PORT
  ```
- **`runtime.txt`**: Specifies the Python version:
  ```text
  python-3.12.11
  ```

#### Deploying to Render:
1. Push your code to a GitHub repository (ensure `.env` is **not** committed).
2. Go to [Render Dashboard](https://dashboard.render.com/) and click **New > Web Service**.
3. Select your repository.
4. Set the following settings:
   - **Environment:** `Python`
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `gunicorn app:app --bind 0.0.0.0:$PORT`
5. In the **Environment Variables** section, add:
   - `TMDB_API_KEY`: *(Optional)* Your TMDB API key
   - `MOVIES_CSV`: `data/movies.csv`
6. Click **Deploy Web Service**.

---

## API Reference

| Endpoint | Method | Description |
|---|---|---|
| `/` | `GET` | Main application UI |
| `/health` | `GET` | Health check & model status |
| `/api/config` | `GET` | Non-secret client configuration |
| `/api/metadata` | `GET` | Catalogue count, genres, years, and vibes |
| `/api/catalogue` | `GET` | Paginated catalogue with `q`, `genre`, `year`, `sort` |
| `/api/discover` | `GET` | Live TMDB discovery with filters (`q`, `genre`, `year`, `status`, `sort`) |
| `/api/movies/latest` | `GET` | Live recently released movies |
| `/api/movies/upcoming`| `GET` | Scheduled upcoming theatrical releases |
| `/api/movie/<id>` | `GET` | Movie details by ID (local or TMDB) |
| `/api/recommend` | `GET` | Content-based recommendations (`title`, `vibes`, `limit`) |

---

## License

This project is open-source and intended for educational and personal use.
Live Web Link:- https://pmi-ai.vercel.app/
