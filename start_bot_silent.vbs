Set WshShell = CreateObject("WScript.Shell")
WshShell.CurrentDirectory = "C:\Users\Hp\Documents\devMode\forkVclassAutomation"
WshShell.Run "C:\Users\Hp\Documents\devMode\forkVclassAutomation\.venv\Scripts\python.exe bot_telegram.py", 0, False
