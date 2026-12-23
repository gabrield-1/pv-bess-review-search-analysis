# Search strings S1–S11

Generic Boolean form; `*` marks truncation. Field wrappers per source: see Table 'Field wrapper of each source' in the supplementary material. S1–S10 are topic searches; S11 checks the gaps between functions (run 20 Nov 2026). OSTI.gov was queried only with S1, S2, S5, S6, S10 (see `01_literature_selection/osti_fetch.py`).

## S1 — Safe and constrained RL for storage

```
("safe reinforcement learning" OR "constrained reinforcement learning" OR "constrained Markov decision process" OR "robust reinforcement learning" OR ("Lagrangian" AND "reinforcement learning") OR ("degradation-aware" AND "reinforcement learning") OR ("aging-aware" AND "reinforcement learning") OR ("reinforcement learning" AND "model predictive control")) AND (battery OR "energy storage" OR BESS OR microgrid* OR "distribution system") AND (scheduling OR dispatch OR "energy management" OR "voltage control" OR "load shedding")
```

## S2 — Islanded battery control and SoC

```
("state of charge" OR SoC OR "battery energy storage" OR BESS) AND (islanded OR standalone OR "stand-alone" OR "off-grid") AND ("reinforcement learning" OR "model predictive control" OR "SoC balancing" OR "SoC limits" OR "distributed control" OR "secondary control" OR "energy management" OR "frequency regulation" OR "event-triggered" OR consensus OR degradation OR resilience OR "critical load")
```

## S3 — Faults in inverter-based microgrids

```
("inverter-based" OR "inverter-interfaced" OR "inverter-dominated" OR islanded OR "grid-forming") AND (microgrid* OR "distribution system") AND (fault* OR protection OR "fault current") AND ("battery energy storage" OR BESS OR "energy storage" OR "machine learning" OR "neural network")
```

## S4 — Edge, strict

```
("edge computing" OR "edge AI" OR "edge device" OR "on-device" OR microcontroller OR FPGA OR Jetson OR "Raspberry Pi" OR TinyML OR embedded) AND (microgrid* OR "power system" OR "distribution network" OR "protective relay" OR "battery management system") AND (fault* OR relay OR "energy management" OR control OR "state of charge") AND ("neural network" OR "deep learning" OR "machine learning") AND (latency OR "real-time" OR quantiz* OR "resource-constrained") NOT ("smart meter" OR "object detection" OR privacy OR "load forecasting" OR "cloud computing")
```

## S5 — Resilience

```
(resilien* OR "hurricane" OR "extended outage" OR "long-duration outage" OR "survivability") AND (microgrid* OR "networked microgrids" OR "distribution system") AND ("battery energy storage" OR "energy storage" OR BESS) AND ("critical load" OR "load shedding" OR "hardware-in-the-loop" OR islanded OR "islanded mode")
```

## S6 — Degradation and health

```
("degradation" OR "state of health" OR "aging" OR "health-aware" OR "thermal runaway") AND ("battery energy storage" OR BESS OR "stationary storage" OR microgrid*) AND (control OR dispatch OR "reinforcement learning" OR estimation OR fault*)
```

## S7 — Graph models and topology

```
("graph neural network" OR "graph convolutional" OR "graph attention" OR GNN OR "network topology" OR "topology identification" OR "topology detection" OR "topology reconfiguration") AND (microgrid* OR "distribution system" OR "distribution network" OR "power system") AND (fault* OR "reinforcement learning" OR "state estimation" OR "load shedding" OR "voltage control") NOT ("DC-DC" OR "zero-voltage switching" OR "switching loss" OR "resonant converter")
```

## S8 — Edge, loose

```
("edge computing" OR "edge AI" OR "embedded" OR "on-device") AND ("power system" OR microgrid* OR "smart grid") AND (inference OR "neural network")
```

## S9 — Fault detection with ML

```
("fault detection" OR "fault diagnosis" OR "fault location") AND (microgrid* OR "distribution system") AND ("machine learning" OR "neural network" OR "graph neural network")
```

## S10 — Battery control in microgrids

```
("battery energy storage" OR BESS OR "state of charge") AND (microgrid* OR islanded) AND (control OR "reinforcement learning" OR dispatch)
```

## S11 — Check across functions

```
(fault* OR protection OR "fault detection") AND ("battery energy storage" OR BESS OR "energy storage") AND ("state of charge" OR "energy management" OR dispatch OR "load shedding") AND (microgrid* OR islanded)
```
