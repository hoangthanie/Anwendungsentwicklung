# Architecture Decision Records (ADR)

Jede wichtige Entscheidung bekommt eine kurze Datei – das ist der Nachweis für die im Modul geforderte
**Begründung der getroffenen Entscheidungen** im Begleitdokument.

Neue Entscheidung: `0000-vorlage.md` kopieren, nächste Nummer vergeben, als PR einreichen, im Jour fixe beschließen.
Die ADRs zum Frontend und Raspberry Pi (DB) zählen ab 1001.

| Nr. | Entscheidung | Status |
|---|---|---|
| [0001](0001-lokales-llm.md) | Lokales LLM (Qwen3 über Ollama) statt Cloud-API | angenommen |
| [0002](0002-build-time-runtime-split.md) | Build-Time auf Entwicklungsrechner, Runtime auf Raspberry Pi | angenommen |
| [0003](0003-ein-generisches-image.md) | Ein generisches Runner-Image + Konfiguration statt generiertem Code | angenommen |
| [0004](0004-harness.md) | Agent-Harness: eigene Mini-Harness statt OpenCode | angenommen |
| [0005](0005-github-actions.md) | GitHub + GitHub Actions für Repo und CI/CD | angenommen |
| [0006](0006-modellwahl.md) | Modellwahl: ohne Denkmodus; Hauptmodell qwen3.5:35b-a3b statt qwen3:8b (revidiert 29.11.2026) | angenommen |
| [0007](0007-schritt1-deterministisch.md) | Schritt 1 deterministisch, Daten über die gemeinsamen Bausteine laden | angenommen |
| [0008](0008-pruefschichten-sql.md) | Prüfschichten für generiertes SQL | angenommen |
| [0009](0009-schritt4-und-pipeline-lauf.md) | Schritt 4 und Pipeline-Lauf: Doku für den Anwender, ein Aufruf, keine halben Pakete | angenommen |
| [0010](0010-intent-layer.md) | Intent Layer für Schritt 2: Prototyp gemessen, vorerst nicht in die Pipeline | angenommen |
| [0011](0011-frontend-backend-zusammenfuehren.md) | Frontend und Backend zusammenführen: vom Knopf zum Dashboard auf dem Pi | teilweise entschieden, Rest vorgeschlagen |
| [1001](1001-fachlogik-getrennt-von-streamlit.md) | Fachlogik in reinen Funktionen, Streamlit dünn, Frontend als installierbares Paket | angenommen |
| [1002](1002-pruefung-im-artefakt-modell.md) | Prüfregeln im Artefakt-Modell, strenge Bezeichner, sicheres YAML-Laden | angenommen |
| [1003](1003-spaltenverweise-in-anfuehrungszeichen.md) | Spaltenverweise in Anführungszeichen (gespeichert mit Backticks), Datum mit Uhrzeit | angenommen |
| [1004](1004-schritt3-modell-waehlt-nur-darstellung.md) | Schritt 3: Modell wählt nur die Darstellung, Abbruch statt Ersatzkonfiguration | angenommen |
| [1005](1005-upload-nur-anhaengen.md) | Daten-Upload im Runner: zunächst nur anhängen, geprüft und atomar | angenommen |
| [1006](1006-sicherheit-im-runner.md) | Sicherheit im Runner: nur lesendes SQL, neu kodiertes Logo, escaptes HTML | angenommen |
| [1007](1007-gestaltungssystem-formblatt.md) | Gestaltungssystem „Formblatt“: festes helles Theme, Kundenfarbe nur als Akzent | angenommen |
| [1008](1008-frontend-komplett-auf-dem-pi.md) | Gesamtes Frontend auf dem Raspberry Pi, Sprachmodell nicht | angenommen |
| [1009](1009-docker-einrichtung-und-netzwerkzugriff-pi.md) | Docker (zwei Container), Einrichtung per Skript, Zugriff über LAN und Tailscale | angenommen |
