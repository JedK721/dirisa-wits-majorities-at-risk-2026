# Working on the dashboard

Step-by-step setup for a Windows computer with VS Code. Pick **one** of the two options in step 3: Windows PowerShell, or Ubuntu (WSL).

## 1. Unzip the project

Unzip `dirisa_dashboard.zip` somewhere with a **short** path, **not** inside OneDrive and with no spaces, for example:

```
C:\Users\<your name>\dirisa_dashboard
```

Not deep inside Downloads (e.g. `Downloads\dirisa_dashboard (1)\dirisa_dashboard\...`): Windows limits file paths to 260 characters, and installing the packages fails in long paths.

You should see:

| File / folder | What it is |
|---|---|
| `app.py` | the dashboard: **this is the file you edit** |
| `data/` | the data the dashboard reads (do not edit) |
| `models/final_model.joblib` | the trained model the dashboard loads (do not edit) |
| `requirements.txt` | the Python packages needed (exact versions, do not change) |
| `test_app.py` | a quick automatic test: run it after every change |
| `prepare_data.py` | rebuilds `data/` from the notebook (JD runs this; you don't need it) |
| `README.md` | what the dashboard is |

`data/` now also holds `past_majorities.parquet` (the majorities of 2011→2016 and 2016→2021, for the "What happened" charts) and `model_test.json` (the model's test result on 2016→2021).

## 2. Open it in VS Code

1. Install the **Python** extension (by Microsoft) in VS Code, if you don't have it.
2. If you will use Ubuntu (WSL), also install the **WSL** extension (by Microsoft).
3. PowerShell users: **File → Open Folder** → choose the `dirisa_dashboard` folder. (WSL users: open it from Ubuntu instead, see 3B.)
4. Open a terminal inside VS Code: **Terminal → New Terminal**.

## 3A. Option A: Windows PowerShell

Check you have Python 3.10, 3.11 or 3.12:

```powershell
python --version
```

If that fails, install Python from https://www.python.org/downloads/ and tick **"Add python.exe to PATH"** during installation, then close and reopen VS Code.

One-time setup (in the `dirisa_dashboard` folder):

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

If `Activate.ps1` says *"running scripts is disabled on this system"*, run this once, then activate again:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
```

Start the dashboard:

```powershell
streamlit run app.py
```

It opens in your browser at **http://localhost:8501**.

Every time after that, you only need:

```powershell
.venv\Scripts\Activate.ps1
streamlit run app.py
```

## 3B. Option B: Ubuntu (WSL)

WSL is much faster if the project lives in your Ubuntu home folder rather than on the C: drive. In an Ubuntu terminal:

```bash
cp -r /mnt/c/Users/<your name>/dirisa_dashboard ~/
cd ~/dirisa_dashboard
code .
```

`code .` opens the folder in VS Code, connected to Ubuntu (the bottom-left corner shows **WSL: Ubuntu**). Use the VS Code terminal from here on.

One-time setup:

```bash
sudo apt update && sudo apt install -y python3-venv python3-pip
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Start the dashboard:

```bash
streamlit run app.py
```

Open **http://localhost:8501** in your normal Windows browser (WSL shares localhost with Windows).

Every time after that, you only need:

```bash
cd ~/dirisa_dashboard
source .venv/bin/activate
streamlit run app.py
```

## 4. Tell VS Code which Python to use

Press **Ctrl+Shift+P** → type **Python: Select Interpreter** → choose the one inside `.venv`. This makes autocomplete and error highlighting work.

## 5. The development loop

1. Keep `streamlit run app.py` running in one terminal.
2. Edit `app.py` and save (**Ctrl+S**).
3. In the browser, click **Rerun** at the top right (or choose **Always rerun** once, so it updates on every save).
4. Stop the dashboard with **Ctrl+C** in the terminal.

Useful Streamlit docs: https://docs.streamlit.io (charts: `st.plotly_chart`; layout: `st.columns`, `st.expander`, `st.tabs`).

## 6. Test before you send anything back

**Automatic test:** open a *second* terminal (click **+** in the terminal panel), activate the environment again (step 3), then run:

```
python test_app.py
```

It clicks through every control (slider, province and council filters, several council cards, the what-if panel) and must end with **ALL CHECKS PASSED**. If it prints `FAILED at: ...`, it tells you which control broke and the error.

**Check by eye:**

- **Light and dark mode:** in the dashboard, **⋮** menu (top right) → **Settings** → **Choose app theme** → try *Light*, *Dark* and *Use system setting*. Every label, chart, legend and the map should be readable in both.
- **Phone size:** in Chrome or Edge press **F12** → click the phone/tablet icon (device toolbar) → pick a phone. Nothing should be squashed or cut off.
- **Hover** over map councils and chart bars: labels should show in full.
- **Numbers** on the page should match the notebook.
- **"Use my location"** (in *Find your council*): click it and allow access; it should say which council you're in and open its card. Then block location for the page (padlock icon next to the address → Location → Block), click again, and check the "blocked" message appears. The automatic test can't click the browser's permission popup, so this one is by hand.

## 7. Rules

- Only edit `app.py` (and add new files if you need them). Do **not** change `data/`, `models/` or `requirements.txt`: the model only loads with the exact package versions listed.
- Need extra data for a new chart? Ask JD; don't edit the data files.
- **Never put notes to the team on the page** (in `st.info`, `st.warning`, captions and so on): judges and the mentor see everything the page shows. Leave notes as `# TODO` comments in the code, or send them in a message.
- Keep the notebook's colours: ANC `#007A4D`, DA `#0058A3`, IFP `#F1B434`, no majority `#D5DADF`.

## 8. Sending your work back

1. Run `python test_app.py` one last time: it must pass.
2. Zip **only** `app.py` plus any new files you created. Leave out `.venv`, `__pycache__`, `data` and `models`.
3. Send it to JD with a short note of what you changed.

## Troubleshooting

| Problem | Fix |
|---|---|
| `pip install` fails with `OSError ... No such file or directory` and a hint about *Long Path support* | The folder path is too long: move the project to `C:\Users\<your name>\dirisa_dashboard`, delete `.venv`, and redo the setup. |
| `ModuleNotFoundError: No module named 'streamlit'` | The environment isn't active: run the activate line from step 3 again. |
| `Port 8501 is already in use` | Another dashboard is still running: stop it with Ctrl+C, or run `streamlit run app.py --server.port 8502`. |
| `python: command not found` (WSL) | Use `python3` instead of `python`. |
| `No module named venv` (WSL) | Run `sudo apt install -y python3-venv`. |
| The map is blank or old | Refresh the browser (Ctrl+F5). |
| WSL: changes don't show up | Make sure the project is in `~/dirisa_dashboard` (not `/mnt/c/...`), and click **Rerun**. |
