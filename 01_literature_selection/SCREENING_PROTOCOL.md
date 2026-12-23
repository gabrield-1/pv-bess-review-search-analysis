# Screening Protocol — Version 1.1

## Criteria Frozen

- **Date:** November 26, 2026
- **Change:** Clarification for `Q1a` (battery control).
- **Reason:** Resolve ambiguity concerning partial battery-control contributions in broader energy-management studies.
- **Applies to:** Stage 1 and Stage 2.
- **After this date:** Do not modify the criteria based on the results of subsequent records.

---

## Screening Criteria for the Second Reviewer

Version 1, draft for the pilot. Review: *Battery Control and Fault Detection in Islanded PV-BESS Microgrids* (critical review for IEEE Access).

### Your Task

Screen the records on your own, without seeing my decisions. For each one fill `screen2` (`include` or `exclude`) and, if you exclude, `reason2` (a code from the table below). Use `note` for anything the rules do not cover. Stage 1 uses the title and abstract. Stage 2 uses the full text of the records that passed Stage 1.

### Topics

A record is relevant if one of these is its main subject:

- **Q1a, battery discharge control:** rules and state-of-charge (`SoC`) limits, model predictive control, reinforcement learning, degradation-aware objectives, coordination of several storage units.
- **Q1b, battery state and health:** `SoC`, state of health (`SoH`), and remaining-useful-life (`RUL`) estimation; thermal runaway and battery fault warning.
- **Q2, fault detection:** detection, classification, location, or protection in microgrids or feeders, including graph models and topology changes.
- **Q3, where computation runs:** embedded or edge hardware, latency, memory, quantization, sparse models, operation without a network link.
- **Q4, resilience measurement:** metrics for single events or long outages, including critical loads.

*Main subject* means the title or the stated objective names the topic, or the main result is about it. A passing mention does not count—for example, fault detection listed as future work or reported only as a secondary observation.

### Clarification for Q1a (Battery Control)

A study may be included even when battery control is not the sole main objective, provided that the abstract explicitly reports a battery control action, battery-related state variable, or battery-related operational constraint that can be extracted for data charting (e.g., charge/discharge commands, `SoC` limits, `SoH` constraints, degradation-aware operation, battery coordination). Mere mention of an energy storage system as one component of a broader energy-management framework is not sufficient.

### Stage 1: Title and Abstract

Include if all three hold. If you are unsure, **include**.

1. **Setting.** A microgrid, a battery storage system, an inverter-based system, or a distribution feeder whose method could transfer to a microgrid.
2. **Main subject.** At least one topic above. A partial treatment also counts if the abstract reports something we chart: latency on embedded hardware, the type of limit on battery `SoC`, or the validation level.
3. **Not clearly without evaluation.** Exclude only if the abstract says the work is a proposal, an opinion, a tutorial, or purely theoretical. If it says nothing about evaluation, include.

### Stage 2: Full Text

Keep the record only if all four hold, and fill `topic`, `directness`, and `validation`.

1. **The main subject is confirmed.**
2. **It reports an evaluation:** simulation, real-time or hardware-in-the-loop, laboratory, physical hardware, field data, or a dataset. If the dataset is not electrical, write `non-electrical data` in `note`.
3. **The test system and the main result can be determined.** The other register fields (islanded or grid-connected, storage present or not, topology handling, constraint type, degradation, hardware, latency) may stay as `n.r.` (not reported). If the test system or the main result cannot be determined, exclude with `insufficient-data`.
4. **Directness.** `direct` is an islanded or inverter-based system with storage. `transferable` is a grid-connected system, a feeder, or a vehicle or laboratory battery study; keep it if the quantities its method needs (voltage, current, `SoC`, temperature) also exist in an islanded microgrid. If the method depends on an electricity market or prices, or on a driving cycle, keep it and write `market-dependent` or `driving-cycle` in `note`. Exclude with `context` only when the method needs something an islanded microgrid does not have.

### Types, Years, and Language

No year limit. English only. Peer-reviewed journal and conference papers, and national-laboratory reports that describe and evaluate a method, count as evidence. Preprints are eligible; write `preprint` in `note`. Context sources on Puerto Rico and Haiti (reports of international organizations, theses, local data) are searched separately and do not go through this screening; if one appears in your list, exclude it with `type`. Reviews and surveys are excluded with `review`; standards, opinion pieces, editorials, and tutorials with `type`. If a preprint and its published version are both listed, keep the published one. If the full text is not available at Stage 2, exclude with `no-fulltext` and do not guess from the abstract. A peer-reviewed paper or a national-laboratory report about Puerto Rico, Haiti, or any other Caribbean site is screened like any other record: location does not make it eligible or ineligible, and it is included when it meets the criteria above.

### Exclusion Codes

Use them exactly as written. If more than one applies, use the first in the table.

| Code | Use it when |
| --- | --- |
| `off-topic` | No topic is the main subject, or the setting is unrelated to microgrids, storage, or feeders |
| `retracted` | The article has been retracted (as indicated in the registry or on the publisher's website) |
| `context` | The method needs something an islanded microgrid does not have |
| `no-validation` | No evaluation of any kind |
| `type` | Thesis, standard, opinion, editorial, tutorial, patent, or proceedings front matter or index (not a single paper) |
| `review` | Review or survey |
| `duplicate` | Same study as another record that is kept |
| `language` | Not in English |
| `no-fulltext` | Full text not available (Stage 2) |
| `insufficient-data` | Read in full, but the test system or the main result cannot be determined (Stage 2) |

### Procedure

We first screen the same 30 records, compare, and fix any rule that caused disagreement, logging each change with its date. After that, the criteria are frozen. Then you screen the blind file on your own. We discuss disagreements, and a third reader, named before we start, decides if we do not agree.

Agreement is measured on Stage 1 only, on records outside the pilot. I will report Cohen's kappa, the percentage of agreement, and a prevalence-adjusted kappa (`PABAK`), because including when in doubt makes most decisions `include` and lowers kappa even when we agree. Apply these rules, not what you think I would decide.
