# Offline renewable-economy report tools

The single-file browser observer is `tools/observer.html`. Open it directly via the browser's File menu; choose one or more `renewable-report.json` files. It reads selected files locally with `FileReader` and draws the daily paid-order, production, unmet household demand, harvest, rest and public nutrition series on ordinary Canvas elements. No web server, API call, online charting dependency or LLM is needed. It accepts current and earlier renewable-report formats, including reports that do not yet contain extended timing metadata.

To produce a table from extracted GitHub Actions smoke files:

```bash
python scripts/summarize_reports.py /path/to/extracted/smoke --csv summary.csv
```

The utility recursively discovers `renewable-report.json` and prints one table; the row count is determined by actual discovered files, not hardcoded to 22. CSV is optional. If a file is unreadable/malformed, the program exits with an error. A synthetic 22-file test protects recursive discovery; **it is not a claim that the original Actions ZIP was tested**.

`last_active_day` is the latest numbered daily record with positive completed work, paid orders, public meals or real sleep; `last_econ_day` is the latest with completed work or a paid order. Harvesting alone is not counted as work activity by this specific diagnostic. A report's explicit `last_active_day` and `last_economic_activity_day` override the fallback when present. Both can legitimately be absent, shown as blank, when no qualifying activity occurred. The new `virtual_days_elapsed` field, if available, is displayed in the CSV/table. All original report JSON data remain unchanged by these tools.

This observer is **read-only**: it must not mutate persistent simulation state, presume that 90 days of sleep implies 90 economically active days, or interpret conserved cash as evidence that residents are nutritionally or economically self-sufficient.
