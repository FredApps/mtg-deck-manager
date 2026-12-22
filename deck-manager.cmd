@echo off
rem Deck-Manager v1.7.0: startet das Programm (app.py, eigenes Fenster; Arena: Decks, Matches, Planen, Sammlung, Wildcards; Papier: Decks, Matches, Planen).
rem Ohne Fenster-Lebenszeichen endet app.py nach 5 Minuten von selbst. Log: logs\app.log
cd /d "%~dp0"
start "" pythonw "%~dp0app.py"
