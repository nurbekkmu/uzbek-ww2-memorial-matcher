"""
Scrapes soldier records from pamyat-naroda.ru for a given draft district (RVK).

The site groups records by the military enlistment office that drafted the
soldier, so filtering by district gives everyone drafted from that area.

Two modes:
  normal      walks the paginated search results start to finish
  --by-letter runs a separate search per surname initial (А, Б, В...).
              The site caps how deep you can paginate on big result sets,
              so for districts with 10k+ records this is the only way to
              reach everyone.

Progress is checkpointed after every page, so you can Ctrl+C and re-run
later - already-saved records are skipped.

Usage:
    python scraper.py chinaz
    python scraper.py mirzachul --by-letter
"""

import argparse
import csv
import json
import os
import random
import re
import time
from urllib.parse import quote

from playwright.sync_api import sync_playwright

# --- CONFIGURATION ---

# Draft office strings exactly as pamyat-naroda.ru expects them.
# To add a district: run a manual search on the site, copy the
# data_i_mesto_priziva value out of the URL and paste it here.
DISTRICTS = {
    "chinaz":    "Узбекская ССР Чиназский РВК, Чиназский р-н",
    "mirzachul": "Мирзачульский РВК, Узбекская ССР, Ташкентская обл., Мирзачульский р-н",
}

# Every document collection on the site - award sheets, hospital records,
# POW cards, memory books etc. Searching all of them at once means one
# person can appear several times (deduped later by dedupe.py).
TYPES = (
    "pamyat_commander:nagrady_nagrad_doc:nagrady_uchet_kartoteka:"
    "nagrady_ubilein_kartoteka:pdv_kart_in:pdv_kart_in_inostranec:"
    "pamyat_voenkomat:potery_vpp:pamyat_zsp_parts:kld_ran:kld_bolezn:"
    "kld_card:kld_upk:kld_vmf:kld_partizan:potery_doneseniya_o_poteryah:"
    "potery_gospitali:potery_utochenie_poter:potery_spiski_zahoroneniy:"
    "potery_voennoplen:potery_iskluchenie_iz_spiskov:potery_kartoteki:"
    "potery_rvk_extra:potery_isp_extra:same_doroga:same_rvk:same_guk:"
    "potery_knigi_pamyati"
)

RUSSIAN_LETTERS = [
    "А", "Б", "В", "Г", "Д", "Е", "Ё", "Ж", "З", "И", "Й",
    "К", "Л", "М", "Н", "О", "П", "Р", "С", "Т", "У", "Ф",
    "Х", "Ц", "Ч", "Ш", "Щ", "Ъ", "Ы", "Ь", "Э", "Ю", "Я",
]

FIELDNAMES = ["Full Name", "Year of Birth", "Service Details", "Profile Link"]


def build_url(priziv, page, letter=None):
    letter_part = f"?last_name={quote(letter)}&" if letter else "?"
    return (
        "https://pamyat-naroda.ru/heroes/"
        f"{letter_part}data_i_mesto_priziva={quote(priziv)}"
        "&place_birth_ids="
        "&division_ids="
        "&group=all"
        f"&types={TYPES}"
        f"&page={page}"
        "&grouppersons=1"
        "&division_rod_ids="
        "&collection="
        "&award_ids="
    )


def extract_year(text):
    m = re.search(r"\b(19\d{2}|18\d{2})\b", text or "")
    return m.group(0) if m else ""


def unique_id_from_url(url):
    m = re.search(r"/heroes/([^/?]+)", url or "")
    return m.group(1) if m else url


def load_checkpoint(path):
    if os.path.isfile(path):
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        seen = set(data.get("seen_ids", []))
        done_letters = set(data.get("done_letters", []))
        print(f"Checkpoint loaded — {len(seen)} records already saved.")
        if done_letters:
            print(f"Letters already done: {', '.join(sorted(done_letters))}")
        return seen, done_letters
    return set(), set()


def save_checkpoint(path, seen, done_letters):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(
            {"seen_ids": list(seen), "done_letters": list(done_letters)},
            f, ensure_ascii=False,
        )


