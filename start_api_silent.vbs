Dim WshShell
Set WshShell = CreateObject("WScript.Shell")
WshShell.CurrentDirectory = "C:\Users\Hp\Documents\devMode\forkVclassAutomation"
WshShell.Run "C:\Users\Hp\Documents\devMode\forkVclassAutomation\.venv\Scripts\python.exe api_server.py", 0, False
