from pathlib import Path
p = Path('app.py')
s = p.read_text(encoding='utf-8')
old = """from streamlit.components.v1 import components as st_components

_kanban_component = st_components.declare_component(
    \"vynox_kanban\",
    path=str(Path(__file__).resolve().parent / \"components\" / \"kanban\"),
)
"""
new = """import streamlit.components.v1 as _components

_kanban_component = _components.declare_component(
    "vynox_kanban",
    path=str(Path(__file__).resolve().parent / "components" / "kanban"),
)
"""
if old not in s:
    print('NOT FOUND'); raise SystemExit(1)
p.write_text(s.replace(old,new), encoding='utf-8')
print('ok')
