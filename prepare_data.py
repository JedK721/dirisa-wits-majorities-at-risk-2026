"""
Build the small data files the dashboard reads (data/*.parquet, data/municipalities.geojson).

Run once after the notebook has produced its outputs:
    python prepare_data.py --clean <path to the notebook's cleaned/ folder>

Inputs
  cleaned/ranking_2026.parquet            2026 risk ranking of the 141 majority councils (from the notebook)
  cleaned/already_contested_2026.parquet  the 72 councils with no majority in 2021 (from the notebook)
  cleaned/scoring_2026.parquet            by-election counts for the 141
  cleaned/lge_results_clean.parquet       local election results 2011-2021 (PR ballot -> party vote shares)
  cleaned/npe_results_clean.parquet       national election results 2014-2024 (2024 party vote shares)
  cleaned/municipality_registration_clean.parquet   registered voters (2026)
  cleaned/model_table.parquet             the majorities of 2011->2016 and 2016->2021 (past loss rates, model test)
  municipality_demographics_direct.csv    Stats SA Census 2022 population per municipality
  zaf_geo.zip                             Municipal Demarcation Board boundaries (via HDX, CC BY-IGO)
Only this script needs shapely (to simplify the map); the app itself does not.
"""
import argparse
import json
import zipfile
from pathlib import Path

import pandas as pd
from shapely.geometry import MultiPolygon, Polygon, mapping, shape
from shapely.geometry.polygon import orient

HERE = Path(__file__).parent
OUT = HERE / "data"

parser = argparse.ArgumentParser()
parser.add_argument("--clean", required=True, help="the notebook's cleaned/ folder")
parser.add_argument("--census", default=str(HERE / "data" / "municipality_demographics_direct.csv"))
parser.add_argument("--geo", default=str(HERE / "data" / "zaf_geo.zip"))
args = parser.parse_args()
CLEAN = Path(args.clean)

# ---- 1. One row per municipality (all 213) ---------------------------------------------
ranking = pd.read_parquet(CLEAN / "ranking_2026.parquet")
scoring = pd.read_parquet(CLEAN / "scoring_2026.parquet")[["MunCode", "share_t", "n_byelections", "n_flips"]]
majority = ranking.merge(scoring, on="MunCode", how="left").assign(status="Majority")
majority = majority.rename(columns={"raises risk": "raises_risk", "lowers risk": "lowers_risk", "share_t": "share_2021"})

hung = pd.read_parquet(CLEAN / "already_contested_2026.parquet").rename(columns={
    "Province": "province", "PartyName_largest": "party", "share_largest": "share_2021",
    "PartyName_second": "second_party", "share_second": "second_share"})
hung = hung.assign(status="No majority (coalition)")

mun = pd.concat([majority, hung], ignore_index=True)
assert len(mun) == 213 and not mun["MunCode"].duplicated().any()

reg = pd.read_parquet(CLEAN / "municipality_registration_clean.parquet")[["municipality_code", "registered_total"]]
pop = pd.read_csv(args.census)[["MunCode", "pop_total"]]
mun = (mun.merge(reg.rename(columns={"municipality_code": "MunCode", "registered_total": "registered_voters"}),
                 on="MunCode", how="left")
          .merge(pop.rename(columns={"pop_total": "population"}), on="MunCode", how="left"))
mun["province"] = mun["province"].str.title().str.replace("Kwazulu", "KwaZulu")
assert mun[["population", "registered_voters"]].notna().all().all()

# ---- 2. Party vote shares: local elections 2011-2021 (PR ballot) and national 2024 ------
lge = pd.read_parquet(CLEAN / "lge_results_clean.parquet", columns=["Year", "MunCode", "BallotType", "PartyName", "TotalValidVotes"])
lge = lge[lge["BallotType"] == "PR"].groupby(["Year", "MunCode", "PartyName"])["TotalValidVotes"].sum().rename("votes").reset_index()
lge["election"] = lge["Year"].astype(str) + " local"

npe = pd.read_parquet(CLEAN / "npe_results_clean.parquet", columns=["Year", "MunCode", "PartyName", "PartyVotes"])
npe = npe[npe["Year"] == 2024].groupby(["Year", "MunCode", "PartyName"])["PartyVotes"].sum().rename("votes").reset_index()
npe["election"] = "2024 national"

votes = pd.concat([lge, npe], ignore_index=True)
votes["share"] = votes["votes"] / votes.groupby(["election", "MunCode"])["votes"].transform("sum")
votes = votes[votes["MunCode"].isin(mun["MunCode"])]