def scrape_pages(page, writer, csv_file, priziv, seen_ids, letter=None,
                 on_progress=None):
    """Walk paginated results (optionally for one surname letter).
    Returns how many new records were written."""
    added = 0
    page_num = 1
    tag = f"[{letter}] " if letter else ""

    while True:
        url = build_url(priziv, page_num, letter)

        # Network retry loop - the site drops connections now and then,
        # waiting it out has always been enough.
        while True:
            try:
                page.goto(url, wait_until="domcontentloaded", timeout=60000)
                try:
                    page.wait_for_selector(".heroes-list-item", timeout=15000)
                except Exception:
                    pass  # empty page = last page, handled below
                cards = page.query_selector_all(".heroes-list-item")
                break
            except Exception as e:
                print(f"  [NETWORK ERROR] {e} — retrying in 15s...")
                time.sleep(15)

        if not cards:
            print(f"  {tag}Page {page_num}: no more results.")
            break

        rows = []
        for card in cards:
            name_el = card.query_selector("a.heroes-list-item-name")
            if not name_el:
                continue

            name = name_el.inner_text().strip()
            href = name_el.get_attribute("href") or ""
            link = f"https://pamyat-naroda.ru{href}" if href.startswith("/") else href
            uid = unique_id_from_url(link)

            if uid in seen_ids:
                continue

            info_el = card.query_selector(".heroes-list-item-info")
            info_text = info_el.inner_text().strip() if info_el else ""

            seen_ids.add(uid)
            rows.append({
                "Full Name":       name,          # Russian, as-is from the site
                "Year of Birth":   extract_year(info_text),
                "Service Details": info_text,
                "Profile Link":    link,
            })

        if rows:
            writer.writerows(rows)
            csv_file.flush()
            added += len(rows)

        print(f"  {tag}Page {page_num}: +{len(rows)} new")

        if on_progress:
            on_progress()

        page_num += 1
        time.sleep(random.uniform(3, 6))  # be polite to the archive

    return added


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("district", choices=sorted(DISTRICTS),
                        help="which district to scrape")
    parser.add_argument("--by-letter", action="store_true",
                        help="run one search per surname initial "
                             "(needed for districts with 10k+ records)")
    args = parser.parse_args()

    priziv = DISTRICTS[args.district]
    os.makedirs("data", exist_ok=True)
    output_file = os.path.join("data", f"{args.district}_soldiers.csv")
    checkpoint_file = os.path.join("data", f"{args.district}_checkpoint.json")

    seen_ids, done_letters = load_checkpoint(checkpoint_file)
    new_this_run = 0

    file_exists = os.path.isfile(output_file) and os.path.getsize(output_file) > 0
    csv_file = open(output_file, "a", newline="", encoding="utf-8-sig")
    writer = csv.DictWriter(csv_file, fieldnames=FIELDNAMES)
    if not file_exists:
        writer.writeheader()

    def checkpoint():
        save_checkpoint(checkpoint_file, seen_ids, done_letters)

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        ctx = browser.new_context(
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            ),
            viewport={"width": random.randint(1366, 1920),
                      "height": random.randint(768, 1080)},
        )
        page = ctx.new_page()
        page.add_init_script(
            "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"
        )
        page.set_extra_http_headers({"Accept-Language": "ru-RU,ru;q=0.9,en-US;q=0.8"})

        if args.by_letter:
            for letter in RUSSIAN_LETTERS:
                if letter in done_letters:
                    print(f"[{letter}] Already done — skipping.")
                    continue

                print(f"\n{'=' * 55}")
                print(f"  Searching last names starting with:  {letter}")
                print(f"{'=' * 55}")

                count = scrape_pages(page, writer, csv_file, priziv, seen_ids,
                                     letter=letter, on_progress=checkpoint)
                new_this_run += count
                done_letters.add(letter)
                checkpoint()
                print(f"  [{letter}] Complete — {count} new records.")
                time.sleep(random.uniform(2, 4))
        else:
            new_this_run = scrape_pages(page, writer, csv_file, priziv, seen_ids,
                                        on_progress=checkpoint)

        browser.close()

    csv_file.close()
    checkpoint()
    print(f"\nDone. {new_this_run} new people added this run.")
    print(f"Total unique people ever saved: {len(seen_ids)}")


if __name__ == "__main__":
    main()
