# Phase 8 reliability log

Windows 11, 64-bit CPython 3.12.10. Phase 7 tracebacks reached pipeline.run's
incoming.errors branch in interruption, replay and conflicting-duplicate tests.
The retained failure records identified MemoryError. The generic ingestion handler
discarded the allocation traceback. The exact historical cause remains unresolved.
No Phase 8 ingestion failure recurred. No failing cases were skipped.

A GlobalMemoryStatusEx sample showed 752 MiB available physical out of 7,863 MiB,
about 4,963 MiB available commit, and a 178 MiB Python working-set high water
after verification. This is a snapshot, not a measurement at the original failures.
OpenBLAS and OpenMP each reported 12 threads by default. The forest uses n_jobs=1.
No parallel pytest workers were used. Limiting thread pools may reduce competition.
These trials cannot attribute the original failures to numerical libraries.

On the same 840-byte schema file, tracemalloc measured a 33,564,134-byte peak
for the previous stream.read(33554433) and 75,378 bytes with bounded_read.
The new loop reads up to 64 KiB per call, handles short reads and probes one byte
beyond the permitted size. This avoids requesting 32 MiB for each tiny input.
Large files still need chunks, a joined buffer, parsed data, normalized rows and
per-line evidence. A MemoryError from ingestion now propagates for diagnosis.
The CLI reports resource failure without echoing cell contents.

In the affected paths ingestion precedes fitting and feature extraction. Profiling
creates a pandas frame separately. Training constructs numeric arrays, filters columns
and imputes copies. Inference creates a matrix for eligible positions. Model restore
occurs per invocation without a global model cache. Historical projections and
sample arrays last for a batch. Pytest uses temporary roots and restores monkeypatches.
File and workbook contexts close on exit. Interrupted staging may remain on disk.
No evidence established a persistent handle leak, DataFrame retention or a race.
No frozen method file changed. Development checks cover memory exception propagation,
short reads, limits, scope, conservation and repeat publication.

## Fresh-process full suites

| Stage | Thread settings | Passed | Seconds |
|---|---|---:|---:|
| Original 1 | default | 156 | 6.07 |
| Original 2 | default | 156 | 6.02 |
| Bounded read | default | 156 | 8.86 |
| Bounded read | OpenBLAS and OMP 1 | 156 | 7.01 |
| Application tests | default | 173 | 17.14 |
| Final 1 | bounded | 175 | 12.53 |
| Final 2 | bounded | 175 | 14.75 |
| Final 3 | bounded | 175 | 11.87 |
| Final 4 | bounded | 175 | 12.24 |
| Final 5 | bounded | 175 | 11.50 |
| Final comparison | default | 175 | 9.57 |

All ten runs completed without pytest failures or reported warnings. Bounded uses
OPENBLAS_NUM_THREADS, OMP_NUM_THREADS and MKL_NUM_THREADS set to 1 before Python starts.
The README gives the commands. Timings include different system loads. A successful
series cannot guarantee that a resource failure will never recur.

Offline installation used locally cached wheels. The initial cache inventory assumed
an absent six distribution. After correcting it, build tools installed successfully.
Wheel resolution first lacked cloudpickle and then narwhals. A premature CLI probe
therefore found no installed package. Supplying both cached dependencies resolved
the install. Editable installation produced a setuptools import precedence advisory.
The source import smoke test verified the intended package location.
