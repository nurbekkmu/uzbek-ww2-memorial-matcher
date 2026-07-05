"""
Matches a local list of people (Uzbek Cyrillic) against records scraped
from pamyat-naroda.ru (Russian Cyrillic).

Exact search doesn't work here: the archive was filled in by Russian
clerks in the 1940s who wrote Uzbek names down phonetically, so the same
person can be spelled three different ways. Instead of exact lookup this
script normalizes both sides to a common alphabet and ranks candidates
by fuzzy similarity, using birth year as a confirmation signal.

Output is a grouped CSV meant for a human reviewer:
  - the local-list columns are only filled on the FIRST row of each group
  - archive candidates appear as sub-rows underneath, best score first
  - an empty separator row between groups

Usage:
    python matcher.py my_list.xlsx data/mirzachul_soldiers.csv -o data/matched.csv
"""

import argparse
import re

import pandas as pd
from rapidfuzz import fuzz, process

# ─────────────────────────────────────────────
# CONFIGURATION — adjust these as needed
# ─────────────────────────────────────────────

# Local list (File 1) column names
F1_INDEX_COL  = '№'
F1_NAME_COL   = 'Тўлиқ исм'
F1_YEAR_COL   = 'Туғилган йил'
F1_STATUS_COL = 'Ҳолати'

# Scraped archive (File 2) column names
F2_NAME_COL = 'Full Name'
F2_YEAR_COL = 'Year of Birth'
F2_LINK_COL = 'Profile Link'

# Similarity threshold (0-100). Matches below this are ignored.
# 80 catches the Uzbek/Russian spelling differences without letting
# in too much noise. Lower it if you're missing people.
SCORE_THRESHOLD = 80

# Maximum number of archive candidates to keep per person
MAX_CANDIDATES = 10


# ─────────────────────────────────────────────
# 1. UZBEK → RUSSIAN CYRILLIC NORMALIZATION
# ─────────────────────────────────────────────

# Uzbek Cyrillic has letters Russian doesn't. Wartime clerks substituted
# the closest Russian letter, so we do the same before comparing.
UZ_TO_RU = {
    'Қ': 'К', 'қ': 'к',
    'Ғ': 'Г', 'ғ': 'г',
    'Ҳ': 'Х', 'ҳ': 'х',
    'Ў': 'У', 'ў': 'у',
    'Ҷ': 'Дж', 'ҷ': 'дж',
    'Ъ': '',   'ъ': '',
}

# Regex to strip award/medal suffixes from archive names
# e.g. "Маматов Абдураим . Орден Славы III степени" → "Маматов Абдураим"
AWARD_PATTERN = re.compile(r'\s*[\.\·]\s*(Орден|Медаль|Medal|Order).*', re.IGNORECASE)


def normalize(name: str) -> str:
    """
    Prepare a name for similarity comparison:
      1. Strip award/medal suffixes (archive names often have these)
      2. Convert Uzbek Cyrillic letters to Russian equivalents
      3. Uppercase and strip whitespace
    """
    if not isinstance(name, str):
        return ''
    name = AWARD_PATTERN.sub('', name)
    for uz, ru in UZ_TO_RU.items():
        name = name.replace(uz, ru)
    return name.upper().strip()


def similarity_score(name1: str, name2: str) -> int:
    """
    Similarity between two normalized names. Takes the max of:
      - token_sort_ratio: handles word-order differences
        (surname/firstname swapped, which the archive does constantly)
      - partial_ratio: handles one name being a substring of the other
        (missing patronymic)
    Returns an integer 0-100.
    """
    return max(
        fuzz.token_sort_ratio(name1, name2),
        fuzz.partial_ratio(name1, name2),
    )


