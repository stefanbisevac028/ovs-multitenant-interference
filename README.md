# Inter-tenant interference in a multi-tenant Open vSwitch environment

Data, measurement scripts and analysis for the paper *"Inter-Tenant Interference in Multi-Tenant Open vSwitch
Kernel-Datapath Infrastructure: Mechanisms, Patterns, and the Cost of Isolation"*. The repository contains
all fast-path measurements used in the paper: the main measurements (2060) and the additional measurements (400) with new
hash realizations, a measured flow → queue → core map, the A3r variant and a record of the OVS runtime, whose
results confirm the findings of the main measurements. Along with the data, it provides the scripts used to run the measurements and
the scripts that regenerate all tables and figures from the raw data.

## Variants

| Label | Description | What is separated per tenant |
|---|---|---|
| A0 | flat OVS, a single bridge on the host | nothing (addresses only) |
| A1 | flat OVS, one bridge per tenant (patch ports) | logical bridge |
| A2 | two-tier hierarchy: one tier1 OVS instance per tenant in its own namespace | processes, datapath, configuration |
| A3 | A2 + cpuset for the tier1 containers ({4,12}, {5,13}, {6,14}) | + slow-path CPU |
| A4 | A3 + per-tenant RPS on `uplink0` | + tier1 fast-path CPU |

## Experiments

| Folder | What is measured | Variants | Parameters |
|---|---|---|---|
| `data/raw/interference_2x2/` | fast-path interference, 2×2 design | A0–A4 | 4 cells: narrow (`0000`) / wide (`ffff`) NIC RPS × same / different queue; 64 B load-generating flow, 0–450 kpps; observed tenants 20 kpps + latency flow 1000 pps |
| `data/raw/frame_size/` | same, larger frames of the load-generating flow | A0, A2, A4 | 512 B and 1400 B; narrow RPS, same queue; 0/150/300/450 kpps |
| `data/raw/tcp/` | same, TCP load-generating flow | A0, A2, A4 | TCP 64 B (segments of a fixed flow with the RST flag, no connection) |
| `data/raw/self_load/` | load-generating tenant alone (self-load) | A0, A2, A4 | 50–450 kpps, narrow RPS |
| `data/raw/cpu_budget/` | CPU time per packet (CPU budget) | A0, A1, A2 | single 64 B flow, 100–250 kpps, narrow RPS |
| `data/raw/additional/` | additional measurements: same as `interference_2x2` (narrow RPS) with three new port sets per cell, plus A3r | A0, A2, A4, A3r | same / different queue; 0 and 450 kpps; snapshot of queues, interrupts, softirq and OVS runtime with every run |

The base frame is 64 B; the upper frame size is 1400 B (close to the 1500 B MTU, allowing for headers). Frame
sizes include the 4 B FCS (TRex adds it to the generated packet). Each run lasts 15 s after a 2 s warm-up, with 10 repetitions per cell and a random
order of load levels. Platform: server with an AMD Ryzen 7 2700X, Ubuntu 24.04 (kernel 6.8.0-142), OVS 3.3.9,
Netronome Agilio CX 2×25GbE in 2×10G mode (firmware `bpf-2.0.6.124`, no ntuple filters); generator with an Intel i3-9100F running TRex v3.06
(af_packet) and a Mellanox ConnectX.

## Structure

```
data/raw/<experiment>/<group>/<variant>/p<kpps>k_r<NN>/
    server/cpu.jsonl.gz      eBPF CPU time of the OVS datapath per instance (0.5 s)
    server/ovs.jsonl.gz      OVS datapath counters, softnet_stat and softirq per core (1 s)
    server/meta.json         NIC and system configuration at the time of the run
    generator/tenantN.json   TRex result for tenant N (sent, latency, histogram)
data/raw/index/              list of runs per experiment (column run = path of the run)
measurement/server-lab/      base lab on the server (OVS image, tier0/tier1, services; lab.env)
  ns-ovs-isolation/          variants A0–A4, measurement, NIC RPS, eBPF tool, campaign orchestration
measurement/traffic-generator/  base lab on the generator (TRex containers; lab.env)
  ns-ovs-isolation/scripts/  TRex profiles (load-generating flow, background and latency flow)
analysis/                    processing, statistics, tables and figures (01_ … 08_, run_all.sh)
results/processed/           derived CSV/JSON (per run, per cell, statistical tests)
results/tables/, figures/    tables (LaTeX) and figures from the paper
```

