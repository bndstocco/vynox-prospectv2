from pathlib import Path
p = Path('app.py')
s = p.read_text(encoding='utf-8')
old = """try:
    from streamlit_kanban import st_kanban
except Exception:
    st_kanban = None"""
new = """from streamlit.components.v1 import components as st_components

_kanban_component = st_components.declare_component(
    "vynox_kanban",
    path=str(Path(__file__).resolve().parent / "components" / "kanban"),
)
"""
if old not in s:
    print('NOT FOUND'); raise SystemExit(1)
p.write_text(s.replace(old, new), encoding='utf-8')
print('ok')
