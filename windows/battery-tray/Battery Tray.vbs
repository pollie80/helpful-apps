' Launches Battery Tray with no console window, passing on any arguments.
Dim fso, sh, dir, args, a
Set fso = CreateObject("Scripting.FileSystemObject")
Set sh = CreateObject("WScript.Shell")
dir = fso.GetParentFolderName(WScript.ScriptFullName)
For Each a In WScript.Arguments
  args = args & " " & a
Next
sh.CurrentDirectory = dir
sh.Run "pythonw.exe """ & dir & "\battery_tray.py""" & args, 0, False
