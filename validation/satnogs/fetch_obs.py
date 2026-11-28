"""List recent good SatNOGS observations with the TLE used. Public API, no account."""
import json, sys, urllib.request
norad = sys.argv[1] if len(sys.argv) > 1 else "25544"
url = f"https://network.satnogs.org/api/observations/?norad_cat_id={norad}&status=good&format=json"
rows = json.load(urllib.request.urlopen(url, timeout=30))
keep = ["id", "start", "end", "station_lat", "station_lng", "station_alt", "observation_frequency",
        "transmitter_mode", "waterfall", "tle1", "tle2", "tle_source", "max_altitude"]
json.dump([{k: r.get(k) for k in keep} for r in rows], open(f"obs_{norad}.json", "w"), indent=1)
print(len(rows), "observations saved")
