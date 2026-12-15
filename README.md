# Interferencija tenanata u multitenant Open vSwitch okruženju

Podaci, merne skripte i analiza za rad *„Inter-Tenant Interference in Multi-Tenant Open vSwitch
Kernel-Datapath Infrastructure: Mechanisms, Patterns, and the Cost of Isolation“*. Repozitorijum sadrži
sva merenja brze putanje korišćena u radu: glavna merenja (2060) i dodatna merenja (400) sa novim
realizacijama heša, izmerenom mapom tok → red → jezgro, varijantom A3r i zapisom OVS runtime-a, čiji
rezultati potvrđuju nalaze glavnih merenja. Uz podatke su skripte kojima su merenja izvedena i
skripte koje iz sirovih podataka ponovo prave sve tabele i slike.

## Varijante

| Oznaka | Opis | Šta se razdvaja po tenantu |
|---|---|---|
| A0 | beslojni OVS, jedan bridge na hostu | ništa (samo adrese) |
| A1 | beslojni OVS, bridge po tenantu (patch portovi) | logički bridge |
| A2 | dvoslojna hijerarhija: tier1 OVS instanca po tenantu u imenskom prostoru | procesi, datapath, konfiguracija |
| A3 | A2 + cpuset za tier1 kontejnere ({4,12}, {5,13}, {6,14}) | + CPU spore putanje |
| A4 | A3 + RPS po tenantu na `uplink0` | + CPU tier1 brze putanje |

## Eksperimenti

| Folder | Šta se meri | Varijante | Parametri |
|---|---|---|---|
| `data/raw/interference_2x2/` | interferencija na brzoj putanji, dizajn 2×2 | A0–A4 | 4 ćelije: RPS kartice uzak (`0000`) / širok (`ffff`) × isti / različiti red; opterećujući tok 64 B, 0–450 kpps; posmatrani tenanti 20 kpps + latency 1000 pps |
| `data/raw/frame_size/` | isto, veći okviri opterećujućeg toka | A0, A2, A4 | 512 B i 1400 B; uzak RPS, isti red; 0/150/300/450 kpps |
| `data/raw/tcp/` | isto, TCP opterećujući tok | A0, A2, A4 | TCP 64 B (segmenti fiksnog toka sa RST zastavicom, bez veze) |
| `data/raw/self_load/` | opterećujući tenant sam (samoopterećenje) | A0, A2, A4 | 50–450 kpps, uzak RPS |
| `data/raw/cpu_budget/` | CPU vreme po paketu (CPU budžet) | A0, A1, A2 | jedan tok 64 B, 100–250 kpps, uzak RPS |
| `data/raw/additional/` | dodatna merenja: isto kao `interference_2x2` (uzak RPS) sa tri nova skupa portova po ćeliji, plus A3r | A0, A2, A4, A3r | isti / različiti red; 0 i 450 kpps; snimak redova, prekida, softirq-a i OVS runtime-a uz svako merenje |

Osnovni okvir je 64 B; gornja veličina okvira je 1400 B (blizu MTU-a od 1500 B, uz zaglavlja). Veličine
okvira uključuju FCS od 4 B (TRex ga dodaje na generisani paket). Svako merenje traje 15 s posle 2 s zagrevanja, sa 10 ponavljanja po ćeliji i slučajnim
redosledom intenziteta. Platforma: server AMD Ryzen 7 2700X, Ubuntu 24.04 (kernel 6.8.0-142), OVS 3.3.9,
Netronome Agilio CX 2×25GbE u režimu 2×10G (firmware `bpf-2.0.6.124`, bez ntuple filtera); generator Intel i3-9100F sa TRex v3.06
(af_packet) i Mellanox ConnectX.

## Struktura

```
data/raw/<eksperiment>/<grupa>/<varijanta>/p<kpps>k_r<NN>/
    server/cpu.jsonl.gz      eBPF CPU vreme OVS datapath-a po instanci (0,5 s)
    server/ovs.jsonl.gz      brojači OVS datapath-a, softnet_stat i softirq po jezgru (1 s)
    server/meta.json         konfiguracija kartice i sistema u trenutku merenja
    generator/tenantN.json   TRex rezultat tenanta N (poslato, latencija, histogram)
data/raw/index/              spisak merenja po eksperimentu (kolona run = putanja merenja)
measurement/server-lab/      osnovni lab na serveru (OVS image, tier0/tier1, servisi; lab.env)
  ns-ovs-isolation/          varijante A0–A4, merenje, RPS kartice, eBPF alat, orkestracija kampanja
measurement/traffic-generator/  osnovni lab na generatoru (TRex kontejneri; lab.env)
  ns-ovs-isolation/scripts/  TRex profili (opterećujući tok, pozadinski i latency tok)
analysis/                    obrada, statistika, tabele i slike (01_ … 08_, run_all.sh)
results/processed/           izvedeni CSV/JSON (po merenju, po ćeliji, statistički testovi)
results/tables/, figures/    tabele (LaTeX) i slike iz rada
```