OUTPUT_COLUMNS = [
    'File1 Index', 'File1 Name (Uzbek)', 'File1 Birth Year', 'File1 Status',
    'File2 Index', 'File2 Name (Russian)', 'File2 Birth Year',
    'Birth Year Match', 'Similarity Score (%)', 'Profile Link',
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("local_list", help="xlsx with the people you're looking for")
    parser.add_argument("archive_csv", help="csv produced by scraper.py")
    parser.add_argument("-o", "--output", default="data/matched.csv")
    parser.add_argument("--threshold", type=int, default=SCORE_THRESHOLD)
    args = parser.parse_args()

    # ─── 2. LOAD DATA ───

    print("Loading files...")
    df1 = pd.read_excel(args.local_list)
    df2 = pd.read_csv(args.archive_csv)

    print(f"  Local list: {len(df1)} records")
    print(f"  Archive:    {len(df2)} records")

    df1['_norm'] = df1[F1_NAME_COL].apply(normalize)
    df2['_norm'] = df2[F2_NAME_COL].apply(normalize)

    # Years come in as floats from Excel ("1923.0") — force clean strings
    df1[F1_YEAR_COL] = df1[F1_YEAR_COL].astype(str).str.strip().str.split('.').str[0]
    df2[F2_YEAR_COL] = df2[F2_YEAR_COL].astype(str).str.strip().str.split('.').str[0]

    f2_names = df2['_norm'].tolist()

    # ─── 3. MATCHING ───

    print(f"\nMatching (threshold={args.threshold}%)...")

    output_rows = []

    for i, row1 in df1.iterrows():
        name1_norm = row1['_norm']
        year1      = row1[F1_YEAR_COL]
        f1_idx     = row1.get(F1_INDEX_COL, i + 1)
        f1_name    = row1[F1_NAME_COL]
        f1_status  = row1.get(F1_STATUS_COL, '')

        # First pass: cheap token_sort screening over the whole archive.
        # Fetch extra because the second pass re-scores with the combined
        # metric and some candidates move up.
        candidates = process.extract(
            name1_norm,
            f2_names,
            scorer=fuzz.token_sort_ratio,
            limit=MAX_CANDIDATES * 2,
        )

        matches = []
        for match_norm, _, idx in candidates:
            score = similarity_score(name1_norm, match_norm)
            if score < args.threshold:
                continue
            row2 = df2.iloc[idx]
            year2 = row2[F2_YEAR_COL]
            matches.append({
                'f2_idx':     idx,
                'f2_name':    row2[F2_NAME_COL],
                'f2_year':    year2,
                'year_match': year1 == year2,
                'score':      score,
                'link':       row2[F2_LINK_COL],
            })

        matches.sort(key=lambda x: -x['score'])
        matches = matches[:MAX_CANDIDATES]

        if not matches:
            # Still include the person, so no-matches are visible in review
            output_rows.append({
                'File1 Index':          f1_idx,
                'File1 Name (Uzbek)':   f1_name,
                'File1 Birth Year':     year1,
                'File1 Status':         f1_status,
                'File2 Index':          'NO MATCH',
                'File2 Name (Russian)': '',
                'File2 Birth Year':     '',
                'Birth Year Match':     '',
                'Similarity Score (%)': '',
                'Profile Link':         '',
            })
        else:
            for j, m in enumerate(matches):
                # Only fill local-list columns on the first sub-row,
                # so the reviewer sees clean groups
                first = (j == 0)
                output_rows.append({
                    'File1 Index':          f1_idx if first else '',
                    'File1 Name (Uzbek)':   f1_name if first else '',
                    'File1 Birth Year':     year1 if first else '',
                    'File1 Status':         f1_status if first else '',
                    'File2 Index':          m['f2_idx'],
                    'File2 Name (Russian)': m['f2_name'],
                    'File2 Birth Year':     m['f2_year'],
                    'Birth Year Match':     '✓' if m['year_match'] else '✗',
                    'Similarity Score (%)': m['score'],
                    'Profile Link':         m['link'],
                })

        # Empty separator row between groups
        output_rows.append({col: '' for col in OUTPUT_COLUMNS})

        if (i + 1) % 50 == 0:
            print(f"  Processed {i + 1}/{len(df1)}...")

    # ─── 4. SAVE OUTPUT ───

    out_df = pd.DataFrame(output_rows, columns=OUTPUT_COLUMNS)
    out_df.to_csv(args.output, index=False, encoding='utf-8-sig')

    # ─── 5. SUMMARY ───

    total     = len(df1)
    no_match  = sum(1 for r in output_rows if r.get('File2 Index') == 'NO MATCH')
    has_match = total - no_match

    print(f"\nDone. Results saved to: {args.output}")
    print(f"\nSummary:")
    print(f"  Total people in local list    : {total}")
    print(f"  People with at least 1 match  : {has_match}")
    print(f"  People with NO match          : {no_match}")
    print(f"  Score threshold used          : {args.threshold}%")


if __name__ == "__main__":
    main()
