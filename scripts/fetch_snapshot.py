"""Download a pinned snapshot of public orbit data from CelesTrak (no account needed).
Usage: python scripts/fetch_snapshot.py [outdir]. Be polite: one request every few seconds."""
import sys, time, urllib.request, pathlib, datetime

BASE = "https://celestrak.org/NORAD/elements/"
SETS = {
    "iridium_gp.tle": "gp.php?GROUP=iridium-NEXT&FORMAT=tle",
    "orbcomm_gp.tle": "gp.php?GROUP=orbcomm&FORMAT=tle",
    "gps_gp.tle": "gp.php?GROUP=gps-ops&FORMAT=tle",
    "oneweb_gp.tle": "gp.php?GROUP=oneweb&FORMAT=tle",
    "iridium_supgp.tle": "supplemental/sup-gp.php?SOURCE=Iridium&FORMAT=tle",
    "orbcomm_supgp.tle": "supplemental/sup-gp.php?SOURCE=Orbcomm&FORMAT=tle",
    "oneweb_supgp.tle": "supplemental/sup-gp.php?SOURCE=OneWeb&FORMAT=tle",
}

def get(url, tries=3):
    for k in range(tries):
        req = urllib.request.Request(url, headers={"User-Agent": "leopnt-toolkit/0.1"})
        try:
            data = urllib.request.urlopen(req, timeout=60).read().decode()
            if data.count("\n") >= 3 and data.lstrip()[:1] != "<":
                return data
        except Exception as e:
            print("retry", url, e)
        time.sleep(5 * (k + 1))
    return ""

if __name__ == "__main__":
    out = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "data/tle")
    out.mkdir(parents=True, exist_ok=True)
    for name, path in SETS.items():
        txt = get(BASE + path)
        (out / name).write_text(txt)
        print(name, txt.count("\n") // 3, "objects")
        time.sleep(3)
    (out / "SNAPSHOT.txt").write_text("fetched_utc=" + datetime.datetime.utcnow().isoformat() + "Z\nsource=https://celestrak.org\n")
