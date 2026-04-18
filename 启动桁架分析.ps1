Set-Location -Path $PSScriptRoot
& "$PSScriptRoot\.venv\Scripts\streamlit.exe" run "$PSScriptRootpp.py" --server.port 8504