# Keep parties with at least 5% in some election in that municipality; the rest become "Other"
big = votes.groupby(["MunCode", "PartyName"])["share"].transform("max") >= 0.05
votes.loc[~big, "PartyName"] = "OTHER"
history = (votes.groupby(["MunCode", "election", "Year", "PartyName"])["share"].sum().reset_index()
                .sort_values(["MunCode", "Year", "share"], ascending=[True, True, False]))

# Check: the 2021 local share of the majority party matches the notebook's share_t
chk = majority[["MunCode", "party", "share_2021"]].merge(
    history[history["election"] == "2021 local"], left_on=["MunCode", "party"], right_on=["MunCode", "PartyName"])
assert len(chk) == 141 and (chk["share_2021"] - chk["share"]).abs().max() < 1e-9

# ---- 3. Map: simplify the MDB boundaries so the page loads fast -------------------------
geo = json.loads(zipfile.ZipFile(args.geo).read("zaf_admin3.geojson"))
features = []
for f in geo["features"]:
    g = shape(f["geometry"]).simplify(0.01, preserve_topology=True)
    # Plotly's map projection (d3-geo) expects clockwise outer rings; the other way round fills the whole globe
    if isinstance(g, Polygon):
        g = orient(g, sign=-1.0)
    elif isinstance(g, MultiPolygon):
        g = MultiPolygon([orient(part, sign=-1.0) for part in g.geoms])
    gj = json.loads(json.dumps(mapping(g)), parse_float=lambda x: round(float(x), 4))
    features.append({"type": "Feature", "id": f["properties"]["adm3_name1"],
                     "properties": {"code": f["properties"]["adm3_name1"], "name": f["properties"]["adm3_name"]},
                     "geometry": gj})
assert {f["id"] for f in features} == set(mun["MunCode"])

# Province borders (drawn as lines on top of the councils) and a label point per province
prov = json.loads(zipfile.ZipFile(args.geo).read("zaf_admin1.geojson"))
prov_features = []
for f in prov["features"]:
    g = shape(f["geometry"]).simplify(0.01, preserve_topology=True)
    gj = json.loads(json.dumps(mapping(g)), parse_float=lambda x: round(float(x), 4))
    prov_features.append({"type": "Feature", "properties": {
        "name": f["properties"]["adm1_name"].replace("Nothern Cape", "Northern Cape"),   # typo in the source file
        "label_lat": f["properties"]["center_lat"], "label_lon": f["properties"]["center_lon"]}, "geometry": gj})
assert {f["properties"]["name"] for f in prov_features} == set(mun["province"])

# ---- 4. Past majorities and the model's test result (the "What happened" and "How the model works" sections) ----
# One row per majority at the start of 2011->2016 (172) and 2016->2021 (186), exactly as in the notebook
past = pd.read_parquet(CLEAN / "model_table.parquet")
past_out = past[["transition", "MunCode", "MunName", "province", "party", "any_flip", "majority_lost"]].copy()
past_out["province"] = past_out["province"].str.title().str.replace("Kwazulu", "KwaZulu")
assert past_out.groupby("transition").size().tolist() == [172, 186]

# The notebook's main test: logistic regression trained on 2011->2016, tested on 2016->2021
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import confusion_matrix
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

TEST_FEATURES = ["margin", "national_swing", "avg_byelection_swing", "any_flip", "has_byelection_swing"]
train, test = past[past["transition"] == "2011→2016"], past[past["transition"] == "2016→2021"]
lr = make_pipeline(StandardScaler(), LogisticRegression(class_weight="balanced", max_iter=1000))
lr.fit(train[TEST_FEATURES].assign(period_2016=0), train["majority_lost"])
scores = lr.predict_proba(test[TEST_FEATURES].assign(period_2016=1))[:, 1]
tn, fp, fn, tp = confusion_matrix(test["majority_lost"], scores >= 0.5).ravel()
top20 = test["majority_lost"].to_numpy()[scores.argsort()[::-1][:20]]
model_test = {"trained_on": "2011→2016", "tested_on": "2016→2021", "kept_correct": int(tn), "false_alarms": int(fp),
              "missed": int(fn), "caught": int(tp), "top20_lost": int(top20.sum())}
print("model test:", model_test)

OUT.mkdir(exist_ok=True)
past_out.to_parquet(OUT / "past_majorities.parquet", index=False)
(OUT / "model_test.json").write_text(json.dumps(model_test, indent=1))
(OUT / "provinces.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": prov_features}))
mun.to_parquet(OUT / "municipalities.parquet", index=False)
history.to_parquet(OUT / "vote_history.parquet", index=False)
(OUT / "municipalities.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": features}))
print("municipalities:", mun.shape, "| vote history:", history.shape,
      "| geojson:", round((OUT / "municipalities.geojson").stat().st_size / 1e6, 1), "MB")
