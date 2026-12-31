from pathlib import Path
p = Path('app.py')
s = p.read_text(encoding='utf-8')

old = """import streamlit.components.v1 as _components

_kanban_component = _components.declare_component(
    "vynox_kanban",
    path=str(Path(__file__).resolve().parent / "components" / "kanban"),
)
"""
new = ""
if old not in s:
    print('NOT FOUND')
else:
    p.write_text(s.replace(old, new), encoding='utf-8')
    print('ok')
