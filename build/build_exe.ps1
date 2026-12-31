$root = Split-Path $PSScriptRoot -Parent
Set-Location $root

python -m PyInstaller --onefile --clean --noconfirm --name "Vynox Leads" --distpath . --workpath build\build --specpath build --add-data "$root\app.py;." --hidden-import app --hidden-import database --hidden-import importer --hidden-import search --hidden-import crm --hidden-import messages --hidden-import whatsapp --hidden-import utils --collect-all streamlit --collect-all streamlit_kanban build\launcher.py

if (-not (Test-Path ".\Vynox Leads.exe")) {
    throw "Falha ao gerar o executável."
}

Write-Host "Executavel gerado: .\Vynox Leads.exe"