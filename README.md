# SaaS News Radar Phase 3

Run from PowerShell with Python 3.10+ and no external packages.

    .\.venv\Scripts\python.exe radar.py articles.json -o ranked.json
    .\.venv\Scripts\python.exe radar.py sample.json --as-of 2026-12-27 -o sample-results.json
    .\.venv\Scripts\python.exe -m unittest -v

The sample is fictional. Input can be a JSON list, a JSON object with an articles list, or a UTF-8 CSV with headers. Supply title or headline. Optional fields include url, source, published_at (ISO 8601, assumed UTC if naive), and content, body, text, description or summary in order of preference. Use plain text. Output includes filtered record numbers starting at one and duplicate sources under each retained story.

English topic rules consider the title and first 1500 body characters. Scores award 35 for topic, 15 for headline match, up to 10 for additional topics, 20 for headline events and up to 20 for freshness with a seven-day half-life. Missing or future dates earn no freshness points.

Normalized URLs match regardless of date. Headline comparisons use normalized word overlap, matching numeric tokens and a seven-day window when both dates exist. Similar headlines can conflate separate events and paraphrases can escape matching. Comparisons are quadratic in story count.

Local TextRank selects up to two original sentences from the first 100, using headline similarity and redundancy filtering. Missing text yields null unless a duplicate supplies text. No external model or network is used.

## Project prompts

[Read all eight prompts](SaaS-News-Radar-Prompts.md) covering research, planning, implementation and testing.
