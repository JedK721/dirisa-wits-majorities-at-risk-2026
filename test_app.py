"""
Quick automated check of the dashboard: runs app.py headless and tries every control.
Run it after every change:   python test_app.py
It prints "ALL CHECKS PASSED" or the error it hit.
(The "Use my location" button needs a real browser, so it is checked by hand: see DEVELOPING.md.)
"""
from streamlit.testing.v1 import AppTest

at = AppTest.from_file("app.py", default_timeout=120).run()


def check(step):
    if at.exception:
        raise SystemExit(f"FAILED at: {step}\n{at.exception[0].value}")
    print("ok -", step)


check("page loads")
for n in (0, 20, 40, 60):
    at.sidebar.select_slider[0].set_value(n).run()
    check(f"at-risk slider = {n}")
for province in ["KwaZulu-Natal", "Western Cape", "Limpopo", "All provinces"]:
    for group in ["ANC majorities", "DA majorities", "IFP majorities", "No majority (coalition)", "All councils"]:
        at.sidebar.selectbox[0].set_value(province).run()
        at.sidebar.selectbox[1].set_value(group).run()
        check(f"filters: {province} / {group}")
for option in at.radio(key="map_year").options:
    at.radio(key="map_year").set_value(option).run()
    check(f"map: {option}")
    at.sidebar.selectbox[0].set_value("KwaZulu-Natal").run()
    check(f"map: {option}, KwaZulu-Natal only")
    at.sidebar.selectbox[0].set_value("All provinces").run()
at.radio(key="map_year").set_value("2021 local election").run()
for town, expected in [("Pietermaritzburg", "Msunduzi"), ("Witbank", "Emalahleni"), ("Standerton", "Lekwa"),
                       ("Stellenbosch", "Stellenbosch"), ("ba", None), ("zzz", None)]:
    at.text_input(key="town_search").set_value(town).run()
    check(f"town search: {town}")
    if expected:
        assert at.success and expected in at.success[0].value, (town, [s.value for s in at.success])
at.text_input(key="town_search").set_value("").run()
for code in ["KZN291", "CPT", "WC051"]:   # a top-ranked majority, a metro, a council with no majority
    at.selectbox[0].set_value(code).run()
    check(f"council card: {code}")
at.selectbox[0].set_value("KZN291").run()
at.slider(key="wi_margin_KZN291").set_value(20.0).run()
check("what-if slider")
at.selectbox(key="compare_a").set_value("CPT").run()
at.selectbox(key="compare_b").set_value("KZN291").run()
check("compare two councils")
page_text = " ".join(str(e.value) for kind in ("markdown", "caption", "info", "warning", "success")
                     for e in getattr(at, kind))
for note in ("JD", "DEVELOPING", "TODO", "app.py"):
    assert note not in page_text, f"a note meant for the team is showing on the page: '{note}'"
check("no team notes on the page")
print("\nALL CHECKS PASSED")
