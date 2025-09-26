#!/usr/bin/env python3
"""
robust RailYatri timetable scraper
usage: python scraper.py
"""

import requests
from bs4 import BeautifulSoup
import json
import csv
import sys

def extract_json_array_from_text(text, key):
    """
    Find the first occurrence of '"key":' and extract the JSON array that follows.
    Returns the JSON string for the array (including the surrounding [ ... ]).
    """
    idx = text.find(f'"{key}"')
    if idx == -1:
        return None
    # find the colon after the key
    colon = text.find(':', idx)
    if colon == -1:
        return None
    # find first '[' after colon
    start = text.find('[', colon)
    if start == -1:
        return None

    # bracket matching to find the closing ']'
    stack = []
    i = start
    while i < len(text):
        ch = text[i]
        if ch == '[':
            stack.append('[')
        elif ch == ']':
            if not stack:
                # unbalanced, but continue
                return None
            stack.pop()
            if not stack:
                # found matching closing bracket
                return text[start:i+1]
        elif ch == '"' or ch == "'":
            # skip strings (to avoid brackets inside strings)
            quote = ch
            i += 1
            while i < len(text):
                if text[i] == '\\':
                    i += 2
                    continue
                if text[i] == quote:
                    break
                i += 1
        i += 1
    return None

def scrape_timetable(train_no, output_prefix=None, html_text=None):
    url = f"https://www.railyatri.in/live-train-status/{train_no}"
    if html_text is None:
        resp = requests.get(url, headers={"User-Agent": "Mozilla/5.0"})
        if resp.status_code != 200:
            raise RuntimeError(f"HTTP {resp.status_code} when fetching {url}")
        text = resp.text
    else:
        text = html_text

    # first, try __NEXT_DATA__ (clean JSON)
    soup = BeautifulSoup(text, "html.parser")
    next_data = soup.find("script", {"id": "__NEXT_DATA__"})
    timetable = None
    if next_data and next_data.string:
        try:
            data = json.loads(next_data.string)
            # try path that may exist
            tt = data.get("props", {}).get("pageProps", {}).get("ltsData", {}).get("timeTableData")
            if tt and isinstance(tt, list) and len(tt) > 0 and "route" in tt[0]:
                timetable = tt[0]["route"]
        except Exception:
            timetable = None

    # fallback: find any script that contains "timeTableData" and extract array safely
    if timetable is None:
        script_tags = soup.find_all("script")
        found = None
        for s in script_tags:
            s_text = s.string or s.get_text() or ""
            if "timeTableData" in s_text:
                found = s_text
                break
        if not found:
            # as final fallback, search raw HTML text
            found = text if "timeTableData" in text else None

        if not found:
            raise RuntimeError("Could not find timeTableData in page (searched scripts & raw HTML).")

        arr_text = extract_json_array_from_text(found, "timeTableData")
        if not arr_text:
            raise RuntimeError("Failed to extract timeTableData JSON array via bracket-matching.")

        # parse JSON
        timetable_data = json.loads(arr_text)
        if not timetable_data or not isinstance(timetable_data, list):
            raise RuntimeError("Extracted timeTableData is not a JSON array.")
        timetable = timetable_data[0].get("route", [])

    if timetable is None:
        raise RuntimeError("Could not obtain timetable.")

    # group by day
    days = {}
    for stop in timetable:
        d = stop.get("day", 1)
        days.setdefault(d, []).append(stop)

    if not output_prefix:
        output_prefix = f"{train_no}_timetable"

    # write one CSV per day
    for day, stops in sorted(days.items()):
        fname = f"{output_prefix}_day{day}.csv"
        with open(fname, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["Day", "Station Code", "Station Name", "Distance (km)",
                             "Arrival (STA)", "Departure (STD)", "Platform", "Halt (min)"])
            for s in stops:
                writer.writerow([
                    s.get("day", ""),
                    s.get("station_code", ""),
                    s.get("station_name", ""),
                    s.get("distance_from_source", ""),
                    s.get("sta", ""),   # formatted hh:mm if present
                    s.get("std", ""),
                    s.get("platform_number", ""),
                    s.get("halt", "")
                ])
        print(f"Saved: {fname}")

if __name__ == "__main__":
    train_no = input("Enter train number: ").strip()
    try:
        scrape_timetable(train_no)
    except Exception as e:
        print("Error:", e, file=sys.stderr)
        sys.exit(1)