Svako merenje je određeno svojom putanjom, npr.
`data/raw/interference_2x2/rps-narrow_queue-same/A2/p450k_r01/` (A2, uzak RPS, isti red, 450 kpps,
ponavljanje 1). Oznake varijanti u indeksima i izvedenim CSV-ovima: `A2n` = A2 uz uzak RPS, `A2w` = uz širok RPS,
`A2n_f1400` = okvir 1400 B, `A2n_tcp` = TCP.

## Reprodukcija

Potrebno: Python 3 sa `numpy` i `matplotlib`.

```
bash analysis/run_all.sh
```

| Skripta | Izlaz |
|---|---|
| `01_process_runs.py` | `results/processed/{interference,cpu_budget,self_load}_runs.csv`, `interference_cells.csv` |
| `02_interference_tables.py` | `table_2x2`, `table_mehanizam`, `table_cpu_budget`, `table_self_load`; `rev_tests_vs_A0.csv` |
| `03_tests_vs_baseline.py` | `rev_tests_vs_P0.csv` (P = 450 kpps prema P = 0) |
| `04_frame_size_tcp.py` | `table_frame_size_tcp` |
| `05_capacity_model.py` | `table_capacity_model`, `rev_model.csv` (tačka zasićenja) |
| `06_interference_law.py` | `table_rho`: stepen opterećenja ρ i isporuka min(1, 1/ρ) |
| `07_loss_latency_tradeoff.py` | `table_loss_latency`: kompromis gubitka i latencije |
| `08_paper_figures.py` | slike iz sekcije 5 rada: `k5_toplotna_mapa.pdf` (sl. 3), `k5_deljeno_jezgro.pdf` (sl. 4), `k5_okviri_tcp.pdf` (sl. 5), `k5_zakon_cena.pdf` (sl. 6) |
| `09_figures_en.py` | iste slike na engleskom, u boji, kako stoje u radu: `results/figures/en/fig3_*` – `fig6_*` (PDF i PNG) |

Blok-dijagrami (sl. 1 i 2) crtaju se iz `results/figures/en/fig1_variants.tex` i `fig2_testbed.tex`
(`pdflatex fig1_variants.tex`), pa se svih šest slika iz rada dobija iz ovog repozitorijuma.



## Dodatna merenja

Na istom testbedu i u istoj konfiguraciji kao glavna merenja (kernel 6.8.0-142, firmware bpf-2.0.6.124,
prstenovi 4096, 4 reda, coalescing 50 µs/64, uzak RPS `0000`). 400 merenja (399 ispravnih) u
`data/raw/additional/<ćelija>/<skup portova>/<varijanta>/`, indeks
`data/raw/index/additional_runs.csv`, mapa portova na redove `additional_rss_map.csv`.

- Realizacije heša: tri nova skupa izvornih portova po ćeliji (deljeni red 0, 1, 2; opterećujući tok u
  svom redu), varijante A0, A2, A4, ciljno 0 i 450 kpps, 10 ponavljanja.
- Isti CPU budžet: varijanta A3r = A3 + jedna zajednička RPS maska na jezgrima tenanata (4–6, 12–14),
  tj. ista jezgra kao A4, ali bez dodele po tenantu (skup s1).
- Uz svako merenje `server/extra_{pre,post}.txt.gz`: brojači po prijemnom redu kartice, prekidi, softirq i
  softnet po CPU-u, RSS ključ, offload podešavanja (`ethtool -k`) i OVS runtime (dpif/show, upcall/show,
  other_config) za tier0 i tier1.

Skripte: `measurement/server-lab/ns-ovs-isolation/orchestrator/run_additional.sh`, `additional_cell.sh`, `additional_ports.env`,
`rss_probe_additional.sh`, `pick_ports_additional.py`, `scripts/extra_snapshot.sh`. Analiza:
`python3 analysis/11_additional_measurements.py` → `results/tables/supplementary/additional_*.csv` i
`results/tables/supplementary/queue_map_original.csv` (prijemni redovi i jezgra sa odbacivanjem u glavnim
merenjima, iz brojača po redu zabeleženih u svakom `ovs.jsonl`).
