# uzbek-ww2-memorial-matcher

Finding Uzbek WW2 soldiers in Russian military archives, despite 80-year-old
spelling mistakes.

![how one name gets matched](assets/matching_demo.gif)

## Why this exists

My aunt works with the G'alaba bog'i (Victory Garden) memorial in Uzbekistan.
The project is trying to account for every person from Uzbekistan who served
in WW2, and the main source is [pamyat-naroda.ru](https://pamyat-naroda.ru) —
the Russian Ministry of Defense archive with digitized wartime documents.

She was searching it one name at a time. For thousands of names. And most
searches failed anyway, because the person she was looking for *is* in the
archive, just not under the spelling she typed.

The archive was filled in by Russian clerks in the 1940s. Uzbek Cyrillic has
letters that Russian doesn't (Қ, Ғ, Ҳ, Ў), so the clerks substituted whatever
sounded close, and every clerk did it differently. Ҳакимов became Хакимов.
Ғулом became Гулям, or Гулом, or Гулам. Add ordinary spelling errors on top
and exact search is hopeless.

So instead of searching names one by one, this project:

1. downloads *all* soldiers drafted from a given district
2. normalizes both name lists into the same alphabet
3. ranks candidates by fuzzy string similarity, using birth year as a
   confirmation signal
4. outputs a review file where a human makes the final call

## Results

Two districts done so far (Chinaz and Mirzachul), ~18,600 archive records
scraped in total.

![results](assets/results.png)

For the Chinaz memorial list of 7,056 people, the matcher found archive
candidates for 4,882 of them (69%) — 2,098 of those also confirmed by birth
year. Every one of the remaining "name only" and "not found" cases would have
been a dead-end manual search; now they're a ranked short-list or a definite
gap in the archive.

To be clear about what the tool does and doesn't do: it does **not** decide
that two records are the same person. It ranks candidates and flags birth-year
agreement, and a human reviewer confirms. With names this mangled, that's the
only honest design.

## How it works

```
pamyat-naroda.ru ──> scraper.py ──> district_soldiers.csv ──┐
                                                            ├──> matcher.py ──> matched.csv (for human review)
memorial list (xlsx, Uzbek Cyrillic) ───────────────────────┘
                                         dedupe.py <── finds repeated records across document collections
```

**scraper.py** — Playwright scraper for the archive's search results.
Checkpoints after every page so it survives crashes and can be re-run without
losing progress. For big districts (10k+ records) the site caps pagination
depth, so `--by-letter` runs a separate search per surname initial. Requests
are spaced 3–6 seconds apart; a full district takes hours, which is fine —
it only has to happen once.

**matcher.py** — the interesting part. Names are normalized with an
Uzbek→Russian letter table (Қ→К, Ғ→Г, Ҳ→Х, Ў→У...), award suffixes are
stripped, then each person is scored against the whole district with
RapidFuzz. Two scorers are combined: `token_sort_ratio` because the archive
constantly swaps surname/firstname order, and `partial_ratio` because
patronymics are often missing. Candidates above the threshold (80 by default)
are kept, best first.

**dedupe.py** — one soldier appears in several document collections (award
sheet, hospital record, memory book...), so the scraped data has repeats.
This flags them at three confidence levels for review.

## Running it

```
pip install -r requirements.txt
playwright install chromium

python scraper.py mirzachul --by-letter
python matcher.py my_list.xlsx data/mirzachul_soldiers.csv -o data/matched.csv
python dedupe.py data/mirzachul_soldiers.csv
```

The matcher expects the local list as an .xlsx with columns for name, birth
year and status (column names are configured at the top of `matcher.py`,
currently in Uzbek as that's what the memorial list uses).

To add a district: search it manually on pamyat-naroda.ru once, copy the
`data_i_mesto_priziva` value from the URL into the `DISTRICTS` dict in
`scraper.py`.

A 50-row sample of scraped output is in [data/samples/](data/samples/) so you
can see the format without running anything. Full datasets and the memorial
list itself aren't committed — the archive data is public, but it's not mine
to redistribute in bulk, and the memorial list belongs to the G'alaba bog'i
project.

## What I'd improve

- The 2,174 not-found people deserve a second pass with a lower threshold
  and more transliteration rules (е/э, и/ы variants) — some of them are
  findable.
- Scoring could use the service details text (military unit, rank) as extra
  confirmation signals beyond birth year.
- More districts. Two down.

## License

MIT
