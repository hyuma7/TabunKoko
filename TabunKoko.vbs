Set fso = CreateObject("Scripting.FileSystemObject")
Set sh = CreateObject("WScript.Shell")
dir = fso.GetParentFolderName(WScript.ScriptFullName)
sh.CurrentDirectory = dir
portPyw = dir & "\python\pythonw.exe"
venvPyw = dir & "\.venv\Scripts\pythonw.exe"
If fso.FileExists(portPyw) Then
    sh.Run """" & portPyw & """ -s shortcuts.py", 0, False
ElseIf fso.FileExists(venvPyw) Then
    sh.Run """" & venvPyw & """ shortcuts.py", 0, False
Else
    sh.Run """" & dir & "\Start.cmd""", 1, False
End If
