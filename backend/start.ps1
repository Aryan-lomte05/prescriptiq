$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $ScriptDir
. .\venv\Scripts\Activate.ps1
uvicorn main:app --reload
