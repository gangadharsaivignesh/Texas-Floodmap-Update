"""
Download the two OpenFEMA files for Texas (no API key needed).

    python src/fetch_data.py               # writes data/tx_claims.csv and data/tx_policies.csv
    python src/fetch_data.py --only claims

Sources (version 3; version 2 of the claims endpoint returned 0 rows for this project):
  FIMA NFIP Redacted Claims v3   https://www.fema.gov/api/open/v3/FimaNfipClaims
  FIMA NFIP Redacted Policies v3 https://www.fema.gov/api/open/v3/FimaNfipPolicies
The API returns at most 10,000 rows a call, so the script pages with $skip. Texas claims are
about 394,000 rows (a few minutes); Texas policies are about 11.6 million rows (expect a few
hours; the script resumes from the last full page if it is interrupted).
Only the columns the analysis uses are requested for the policy file, to keep it small.
The raw files are not committed to the repository (see .gitignore): they are public but large.
"""
import argparse, csv, io, os, sys, time
import urllib.parse, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = "https://www.fema.gov/api/open/v3/"
DATASETS = {
    "claims": dict(endpoint="FimaNfipClaims", state_field="state", out="tx_claims.csv", select=None),
    "policies": dict(endpoint="FimaNfipPolicies", state_field="propertyState", out="tx_policies.csv",
                     select="id,policyEffectiveDate,policyTerminationDate,ratedFloodZone,floodZoneCurrent,"
                            "policyCount,censusGeoid,nfipRatedCommunityNumber"),
}
PAGE = 10000

def get(url, tries=5):
    for i in range(tries):
        try:
            with urllib.request.urlopen(url, timeout=300) as resp:
                return resp.read().decode("utf-8")
        except Exception as e:
            wait = 10 * (i + 1)
            print("  retry %d after error: %s (waiting %ds)" % (i + 1, e, wait), flush=True)
            time.sleep(wait)
    sys.exit("Giving up on " + url)

def fetch(name, cfg, out_dir, state):
    path = os.path.join(out_dir, cfg["out"])
    skip, header_written = 0, False
    if os.path.exists(path):                       # resume
        with open(path, newline="", encoding="utf-8") as fh:
            skip = max(sum(1 for _ in csv.reader(fh)) - 1, 0)
        header_written = skip > 0 or os.path.getsize(path) > 0
        print("%s: resuming at row %d" % (name, skip))
    params = {"$filter": "%s eq '%s'" % (cfg["state_field"], state), "$format": "csv", "$top": str(PAGE)}
    if cfg["select"]:
        params["$select"] = cfg["select"]
    with open(path, "a", newline="", encoding="utf-8") as out:
        while True:
            params["$skip"] = str(skip)
            text = get(BASE + cfg["endpoint"] + "?" + urllib.parse.urlencode(params, quote_via=urllib.parse.quote))
            rows = list(csv.reader(io.StringIO(text)))
            if len(rows) <= 1:
                break
            wr = csv.writer(out)
            if not header_written:
                wr.writerow(rows[0]); header_written = True
            wr.writerows(rows[1:])
            skip += len(rows) - 1
            print("  %s: %d rows" % (name, skip), flush=True)
            if len(rows) - 1 < PAGE:
                break
    print("%s: done, %d rows -> %s" % (name, skip, path))

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", default=os.path.join(ROOT, "data"))
    ap.add_argument("--state", default="TX")
    ap.add_argument("--only", choices=list(DATASETS), default=None)
    ap.add_argument("--claims-endpoint", default=DATASETS["claims"]["endpoint"],
                    help="dataset name after /api/open/v3/ (check the OpenFEMA data set page if FEMA renames it)")
    ap.add_argument("--policies-endpoint", default=DATASETS["policies"]["endpoint"])
    a = ap.parse_args()
    DATASETS["claims"]["endpoint"], DATASETS["policies"]["endpoint"] = a.claims_endpoint, a.policies_endpoint
    os.makedirs(a.out_dir, exist_ok=True)
    for k, cfg in DATASETS.items():
        if a.only in (None, k):
            fetch(k, cfg, a.out_dir, a.state)
