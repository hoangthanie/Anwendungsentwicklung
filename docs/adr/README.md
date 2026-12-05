# Architecture Decision Records (ADR)

Jede wichtige Entscheidung bekommt eine kurze Datei – das ist der Nachweis für die im Modul geforderte
**Begründung der getroffenen Entscheidungen** im Begleitdokument.

Neue Entscheidung: `0000-vorlage.md` kopieren, nächste Nummer vergeben, als PR einreichen, im Jour fixe beschließen.

| Nr. | Entscheidung | Status |
|---|---|---|
| [0001](0001-lokales-llm.md) | Lokales LLM (Qwen3 über Ollama) statt Cloud-API | angenommen |
| [0002](0002-build-time-runtime-split.md) | Build-Time auf Entwicklungsrechner, Runtime auf Raspberry Pi | angenommen |
| [0003](0003-ein-generisches-image.md) | Ein generisches Runner-Image + Konfiguration statt generiertem Code | angenommen |
| [0004](0004-harness.md) | Agent-Harness: eigene Mini-Harness statt OpenCode | vorgeschlagen |
| [0005](0005-github-actions.md) | GitHub + GitHub Actions für Repo und CI/CD | angenommen |
| [0006](0006-modellwahl.md) | Modellwahl: ohne Denkmodus; Hauptmodell qwen3.5:35b-a3b statt qwen3:8b (revidiert 29.11.2026) | vorgeschlagen |
| [0007](0007-schritt1-deterministisch.md) | Schritt 1 deterministisch, Daten über die gemeinsamen Bausteine laden | vorgeschlagen |
| [0008](0008-pruefschichten-sql.md) | Prüfschichten für generiertes SQL | vorgeschlagen |
| [0009](0009-schritt4-und-pipeline-lauf.md) | Schritt 4 und Pipeline-Lauf: Doku für den Anwender, ein Aufruf, keine halben Pakete | vorgeschlagen |
| [0010](0010-intent-layer.md) | Intent Layer für Schritt 2: Prototyp gemessen, vorerst nicht in die Pipeline | vorgeschlagen |
| [0011](0011-frontend-backend-zusammenfuehren.md) | Frontend und Backend zusammenführen: vom Knopf zum Dashboard auf dem Pi | teilweise entschieden, Rest vorgeschlagen |
