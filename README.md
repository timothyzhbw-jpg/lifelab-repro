# lifelab-repro

A **1080-day, 100-resident** reproduction of [YunkunSong123/LifeLab](https://github.com/YunkunSong123/LifeLab) (World 1, seed `210801`).

This repository contains the reproduction code used for the run, the completed experiment archive metadata and logs, and year reports. API keys and other secrets have been removed; bring your own credentials via `.env` (see `LifeLab-repro/.env.example`).

## Layout

| Path | Contents |
|------|----------|
| `LifeLab-repro/` | Reproduction codebase (town engine, runners, tests) |
| `LifeLab-repro/runs/world1_overflow_1080d/` | Completed 1080-day archive: `summary.json`, `run.log`, `manifest.json`, `skips.jsonl`, `approvals.jsonl`, `town-source.zip`. The large `study.sqlite` ledger is **not** in git; see `STUDY_SQLITE.txt` and the GitHub Release `archive-world1-overflow-1080d`. |
| `report/` | Year reports (HTML/PDF) and the full-run comparison HTML, plus the scripts that generated them |

## Large ledger (`study.sqlite`)

Download the split zstd parts from the release **archive-world1-overflow-1080d**, then:

```bash
cat world1_overflow_1080d-study.sqlite.zst.part-* > world1_overflow_1080d-study.sqlite.zst
zstd -d world1_overflow_1080d-study.sqlite.zst -o LifeLab-repro/runs/world1_overflow_1080d/study.sqlite
```

## Notes

- Do not commit a real `.env`. Use `LifeLab-repro/.env.example` as a template.
- Old interrupted run folders and local virtualenvs were omitted on purpose.
