import pathlib
import zipfile

p = pathlib.Path("build/pkg/streamlit_kanban-0.3.2.post1-py3-none-any.whl")
with zipfile.ZipFile(p) as z:
    for n in z.namelist():
        if n.endswith(("METADATA", "README.md", "README", "__init__.py")):
            print("=====", n)
            print(z.read(n).decode("utf-8", "ignore")[:8000])