Each run is identified by its path, e.g.
`data/raw/interference_2x2/rps-narrow_queue-same/A2/p450k_r01/` (A2, narrow RPS, same queue, 450 kpps,
repetition 1). Variant labels in the indexes and derived CSVs: `A2n` = A2 with narrow RPS, `A2w` = with wide RPS,
`A2n_f1400` = 1400 B frame, `A2n_tcp` = TCP.

## Reproduction

Requirements: Python 3 with `numpy` and `matplotlib`.

```
bash analysis/run_all.sh
```

| Script | Output |
|---|---|
| `01_process_runs.py` | `results/processed/{interference,cpu_budget,self_load}_runs.csv`, `interference_cells.csv` |
| `02_interference_tables.py` | `table_2x2`, `table_mehanizam`, `table_cpu_budget`, `table_self_load`; `rev_tests_vs_A0.csv` |
| `03_tests_vs_baseline.py` | `rev_tests_vs_P0.csv` (P = 450 kpps vs. P = 0) |
| `04_frame_size_tcp.py` | `table_frame_size_tcp` |
| `05_capacity_model.py` | `table_capacity_model`, `rev_model.csv` (saturation point) |
| `06_interference_law.py` | `table_rho`: load factor ρ and delivery min(1, 1/ρ) |
| `07_loss_latency_tradeoff.py` | `table_loss_latency`: loss–latency trade-off |
| `08_paper_figures.py` | figures from Section 5 of the paper: `k5_toplotna_mapa.pdf` (Fig. 3), `k5_deljeno_jezgro.pdf` (Fig. 4), `k5_okviri_tcp.pdf` (Fig. 5), `k5_zakon_cena.pdf` (Fig. 6) |
| `09_figures_en.py` | the same figures in English, in colour, as they appear in the paper: `results/figures/en/fig3_*` – `fig6_*` (PDF and PNG) |

The block diagrams (Figs. 1 and 2) are drawn from `results/figures/en/fig1_variants.tex` and `fig2_testbed.tex`
(`pdflatex fig1_variants.tex`), so all six figures of the paper can be produced from this repository.



## Additional measurements

Performed on the same testbed and in the same configuration as the main measurements (kernel 6.8.0-142, firmware bpf-2.0.6.124,
4096-entry rings, 4 queues, coalescing 50 µs/64, narrow RPS `0000`). 400 runs (399 valid) in
`data/raw/additional/<cell>/<port set>/<variant>/`, index
`data/raw/index/additional_runs.csv`, port-to-queue map `additional_rss_map.csv`.

- Hash realizations: three new sets of source ports per cell (shared queue 0, 1, 2; the load-generating flow in
  its own queue), variants A0, A2, A4, target load 0 and 450 kpps, 10 repetitions.
- Same CPU budget: variant A3r = A3 + one shared RPS mask over the tenants' cores (4–6, 12–14),
  i.e. the same cores as A4 but without per-tenant assignment (set s1).
- With every run, `server/extra_{pre,post}.txt.gz`: counters per NIC receive queue, interrupts, softirq and
  softnet per CPU, RSS key, offload settings (`ethtool -k`) and OVS runtime (dpif/show, upcall/show,
  other_config) for tier0 and tier1.

Scripts: `measurement/server-lab/ns-ovs-isolation/orchestrator/run_additional.sh`, `additional_cell.sh`, `additional_ports.env`,
`rss_probe_additional.sh`, `pick_ports_additional.py`, `scripts/extra_snapshot.sh`. Analysis:
`python3 analysis/11_additional_measurements.py` → `results/tables/supplementary/additional_*.csv` and
`results/tables/supplementary/queue_map_original.csv` (receive queues and cores with drops in the main
measurements, from the per-queue counters recorded in every `ovs.jsonl`).
