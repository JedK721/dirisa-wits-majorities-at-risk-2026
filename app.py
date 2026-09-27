"""
2026 local government elections: which council majorities are at risk?
Streamlit dashboard. Run with:  streamlit run app.py
All data comes from data/ (built by prepare_data.py from the notebook's outputs); the risk scores are
calculated here by the saved model, models/final_model.joblib.
"""
import json
import re
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

st.set_page_config(page_title="Majorities at risk in 2026", page_icon="🗳️", layout="wide")
DATA = Path(__file__).parent / "data"
MODEL_FILE = Path(__file__).parent / "models" / "final_model.joblib"

# TODO(JD): paste the link to the project notebook (e.g. the Colab link); the footer leaves it out while empty
NOTEBOOK_URL = ""
DATA_AS_AT = "27 September 2026"   # the date data/ was last rebuilt with prepare_data.py

# ---- Theme (light/dark mode) -----------------------------------------------------------
# st.context.theme reports the viewer's chosen theme (Light / Dark / "Use system setting"
# resolves to whichever is active). A few colours below (province borders, chart text,
# the 50% line) were hardcoded dark greys that disappear on a dark background.
try:
    DARK = st.context.theme.type == "dark"
except Exception:
    DARK = False
TEXT_COLOUR = "#E8EAED" if DARK else "#2B2F36"
BORDER_COLOUR = "#9AA1AC" if DARK else "#2B2F36"
GRIDLINE_COLOUR = "#4A4F58" if DARK else "#E6E9EC"
PLOTLY_TEMPLATE = "plotly_dark" if DARK else "plotly_white"


def themed(fig, **layout_kwargs):
    """Apply the current light/dark theme to a plotly figure: transparent background so it
    matches the page, and text/gridline colours that stay readable either way."""
    fig.update_layout(template=PLOTLY_TEMPLATE, paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                      font=dict(color=TEXT_COLOUR), **layout_kwargs)
    return fig

# Same colours as the notebook: parties in colours voters know, grey for "no majority"
PARTY_COLOURS = {
    "ANC": "#007A4D", "DA": "#0058A3", "EFF": "#B5121B", "IFP": "#F1B434", "MK": "#1F1F1F",
    "FF Plus": "#E07B39", "PA": "#6F4E7C", "ActionSA": "#0B84A5", "ATM": "#8D6E63",
    "ACDP": "#7CB342", "UDM": "#C2185B", "Other": "#B0B0B0",
}
HUNG_COLOUR = "#D5DADF"
# Charts that are not about a party use the notebook's two non-party colours
NEUTRAL = "#8C99A6"     # ordinary data
HIGHLIGHT = "#E4572E"   # losses / risk
EXTRA_COLOURS = ["#5E81AC", "#A3BE8C", "#B48EAD", "#D08770", "#88C0D0", "#EBCB8B"]
SHORT_NAMES = {
    "AFRICAN NATIONAL CONGRESS": "ANC", "DEMOCRATIC ALLIANCE": "DA", "INKATHA FREEDOM PARTY": "IFP",
    "ECONOMIC FREEDOM FIGHTERS": "EFF", "UMKHONTO WESIZWE": "MK", "VRYHEIDSFRONT PLUS": "FF Plus",
    "PATRIOTIC ALLIANCE": "PA", "ACTIONSA": "ActionSA", "AFRICAN TRANSFORMATION MOVEMENT": "ATM",
    "AFRICAN CHRISTIAN DEMOCRATIC PARTY": "ACDP", "UNITED DEMOCRATIC MOVEMENT": "UDM", "OTHER": "Other",
}
ELECTIONS = ["2011 local", "2016 local", "2021 local", "2024 national"]
# Province label positions (lon, lat), moved where the default centre point sits under busy councils
LABEL_POSITIONS = {"KwaZulu-Natal": (29.75, -28.75), "Mpumalanga": (30.35, -25.35), "Western Cape": (20.6, -33.1),
                   "Gauteng": (28.1, -25.95)}
# Well-known towns whose name doesn't match their council's official name. A starting list, not exhaustive -
# add to it as people search for towns that don't turn up (matched as a substring of MunName, so "Msunduzi"
# below matches a council officially named e.g. "Msunduzi Local Municipality").
TOWN_TO_COUNCIL = {
    "pietermaritzburg": "Msunduzi", "durban": "eThekwini", "cape town": "Cape Town", "johannesburg": "Johannesburg",
    "soweto": "Johannesburg", "sandton": "Johannesburg", "pretoria": "Tshwane", "centurion": "Tshwane",
    "hammanskraal": "Tshwane", "port elizabeth": "Nelson Mandela Bay", "gqeberha": "Nelson Mandela Bay",
    "uitenhage": "Nelson Mandela Bay", "kariega": "Nelson Mandela Bay", "bloemfontein": "Mangaung",
    "east london": "Buffalo City", "kimberley": "Sol Plaatje", "paarl": "Drakenstein", "worcester": "Breede Valley",
    "vereeniging": "Emfuleni", "vanderbijlpark": "Emfuleni", "sasolburg": "Metsimaholo", "welkom": "Matjhabeng",
    "richards bay": "uMhlathuze", "empangeni": "uMhlathuze", "klerksdorp": "Matlosana", "potchefstroom": "JB Marks",
    "middelburg": "Steve Tshwete", "witbank": "Emalahleni", "emalahleni": "Emalahleni", "secunda": "Govan Mbeki",
    "bethal": "Govan Mbeki", "ermelo": "Msukaligwa", "kroonstad": "Moqhaka", "bethlehem": "Dihlabeng",
    "queenstown": "Enoch Mgijima", "komani": "Enoch Mgijima", "grahamstown": "Makana", "makhanda": "Makana",
    "vryheid": "AbaQulusi", "thohoyandou": "Thulamela", "giyani": "Greater Giyani", "tzaneen": "Greater Tzaneen",
    "phalaborwa": "Ba-Phalaborwa", "standerton": "Lekwa", "krugersdorp": "Mogale City", "carletonville": "Merafong",
    "fochville": "Merafong", "springs": "Ekurhuleni", "boksburg": "Ekurhuleni", "benoni": "Ekurhuleni",
    "kempton park": "Ekurhuleni", "germiston": "Ekurhuleni", "alberton": "Ekurhuleni", "mthatha": "King Sabata",
    "butterworth": "Mnquma", "graaff-reinet": "Beyers Naude", "springbok": "Nama Khoi", "kuruman": "Ga-Segonyana",
    "brits": "Madibeng", "lydenburg": "Thaba Chweu", "mashishing": "Thaba Chweu", "sabie": "Thaba Chweu",
    "barberton": "Mbombela", "white river": "Mbombela", "nelspruit": "Mbombela", "mbombela": "Mbombela",
}
# Towns whose council name is shared by councils in two provinces
TOWN_PROVINCE = {"witbank": "Mpumalanga"}


def short(party):
    return SHORT_NAMES.get(party, party.title())


