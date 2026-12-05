# ADR 0001: Lokales LLM statt Cloud-API

- **Status:** angenommen
- **Datum:** 12.09.2026 · **Quelle:** Concept Paper, Kap. 4

## Kontext
Bei einer Cloud-API würden zumindest Schema-Metadaten das eigene System verlassen. Zielgruppe sind KMU mit Anspruch auf Datenhoheit.

## Entscheidung
Inferenz lokal mit Qwen3 über Ollama auf dem Entwicklungsrechner (RTX 4070 Super, aktuell qwen3:14b).

_Nachtrag 08.11.2026: Das konkrete Modell legt [ADR 0006](0006-modellwahl.md) fest (qwen3:8b ohne Denkmodus)._

_Nachtrag 29.11.2026: Nach den Messungen an schwierigeren KPIs ist die Modellwahl revidiert; vorgeschlagen ist qwen3.5:35b-a3b, weiterhin lokal über Ollama ([ADR 0006](0006-modellwahl.md), Nachtrag 29.11.2026)._

## Konsequenzen
Datenschutz-Spannungsfeld aufgelöst; dafür begrenzte Modellqualität und VRAM (Risiken R01–R03). Self-hosted CI-Runner nötig.
