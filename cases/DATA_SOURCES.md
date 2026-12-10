# Data sources and license notes

Full provenance, license, and citation research for the four real datasets used in
`cases/leaderboard-fragility-examples.ipynb`. The notebook itself gives each dataset one attribution
line and a pointer here; this file has the analysis behind it.

## CDC FluSight 2022-23 (hero case, §1)

- **Citation**: Mathis, S.M. et al. (2024). Evaluation of FluSight influenza forecasting in the
  2021–22 and 2022–23 seasons with a new target laboratory-confirmed influenza hospitalizations.
  *Nature Communications* 15, 6289. DOI [10.1038/s41467-024-50601-9](https://doi.org/10.1038/s41467-024-50601-9).
- **Code/scores**: [cdcepi/FluSight-manuscripts](https://github.com/cdcepi/FluSight-manuscripts).
- **License, repo level**: README states CC0 1.0 / 17 USC §105 (U.S. Government work); top-level
  `LICENSE` file is MIT ("Copyright (c) 2023 FluSight Consortium"). The manuscript's own repo
  snapshot (code + output tables) carries a CC-BY-4.0 Zenodo deposit, DOI
  [10.5281/zenodo.12625724](https://doi.org/10.5281/zenodo.12625724), v1.0.1 ("Minor bug fixes" in
  Zenodo's own metadata). This deposit covers only the 2021-22/2022-23 manuscript — it does **not**
  cover the 2023-24 season (see below).
- **License, team level**: individual forecasts carry their own per-team license in each model's
  metadata in `cdcepi/Flusight-forecast-data`. That repo's README states a CC-BY-4.0 default,
  "although teams may specify release under a different license in their metadata." Separately,
  the manuscript subfolder's own README
  (`FluSight-manuscripts/HospitalAdmissionsForecasts_2021-22_2022-23/README.md`) notes its MIT
  license does not cover team model code or data. We checked two: PSI-DICE is `mit`;
  `MOBS-GLEAM_FLUH` (the model k\* flips to) is declared `license: other`, unresolved beyond that.
- **What we did**: attribute as if the strictest of these applies, report derived aggregate
  statistics rather than raw forecasts, and flag `MOBS-GLEAM_FLUH`'s unresolved license rather than
  rounding it away.
- Not an official CDC publication or endorsement; not affiliated with CDC, NIH, or the FluSight
  Consortium. The repo's own disclaimer notes its findings don't necessarily represent CDC/NIH
  views.

## CDC FluSight 2023-24 (certify-robust case, §3)

- **Data**: [cdcepi/FluSight-manuscripts/FluSight2023_24](https://github.com/cdcepi/FluSight-manuscripts/tree/main/FluSight2023_24)
  — the repo's own published per-jurisdiction table (table2, used for the panel) and
  season-aggregate ranking (table1, used only to confirm the top-8 selection).
- **License**: this folder postdates the 2021-22/2022-23 manuscript's CC-BY-4.0 Zenodo deposit
  (v1.0.1, 2024-07-02) — that deposit does **not** cover it. For 2023-24 the applicable signals are
  repo-level only: the README's CC0 1.0 / U.S. Government public-domain notice, and the top-level
  MIT `LICENSE` file. We attribute as if the stricter of those two applies.
- **Team level**: unlike the 2022-23 season, these forecasts don't live in the archival
  `cdcepi/Flusight-forecast-data` repo; 2023-24 submissions moved to `cdcepi/FluSight-forecast-hub`,
  where each team's own metadata license is declared separately (not individually re-checked here).
- Not an official CDC publication or endorsement.

## Stanford HELM Lite v1.13.0 (§4)

- **Citation**: Liang, P. et al. (2023). Holistic Evaluation of Language Models. *Transactions on
  Machine Learning Research* (the parent HELM framework; HELM *Lite* is a later, narrower release
  on the same framework).
- **Scores**: [crfm.stanford.edu/helm/lite/v1.13.0](https://crfm.stanford.edu/helm/lite/v1.13.0).
- **License**: CRFM's own
  [Maintenance Mode Policy](https://crfm-helm.readthedocs.io/en/latest/maintenance_mode/) states,
  in its "Research Collaborations" section, with no condition attached: "You are welcome to use the
  HELM software or data for your own research." Separately, its "Forking" section asks anyone
  maintaining a *public* fork of HELM for community use to provide attribution and not claim
  Stanford endorsement — a different clause, about code forks, not a condition on the research-use
  sentence. We follow that same practice anyway, as good practice.
- Not affiliated with or endorsed by Stanford or any model provider named.

## Hugging Face Open LLM Leaderboard v2 (§4)

- **Citation**: Fourrier, C., Habib, N., Lozovskaya, A., Szafer, K., & Wolf, T. (2024). Open LLM
  Leaderboard v2. Hugging Face.
  [huggingface.co/spaces/open-llm-leaderboard/open_llm_leaderboard](https://huggingface.co/spaces/open-llm-leaderboard/open_llm_leaderboard)
  — the leaderboard's own requested citation (its BibTeX). Secondary: their launch blog post,
  *Open-LLM performances are plateauing, let's make the leaderboard steep again*, same authors,
  June 2024.
- **Scores**: [`open-llm-leaderboard/contents`](https://huggingface.co/datasets/open-llm-leaderboard/contents)
  archive (4,576 rows, mostly community fine-tunes and merges — not the 458 official-provider,
  non-merged, non-flagged figure used for the top-8 selection, a different denominator).
- **License**: no dataset license is set on the Hub for this archive. The leaderboard project
  publishes it openly, ungated, with a requested citation (above) — precedent-and-practice rather
  than an explicit permission like HELM's, but real: more than two years of papers reproducing this
  same archive since its June 2024 launch, with no recorded objection we found.
- **Legal background**: raw benchmark scores are facts, not independently copyrightable in the US
  under *Feist Publications, Inc. v. Rural Telephone Service Co.*, 499 U.S. 340 (1991) — facts,
  alone or in a compilation, are not original and so aren't copyrightable, though a particular
  compilation's own selection/arrangement can carry thin protection. We reproduce a small derived
  slice (8 of 4,576 rows, 48 scores), not the archive's own table layout.
- Not affiliated with or endorsed by Hugging Face or any model provider named.

## General policy

Both HELM and Open LLM Leaderboard v2 are treated as low-risk, public, research-use benchmark
data, reproduced here as a small derived slice with clear attribution and vendor-neutral framing
(critiquing the ranking *method*, never a lab or model). This is a judgment call informed by the
above, not a legal opinion; final sign-off on whether it's sufficient to publish is the author's.
