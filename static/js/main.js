(() => {
  'use strict';

  const FALLBACK_POSTER = '/static/images/posters/interstellar.svg';
  const WATCHLIST_KEY   = 'pmi-ai-watchlist-v1';
  const $  = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

  // -- TMDB ----------------------------------------------------------------------
  const tmdb = {
    apiKey:    '',
    imageBase: 'https://image.tmdb.org/t/p/w500',
    cache:     {},
  };

  async function loadConfig() {
    try {
      const cfg = await api('/api/config');
      // The server intentionally exposes only non-secret configuration.
      // TMDB_API_KEY remains server-side; the live movie routes use it there.
      tmdb.imageBase = cfg.tmdb_image_base || tmdb.imageBase;
      if (cfg.has_tmdb === false) {
        console.warn('Server-side TMDB_API_KEY is not configured; live movie requests may return no data.');
      }
    } catch (error) {
      console.warn('PMI.AI optional API configuration is unavailable.', error);
    }
  }

  async function tmdbEnrich(title, year) {
    if (!tmdb.apiKey) return null;
    const key = `${title}|${year || ''}`;
    if (key in tmdb.cache) return tmdb.cache[key];
    try {
      const params = new URLSearchParams({ api_key: tmdb.apiKey, query: title, language: 'en-US', page: '1' });
      if (year) params.set('year', String(year));
      const res  = await fetch(`https://api.themoviedb.org/3/search/movie?${params}`);
      if (!res.ok) { tmdb.cache[key] = null; return null; }
      const hit = ((await res.json()).results || [])[0];
      if (!hit)   { tmdb.cache[key] = null; return null; }
      tmdb.cache[key] = {
        poster:   hit.poster_path   ? `${tmdb.imageBase}${hit.poster_path}`                   : null,
        backdrop: hit.backdrop_path ? `https://image.tmdb.org/t/p/w1280${hit.backdrop_path}` : null,
        overview: hit.overview      || null,
        rating:   hit.vote_average  ? Math.round(hit.vote_average * 10) / 10                  : null,
      };
      return tmdb.cache[key];
    } catch (_e) { tmdb.cache[key] = null; return null; }
  }

  async function enrichMoviePosters(movies) {
    await Promise.all(movies.map(async (movie) => {
      const e = await tmdbEnrich(movie.title, movie.year).catch(() => null);
      if (e && e.poster)          movie._tmdb_poster   = e.poster;
      if (e && e.overview)        movie._tmdb_overview = e.overview;
      if (e && e.rating != null)  movie._tmdb_rating   = e.rating;
    }));
  }

  // -- State ----------------------------------------------------------------------
  const state = {
    metadata:     null,
    allMovies:    [],
    visibleMovies:[],
    discoverMovies: [],
    discoverPage: 1,
    discoverTotal: 0,
    discoverTotalPages: 1,
    isLoadingDiscover: false,
    recommendedMovies: [],
    latestMovies: [],
    upcomingMovies: [],
    watchlist:    readWatchlist(),
    activeMovie:  null,
    selectedMovieForRecommendations: '',
    selectedVibes: [],
    selectedIndustry: 'all',
    filters:      { q: '', industry: 'all', genre: '', year: '', status: 'all', sort: 'recommended' },
    requestCounter: 0,
  };

  const VIBES = [
    { name: 'Sci-Fi',        icon: '🪐', desc: 'Cosmic journeys, AI & future worlds',     accent: 'linear-gradient(135deg, rgba(37,99,235,0.22), rgba(147,51,234,0.18))' },
    { name: 'Adventure',     icon: '🗺️', desc: 'Wild quests, expeditions & odysseys',    accent: 'linear-gradient(135deg, rgba(217,119,6,0.22), rgba(180,83,9,0.18))' },
    { name: 'Comedy',        icon: '🎭', desc: 'Clever satire & laugh-out-loud humor',    accent: 'linear-gradient(135deg, rgba(234,179,8,0.22), rgba(202,138,4,0.18))' },
    { name: 'Drama',         icon: '🎬', desc: 'Deep human dilemmas & powerful stories',   accent: 'linear-gradient(135deg, rgba(168,85,247,0.22), rgba(126,34,206,0.18))' },
    { name: 'Action',        icon: '⚡', desc: 'High-octane fights, stunts & adrenaline', accent: 'linear-gradient(135deg, rgba(239,68,68,0.22), rgba(245,158,11,0.18))' },
    { name: 'Thriller',      icon: '🔍', desc: 'Nail-biting suspense & high tension',     accent: 'linear-gradient(135deg, rgba(220,38,38,0.22), rgba(79,70,229,0.18))' },
    { name: 'Mystery',       icon: '🔮', desc: 'Enigmas, puzzle clues & major twists',    accent: 'linear-gradient(135deg, rgba(99,102,241,0.22), rgba(139,92,246,0.18))' },
    { name: 'Romance',       icon: '💖', desc: 'Tender chemistry, passion & devotion',    accent: 'linear-gradient(135deg, rgba(236,72,153,0.22), rgba(244,63,94,0.18))' },
    { name: 'Fantasy',       icon: '🦄', desc: 'Mythical realms, magic & wonders',        accent: 'linear-gradient(135deg, rgba(168,85,247,0.22), rgba(59,130,246,0.18))' },
    { name: 'Horror',        icon: '👁️', desc: 'Supernatural dread & chilling frights',   accent: 'linear-gradient(135deg, rgba(153,27,27,0.25), rgba(0,0,0,0.5))' },
    { name: 'Crime',         icon: '⚖️', desc: 'Underworld syndicates, heists & noir',    accent: 'linear-gradient(135deg, rgba(100,116,139,0.25), rgba(30,41,59,0.4))' },
    { name: 'Animation',     icon: '🎨', desc: 'Visual artistry & imaginative worlds',    accent: 'linear-gradient(135deg, rgba(14,165,233,0.22), rgba(168,85,247,0.18))' },
    { name: 'Family',        icon: '🎪', desc: 'Wholesome charm for all generations',     accent: 'linear-gradient(135deg, rgba(16,185,129,0.22), rgba(245,158,11,0.18))' },
    { name: 'Emotional',     icon: '💧', desc: 'Poignant, heartfelt & bittersweet tears', accent: 'linear-gradient(135deg, rgba(56,189,248,0.22), rgba(129,140,248,0.18))' },
    { name: 'Mind-Bending',  icon: '🌀', desc: 'Reality shifts & philosophical twists',   accent: 'linear-gradient(135deg, rgba(192,132,252,0.25), rgba(79,70,229,0.22))' },
    { name: 'Feel-Good',     icon: '✨', desc: 'Warm comfort, optimism & joyous energy',  accent: 'linear-gradient(135deg, rgba(250,204,21,0.25), rgba(249,115,22,0.18))' },
    { name: 'Dark & Intense', icon: '🌑', desc: 'Gritty realism, raw edge & tension',     accent: 'linear-gradient(135deg, rgba(71,85,105,0.3), rgba(15,23,42,0.5))' },
    { name: 'Inspiring',     icon: '🌟', desc: 'Human triumph, courage & rising above',   accent: 'linear-gradient(135deg, rgba(251,191,36,0.25), rgba(234,88,12,0.18))' },
  ];
  const MAX_VIBES = 5;

  const RECOMMEND_INDUSTRIES = [
    { id: 'all',          name: 'All Industries',            icon: '🌐', tag: 'Global Cinema' },
    { id: 'hollywood',    name: 'Hollywood / International', icon: '🎬', tag: 'English & Global' },
    { id: 'bollywood',    name: 'Bollywood / Hindi',         icon: '🪷', tag: 'Hindi Cinema' },
    { id: 'tollywood',    name: 'Telugu',                    icon: '🏹', tag: 'Tollywood' },
    { id: 'kollywood',    name: 'Tamil',                     icon: '🐅', tag: 'Kollywood' },
    { id: 'mollywood',    name: 'Malayalam',                 icon: '🌊', tag: 'Mollywood' },
    { id: 'sandalwood',   name: 'Kannada',                   icon: '👑', tag: 'Sandalwood' },
    { id: 'marathi',      name: 'Marathi',                   icon: '🚩', tag: 'Marathi Cinema' },
    { id: 'bengali',      name: 'Bengali',                   icon: '📖', tag: 'Bengali Cinema' },
    { id: 'punjabi',      name: 'Punjabi',                   icon: '🥁', tag: 'Punjabi Cinema' },
    { id: 'other_indian', name: 'Other Indian Cinema',       icon: '✨', tag: 'Regional India' },
  ];

  // -- Utilities ------------------------------------------------------------------
  function escapeHTML(value) {
    return String(value ?? '').replace(/[&<>"']/g, (c) =>
      ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
  }

  function safePoster(movie) {
    if (movie._tmdb_poster) return movie._tmdb_poster;
    const v = String(movie.poster_path || '').trim();
    if (v.startsWith('/static/') || /^https:\/\//i.test(v)) return v;
    return FALLBACK_POSTER;
  }

  function prettyGenres(raw, limit = 3) {
    return String(raw || '').split(/[,;|/]/).map(s => s.trim()).filter(Boolean)
      .slice(0, limit).join('  ·  ') || 'Genre not listed';
  }

  function movieIsSaved(movieId) {
    return state.watchlist.some(m => String(m.movieId) === String(movieId));
  }

  function readWatchlist() {
    try {
      const p = JSON.parse(localStorage.getItem(WATCHLIST_KEY) || '[]');
      return Array.isArray(p) ? p.filter(m => m && m.movieId && m.title) : [];
    } catch (_e) { return []; }
  }

  function persistWatchlist() {
    try { localStorage.setItem(WATCHLIST_KEY, JSON.stringify(state.watchlist)); }
    catch (_e) { toast('Could not save watchlist.', 'error'); }
    updateWatchlistCounters();
  }

  function updateWatchlistCounters() {
    const n = state.watchlist.length;
    $('#watchlist-count').textContent         = String(n);
    $('#watchlist-section-count').textContent = String(n);
  }

  async function api(path, options = {}) {
    let response;
    try { response = await fetch(path, { headers: { Accept: 'application/json' }, ...options }); }
    catch (_e) { throw new Error('Cannot reach the PMI.AI server. Make sure Flask is running.'); }
    if (!(response.headers.get('content-type') || '').includes('application/json'))
      throw new Error('Unexpected server response. Restart Flask and try again.');
    const payload = await response.json();
    if (!response.ok || payload.success === false)
      throw new Error(payload.error || `Request failed (${response.status}).`);
    return payload;
  }

  function toast(message, type = 'success') {
    const region = $('#toast-region');
    if (!region) return;
    const el = document.createElement('div');
    el.className   = `toast ${type}`;
    el.textContent = message;
    region.appendChild(el);
    window.setTimeout(() => el.remove(), 3400);
  }

  // -- Card rendering -------------------------------------------------------------
  function renderMovieCard(movie, options = {}) {
    const id      = escapeHTML(movie.movieId);
    const title   = escapeHTML(movie.title);
    const poster  = escapeHTML(safePoster(movie));
    const saved   = movieIsSaved(movie.movieId);
    const year    = movie.year ? escapeHTML(movie.year) : 'Year n/a';
    const genre   = escapeHTML(prettyGenres(movie.genres, 2));
    const overview= escapeHTML(movie._tmdb_overview || movie.overview || 'No overview available.');
    const scoreVal= movie.match_percent !== undefined ? movie.match_percent : movie.similarity_percent;
    const score   = Number.isFinite(Number(scoreVal))
      ? `<span class="match-ribbon">${Math.round(Number(scoreVal))}% match</span>` : '';
    const reason  = options.recommendation && movie.explanation
      ? `<p class="card-reason">${escapeHTML(movie.explanation)}</p>` : '';

    const ratingNum = movie.rating !== '' && movie.rating != null ? Number(movie.rating) : null;
    const ratingBadge = ratingNum && ratingNum > 0
      ? `<span class="rating-ribbon">&#9733; ${ratingNum.toFixed(1)}</span>` : '';
    const isUpcoming = options.upcoming || movie.category === 'upcoming' || (Boolean(movie.countdown_label) && Number(movie.days_until_release) > 0);
    const countdownBadge = isUpcoming && movie.countdown_label
      ? `<span class="countdown-ribbon">${escapeHTML(movie.countdown_label || 'Coming Soon')}</span>` : '';

    const displayBadge = score || countdownBadge || ratingBadge;
    const dateOrYear   = escapeHTML(movie.formatted_date || movie.release_date || year);

    return `<article class="movie-card ${isUpcoming ? 'upcoming-card' : ''}">
      <div class="movie-poster-shell">
        <img class="movie-poster" src="${poster}" data-fallback="${FALLBACK_POSTER}" alt="Artwork for ${title}" loading="lazy">
        <div class="poster-overlay"></div>
        <div class="poster-topline">
          ${displayBadge}
          <span class="poster-year">${dateOrYear}</span>
          <button class="watch-toggle ${saved ? 'saved' : ''}" type="button" data-action="watch" data-id="${id}" aria-label="${saved ? 'Remove' : 'Add'} ${title} ${saved ? 'from' : 'to'} watchlist" aria-pressed="${saved}">${saved ? '&#10003;' : '+'}</button>
        </div>
        <div class="card-overlay-info"><div class="card-genre-label">${genre}</div><h3>${title}</h3><p>${overview}</p></div>
      </div>
      <div class="card-btn-bar">
        <button class="card-btn card-btn-similar" type="button" data-action="similar" data-id="${id}" data-title="${title}" aria-label="Find movies similar to ${title}">Similar</button>
        <button class="card-btn card-btn-details" type="button" data-action="details" data-id="${id}" aria-label="View details for ${title}">Details</button>
      </div>
      ${reason}
    </article>`;
  }

  function renderCards(container, movies, options = {}) {
    if (!container) return;
    container.innerHTML = movies.length ? movies.map(m => renderMovieCard(m, options)).join('') : '';
  }

  // -- Section renders ------------------------------------------------------------
  function renderDiscover() {
    renderCards($('#movie-grid'), state.discoverMovies);
    const count = state.discoverMovies.length;
    const total = state.discoverTotal || count;
    const totalFormatted = total.toLocaleString();

    $('#discover-empty').hidden = count !== 0;
    const catalogueCount = $('#catalogue-count');
    if (!catalogueCount) throw new Error('Required page element #catalogue-count is missing.');
    catalogueCount.textContent = totalFormatted;

    let statusLabel = '';
    if (state.filters.status === 'upcoming') statusLabel = '  ·  Upcoming';
    else if (state.filters.status === 'released') statusLabel = '  ·  Released';

    let industryLabel = '';
    const indEl = $('#industry-filter');
    if (indEl && indEl.value && indEl.value !== 'all') {
      const opt = indEl.options[indEl.selectedIndex];
      industryLabel = `  ·  ${opt ? opt.text : indEl.value}`;
    }

    $('#active-filter-line').textContent =
      `Showing ${count} of ${totalFormatted} ${total === 1 ? 'film' : 'films'}` +
      (state.filters.q     ? ` for "${state.filters.q}"`  : '') +
      industryLabel +
      (state.filters.genre ? `  ·  ${state.filters.genre}` : '') +
      (state.filters.year  ? `  ·  ${state.filters.year}`  : '') +
      statusLabel + '.';

    $('#catalogue-status').textContent = `Showing ${count} of ${totalFormatted} titles`;

    const hasMore = state.discoverPage < state.discoverTotalPages && count > 0;
    const loadMoreBtn = $('#load-more');
    if (loadMoreBtn) {
      loadMoreBtn.hidden = !hasMore;
    }
  }
  const renderCatalogue = renderDiscover;

  function renderWatchlist() {
    const grid  = $('#watchlist-grid');
    const empty = $('#watchlist-empty');
    if (!grid) return;
    empty.hidden = state.watchlist.length > 0;
    grid.hidden  = state.watchlist.length === 0;
    renderCards(grid, state.watchlist);
    updateWatchlistCounters();
  }

  function renderRecommendationResults(result = {}) {
    const wrapper = $('#recommendation-results-wrap');
    if (!state.recommendedMovies.length) { wrapper.hidden = true; return; }
    wrapper.hidden = false;

    const title = state.selectedMovieForRecommendations;
    const vibes = state.selectedVibes || [];
    const industry = state.selectedIndustry || result.industry || 'all';
    const indObj = RECOMMEND_INDUSTRIES.find(i => i.id === industry);
    const industryLabel = (indObj && indObj.id !== 'all') ? indObj.name : '';
    const fallbackNotice = $('#vibe-fallback-notice');

    if (result.movie_not_found && result.searched_title) {
      if (fallbackNotice) {
        fallbackNotice.hidden = false;
        let note = `We could not find <strong>"${escapeHTML(result.searched_title)}"</strong> in the database`;
        if (vibes.length && industryLabel) {
          note += `, but here are curated matches for your <strong>${escapeHTML(vibes.join(' & '))}</strong> vibe in <strong>${escapeHTML(industryLabel)}</strong>.`;
        } else if (vibes.length) {
          note += `, but here are curated matches for your <strong>${escapeHTML(vibes.join(' & '))}</strong> vibe across cinema.`;
        } else if (industryLabel) {
          note += `, but here are top recommendations from <strong>${escapeHTML(industryLabel)}</strong>.`;
        } else {
          note += `. Here are popular recommendations across cinema.`;
        }
        fallbackNotice.innerHTML = note;
      }
    } else {
      if (fallbackNotice) fallbackNotice.hidden = true;
    }

    if (title && vibes.length && industryLabel) {
      $('#results-title').innerHTML = `Because you loved <span>${escapeHTML(title)}</span>`;
      $('#results-subtitle').textContent =
        `Top picks from ${industryLabel}, fine-tuned for your ${vibes.join(', ')} vibe.`;
    } else if (title && vibes.length) {
      $('#results-title').innerHTML = `Because you loved <span>${escapeHTML(title)}</span>`;
      $('#results-subtitle').textContent =
        `Ranked by content similarity and fine-tuned for your ${vibes.join(', ')} vibe.`;
    } else if (title && industryLabel) {
      $('#results-title').innerHTML = `Because you loved <span>${escapeHTML(title)}</span>`;
      $('#results-subtitle').textContent =
        `Similar films discovered from ${industryLabel}.`;
    } else if (title) {
      $('#results-title').innerHTML = `Because you loved <span>${escapeHTML(title)}</span>`;
      $('#results-subtitle').textContent =
        `Ranked by storyline, genre, and creative style similarity across all industries.`;
    } else if (vibes.length && industryLabel) {
      $('#results-title').innerHTML = `Curated for your <span>${escapeHTML(vibes.join(' & '))}</span> vibe`;
      $('#results-subtitle').textContent =
        `Top recommendations from ${industryLabel} matching your mood profile.`;
    } else if (vibes.length) {
      $('#results-title').innerHTML = `Curated for your <span>${escapeHTML(vibes.join(' & '))}</span> vibe`;
      $('#results-subtitle').textContent =
        `Personalized recommendations matching your ${vibes.join(', ')} mood profile.`;
    } else if (industryLabel) {
      $('#results-title').innerHTML = `Top Picks from <span>${escapeHTML(industryLabel)}</span>`;
      $('#results-subtitle').textContent =
        `Highest-rated and popular cinema selections from ${industryLabel}.`;
    } else {
      $('#results-title').innerHTML = `Your <span>Personalized</span> Matches`;
      $('#results-subtitle').textContent =
        `Top-rated and trending movies across all cinema industries.`;
    }

    renderCards($('#recommendation-grid'), state.recommendedMovies, { recommendation: true });
  }

  function renderLatestMovies() {
    const carousel = $('#latest-carousel');
    const empty    = $('#latest-empty');
    if (!carousel) return;
    if (!state.latestMovies.length) {
      if (empty) empty.hidden = false;
      carousel.innerHTML = '';
    } else {
      if (empty) empty.hidden = true;
      renderCards(carousel, state.latestMovies, { latest: true });
    }
  }

  function renderUpcomingMovies() {
    const carousel = $('#upcoming-carousel');
    const empty    = $('#upcoming-empty');
    if (!carousel) return;
    if (!state.upcomingMovies.length) {
      if (empty) empty.hidden = false;
      carousel.innerHTML = '';
    } else {
      if (empty) empty.hidden = true;
      renderCards(carousel, state.upcomingMovies, { upcoming: true });
    }
  }

  async function loadLatestMovies(forceRefresh = false) {
    const carousel = $('#latest-carousel');
    const empty    = $('#latest-empty');
    const btn      = $('#refresh-latest');
    if (btn) btn.classList.add('spinning');
    if (empty) empty.hidden = true;
    if (!state.latestMovies.length || forceRefresh) {
      if (carousel) carousel.innerHTML = Array(6).fill('<div class="movie-skeleton carousel-skeleton"></div>').join('');
    }

    try {
      const res = await api(`/api/movies/latest?region=IN&language=en-US${forceRefresh ? '&refresh=1' : ''}`);
      state.latestMovies = Array.isArray(res.data) ? res.data : [];
      renderLatestMovies();
      if (forceRefresh) toast('Refreshed latest releases from TMDB.');
    } catch (err) {
      console.error('Latest movies could not be loaded.', err);
      // Direct client fallback to TMDB API if key is present
      if (tmdb.apiKey) {
        try {
          const directRes = await fetch(`https://api.themoviedb.org/3/movie/now_playing?api_key=${tmdb.apiKey}&region=IN&language=en-US&page=1`);
          if (directRes.ok) {
            const data = await directRes.json();
            const todayStr = new Date().toISOString().slice(0, 10);
            state.latestMovies = (data.results || [])
              .filter(m => m.release_date && m.release_date <= todayStr)
              .map(m => ({
                movieId: `tmdb-${m.id}`,
                tmdb_id: m.id,
                title: m.title,
                year: m.release_date ? parseInt(m.release_date.slice(0, 4), 10) : '',
                release_date: m.release_date,
                formatted_date: m.release_date,
                genres: '',
                overview: m.overview || '',
                rating: m.vote_average ? Math.round(m.vote_average * 10) / 10 : '',
                poster_path: m.poster_path ? `${tmdb.imageBase}${m.poster_path}` : FALLBACK_POSTER,
                backdrop_path: m.backdrop_path ? `https://image.tmdb.org/t/p/w1280${m.backdrop_path}` : null,
                category: 'latest',
              }));
            renderLatestMovies();
            return;
          }
        } catch (_fbErr) {}
      }
      if (carousel) carousel.innerHTML = '';
      if (empty) {
        empty.hidden = false;
        const p = empty.querySelector('p');
        if (p) p.textContent = err.message || 'Could not load recent releases.';
      }
    } finally {
      if (btn) btn.classList.remove('spinning');
    }
  }

  async function loadUpcomingMovies(forceRefresh = false) {
    const carousel = $('#upcoming-carousel');
    const empty    = $('#upcoming-empty');
    const btn      = $('#refresh-upcoming');
    if (btn) btn.classList.add('spinning');
    if (empty) empty.hidden = true;
    if (!state.upcomingMovies.length || forceRefresh) {
      if (carousel) carousel.innerHTML = Array(6).fill('<div class="movie-skeleton carousel-skeleton"></div>').join('');
    }

    try {
      const res = await api(`/api/movies/upcoming?region=IN&language=en-US${forceRefresh ? '&refresh=1' : ''}`);
      state.upcomingMovies = Array.isArray(res.data) ? res.data : [];
      renderUpcomingMovies();
      if (forceRefresh) toast('Refreshed upcoming premieres from TMDB.');
    } catch (err) {
      console.error('Upcoming movies could not be loaded.', err);
      if (carousel) carousel.innerHTML = '';
      if (empty) {
        empty.hidden = false;
        const p = empty.querySelector('p');
        if (p) p.textContent = err.message || 'Could not load upcoming movies.';
      }
    } finally {
      if (btn) btn.classList.remove('spinning');
    }
  }

  // -- Data loading ---------------------------------------------------------------
  async function loadInitialData() {
    // These live sections do not depend on catalogue metadata. Start them first
    // so a catalogue or Discover failure cannot prevent either carousel loading.
    const latestTask = loadLatestMovies().catch(error => {
      console.error('Latest movies initialization failed.', error);
    });
    const upcomingTask = loadUpcomingMovies().catch(error => {
      console.error('Upcoming movies initialization failed.', error);
    });

    const [configResult, metadataResult, catalogueResult] = await Promise.allSettled([
      loadConfig(),
      api('/api/metadata'),
      api('/api/catalogue?page=1&per_page=100&sort=title'),
    ]);

    if (configResult.status === 'rejected') {
      console.warn('PMI.AI configuration could not be loaded.', configResult.reason);
    }
    state.metadata = metadataResult.status === 'fulfilled' && metadataResult.value.data
      ? metadataResult.value.data : null;
    state.allMovies = catalogueResult.status === 'fulfilled' && Array.isArray(catalogueResult.value.data)
      ? catalogueResult.value.data : [];

    if (metadataResult.status === 'rejected') {
      console.error('Catalogue metadata could not be loaded.', metadataResult.reason);
    }
    if (catalogueResult.status === 'rejected') {
      console.error('The local catalogue could not be loaded.', catalogueResult.reason);
    }

    const countElement = $('#catalogue-count');
    if (countElement) {
      const count = state.metadata?.catalogue_count ?? state.allMovies.length;
      countElement.textContent = catalogueResult.status === 'fulfilled' ? String(count) : 'Unavailable';
    } else {
      console.error(new Error('Required page element #catalogue-count is missing.'));
    }

    try {
      populateFilters();
      populateMovieOptions();
      populateGenrePreferences();
      populateIndustryPreferences();
    } catch (error) {
      // A required UI contract failure is logged clearly, but does not cancel
      // the independent Live, Upcoming, or Discover requests.
      console.error('PMI.AI filter controls could not be initialized.', error);
    }

    try {
      await enrichMoviePosters(state.allMovies);
    } catch (error) {
      console.warn('Some catalogue posters could not be enriched.', error);
    }

    const featured = state.allMovies.find(m => m.title.toLowerCase() === 'interstellar') || state.allMovies[0];
    if (featured && $('#featured-poster')) setFeaturedMovie(featured);

    try {
      await fetchDiscover(false);
    } catch (error) {
      console.error('Discover movies could not be initialized.', error);
    }

    try {
      renderWatchlist();
    } catch (error) {
      console.error('The watchlist could not be initialized.', error);
    }
    const currentYear = $('#current-year');
    if (currentYear) currentYear.textContent = String(new Date().getFullYear());
    observeSections();

    await Promise.allSettled([latestTask, upcomingTask]);
  }

  function populateFilters() {
    const genreSelect = $('#genre-filter');
    const yearSelect  = $('#year-filter');

    if (genreSelect) {
      genreSelect.innerHTML = '<option value="">All genres</option>';
      (state.metadata?.genres || []).forEach(g => {
        const o = document.createElement('option');
        o.value = g;
        o.textContent = g;
        genreSelect.appendChild(o);
      });
    }

    if (yearSelect) {
      yearSelect.innerHTML = '<option value="">All Years</option>';
      const currentYear = new Date().getFullYear();
      const futureYearsCount = 2; // configurable upcoming years (e.g. 2027 and 2028 when current is 2026)
      const minYear = 1970;
      const yearsList = (state.metadata?.years && Array.isArray(state.metadata.years) && state.metadata.years.length > 0)
        ? state.metadata.years
        : Array.from({ length: (currentYear + futureYearsCount) - minYear + 1 }, (_, i) => (currentYear + futureYearsCount) - i);

      yearsList.forEach(y => {
        const o = document.createElement('option');
        o.value = String(y);
        o.textContent = String(y);
        yearSelect.appendChild(o);
      });
    }
  }

  function populateMovieOptions() {
    const movieOptions = $('#movie-options');
    if (!movieOptions) return;
    movieOptions.innerHTML = state.allMovies
      .map(m => `<option value="${escapeHTML(m.title)}"></option>`).join('');
  }

  function getSelectedVibes() {
    return $$('#preference-genres input[type="checkbox"]:checked').map(el => el.value);
  }
  const getSelectedGenres = getSelectedVibes;

  function updateVibeCounter() {
    const checked = getSelectedVibes();
    const counter = $('#vibe-counter');
    if (counter) {
      counter.textContent = `${checked.length} / ${MAX_VIBES} selected`;
    }
  }

  function populateGenrePreferences() {
    const root = $('#preference-genres');
    if (!root) return;

    root.innerHTML = VIBES.map(v => `
      <label class="vibe-card" data-vibe="${escapeHTML(v.name)}">
        <input type="checkbox" value="${escapeHTML(v.name)}" aria-label="${escapeHTML(v.name)}">
        <div class="vibe-card-inner" style="--vibe-accent: ${v.accent};">
          <div class="vibe-card-header">
            <div class="vibe-icon-plate">${v.icon}</div>
            <div class="vibe-check-badge" aria-hidden="true">✓</div>
          </div>
          <div class="vibe-card-body">
            <h4 class="vibe-card-title">${escapeHTML(v.name)}</h4>
            <p class="vibe-card-desc">${escapeHTML(v.desc)}</p>
          </div>
        </div>
      </label>
    `).join('');

    root.addEventListener('change', (e) => {
      const checkbox = e.target;
      if (!checkbox || checkbox.type !== 'checkbox') return;
      const checked = getSelectedVibes();
      if (checked.length > MAX_VIBES) {
        checkbox.checked = false;
        toast(`You can select up to ${MAX_VIBES} vibes.`, 'error');
        return;
      }
      updateVibeCounter();
    });
    updateVibeCounter();
  }

  function getSelectedIndustry() {
    const checked = $('#recommend-industry-options input[type="radio"]:checked');
    return checked ? checked.value : 'all';
  }

  function populateIndustryPreferences() {
    const root = $('#recommend-industry-options');
    if (!root) return;

    root.innerHTML = RECOMMEND_INDUSTRIES.map((ind, idx) => `
      <label class="industry-card" data-industry="${escapeHTML(ind.id)}">
        <input type="radio" name="recommend-industry" value="${escapeHTML(ind.id)}" ${idx === 0 ? 'checked' : ''}>
        <div class="industry-card-inner">
          <div class="industry-card-top">
            <span class="industry-icon">${ind.icon}</span>
            <span class="industry-radio-indicator" aria-hidden="true"></span>
          </div>
          <div class="industry-card-name">${escapeHTML(ind.name)}</div>
          <div class="industry-card-tag">${escapeHTML(ind.tag)}</div>
        </div>
      </label>
    `).join('');
  }

  // -- Video Introduction Components (Hero Video & Meet PMI.AI) -----------------
  function initBrandVideo() {
    function setupPlayer(config) {
      const video = $(config.videoSelector);
      if (!video) return;

      const playBtn      = $(config.playBtnSelector);
      const overlayPlay  = $(config.overlayPlaySelector);
      const muteBtn      = $(config.muteBtnSelector);
      const volumeSlider = $(config.volumeSliderSelector);
      const fallback     = $(config.fallbackSelector);

      // Force initial muted state for modern browser autoplay policies
      video.muted = true;
      if (volumeSlider) volumeSlider.value = '0';

      function updatePlayUi(isPlaying) {
        if (playBtn) {
          const pauseIcon = playBtn.querySelector('.icon-pause');
          const playIcon  = playBtn.querySelector('.icon-play');
          if (pauseIcon) pauseIcon.hidden = !isPlaying;
          if (playIcon)  playIcon.hidden  = isPlaying;
          playBtn.setAttribute('aria-label', isPlaying ? 'Pause video' : 'Play video');
        }
        if (overlayPlay) {
          overlayPlay.classList.toggle('playing', isPlaying);
          overlayPlay.setAttribute('aria-label', isPlaying ? 'Pause video' : 'Play video');
        }
      }

      function updateMuteUi() {
        const isMuted = video.muted || video.volume === 0;
        if (muteBtn) {
          const mutedIcon   = muteBtn.querySelector('.icon-muted');
          const unmutedIcon = muteBtn.querySelector('.icon-unmuted');
          if (mutedIcon)   mutedIcon.hidden   = !isMuted;
          if (unmutedIcon) unmutedIcon.hidden = isMuted;
          muteBtn.setAttribute('aria-label', isMuted ? 'Unmute video' : 'Mute video');
        }
        if (volumeSlider) {
          volumeSlider.value = isMuted ? '0' : String(video.volume);
        }
      }

      function togglePlayback() {
        if (video.paused) {
          video.play().then(() => updatePlayUi(true)).catch(() => updatePlayUi(false));
        } else {
          video.pause();
          updatePlayUi(false);
        }
      }

      function toggleMuting() {
        video.muted = !video.muted;
        if (!video.muted && video.volume === 0) {
          video.volume = 0.75;
        }
        updateMuteUi();
      }

      // Attempt muted autoplay
      const autoplayPromise = video.play();
      if (autoplayPromise !== undefined) {
        autoplayPromise
          .then(() => updatePlayUi(true))
          .catch(() => updatePlayUi(false));
      }

      if (playBtn)     playBtn.addEventListener('click', togglePlayback);
      if (overlayPlay) overlayPlay.addEventListener('click', togglePlayback);
      video.addEventListener('click', togglePlayback);

      if (muteBtn) muteBtn.addEventListener('click', toggleMuting);

      if (volumeSlider) {
        volumeSlider.addEventListener('input', () => {
          const val = parseFloat(volumeSlider.value);
          video.volume = val;
          video.muted = (val === 0);
          updateMuteUi();
        });
      }

      function hideFallback() {
        if (fallback) {
          fallback.hidden = true;
          fallback.style.display = 'none';
        }
      }

      function showFallback() {
        if (fallback) {
          fallback.hidden = false;
          fallback.style.display = 'flex';
        }
      }

      hideFallback();
      video.addEventListener('loadeddata', hideFallback);
      video.addEventListener('canplay', hideFallback);
      video.addEventListener('playing', hideFallback);
      video.addEventListener('play', () => {
        hideFallback();
        updatePlayUi(true);
      });
      video.addEventListener('pause', () => updatePlayUi(false));
      video.addEventListener('volumechange', updateMuteUi);
      video.addEventListener('error', () => {
        if (video.error && (video.error.code === 4 || video.error.code === 2)) {
          showFallback();
        }
      });

      updateMuteUi();
    }

    // Hero section personal introduction video
    setupPlayer({
      videoSelector: '#hero-intro-video',
      playBtnSelector: '#hero-video-play-btn',
      overlayPlaySelector: '#hero-video-overlay-play',
      muteBtnSelector: '#hero-video-mute-btn',
      volumeSliderSelector: '#hero-video-volume-slider',
      fallbackSelector: '#hero-video-fallback',
    });
  }

  // -- AI Picks Autocomplete & Refinement Enhancements ---------------------------
  function initRecommendationEnhancements() {
    const input       = $('#recommend-title');
    const dropdown    = $('#movie-autocomplete-dropdown');
    const clearBtn    = $('#movie-clear-btn');
    const toggleBtn   = $('#refinement-toggle');
    const panel       = $('#refinement-panel');

    if (toggleBtn && panel) {
      toggleBtn.addEventListener('click', () => {
        const isHidden = panel.hidden;
        panel.hidden = !isHidden;
        toggleBtn.setAttribute('aria-expanded', String(isHidden));
      });
    }

    if (input && clearBtn) {
      input.addEventListener('input', () => {
        clearBtn.hidden = !input.value.trim();
      });
      clearBtn.addEventListener('click', () => {
        input.value = '';
        clearBtn.hidden = true;
        if (dropdown) dropdown.hidden = true;
        input.focus();
      });
    }

    if (input && dropdown) {
      let activeIndex = -1;
      let lastQuery = '';

      const searchAutocomplete = debounce(async (query) => {
        const q = String(query || '').trim();
        if (q.length < 2) {
          dropdown.hidden = true;
          dropdown.innerHTML = '';
          return;
        }
        if (q === lastQuery) return;
        lastQuery = q;

        try {
          const res = await api(`/api/discover?q=${encodeURIComponent(q)}&per_page=6`);
          const items = res.data || [];
          if (!items.length) {
            dropdown.hidden = true;
            dropdown.innerHTML = '';
            return;
          }

          dropdown.innerHTML = items.map((m, idx) => {
            const posterSrc = m.poster_path || m._tmdb_poster || FALLBACK_POSTER;
            const yearStr = m.year ? `(${m.year})` : '';
            const ratingStr = m.rating != null && m.rating !== '' ? `★ ${m.rating}` : '';
            return `
              <div class="autocomplete-item" role="option" data-idx="${idx}" data-title="${escapeHTML(m.title)}">
                <img class="autocomplete-thumb" src="${escapeHTML(posterSrc)}" alt="" onerror="this.src='${FALLBACK_POSTER}'">
                <div class="autocomplete-info">
                  <div class="autocomplete-title">${escapeHTML(m.title)} ${escapeHTML(yearStr)}</div>
                  <div class="autocomplete-meta">${escapeHTML(prettyGenres(m.genres, 2))}</div>
                </div>
                ${ratingStr ? `<div class="autocomplete-rating">${escapeHTML(ratingStr)}</div>` : ''}
              </div>
            `;
          }).join('');

          dropdown.hidden = false;
          input.setAttribute('aria-expanded', 'true');
          activeIndex = -1;
        } catch (_err) {
          dropdown.hidden = true;
        }
      }, 220);

      input.addEventListener('input', (e) => {
        searchAutocomplete(e.target.value);
      });

      dropdown.addEventListener('click', (e) => {
        const item = e.target.closest('.autocomplete-item');
        if (!item) return;
        const title = item.dataset.title;
        if (title) {
          input.value = title;
          if (clearBtn) clearBtn.hidden = false;
        }
        dropdown.hidden = true;
        input.setAttribute('aria-expanded', 'false');
      });

      document.addEventListener('click', (e) => {
        if (!e.target.closest('.movie-name-section')) {
          if (dropdown) dropdown.hidden = true;
          if (input) input.setAttribute('aria-expanded', 'false');
        }
      });

      input.addEventListener('keydown', (e) => {
        if (dropdown.hidden) return;
        const items = Array.from(dropdown.querySelectorAll('.autocomplete-item'));
        if (!items.length) return;

        if (e.key === 'ArrowDown') {
          e.preventDefault();
          activeIndex = (activeIndex + 1) % items.length;
          items.forEach((it, i) => it.classList.toggle('active', i === activeIndex));
        } else if (e.key === 'ArrowUp') {
          e.preventDefault();
          activeIndex = (activeIndex - 1 + items.length) % items.length;
          items.forEach((it, i) => it.classList.toggle('active', i === activeIndex));
        } else if (e.key === 'Enter') {
          if (activeIndex >= 0 && items[activeIndex]) {
            e.preventDefault();
            input.value = items[activeIndex].dataset.title;
            if (clearBtn) clearBtn.hidden = false;
            dropdown.hidden = true;
            input.setAttribute('aria-expanded', 'false');
          }
        } else if (e.key === 'Escape') {
          dropdown.hidden = true;
          input.setAttribute('aria-expanded', 'false');
        }
      });
    }
  }

  async function setFeaturedMovie(movie) {
    if (!$('#featured-poster')) return;
    const enriched = await tmdbEnrich(movie.title, movie.year).catch(() => null);
    if ($('#featured-poster')) {
      $('#featured-poster').src = enriched?.poster || movie._tmdb_poster || FALLBACK_POSTER;
      $('#featured-poster').alt = `Artwork for ${movie.title}`;
    }
    if ($('#featured-title')) $('#featured-title').textContent = movie.title;
    if ($('#featured-meta')) {
      $('#featured-meta').innerHTML =
        `${escapeHTML(prettyGenres(movie.genres, 1).toUpperCase())}${movie.year ? ` <span>&#x2022;</span> ${escapeHTML(movie.year)}` : ''}`;
    }
    if ($('#featured-overview')) {
      $('#featured-overview').textContent =
        enriched?.overview || movie._tmdb_overview || movie.overview || 'Explore this film and discover its closest content matches.';
    }
    if ($('#featured-similar')) {
      $('#featured-similar').dataset.id    = String(movie.movieId);
      $('#featured-similar').dataset.title = movie.title;
    }
  }

  // -- Discover catalog: Live TMDB discovery & pagination ------------------------
  async function fetchDiscover(isAppend = false) {
    if (state.isLoadingDiscover) return;
    const counter = ++state.requestCounter;
    state.isLoadingDiscover = true;

    if (!isAppend) {
      state.discoverPage = 1;
      state.filters.q        = $('#search-input').value.trim();
      const statusEl         = $('#status-filter');
      state.filters.status   = statusEl ? statusEl.value : 'all';
      const indEl            = $('#industry-filter');
      state.filters.industry = indEl ? indEl.value : 'all';
      state.filters.genre    = $('#genre-filter').value;
      state.filters.year     = $('#year-filter').value;
      state.filters.sort     = $('#sort-filter').value || 'recommended';

      $('#active-filter-line').textContent = 'Exploring the catalog...';
      $('#movie-grid').innerHTML = Array(6).fill('<div class="movie-skeleton"></div>').join('');
      $('#discover-empty').hidden = true;
      const loadBtn = $('#load-more');
      if (loadBtn) loadBtn.hidden = true;
    } else {
      state.discoverPage += 1;
      const loadBtn = $('#load-more');
      if (loadBtn) {
        loadBtn.disabled = true;
        loadBtn.innerHTML = '<span class="refresh-icon spinning">↺</span> Loading more titles...';
      }
    }

    const params = new URLSearchParams({
      page: String(state.discoverPage),
      per_page: '24',
      sort: state.filters.sort || 'recommended',
      status: state.filters.status || 'all',
      industry: state.filters.industry || 'all',
    });
    if (state.filters.q)     params.set('q',     state.filters.q);
    if (state.filters.genre) params.set('genre', state.filters.genre);
    if (state.filters.year)  params.set('year',  state.filters.year);

    try {
      const result = await api(`/api/discover?${params}`);
      if (counter !== state.requestCounter && !isAppend) return;

      const newMovies = result.data || [];
      state.discoverTotal = result.pagination?.total ?? newMovies.length;
      state.discoverTotalPages = result.pagination?.pages ?? 1;

      if (!isAppend) {
        state.discoverMovies = newMovies;
      } else {
        const seen = new Set(state.discoverMovies.map(m => String(m.movieId)));
        for (const m of newMovies) {
          if (!seen.has(String(m.movieId))) {
            seen.add(String(m.movieId));
            state.discoverMovies.push(m);
          }
        }
      }

      await enrichMoviePosters(state.discoverMovies);
      renderDiscover();
    } catch (error) {
      console.error('Discover movies could not be loaded.', error);
      if (counter !== state.requestCounter && !isAppend) return;
      if (!isAppend) {
        state.discoverMovies = [];
        $('#movie-grid').innerHTML = '';
        $('#discover-empty').hidden = false;
        $('#discover-empty h3').textContent = 'Could not search the catalog';
        $('#discover-empty p').textContent  = error.message;
        $('#catalogue-count').textContent   = '0';
        $('#catalogue-status').textContent  = '0 titles';
        $('#active-filter-line').textContent= 'No matching titles found.';
        const loadBtn = $('#load-more');
        if (loadBtn) loadBtn.hidden = true;
      } else {
        state.discoverPage -= 1;
      }
      toast(error.message, 'error');
    } finally {
      state.isLoadingDiscover = false;
      const loadBtn = $('#load-more');
      if (loadBtn) {
        loadBtn.disabled = false;
        loadBtn.innerHTML = 'Load more titles <span>↓</span>';
      }
    }
  }

  const refreshCatalogue = () => fetchDiscover(false);

  function debounce(fn, wait = 240) {
    let timer;
    return (...args) => { window.clearTimeout(timer); timer = window.setTimeout(() => fn(...args), wait); };
  }

  const debouncedRefresh = debounce(() => fetchDiscover(false), 260);
  const debouncedRefreshFromNav = debounce(() => {
    $('#search-input').value = $('#global-search').value;
    $('#discover').scrollIntoView({ behavior: 'smooth', block: 'start' });
    fetchDiscover(false);
  }, 260);

  // -- Recommendations (AI Cinema Picker) ----------------------------------------
  async function requestRecommendations(title) {
    const cleaned = String(title || '').trim();
    const vibes = getSelectedVibes();
    const industry = getSelectedIndustry();

    const limitSelect = $('#pref-limit');
    const limitVal = limitSelect ? limitSelect.value : '8';
    const eraSelect = $('#pref-era');
    const eraVal = eraSelect ? eraSelect.value : 'all';
    const ratingSelect = $('#pref-min-rating');
    const minRatingVal = ratingSelect ? parseFloat(ratingSelect.value) : 0;

    const button   = $('#find-movies');
    const original = button.innerHTML;
    button.disabled      = true;
    button.innerHTML     = '<span class="button-icon spinning">↺</span> Finding films that match your vibe...';
    button.style.opacity = '.78';

    state.selectedMovieForRecommendations = cleaned;
    state.selectedVibes = vibes;
    state.selectedIndustry = industry;

    const params = new URLSearchParams({ limit: limitVal });
    if (cleaned) params.set('title', cleaned);
    if (vibes.length) params.set('vibes', vibes.join(','));
    if (industry && industry !== 'all') params.set('industry', industry);
    else params.set('industry', 'all');

    try {
      const result = await api(`/api/recommend?${params}`);
      state.selectedMovieForRecommendations = result.selected?.title || cleaned;
      let recs = result.data || [];

      // Apply optional preference refinement filters if active
      if (eraVal === '2020s') {
        const filtered = recs.filter(m => (m.year || 0) >= 2020);
        if (filtered.length >= 3) recs = filtered;
      } else if (eraVal === '2010s') {
        const filtered = recs.filter(m => (m.year || 0) >= 2010 && (m.year || 0) < 2020);
        if (filtered.length >= 3) recs = filtered;
      } else if (eraVal === 'classics') {
        const filtered = recs.filter(m => (m.year || 0) < 2010 && m.year);
        if (filtered.length >= 3) recs = filtered;
      }

      if (minRatingVal > 0) {
        const filtered = recs.filter(m => (m.rating || 0) >= minRatingVal);
        if (filtered.length >= 3) recs = filtered;
      }

      state.recommendedMovies = recs;
      await enrichMoviePosters(state.recommendedMovies);
      renderRecommendationResults(result);
      if (result.selected) setFeaturedMovie(result.selected);
      $('#recommendation-results-wrap').scrollIntoView({ behavior: 'smooth', block: 'start' });
      toast(`Found ${state.recommendedMovies.length} recommendations.`, 'success');
    } catch (error) {
      state.recommendedMovies = [];
      renderRecommendationResults({ error: error.message });
      toast(error.message, 'error');
    } finally {
      button.disabled      = false;
      button.innerHTML     = original;
      button.style.opacity = '';
    }
  }

  // -- Movie detail modal --------------------------------------------------------
  async function openMovieDetails(movieId, suppliedMovie = null) {
    const modal = $('#movie-modal');
    modal.hidden = false;
    document.body.classList.add('modal-open');
    $('#modal-title').textContent    = 'Loading movie...';
    $('#modal-overview').textContent = 'Gathering film details...';
    $('#modal-info-grid').innerHTML  = '';
    $('#modal-explanation').hidden   = true;
    $('#modal-poster').src           = FALLBACK_POSTER;
    $('#modal-backdrop').src         = FALLBACK_POSTER;
    $('#modal-close').focus();
    try {
      let movie;
      try {
        const result = await api(`/api/movie/${encodeURIComponent(movieId)}`);
        movie = {
          ...result.data,
          ...(suppliedMovie?.explanation         ? { explanation:         suppliedMovie.explanation }         : {}),
          ...(suppliedMovie?.similarity_percent != null ? { similarity_percent: suppliedMovie.similarity_percent } : {}),
          ...(suppliedMovie?.match_percent      != null ? { match_percent:      suppliedMovie.match_percent }      : {}),
          ...(suppliedMovie?._tmdb_poster   ? { _tmdb_poster:   suppliedMovie._tmdb_poster }   : {}),
          ...(suppliedMovie?._tmdb_overview ? { _tmdb_overview: suppliedMovie._tmdb_overview } : {}),
          ...(suppliedMovie?._tmdb_rating   ? { _tmdb_rating:   suppliedMovie._tmdb_rating }   : {}),
          ...(suppliedMovie?.countdown_label ? { countdown_label: suppliedMovie.countdown_label } : {}),
          ...(suppliedMovie?.formatted_date  ? { formatted_date:  suppliedMovie.formatted_date }  : {}),
        };
      } catch (_apiErr) {
        if (suppliedMovie) {
          movie = { ...suppliedMovie };
        } else {
          throw _apiErr;
        }
      }
      state.activeMovie = movie;

      const enriched    = await tmdbEnrich(movie.title, movie.year).catch(() => null);
      const posterSrc   = movie.poster_path || enriched?.poster   || movie._tmdb_poster  || FALLBACK_POSTER;
      const backdropSrc = movie.backdrop_path || enriched?.backdrop || posterSrc;
      const overviewTxt = movie.overview || enriched?.overview || movie._tmdb_overview || 'No overview available.';
      const ratingVal   = movie.rating !== '' && movie.rating != null
        ? movie.rating
        : (enriched?.rating ?? (movie._tmdb_rating ?? ''));

      $('#modal-title').textContent    = movie.title;
      $('#modal-meta').textContent     = [movie.formatted_date || movie.release_date || movie.year || '', prettyGenres(movie.genres, 5)].filter(Boolean).join('  ·  ');
      $('#modal-overview').textContent = overviewTxt;
      $('#modal-poster').src           = posterSrc;
      $('#modal-poster').alt           = `Artwork for ${movie.title}`;
      $('#modal-backdrop').src         = backdropSrc;
      $('#modal-backdrop').alt         = '';

      const info = [
        ['Release date', movie.formatted_date || movie.release_date || movie.year],
        ['Industry',     movie.industry],
        ['Status',       movie.countdown_label || (movie.days_until_release && movie.days_until_release > 0 ? 'Coming soon' : '')],
        ['Genre',        movie.genres],
        ['Runtime',      movie.runtime ? `${movie.runtime} min` : ''],
        ['Rating',       ratingVal !== '' && ratingVal != null ? `★ ${ratingVal}` : ''],
        ['Director',     movie.director],
        ['Cast',         movie.cast],
      ].filter(([, v]) => v !== '' && v != null);
      $('#modal-info-grid').innerHTML = info
        .map(([label, val]) =>
          `<div class="modal-info-item"><span>${escapeHTML(label)}</span><strong>${escapeHTML(String(val).replace(/;/g, ', '))}</strong></div>`)
        .join('');

      if (movie.explanation) {
        $('#modal-explanation').textContent =
          `Why it matched: ${movie.explanation}` +
          (movie.similarity_percent != null ? ` Cosine similarity: ${Math.round(Number(movie.similarity_percent))}%.` : '') +
          (movie.match_percent      != null ? ` Personalized score: ${Math.round(Number(movie.match_percent))}%.`     : '');
        $('#modal-explanation').hidden = false;
      }

      const saved = movieIsSaved(movie.movieId);
      $('#modal-watchlist').textContent  = saved ? '&#10003; In your watchlist' : '&#xFF0B; Add to watchlist';
      $('#modal-watchlist').dataset.id   = String(movie.movieId);
      $('#modal-similar').dataset.id     = String(movie.movieId);
      $('#modal-similar').dataset.title  = movie.title;
    } catch (error) {
      $('#modal-title').textContent    = 'Movie details unavailable';
      $('#modal-overview').textContent = error.message;
      toast(error.message, 'error');
    }
  }

  function closeModal() {
    $('#movie-modal').hidden = true;
    document.body.classList.remove('modal-open');
    state.activeMovie = null;
  }

  // -- Watchlist -----------------------------------------------------------------
  function toggleWatchlist(movieId) {
    const id       = String(movieId);
    const existing = state.watchlist.findIndex(m => String(m.movieId) === id);
    if (existing >= 0) {
      const removed = state.watchlist.splice(existing, 1)[0];
      persistWatchlist();
      renderCatalogue();
      renderRecommendationResults();
      renderWatchlist();
      renderLatestMovies();
      renderUpcomingMovies();
      if (state.activeMovie && String(state.activeMovie.movieId) === id)
        $('#modal-watchlist').textContent = '&#xFF0B; Add to watchlist';
      toast(`Removed ${removed.title} from your watchlist.`);
      return;
    }
    const movie = [
      ...state.discoverMovies,
      ...state.allMovies,
      ...state.recommendedMovies,
      ...state.latestMovies,
      ...state.upcomingMovies,
    ].find(m => String(m.movieId) === id)
      || (state.activeMovie && String(state.activeMovie.movieId) === id ? state.activeMovie : null);
    if (!movie) { toast('Film could not be saved. Open its details and try again.', 'error'); return; }
    state.watchlist.unshift({ ...movie });
    persistWatchlist();
    renderDiscover();
    renderRecommendationResults();
    renderWatchlist();
    renderLatestMovies();
    renderUpcomingMovies();
    if (state.activeMovie && String(state.activeMovie.movieId) === id)
      $('#modal-watchlist').textContent = '&#10003; In your watchlist';
    toast(`Added ${movie.title} to your watchlist.`);
  }

  function scrollToRecommendations(title = '') {
    if (title) $('#recommend-title').value = title;
    $('#recommendations').scrollIntoView({ behavior: 'smooth', block: 'start' });
    if (title) window.setTimeout(() => $('#recommend-title').focus({ preventScroll: true }), 350);
  }

  function resetFilters() {
    $('#search-input').value  = '';
    $('#global-search').value = '';
    const statusSelect = $('#status-filter');
    if (statusSelect) statusSelect.value = 'all';
    const indSelect = $('#industry-filter');
    if (indSelect) indSelect.value = 'all';
    $('#genre-filter').value  = '';
    $('#year-filter').value   = '';
    $('#sort-filter').value   = 'recommended';
    fetchDiscover(false);
  }

  function handleGlobalSearch() {
    $('#search-input').value = $('#global-search').value;
    $('#discover').scrollIntoView({ behavior: 'smooth', block: 'start' });
    debouncedRefresh();
  }

  // -- Event binding -------------------------------------------------------------
  function bindEvents() {
    $('#search-input').addEventListener('input', () => {
      $('#global-search').value = $('#search-input').value;
      debouncedRefresh();
    });
    $('#global-search').addEventListener('input', debouncedRefreshFromNav);
    $('#global-search').addEventListener('keydown', (e) => {
      if (e.key === 'Enter')  handleGlobalSearch();
      if (e.key === 'Escape') {
        $('#global-search').value = '';
        $('#search-input').value = '';
        fetchDiscover(false);
      }
    });
    const statusSelect = $('#status-filter');
    if (statusSelect) statusSelect.addEventListener('change', () => fetchDiscover(false));
    const indSelect = $('#industry-filter');
    if (indSelect) indSelect.addEventListener('change', () => fetchDiscover(false));
    $('#genre-filter').addEventListener('change', () => fetchDiscover(false));
    $('#year-filter').addEventListener('change',  () => fetchDiscover(false));
    $('#sort-filter').addEventListener('change',  () => fetchDiscover(false));
    $('#clear-filters').addEventListener('click', resetFilters);
    $('#empty-reset').addEventListener('click',   resetFilters);
    $('#load-more').addEventListener('click',     () => fetchDiscover(true));
    $('#recommend-form').addEventListener('submit', (e) => {
      e.preventDefault();
      requestRecommendations($('#recommend-title').value);
    });
    $('#new-search').addEventListener('click',       () => scrollToRecommendations(''));
    if ($('#featured-similar')) {
      $('#featured-similar').addEventListener('click', () => scrollToRecommendations($('#featured-similar').dataset.title || ''));
    }
    $('#modal-close').addEventListener('click', closeModal);
    $('#movie-modal').addEventListener('click', (e) => { if (e.target === $('#movie-modal')) closeModal(); });
    $('#modal-watchlist').addEventListener('click', () => { if (state.activeMovie) toggleWatchlist(state.activeMovie.movieId); });
    $('#modal-similar').addEventListener('click', () => {
      const title = $('#modal-similar').dataset.title || state.activeMovie?.title || '';
      closeModal();
      scrollToRecommendations(title);
    });
    $('#mobile-menu-toggle').addEventListener('click', () => {
      const nav  = $('#main-nav');
      const open = nav.classList.toggle('open');
      $('#mobile-menu-toggle').setAttribute('aria-expanded', String(open));
      $('#mobile-menu-toggle').setAttribute('aria-label', open ? 'Close navigation' : 'Open navigation');
    });
    $$('#main-nav a').forEach(link => link.addEventListener('click', () => {
      $('#main-nav').classList.remove('open');
      $('#mobile-menu-toggle').setAttribute('aria-expanded', 'false');
    }));
    // Carousel navigation and section refresh events
    const refLatest = $('#refresh-latest');
    if (refLatest) refLatest.addEventListener('click', () => loadLatestMovies(true));
    const refUpcoming = $('#refresh-upcoming');
    if (refUpcoming) refUpcoming.addEventListener('click', () => loadUpcomingMovies(true));
    const retryLatest = $('#retry-latest');
    if (retryLatest) retryLatest.addEventListener('click', () => loadLatestMovies(true));
    const retryUpcoming = $('#retry-upcoming');
    if (retryUpcoming) retryUpcoming.addEventListener('click', () => loadUpcomingMovies(true));

    document.addEventListener('click', (e) => {
      const arrow = e.target.closest('.carousel-arrow');
      if (arrow) {
        const targetId = arrow.dataset.target;
        const carousel = document.getElementById(targetId);
        if (carousel) {
          const dir = arrow.classList.contains('carousel-prev') ? -1 : 1;
          const scrollDistance = Math.max(220, carousel.clientWidth * 0.75);
          carousel.scrollBy({ left: dir * scrollDistance, behavior: 'smooth' });
        }
      }
    });

    document.addEventListener('click', (e) => {
      const action = e.target.closest('[data-action]');
      if (!action) return;
      const id = action.dataset.id;
      if (action.dataset.action === 'watch') toggleWatchlist(id);
      if (action.dataset.action === 'details') {
        const supplied = [
          ...state.discoverMovies,
          ...state.allMovies,
          ...state.recommendedMovies,
          ...state.watchlist,
          ...state.latestMovies,
          ...state.upcomingMovies,
        ].find(m => String(m.movieId) === String(id));
        openMovieDetails(id, supplied || null);
      }
      if (action.dataset.action === 'similar') {
        const movie = [
          ...state.discoverMovies,
          ...state.allMovies,
          ...state.recommendedMovies,
          ...state.watchlist,
          ...state.latestMovies,
          ...state.upcomingMovies,
        ].find(m => String(m.movieId) === String(id));
        scrollToRecommendations(movie?.title || action.dataset.title || '');
      }
    });
    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape' && !$('#movie-modal').hidden) closeModal();
      if (e.key === '/' && !['INPUT','TEXTAREA','SELECT'].includes(document.activeElement.tagName)
          && !e.ctrlKey && !e.metaKey && !e.altKey) {
        e.preventDefault();
        $('#global-search').focus();
      }
    });
    document.addEventListener('error', (e) => {
      const img = e.target;
      if (!(img instanceof HTMLImageElement)) return;
      const fallback = img.dataset.fallback || FALLBACK_POSTER;
      if (img.src && !img.src.endsWith(fallback)) img.src = fallback;
    }, true);
  }

  function observeSections() {
    if (!('IntersectionObserver' in window)) return;
    const links    = $$('#main-nav .nav-link');
    const observer = new IntersectionObserver((entries) => {
      entries.forEach(entry => {
        if (!entry.isIntersecting) return;
        links.forEach(link => link.classList.toggle('active', link.getAttribute('href') === `#${entry.target.id}`));
      });
    }, { rootMargin: '-25% 0px -62% 0px', threshold: 0 });
    ['home', 'latest', 'upcoming', 'discover', 'recommendations', 'how-it-works', 'watchlist'].forEach(id => {
      const section = document.getElementById(id);
      if (section) observer.observe(section);
    });
  }

  document.addEventListener('DOMContentLoaded', () => {
    bindEvents();
    initBrandVideo();
    initRecommendationEnhancements();
    updateWatchlistCounters();
    loadInitialData().catch(error => {
      console.error('PMI.AI initialization failed.', error);
      toast('Some PMI.AI sections could not be initialized.', 'error');
    });
  });
})();

