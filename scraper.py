#!/usr/bin/env python3
import requests
from bs4 import BeautifulSoup
import json
import csv
import sys

def extract_json_array_from_text(text, key):
    idx = text.find(f'"{key}"')
    if idx == -1:
        return None
    colon = text.find(':', idx)
    if colon == -1:
        return None
    start = text.find('[', colon)
    if start == -1:
        return None
    stack = []
    i = start
    while i < len(text):
        ch = text[i]
        if ch == '[':
            stack.append('[')
        elif ch == ']':
            if not stack:
                return None
            stack.pop()
            if not stack:
                return text[start:i+1]
        elif ch in ('"', "'"):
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

def minutes_to_time(minutes):
    """Convert minutes from midnight to HH:MM format"""
    if minutes is None or minutes == '':
        return None
    try:
        minutes = int(minutes)
        hours = minutes // 60
        mins = minutes % 60
        return f"{hours:02d}:{mins:02d}"
    except (ValueError, TypeError):
        return None

def scrape_timetable(train_no, output_file=None, html_text=None):
    url = f"https://www.railyatri.in/live-train-status/{train_no}"
    if html_text is None:
        resp = requests.get(url, headers={"User-Agent": "Mozilla/5.0"})
        if resp.status_code != 200:
            raise RuntimeError(f"HTTP {resp.status_code} when fetching {url}")
        text = resp.text
    else:
        text = html_text

    soup = BeautifulSoup(text, "html.parser")
    next_data = soup.find("script", {"id": "__NEXT_DATA__"})
    timetable = None
    if next_data and next_data.string:
        try:
            data = json.loads(next_data.string)
            tt = data.get("props", {}).get("pageProps", {}).get("ltsData", {}).get("timeTableData")
            if tt and isinstance(tt, list) and len(tt) > 0 and "route" in tt[0]:
                timetable = tt[0]["route"]
        except Exception:
            timetable = None

    if timetable is None:
        script_tags = soup.find_all("script")
        found = None
        for s in script_tags:
            s_text = s.string or s.get_text() or ""
            if "timeTableData" in s_text:
                found = s_text
                break
        if not found:
            found = text if "timeTableData" in text else None
        if not found:
            raise RuntimeError("Could not find timeTableData.")

        arr_text = extract_json_array_from_text(found, "timeTableData")
        if not arr_text:
            raise RuntimeError("Failed to extract JSON array.")
        timetable_data = json.loads(arr_text)
        if not timetable_data or not isinstance(timetable_data, list):
            raise RuntimeError("Extracted timeTableData is not a JSON array.")
        timetable = timetable_data[0].get("route", [])

    if timetable is None:
        raise RuntimeError("Could not obtain timetable.")

    if not output_file:
        output_file = f"{train_no}_timetable.csv"

    with open(output_file, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["Day", "Station Code", "Station Name", "Distance (km)",
                         "Arrival Time", "Departure Time", "Platform", "Halt (min)", "Type"])
        
        for i, stop in enumerate(timetable):
            # Convert minutes to HH:MM format
            arrival_time = minutes_to_time(stop.get("sta"))
            # FIX: Use "std_min" instead of "std" for departure time
            departure_time = minutes_to_time(stop.get("std_min"))
            
            # Determine halt type based on actual stop data
            halt_time = stop.get("halt", 0)
            is_stop = stop.get("stop", False)
            
            if is_stop:
                halt_type = "halt"
            else:
                halt_type = "no-halt"
            
            # Special handling for first and last stations
            if i == 0:  # First station
                halt_type = "start"
                arrival_time = "NULL"  # No arrival for starting station
            elif i == len(timetable) - 1:  # Last station
                halt_type = "end"
                departure_time = "NULL"  # No departure for ending station
            
            writer.writerow([
                stop.get("day", ""),
                stop.get("station_code", ""),
                stop.get("station_name", ""),
                stop.get("distance_from_source", ""),
                arrival_time if arrival_time else "NULL",
                departure_time if departure_time else "NULL",
                stop.get("platform_number", "") if stop.get("platform_number") else "NULL",
                halt_time,
                halt_type
            ])
            
            # If there are in-between no-halt stations embedded in "stationsInBetween"
            for nh in stop.get("stationsInBetween", []):
                writer.writerow([
                    stop.get("day", ""),
                    nh.get("station_code", ""),
                    nh.get("station_name", ""),
                    nh.get("distance_from_source", ""),
                    "NULL",  # No arrival for non-stop stations
                    "NULL",  # No departure for non-stop stations
                    "NULL",  # No platform for non-stop stations
                    0,
                    "no-halt"
                ])
    
    print(f"Saved: {output_file}")

if __name__ == "__main__":
    train_no = input("Enter train number: ").strip()
    try:
        scrape_timetable(train_no)
    except Exception as e:
        print("Error:", e, file=sys.stderr)
        sys.exit(1)