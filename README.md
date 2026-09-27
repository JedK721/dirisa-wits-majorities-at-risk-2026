# 2026 local elections: which council majorities are at risk?

An interactive dashboard showing who holds each of South Africa's 213 council majorities today, and which of the 141 majorities are most at risk of falling below 50% at the 2026 local government elections.

- **Map:** every municipality in the colour of the party holding its majority; the 72 councils with no majority in grey. It can switch to the largest party at the 2024 national election, or to how close the 72 hung councils are.
- **"Show the majorities most at risk":** highlights the top 20 / 40 / 60 councils ranked by the model.
- **People affected:** Census 2022 population and registered voters in the at-risk councils, by party and by province.
- **What happened 2011–2021:** majority and hung councils at each election, loss rates, by-election flips as an early warning, and losses by province.
- **How the model works:** odds ratios from the saved model, and its test result on 2016→2021.
- **Find your council:** by location ("Use my location", with the browser's permission; nothing is stored) or by town name.
- **Council card:** margin, the party's 2024 national result, by-elections lost, risk rank, the main reasons, and vote share at each election since 2011. Links can open a council directly (`?council=KZN291`).
- **What if?** Change a council's margin, 2024 national swing or by-election flips and see where the model would rank it.
- **Compare two councils**, the **full ranking** of the 141 majorities (downloadable as CSV) and the list of the 72 councils with no majority.
- Light and dark mode, and phone-sized screens.

The app loads the project's saved model, `models/final_model.joblib` (a logistic regression trained on the 2011→2016 and 2016→2021 local elections; see the project notebook), and calculates every council's risk score live. It is a ranking of risk, not a percentage chance.

## Run it on your computer

```bash
python -m venv .venv
# Windows:        .venv\Scripts\activate
# macOS / Linux:  source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

The dashboard opens at http://localhost:8501.

## Refresh the data (after re-running the notebook)

The app reads only the files in `data/` and `models/`. To rebuild `data/` from the notebook's `cleaned/` folder:

```bash
pip install shapely
python prepare_data.py --clean "path/to/cleaned"
```

Also copy the notebook's `models/final_model.joblib` into `models/`, and set `scikit-learn` in `requirements.txt` to the version that saved it (in Colab: `import sklearn; sklearn.__version__`). A model saved with one version may not load in another.

`data/zaf_geo.zip` (Municipal Demarcation Board boundaries, 94 MB) is only needed for this step and is not stored in the repository. Download `zaf_admin_boundaries.geojson.zip` from https://data.humdata.org/dataset/cod-ab-zaf and save it as `data/zaf_geo.zip`.

## Data sources

- Electoral Commission of South Africa: local government election results 2011–2021, national election results 2024, municipal by-elections, voter registration.
- Statistics South Africa: Census 2022 (population per municipality).
- Municipal Demarcation Board: municipal boundaries, via the Humanitarian Data Exchange (CC BY-IGO).
