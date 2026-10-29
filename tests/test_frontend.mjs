import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import vm from 'node:vm';

const source = readFileSync(new URL('../public/static/js/main.js', import.meta.url), 'utf8');

function createRenderingContext() {
  const elements = new Map([
    ['#latest-carousel', { innerHTML: '', hidden: false }],
    ['#latest-empty', { innerHTML: '', hidden: true }],
    ['#upcoming-carousel', { innerHTML: '', hidden: false }],
    ['#upcoming-empty', { innerHTML: '', hidden: true }],
  ]);
  const utilityStart = source.indexOf('  function escapeHTML(');
  const utilityEnd = source.indexOf('  function readWatchlist()', utilityStart);
  const renderStart = source.indexOf('  // -- Card rendering');
  const renderEnd = source.indexOf('  // -- Data loading', renderStart);
  assert.ok(utilityStart >= 0 && utilityEnd > utilityStart);
  assert.ok(renderStart >= 0 && renderEnd > renderStart);

  const context = vm.createContext({
    FALLBACK_POSTER: '/static/images/posters/interstellar.svg',
    $: selector => elements.get(selector) || null,
    state: { latestMovies: [], upcomingMovies: [], watchlist: [] },
  });
  vm.runInContext(source.slice(utilityStart, utilityEnd) + source.slice(renderStart, renderEnd), context);
  return { context, elements };
}

test('latest and upcoming sections render successful movie data with a safe poster fallback', () => {
  const { context, elements } = createRenderingContext();
  const movie = {
    movieId: 'tmdb-1',
    title: '<Arrival>',
    year: 2016,
    genres: 'Sci-Fi, Drama',
    overview: 'First contact',
    poster_path: '',
    release_date: '2026-10-28',
  };

  context.state.latestMovies = [movie];
  context.state.upcomingMovies = [{ ...movie, movieId: 'tmdb-2', countdown_label: 'In 20 days', days_until_release: 20 }];
  context.renderLatestMovies();
  context.renderUpcomingMovies();

  assert.match(elements.get('#latest-carousel').innerHTML, /&lt;Arrival&gt;/);
  assert.match(elements.get('#latest-carousel').innerHTML, /src="\/static\/images\/posters\/interstellar\.svg"/);
  assert.equal(elements.get('#latest-empty').hidden, true);
  assert.match(elements.get('#upcoming-carousel').innerHTML, /In 20 days/);
  assert.equal(elements.get('#upcoming-empty').hidden, true);
});

test('empty latest and upcoming API results clear cards and show their empty states', () => {
  const { context, elements } = createRenderingContext();
  context.state.latestMovies = [];
  context.state.upcomingMovies = [];

  context.renderLatestMovies();
  context.renderUpcomingMovies();

  assert.equal(elements.get('#latest-carousel').innerHTML, '');
  assert.equal(elements.get('#latest-empty').hidden, false);
  assert.equal(elements.get('#upcoming-carousel').innerHTML, '');
  assert.equal(elements.get('#upcoming-empty').hidden, false);
});