def lighten(hex_colour, amount=0.65):
    # Mix a colour with white: used to fade the councils outside the at-risk group
    rgb = [int(hex_colour[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{int(c + (255 - c) * amount):02x}" for c in rgb)


def colour(party_short):
    if party_short in PARTY_COLOURS:
        return PARTY_COLOURS[party_short]
    return EXTRA_COLOURS[sum(map(ord, party_short)) % len(EXTRA_COLOURS)]


# Shown while the data and model load, instead of Streamlit's default "Running load()..."
LOADING_MESSAGE = "Loading the data, because no data left behind, after all..."


@st.cache_data(show_spinner=LOADING_MESSAGE)
def load():
    mun = pd.read_parquet(DATA / "municipalities.parquet")
    mun["party_short"] = mun["party"].map(short)
    mun["group"] = mun["party_short"].where(mun["status"] == "Majority", "No majority")
    history = pd.read_parquet(DATA / "vote_history.parquet")
    history["party_short"] = history["PartyName"].map(short)
    geojson = json.loads((DATA / "municipalities.geojson").read_text())
    # Bounding box of each council (min lon, max lon, min lat, max lat): used to frame the map
    bbox = {}
    for f in geojson["features"]:
        geom = f["geometry"]
        polygons = [geom["coordinates"]] if geom["type"] == "Polygon" else geom["coordinates"]
        pts = [pt for polygon in polygons for ring in polygon for pt in ring]
        bbox[f["id"]] = (min(p[0] for p in pts), max(p[0] for p in pts), min(p[1] for p in pts), max(p[1] for p in pts))
    # Province borders: each province's rings as one line, separated by gaps (None)
    provinces = {}
    for f in json.loads((DATA / "provinces.geojson").read_text())["features"]:
        geom = f["geometry"]
        polygons = [geom["coordinates"]] if geom["type"] == "Polygon" else geom["coordinates"]
        lon, lat = [], []
        for polygon in polygons:
            for ring in polygon:
                lon += [pt[0] for pt in ring] + [None]
                lat += [pt[1] for pt in ring] + [None]
        provinces[f["properties"]["name"]] = (lon, lat, f["properties"]["label_lon"], f["properties"]["label_lat"])
    return mun, history, geojson, provinces, bbox


@st.cache_resource(show_spinner=LOADING_MESSAGE)
def load_model():
    # The final model from the notebook: a logistic regression (scaler + model in one pipeline)
    bundle = joblib.load(MODEL_FILE)
    return bundle["model"], bundle["features"]


@st.cache_data(show_spinner=LOADING_MESSAGE)
def load_past():
    # The majorities of 2011->2016 and 2016->2021 (as in the notebook), and the model's test on 2016->2021
    past = pd.read_parquet(DATA / "past_majorities.parquet")
    model_test = json.loads((DATA / "model_test.json").read_text())
    return past, model_test


def model_inputs(df):
    # The five features the model uses, in its order; 2026 is scored as the most recent period
    return df.assign(period_2016=1)[FEATURES].astype(float)


def _inside(lon, lat, ring):
    # Ray casting: a point is inside a ring if a line going east from it crosses the ring's edge an odd number of times
    inside = False
    for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]):
        if (y1 > lat) != (y2 > lat) and lon < x1 + (lat - y1) * (x2 - x1) / (y2 - y1):
            inside = not inside
    return inside


def council_at(lon, lat):
    # The council whose boundary contains the point; if the point falls in a gap left by the simplified
    # boundaries (within about 2 km), the council with the nearest boundary point
    nearby = [f for f in geojson["features"]
              if bbox[f["id"]][0] - 0.02 <= lon <= bbox[f["id"]][1] + 0.02 and bbox[f["id"]][2] - 0.02 <= lat <= bbox[f["id"]][3] + 0.02]
    for f in nearby:
        geom = f["geometry"]
        polygons = [geom["coordinates"]] if geom["type"] == "Polygon" else geom["coordinates"]
        if any(_inside(lon, lat, polygon[0]) and not any(_inside(lon, lat, hole) for hole in polygon[1:])
               for polygon in polygons):
            return f["id"]
    distances = {f["id"]: min((p[0] - lon) ** 2 + (p[1] - lat) ** 2
                              for polygon in ([f["geometry"]["coordinates"]] if f["geometry"]["type"] == "Polygon"
                                              else f["geometry"]["coordinates"])
                              for ring in polygon for p in ring)
                 for f in nearby}
    return min(distances, key=distances.get) if distances and min(distances.values()) < 0.02 ** 2 else None


# "Use my location" button: the browser asks the visitor's permission, then sends back the coordinates
locate_button = st.components.v2.component(
    "locate_me",
    html='<button type="button">📍 Use my location</button><span class="status"></span>',
    css="""
    button { font: inherit; padding: 0.45rem 0.9rem; border-radius: 0.5rem; cursor: pointer;
             border: 1px solid rgba(128, 128, 128, 0.45); color: var(--st-text-color, inherit);
             background: var(--st-secondary-background-color, transparent); }
    button:hover { border-color: var(--st-primary-color); color: var(--st-primary-color); }
    .status { margin-left: 0.7rem; opacity: 0.75; }
    """,
    js="""
    export default function(component) {
        const { parentElement, setTriggerValue } = component;
        const button = parentElement.querySelector("button");
        const status = parentElement.querySelector(".status");
        button.onclick = () => {
            if (!navigator.geolocation) { setTriggerValue("location", {error: "unsupported"}); return; }
            status.textContent = "Finding your location…";
            navigator.geolocation.getCurrentPosition(
                (pos) => { status.textContent = "";
                           setTriggerValue("location", {lat: pos.coords.latitude, lon: pos.coords.longitude}); },
                (err) => { status.textContent = "";
                           setTriggerValue("location", {error: err.code === 1 ? "denied" : "unavailable"}); },
                {timeout: 15000, maximumAge: 600000});
        };
    }
    """,
)


mun, history, geojson, borders, bbox = load()
past, model_test = load_past()
model, FEATURES = load_model()

# Shareable council links: ?council=KZN291 opens that council's card directly.
_qp_code = st.query_params.get("council")
if _qp_code in set(mun["MunCode"]) and "selected_code" not in st.session_state:
    st.session_state["selected_code"] = _qp_code

# Score the 141 majorities with the saved model (higher score = more at risk), then rank them
majority_rows = mun["status"] == "Majority"
mun.loc[majority_rows, "risk_score"] = model.decision_function(model_inputs(mun[majority_rows]))
mun.loc[majority_rows, "notebook_rank"] = mun.loc[majority_rows, "risk_rank"]
mun.loc[majority_rows, "risk_rank"] = mun.loc[majority_rows, "risk_score"].rank(ascending=False, method="first")
if not (mun.loc[majority_rows, "risk_rank"] == mun.loc[majority_rows, "notebook_rank"]).all():
    st.warning("The ranking calculated here differs from the notebook's: check that data/ and models/ come from the same run.")

# ---- Controls -------------------------------------------------------------------------
st.sidebar.header("Explore")
top_n = st.sidebar.select_slider(
    "Show the majorities most at risk", options=[0, 20, 40, 60], value=20,
    format_func=lambda n: "Off" if n == 0 else f"Top {n}")
provinces = ["All provinces"] + sorted(mun["province"].unique())
province = st.sidebar.selectbox("Province", provinces)
groups = ["All councils", "ANC majorities", "DA majorities", "IFP majorities", "No majority (coalition)"]
group_filter = st.sidebar.selectbox("Council type", groups)
st.sidebar.caption("Risk is calculated live by the project's model (a logistic regression trained on the "
                   "2011→2016 and 2016→2021 local elections). It ranks councils from most to least at risk; "
                   "it is not a percentage chance.")

view = mun.copy()
if province != "All provinces":
    view = view[view["province"] == province]
if group_filter == "No majority (coalition)":
    view = view[view["status"] != "Majority"]
elif group_filter != "All councils":
    view = view[view["group"] == group_filter.split()[0]]
view["at_risk"] = (view["risk_rank"] <= top_n) & (top_n > 0)

# ---- Headline ----------------------------------------------------------------------------
st.title("2026 local elections: which council majorities are at risk?")
st.markdown("In 2021, one party won an outright majority in **141** of South Africa's 213 councils. "
            "The other **72** had no majority and are run by coalitions. "
            "This page shows who governs each council today and which majorities are most at risk of falling in 2026.")

at_risk = view[view["at_risk"]]
c1, c2, c3, c4 = st.columns(4)
c1.metric("Councils with a majority", int((view["status"] == "Majority").sum()))
c2.metric("Councils with no majority", int((view["status"] != "Majority").sum()))
c3.metric(f"Majorities at risk (top {top_n})" if top_n else "Majorities at risk", len(at_risk) if top_n else "—")
c4.metric("People living in at-risk councils",
          f"{at_risk['population'].sum() / 1e6:.1f} million" if top_n else "—",
          help="Census 2022 population. Registered voters in these councils: "
               f"{at_risk['registered_voters'].sum() / 1e6:.2f} million.")

# ---- Map and party summary ---------------------------------------------------------------
map_col, side_col = st.columns([3, 2])

with map_col:
    map_year = st.radio(
        "Colour the map by:",
        ["2021 local election", "2024 national election", "How close are the 72 hung councils?"],
        horizontal=True, key="map_year",
        help="2024 shows whichever party won the most votes in each council at the 2024 national election - "
             "not a local majority, so it can flip a council that still has an ANC (say) local majority. Useful "
             "for spotting swings, like the MK party's rise in KwaZulu-Natal and Mpumalanga, before they show up "
             "in a local election. The closeness option shades only the 72 councils with no majority by how "
             "close the top two parties were in 2021.")
    is_2021 = map_year == "2021 local election"
    is_closeness = map_year == "How close are the 72 hung councils?"
    st.subheader(
        ("Who holds each council's majority" + (f", and the {top_n} most at risk" if top_n else "")) if is_2021
        else "How close are the 72 councils with no majority?" if is_closeness
        else "Largest party at the 2024 national election, by council")

    map_df = view
    if is_closeness:
        maj_d, hung_d = map_df[map_df["status"] == "Majority"], map_df[map_df["status"] != "Majority"]
        fig = go.Figure()
        if not maj_d.empty:
            fig.add_trace(go.Choropleth(
                geojson=geojson, featureidkey="properties.code", locations=maj_d["MunCode"],
                z=[1] * len(maj_d), colorscale=[[0, "#EDEFF2"], [1, "#EDEFF2"]], showscale=False, showlegend=False,
                text=[f"<b>{r.MunName}</b> ({r.province})<br>Has a majority ({r.party_short}) - not shown here"
                     for r in maj_d.itertuples()],
                hovertemplate="%{text}<extra></extra>", marker=dict(line=dict(color="white", width=0.4))))
        if not hung_d.empty:
            fig.add_trace(go.Choropleth(
                geojson=geojson, featureidkey="properties.code", locations=hung_d["MunCode"],
                z=hung_d["gap_points"], zmin=0, zmax=max(hung_d["gap_points"].max(), 1),
                colorscale="OrRd", reversescale=True, showscale=True,
                colorbar=dict(title="Gap (points)", thickness=14, len=0.7),
                text=[f"<b>{r.MunName}</b> ({r.province})<br>{r.party_short} {r.share_2021:.1%} vs "
                     f"{short(r.second_party)} {r.second_share:.1%}<br>Gap: {r.gap_points:.1f} points"
                     for r in hung_d.itertuples()],
                hovertemplate="%{text}<extra></extra>", marker=dict(line=dict(color="#111111", width=0.6))))
        st.caption("Darker red: the top two parties were closer together in 2021 (more contested). Councils "
                  "with a majority are shown in pale grey.")
    else:
        if is_2021:
            order = ["ANC", "DA", "IFP", "No majority"]
        else:
            # Not a local majority: whichever party polled highest in that council at the 2024 national ballot.
            nat_2024 = history[history["election"] == "2024 national"]
            winners = (nat_2024.loc[nat_2024.groupby("MunCode")["share"].idxmax(), ["MunCode", "party_short", "share"]]
                       .rename(columns={"party_short": "party_2024"}))
            # party_short stays the 2021 party, for the "2021 local majority" line in the hover
            map_df = view.drop(columns=["group"]).merge(winners, on="MunCode", how="left")
            map_df["group"] = map_df["party_2024"].fillna("No 2024 result")
            map_df["at_risk"] = False
            order = ["ANC", "MK", "DA", "EFF", "IFP"]

        groups_present = [g for g in order + sorted(set(map_df["group"]) - set(order)) if g in set(map_df["group"])]
        swatches = " &nbsp; ".join(
            f'<span style="display:inline-block;width:12px;height:12px;background:{HUNG_COLOUR if g in ("No majority", "No 2024 result") else colour(g)};'
            f'border-radius:2px;vertical-align:middle"></span> {"No majority (coalition)" if g == "No majority" else "No 2024 result" if g == "No 2024 result" else g + (" majority" if is_2021 else " won")}'
            for g in groups_present)
        swatches += (f' &nbsp; <span style="display:inline-block;width:16px;border-top:2px dashed {BORDER_COLOUR};'
                     'vertical-align:middle"></span> Province border')
        if top_n and is_2021:
            # Filled grey so the black outline also shows on a dark background
            swatches += (f' &nbsp; <span style="display:inline-block;width:12px;height:12px;border:2px solid #111;background:{HUNG_COLOUR};'
                         f'vertical-align:middle"></span> Top {top_n} at risk (others shown lighter)')
        st.markdown(f'<div style="font-size:0.85rem">{swatches}</div>', unsafe_allow_html=True)

        fig = go.Figure()
        for grp in groups_present:
            for risky in (False, True):
                d = map_df[(map_df["group"] == grp) & (map_df["at_risk"] == risky)]
                if d.empty:
                    continue
                base = HUNG_COLOUR if grp in ("No majority", "No 2024 result") else colour(grp)
                fill = lighten(base) if (top_n and not risky and is_2021 and grp != "No majority") else base
                if is_2021:
                    hover = [
                        (f"<b>{r.MunName}</b> ({r.province})<br>No majority in 2021<br>Largest party: {r.party_short} "
                         f"{r.share_2021:.1%}" if r.status != "Majority" else
                         f"<b>{r.MunName}</b> ({r.province})<br>{r.party_short} majority: {r.share_2021:.1%} "
                         f"({r.margin * 100:.1f} points above 50%)<br>Risk rank: {int(r.risk_rank)} of 141")
                        + f"<br>Population: {r.population:,.0f}"
                        for r in d.itertuples()]
                else:
                    hover = [
                        (f"<b>{r.MunName}</b> ({r.province})<br>{r.party_2024} won {r.share:.1%} of the 2024 "
                         f"national vote here" if pd.notna(r.share) else
                         f"<b>{r.MunName}</b> ({r.province})<br>No 2024 national result on file")
                        + f"<br>2021 local majority: {(r.party_short + ' ' + f'{r.share_2021:.1%}') if r.status == 'Majority' else 'none (coalition)'}"
                        for r in d.itertuples()]
                fig.add_trace(go.Choropleth(
                    geojson=geojson, featureidkey="properties.code", locations=d["MunCode"],
                    z=[1] * len(d), colorscale=[[0, fill], [1, fill]], showscale=False, showlegend=False,
                    text=hover, hovertemplate="%{text}<extra></extra>",
                    marker=dict(line=dict(color="#111111" if risky else "white", width=2.2 if risky else 0.4)),
                ))
    # Province borders on top (only the selected province when filtered, so the map still zooms in)
    shown = {k: v for k, v in borders.items() if province in ("All provinces", k)}
    fig.add_trace(go.Scattergeo(lon=sum((v[0] for v in shown.values()), []), lat=sum((v[1] for v in shown.values()), []),
                                mode="lines", hoverinfo="skip", showlegend=False,
                                line=dict(color=BORDER_COLOUR, width=2, dash="dash")))
    label_pos = {k: LABEL_POSITIONS.get(k, (v[2], v[3])) for k, v in shown.items()}
    fig.add_trace(go.Scattergeo(lon=[p[0] for p in label_pos.values()], lat=[p[1] for p in label_pos.values()],
                                text=list(label_pos), mode="text", hoverinfo="skip", showlegend=False,
                                textfont=dict(size=11, color=TEXT_COLOUR)))
    # Frame the map on the councils shown; zoom level 1 is that frame, so it cannot be zoomed out
    # further than the whole country (or the chosen province), and in up to 12x
    boxes = [bbox[c] for c in map_df["MunCode"]] or list(bbox.values())
    pad = 0.3
    fig.update_geos(visible=False, projection_type="mercator",
                    lonaxis_range=[min(b[0] for b in boxes) - pad, max(b[1] for b in boxes) + pad],
                    lataxis_range=[min(b[2] for b in boxes) - pad, max(b[3] for b in boxes) + pad],
                    projection_minscale=1, projection_maxscale=12)
    fig.update_geos(bgcolor="rgba(0,0,0,0)")
    themed(fig, height=470, margin=dict(l=0, r=0, t=0, b=0), dragmode=False)
    event = st.plotly_chart(fig, width="stretch", on_select="rerun", selection_mode="points", key="map")
    if top_n and is_2021:
        st.caption(f"Outlined in black: the {top_n} majorities the model ranks most at risk. "
                   "Hover over a council for details, or click it to open its card below.")
    elif is_closeness:
        st.caption("Hover a hung council for the 2021 gap between its top two parties, or click it to open "
                  "its card below.")
    elif not is_2021:
        st.caption("Shows the 2024 national ballot counted within each council's boundaries, not a local "
                   "majority. Hover for details, or click a council to open its card below.")
    else:
        st.caption("Hover over a council for details, or click it to open its card below.")

    try:
        points = event.selection.points if event else []
        if points and points[0].get("location"):
            st.session_state["selected_code"] = points[0]["location"]
    except AttributeError:
        pass

with side_col:
    st.subheader("Majorities at risk, by party")
    maj = view[view["status"] == "Majority"]
    if maj.empty:
        st.info("No majority councils in this selection.")
    else:
        summary = (maj.groupby("party_short")
                      .agg(majorities=("MunCode", "size"), at_risk=("at_risk", "sum"),
                           people_at_risk=("population", lambda s: s[maj.loc[s.index, "at_risk"]].sum()))
                      .sort_values("majorities"))
        bars = go.Figure()
        group_label = f"in the top {top_n} most at risk" if top_n else "at risk"
        bars.add_trace(go.Bar(y=summary.index, x=summary["at_risk"], orientation="h", name="At risk",
                              marker_color=[colour(p) for p in summary.index],
                              text=summary["at_risk"], textposition="inside", insidetextfont=dict(color=["#2B2F36" if p == "IFP" else "white" for p in summary.index]),
                              hovertemplate=f"<b>%{{y}}</b>: %{{x}} majorities {group_label}<extra></extra>"))
        bars.add_trace(go.Bar(y=summary.index, x=summary["majorities"] - summary["at_risk"], orientation="h",
                              name="Not in the at-risk group", marker_color="#E6E9EC",
                              text=summary["majorities"] - summary["at_risk"], textposition="inside",
                              insidetextfont=dict(color="#2B2F36"), hovertemplate=f"<b>%{{y}}</b>: %{{x}} majorities not {group_label}<extra></extra>"))
        themed(bars, barmode="stack", height=230, margin=dict(l=0, r=0, t=10, b=0),
              xaxis_title="Majority councils", showlegend=False)
        bars.update_xaxes(gridcolor=GRIDLINE_COLOUR)
        bars.update_traces(textposition="auto", insidetextanchor="middle")
        # No toolbar on this small chart: it covered the top bar
        st.plotly_chart(bars, width="stretch", config={"displayModeBar": False})
        st.caption(f"Coloured part: majorities in the top {top_n} most at risk. Grey: the rest." if top_n
                   else "Move the slider on the left to see which majorities are most at risk.")
        if top_n:
            table = summary.sort_values("majorities", ascending=False).reset_index()
            table.columns = ["Party", "Majority councils", f"In the top {top_n}", "People in at-risk councils"]
            table["People in at-risk councils"] = (table["People in at-risk councils"] / 1e6).map(lambda v: f"{v:.2f} million")
            st.dataframe(table, hide_index=True, width="stretch")

    with st.expander("What does losing a majority mean?"):
        st.markdown(
            "A party loses its majority when it falls to **50% or less** of the vote. It does not mean the party is "
            "voted out: in the past, most parties that lost a majority **stayed the largest party** (54 of 68 cases "
            "in 2016 and 2021). The council then needs a **coalition**, which can make it harder to pass budgets "
            "and keep leadership stable.")
    with st.expander("How reliable is this?"):
        st.markdown(
            "- The model learned from the 2011→2016 and 2016→2021 local elections, using each council's **2021 margin**, "
            "the party's result at the **2024 national election**, and **by-elections** since 2021.\n"
            "- Tested on an election it had not seen: **17 of its 20 highest-risk councils really lost their majority in 2021**.\n"
            "- It is a **ranking of risk, not a percentage chance**.\n"
            "- Some 2024 national swings (largely the rise of the MK party) were bigger than anything seen in "
            "2011–2021, so the exact order of those councils should be read with care.")

# ---- Province summary -------------------------------------------------------------------
st.divider()
st.subheader("Where are the majorities at risk?")
mun["at_risk_overall"] = (mun["status"] == "Majority") & (top_n > 0) & (mun["risk_rank"] <= top_n)


def _prov_row(g):
    at_risk = g[g["at_risk_overall"]]
    return pd.Series({"Majority councils": int((g["status"] == "Majority").sum()),
                      "At risk": int(at_risk.shape[0]),
                      "People at risk (m)": round(at_risk["population"].sum() / 1e6, 2)})


prov_tbl = mun.groupby("province").apply(_prov_row, include_groups=False).reset_index().sort_values("At risk", ascending=False)
prov_tbl[["Majority councils", "At risk"]] = prov_tbl[["Majority councils", "At risk"]].astype(int)
if top_n:
    prov_fig = go.Figure(go.Bar(x=prov_tbl["province"], y=prov_tbl["At risk"], marker_color=HIGHLIGHT,
                                text=prov_tbl["At risk"], textposition="outside", customdata=prov_tbl["People at risk (m)"],
                                hovertemplate="<b>%{x}</b>: %{y} majorities at risk<br>%{customdata:.2f} million people<extra></extra>"))
    themed(prov_fig, height=280, margin=dict(l=0, r=0, t=10, b=0), xaxis_title="",
          yaxis_title=f"Majorities in the top {top_n} at risk")
    prov_fig.update_xaxes(gridcolor=GRIDLINE_COLOUR)
    prov_fig.update_yaxes(gridcolor=GRIDLINE_COLOUR)
    st.plotly_chart(prov_fig, width="stretch")
    st.caption("Counts every majority in the top group nationally, independent of the province filter above, "
              "so provinces can be compared at a glance.")
else:
    st.dataframe(prov_tbl.rename(columns={"province": "Province"}), hide_index=True, width="stretch")
    st.caption("Move the 'Show the majorities most at risk' slider in the sidebar to see risk by province.")

with st.expander("Glossary"):
    st.markdown(
        "- **Majority**: one party winning more than 50% of the vote (the PR ballot) in a council - full "
        "control, without needing a coalition partner.\n"
        "- **Hung council**: no party reached 50% of the vote, so the council is (or would be) run by a "
        "coalition.\n"
        "- **Coalition**: two or more parties agreeing to jointly run a council, typically because none won a "
        "majority alone.\n"
        "- **PR ballot**: the party ('proportional representation') ballot in local elections, used throughout "
        "this dashboard to work out vote shares; councils also have separate ward seats.\n"
        "- **By-election**: a vote held in a single ward between general elections - for example after a "
        "councillor resigns or dies - that can change which party holds that ward.\n"
        "- **Margin**: how many percentage points above 50% a majority party's 2021 vote share was; the buffer "
        "it can lose before falling below a majority.")

# ---- What happened 2011-2021 ------------------------------------------------------------
st.divider()
st.subheader("What happened in 2011-2021")
LOCAL_ELECTIONS = ["2011 local", "2016 local", "2021 local"]
top_share = (history[history["election"].isin(LOCAL_ELECTIONS)]
            .groupby(["election", "MunCode"])["share"].max().reset_index())
top_share["majority"] = top_share["share"] > 0.5

# Chart 1: majority vs hung councils at each election (a majority means >50% of the PR-ballot vote, not seats)
chart1 = (top_share.groupby("election")["majority"].agg(Majority="sum", n="count").reindex(LOCAL_ELECTIONS))
chart1["No majority"] = chart1["n"] - chart1["Majority"]
fig1 = go.Figure()
fig1.add_trace(go.Bar(x=chart1.index, y=chart1["Majority"], name="Majority", marker_color=NEUTRAL))
fig1.add_trace(go.Bar(x=chart1.index, y=chart1["No majority"], name="No majority", marker_color=HIGHLIGHT))
themed(fig1, barmode="stack", height=300, margin=dict(l=0, r=0, t=10, b=0), yaxis_title="Councils",
      legend=dict(orientation="h", y=-0.15))
fig1.update_yaxes(gridcolor=GRIDLINE_COLOUR)
st.plotly_chart(fig1, width="stretch")
with st.expander("About this chart"):
    st.markdown("A majority here means more than 50% of the **vote** on the PR ballot, not of council seats. "
                "Councils whose boundaries changed before a given election may be missing from it, which is "
                "why the totals below don't always add to 213.")


# Loss rates use the notebook's majorities: a majority is lost when that party falls to 50% or less
chart2 = past.groupby("transition")["majority_lost"].agg(lost="sum", n="size")
chart2["rate"] = chart2["lost"] / chart2["n"]
fig2 = go.Figure(go.Bar(x=chart2.index, y=chart2["rate"] * 100, marker_color=[NEUTRAL, HIGHLIGHT],
                        text=[f"{r:.0%} ({l} of {n})" for r, l, n in zip(chart2["rate"], chart2["lost"], chart2["n"])],
                        textposition="outside", hovertemplate="%{x}: %{y:.1f}% of majorities lost<extra></extra>"))
themed(fig2, height=260, margin=dict(l=0, r=0, t=10, b=0), yaxis_title="Share of majorities lost (%)",
       yaxis_range=[0, chart2["rate"].max() * 100 * 1.25])
fig2.update_yaxes(gridcolor=GRIDLINE_COLOUR)
st.plotly_chart(fig2, width="stretch")
with st.expander("About this chart"):
    st.markdown("Of the councils with a majority at the start of each period, the share where that party fell to "
                "50% or less of the vote by the end of it.")

# Chart 8: loss rate with vs without a ward flipped at a by-election in the same period
st.markdown("**Were by-elections an early warning?**")
chart8 = past.groupby(["transition", "any_flip"])["majority_lost"].agg(lost="sum", n="size").reset_index()
chart8["rate"] = chart8["lost"] / chart8["n"]
fig8 = go.Figure()
for flag, bar_colour, name in [(0, NEUTRAL, "No flipped by-election"), (1, HIGHLIGHT, "At least one ward flipped")]:
    d = chart8[chart8["any_flip"] == flag]
    fig8.add_trace(go.Bar(x=d["transition"], y=d["rate"] * 100, name=name, marker_color=bar_colour,
                          text=[f"{r:.0%} ({l} of {n})" for r, l, n in zip(d["rate"], d["lost"], d["n"])],
                          textposition="outside", hovertemplate=f"{name}<br>" + "%{x}: %{y:.1f}% of majorities lost<extra></extra>"))
themed(fig8, barmode="group", height=300, margin=dict(l=0, r=0, t=10, b=0), yaxis_title="Share of majorities lost (%)",
       yaxis_range=[0, chart8["rate"].max() * 100 * 1.25], legend=dict(orientation="h", y=-0.15))
fig8.update_yaxes(gridcolor=GRIDLINE_COLOUR)
st.plotly_chart(fig8, width="stretch")
with st.expander("About this chart"):
    st.markdown("A 'flip' is a ward changing party at a by-election during the period. In 2016→2021, majorities "
                "fell far more often where a ward had flipped; in 2011→2016 the direction was the same, but with "
                "few losses the difference could be chance.")

st.markdown("**Where were majorities lost?**")
chart9 = (past.groupby(["province", "transition"])["majority_lost"].mean().mul(100)
              .unstack("transition").fillna(0))
fig9 = go.Figure()
fig9.add_trace(go.Bar(x=chart9.index, y=chart9["2011→2016"], name="2011→2016", marker_color=NEUTRAL))
fig9.add_trace(go.Bar(x=chart9.index, y=chart9["2016→2021"], name="2016→2021", marker_color=HIGHLIGHT))
themed(fig9, barmode="group", height=320, margin=dict(l=0, r=0, t=10, b=0), yaxis_title="Majorities lost (%)",
      legend=dict(orientation="h", y=-0.25))
fig9.update_yaxes(gridcolor=GRIDLINE_COLOUR)
st.plotly_chart(fig9, width="stretch")
with st.expander("About this chart"):
    st.markdown("Where majorities **were** lost, by province and period (not a forecast). Bars are loss rates, "
                "not party support - e.g. this is where KwaZulu-Natal's rate jumps between the two periods, "
                "while the Eastern Cape's stays low.")

# ---- How the model works -----------------------------------------------------------------
st.divider()
st.subheader("How the model works")
matters_tab, test_tab = st.tabs(["What matters most", "Test result"])
with matters_tab:
    lr_step = model.named_steps["logisticregression"]
    scaler_step = model.named_steps["standardscaler"]
    FEATURE_LABELS = {"margin": "2021 margin, +10 points", "national_swing": "2024 national swing, +10 points",
                      "avg_byelection_swing": "Avg. by-election swing, +10 points",
                      "any_flip": "A ward flipped at a by-election", "has_byelection_swing": "Had a by-election since 2021"}
    # margin and national_swing are stored as fractions (0.10 = 10 points); avg_byelection_swing is already in points
    STEP = {"margin": 0.10, "national_swing": 0.10, "avg_byelection_swing": 10.0, "any_flip": 1.0, "has_byelection_swing": 1.0}
    odds_rows = [{"feature": FEATURE_LABELS[f], "odds_ratio": float(np.exp(c / s * STEP[f]))}
                for f, c, s in zip(FEATURES, lr_step.coef_[0], scaler_step.scale_) if f in FEATURE_LABELS]
    odds_df = pd.DataFrame(odds_rows).sort_values("odds_ratio", key=lambda s: (np.log(s)).abs(), ascending=True)
    fig_odds = go.Figure(go.Bar(x=odds_df["odds_ratio"], y=odds_df["feature"], orientation="h",
                                marker_color=[HIGHLIGHT if v > 1 else NEUTRAL for v in odds_df["odds_ratio"]],
                                hovertemplate="%{y}: %{x:.2f}x the odds<extra></extra>"))
    fig_odds.add_vline(x=1, line_dash="dash", line_color=BORDER_COLOUR)
    themed(fig_odds, height=280, margin=dict(l=0, r=0, t=10, b=0), xaxis_title="Odds ratio (log scale)")
    fig_odds.update_xaxes(gridcolor=GRIDLINE_COLOUR, type="log", tickvals=[0.05, 0.1, 0.2, 0.5, 1, 2, 5],
                          ticktext=["0.05", "0.1", "0.2", "0.5", "1", "2", "5"])
    st.plotly_chart(fig_odds, width="stretch")
    st.caption("Calculated live from the saved model's coefficients. Orange bars (above 1) raise the risk of "
              "losing a majority; grey bars (below 1) lower it. The 2021 margin and the 2024 national swing "
              "have by far the biggest effect on the ranking.")
with test_tab:
    st.markdown(
        "- The model learned from the 2011→2016 and 2016→2021 local elections.\n"
        f"- Tested on an election it had not seen: **{model_test['top20_lost']} of its 20 highest-risk councils "
        "really lost their majority in 2021**.\n"
        "- It is a **ranking of risk, not a percentage chance**.")
    # The notebook's main test: trained on 2011→2016 only, then asked about every 2016→2021 majority
    mt = model_test
    st.markdown(f"**Every majority in the test ({mt['tested_on']}), after training on {mt['trained_on']} only:**")
    st.dataframe(pd.DataFrame({
        "": [f"Really lost ({mt['caught'] + mt['missed']})", f"Really kept ({mt['kept_correct'] + mt['false_alarms']})"],
        "Flagged as at risk": [f"{mt['caught']} caught", f"{mt['false_alarms']} false alarms"],
        "Not flagged": [f"{mt['missed']} missed", f"{mt['kept_correct']} correctly left alone"],
    }), hide_index=True, width="stretch")
    st.caption(f"The model caught {mt['caught']} of the {mt['caught'] + mt['missed']} majorities that were lost, "
               f"and {mt['false_alarms']} of the councils it flagged kept their majority.")
    st.caption("Accuracy alone can mislead on a question like this one, where the great majority of councils "
              "keep their majority in any given period: a model that always predicted 'no change' would score "
              "well on accuracy while catching none of the councils that actually flip.")

# ---- Find your council: location or town name ---------------------------------------------
st.divider()
st.subheader("Find your council")
located = locate_button(key="locate", on_location_change=lambda: None)
if located.location:
    loc = located.location
    if "error" in loc:
        st.session_state["located"] = {"error": loc["error"]}
    else:
        found_code = council_at(loc["lon"], loc["lat"])
        st.session_state["located"] = {"code": found_code}
        if found_code:
            st.session_state["selected_code"] = found_code
where = st.session_state.get("located")
if where and where.get("code"):
    here = mun.set_index("MunCode").loc[where["code"]]
    st.success(f"📍 You're in **{here['MunName']}** ({here['province']}). Its card is open below.")
    st.caption("Near a council boundary this can pick the neighbouring council: if so, choose yours in "
               "'Look up a council' below.")
elif where and where.get("error") == "denied":
    st.warning("Location access is blocked for this page. Allow it in your browser's site settings, or search "
               "by town name below.")
elif where and "error" in where:
    st.warning("Your location isn't available right now. Search by town name below instead.")
elif where:
    st.warning("That location isn't inside a South African municipality. Search by town name below instead.")
else:
    st.caption("Your browser asks before sharing your location. It is only used to find your council and is "
               "not stored.")

town_query = st.text_input("Or search by town or city (e.g. Pietermaritzburg, Soweto, Nelspruit)", key="town_search")
if town_query and len(town_query.strip()) < 3:
    st.info("Type at least 3 letters of the town's name.")
elif town_query:
    q = town_query.strip().lower()
    # An exact town, a town the text starts, or a town named inside the text (e.g. "Durban North")
    town_key = q if q in TOWN_TO_COUNCIL else next(
        (town for town in TOWN_TO_COUNCIL if town.startswith(q) or town in q), None)
    target_name = TOWN_TO_COUNCIL.get(town_key)
    pattern = re.escape(target_name) if target_name else re.escape(town_query.strip())
    candidates = mun[mun["MunName"].str.contains(pattern, case=False, na=False, regex=True)]
    if town_key in TOWN_PROVINCE:
        candidates = candidates[candidates["province"] == TOWN_PROVINCE[town_key]]
    # Prefer a council with exactly that name (e.g. "Lekwa" rather than "Lekwa-Teemane")
    exact = candidates[candidates["MunName"].str.lower() == (target_name or town_query.strip()).lower()]
    if len(exact) == 1:
        candidates = exact
    if candidates.empty:
        st.warning(f"No council found for '{town_query}'. Try its official council name in 'Look up a council' "
                   "below.")
    elif len(candidates) == 1:
        found = candidates.iloc[0]
        st.success(f"**{town_query}** is in **{found['MunName']}** ({found['province']}).")
        if st.button(f"Open {found['MunName']}'s card", key="town_open"):
            st.session_state["selected_code"] = found["MunCode"]
            st.rerun()
    else:
        st.info("More than one council matches '" + town_query + "': " + ", ".join(candidates["MunName"]) +
                ". Pick one below.")

# ---- Municipality card ------------------------------------------------------------------
st.divider()
st.subheader("Look up a council")
labels = mun.sort_values("MunName").assign(label=lambda d: d["MunName"] + " (" + d["province"] + ")")
codes = labels["MunCode"].tolist()
default_code = st.session_state.get("selected_code", mun.loc[mun["risk_rank"] == 1, "MunCode"].iloc[0])
code = st.selectbox("Council", codes, index=codes.index(default_code) if default_code in codes else 0,
                    format_func=lambda c: labels.set_index("MunCode").loc[c, "label"])
st.session_state["selected_code"] = code
st.query_params["council"] = code
row = mun.set_index("MunCode").loc[code]

left, right = st.columns([2, 3])
with left:
    st.markdown(f"### {row['MunName']}")
    st.caption(f"{row['province']} · {row['population']:,.0f} people (Census 2022) · "
               f"{row['registered_voters']:,.0f} registered voters")
    if row["status"] == "Majority":
        m1, m2, m3 = st.columns(3)
        m1.metric("Majority party (2021)", row["party_short"])
        m2.metric("2021 vote share", f"{row['share_2021']:.1%}")
        m3.metric("Risk rank", f"{int(row['risk_rank'])} of 141")
        m4, m5 = st.columns(2)
        m4.metric("2024 national vote vs 2021", f"{row['national_swing'] * 100:+.1f} points",
                  help="The party's share at the 2024 national election minus its 2021 local share, in this council.")
        m5.metric("By-elections lost since 2021", f"{int(row['n_flips'])} of {int(row['n_byelections'])}")
        st.info(f"**How close is it?** The {row['party_short']} can lose **{row['margin'] * 100:.1f} points** "
                f"of the vote before it loses its majority in {row['MunName']}.")
        st.markdown(f"**What raises the risk:** {row['raises_risk']}")
        if row["lowers_risk"] != "—":
            st.markdown(f"**What lowers it:** {row['lowers_risk']}")

        with st.expander("What if? Change the warning signs and see how the risk rank moves", expanded=True):
            new_margin = st.slider("2021 margin (points above 50%)", 0.1, 45.0, float(round(row["margin"] * 100, 1)), 0.1,
                                   key=f"wi_margin_{code}")
            new_swing = st.slider("2024 national vote vs 2021 (points)", -45.0, 25.0,
                                  float(round(row["national_swing"] * 100, 1)), 0.5, key=f"wi_swing_{code}")
            new_flip = st.toggle("A ward flipped at a by-election since 2021", bool(row["any_flip"]), key=f"wi_flip_{code}")
            changed = pd.DataFrame([{**{f: row[f] for f in FEATURES if f != "period_2016"},
                                     "margin": new_margin / 100, "national_swing": new_swing / 100,
                                     "any_flip": int(new_flip)}])
            new_score = model.decision_function(model_inputs(changed))[0]
            others = mun.loc[majority_rows & (mun["MunCode"] != code), "risk_score"]
            new_rank = int((others > new_score).sum()) + 1
            moved = int(row["risk_rank"]) - new_rank
            st.metric("Risk rank with these changes", f"{new_rank} of 141",
                      delta=("no change" if moved == 0 else f"{abs(moved)} places {'more' if moved > 0 else 'less'} at risk"),
                      delta_color="off" if moved == 0 else ("inverse" if moved > 0 else "normal"))
            st.caption("Calculated live by the saved model; the other 140 councils keep their current values.")
    else:
        m1, m2 = st.columns(2)
        m1.metric("Largest party (2021)", f"{row['party_short']} {row['share_2021']:.1%}")
        m2.metric("Second party (2021)", f"{short(row['second_party'])} {row['second_share']:.1%}")
        st.info(f"**No party won a majority here in 2021**, so the council is already run by a coalition. "
                f"The two largest parties were **{row['gap_points']:.1f} points** apart.")

with right:
    h = history[history["MunCode"] == code]
    if h.empty:
        st.caption("No earlier results for this council.")
    else:
        fig = go.Figure()
        top_parties = h.groupby("party_short")["share"].max().sort_values(ascending=False).index[:6]
        for p in top_parties:
            d = h[h["party_short"] == p].set_index("election").reindex(ELECTIONS)
            fig.add_trace(go.Scatter(x=ELECTIONS, y=d["share"] * 100, name=p, mode="lines+markers",
                                     line=dict(color=colour(p), width=2), marker=dict(size=8),
                                     hovertemplate=f"{p}: " + "%{y:.1f}%<extra></extra>"))
        fig.add_hline(y=50, line_dash="dash", line_color=BORDER_COLOUR,
                      annotation_text="50%: majority line", annotation_font_color=TEXT_COLOUR,
                      annotation_position="top left")
        themed(fig, title="Vote share at each election (%)", height=360, margin=dict(l=0, r=0, t=40, b=0),
              yaxis=dict(range=[0, 100], title="", gridcolor=GRIDLINE_COLOUR),
              xaxis=dict(gridcolor=GRIDLINE_COLOUR), legend=dict(orientation="h", y=-0.2))
        st.plotly_chart(fig, width="stretch")
        st.caption("Local elections use the council (PR) ballot; 2024 is the national ballot counted in this council, "
                   "so it shows direction of travel rather than a like-for-like result. "
                   "Some councils' boundaries changed in 2016, so their 2011 results may be missing.")

# ---- Compare two councils -----------------------------------------------------------------
st.divider()
st.subheader("Compare two councils")
comp_labels = mun.sort_values("MunName").assign(label=lambda d: d["MunName"] + " (" + d["province"] + ")").set_index("MunCode")
comp_codes = comp_labels.index.tolist()
comp_col1, comp_col2 = st.columns(2)
code_a = comp_col1.selectbox("Council A", comp_codes, index=comp_codes.index(code) if code in comp_codes else 0,
                             format_func=lambda c: comp_labels.loc[c, "label"], key="compare_a")
default_b = next((c for c in comp_codes if c != code_a), comp_codes[0])
code_b = comp_col2.selectbox("Council B", comp_codes,
                             index=comp_codes.index(default_b) if default_b in comp_codes else 0,
                             format_func=lambda c: comp_labels.loc[c, "label"], key="compare_b")

mun_idx = mun.set_index("MunCode")


def _compare_metrics(c):
    r = mun_idx.loc[c]
    if r["status"] == "Majority":
        return {"Council": r["MunName"], "Province": r["province"], "Status": f"{r['party_short']} majority",
                "2021 vote share": f"{r['share_2021']:.1%}", "Margin (points above 50%)": f"{r['margin'] * 100:.1f}",
                "Risk rank": f"{int(r['risk_rank'])} of 141",
                "2024 national vs 2021": f"{r['national_swing'] * 100:+.1f} pts",
                "By-elections lost": f"{int(r['n_flips'])} of {int(r['n_byelections'])}",
                "Population": f"{r['population']:,.0f}"}
    return {"Council": r["MunName"], "Province": r["province"], "Status": "No majority (coalition)",
            "Largest party": f"{r['party_short']} {r['share_2021']:.1%}",
            "Second party": f"{short(r['second_party'])} {r['second_share']:.1%}",
            "Gap (points)": f"{r['gap_points']:.1f}", "Population": f"{r['population']:,.0f}"}


metrics_a, metrics_b = _compare_metrics(code_a), _compare_metrics(code_b)
all_keys = [k for k in dict.fromkeys(list(metrics_a) + list(metrics_b)) if k != "Council"]
compare_tbl = pd.DataFrame({"": all_keys,
                            metrics_a["Council"]: [metrics_a.get(k, "—") for k in all_keys],
                            metrics_b["Council"]: [metrics_b.get(k, "—") for k in all_keys]})
st.dataframe(compare_tbl, hide_index=True, width="stretch")

comp_fig = go.Figure()
for c, colour_hex in [(code_a, NEUTRAL), (code_b, HIGHLIGHT)]:
    label_name, top_party = mun_idx.loc[c, "MunName"], mun_idx.loc[c, "party_short"]
    d = history[(history["MunCode"] == c) & (history["party_short"] == top_party)].set_index("election").reindex(ELECTIONS)
    comp_fig.add_trace(go.Scatter(x=ELECTIONS, y=d["share"] * 100, name=f"{label_name} ({top_party})",
                                  mode="lines+markers", line=dict(color=colour_hex, width=2), marker=dict(size=8)))
comp_fig.add_hline(y=50, line_dash="dash", line_color=BORDER_COLOUR, annotation_text="50%: majority line",
                   annotation_font_color=TEXT_COLOUR)
themed(comp_fig, height=320, margin=dict(l=0, r=0, t=10, b=0),
      yaxis=dict(range=[0, 100], title="Vote share (%)", gridcolor=GRIDLINE_COLOUR),
      xaxis=dict(gridcolor=GRIDLINE_COLOUR), legend=dict(orientation="h", y=-0.2))
st.plotly_chart(comp_fig, width="stretch")
st.caption("Each line follows the party that was largest in that council in 2021, at every election - "
          "including elections where another party was ahead.")

# ---- Full ranking -------------------------------------------------------------------------
st.divider()
rank_header, rank_download = st.columns([4, 1])
rank_header.subheader("All 141 majorities, ranked by risk")
rank_view = view[view["status"] == "Majority"].sort_values("risk_rank")
rank_download.download_button(
    "Download as CSV",
    rank_view[["risk_rank", "MunName", "province", "party_short", "margin", "national_swing", "n_flips",
              "population", "registered_voters", "raises_risk", "lowers_risk"]]
    .rename(columns={"risk_rank": "risk_rank", "MunName": "council", "province": "province",
                     "party_short": "party", "margin": "margin_2021", "national_swing": "national_swing_2024",
                     "n_flips": "byelections_lost", "population": "population", "registered_voters": "registered_voters",
                     "raises_risk": "raises_risk", "lowers_risk": "lowers_risk"})
    .to_csv(index=False).encode("utf-8"),
    file_name="majorities_at_risk_2026.csv", mime="text/csv", width="stretch")
st.dataframe(
    rank_view.assign(
        margin_pts=rank_view["margin"] * 100, swing_pts=rank_view["national_swing"] * 100,
    )[["risk_rank", "MunName", "province", "party_short", "margin_pts", "swing_pts", "n_flips", "population", "raises_risk"]]
    .rename(columns={"risk_rank": "Risk rank", "MunName": "Council", "province": "Province", "party_short": "Party",
                     "margin_pts": "Points above 50%", "swing_pts": "2024 national vs 2021 (points)",
                     "n_flips": "By-elections lost", "population": "People", "raises_risk": "Main reasons"}),
    hide_index=True, width="stretch", height=420,
    column_config={"Risk rank": st.column_config.NumberColumn(format="%d"),
                   "Points above 50%": st.column_config.NumberColumn(format="%.1f"),
                   "2024 national vs 2021 (points)": st.column_config.NumberColumn(format="%+.1f"),
                   "People": st.column_config.NumberColumn(format="localized")})

with st.expander("The 72 councils with no majority since 2021"):
    hung = view[view["status"] != "Majority"].sort_values("gap_points")
    st.dataframe(hung.assign(second=hung["second_party"].map(short, na_action="ignore"))
                 [["MunName", "province", "party_short", "share_2021", "second", "second_share", "gap_points", "population"]]
                 .rename(columns={"MunName": "Council", "province": "Province", "party_short": "Largest party",
                                  "share_2021": "Largest share", "second": "Second party", "second_share": "Second share",
                                  "gap_points": "Gap (points)", "population": "People"}),
                 hide_index=True, width="stretch",
                 column_config={"Largest share": st.column_config.NumberColumn(format="%.3f"),
                                "Second share": st.column_config.NumberColumn(format="%.3f"),
                                "Gap (points)": st.column_config.NumberColumn(format="%.1f"),
                                "People": st.column_config.NumberColumn(format="localized")})

st.divider()
footer_bits = ["Sources: Electoral Commission of South Africa (local election results 2011–2021, national "
              "election results 2024, by-elections, voter registration); Statistics South Africa, Census 2022; "
              "Municipal Demarcation Board boundaries (via HDX, CC BY-IGO)."]
if NOTEBOOK_URL:
    footer_bits.append(f"[Project notebook]({NOTEBOOK_URL}).")
if DATA_AS_AT:
    footer_bits.append(f"Data as at {DATA_AS_AT}.")
st.caption(" ".join(footer_bits))
