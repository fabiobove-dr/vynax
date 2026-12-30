# Third-party notices

Vynax is distributed under the Apache License 2.0. This file lists everything
Vynax links against, ships, or requires at runtime, and the licence under which
each is available.

A machine-readable Software Bill of Materials (SBOM) is attached to every
release. This file is the human-readable summary and is the one to read when
asking *"can this be redistributed?"*.

## Derived from

| Component | Licence | Relationship |
|---|---|---|
| [AutoDock Vina](https://github.com/forlilab/AutoDock-Vina) `v1.2.7` | Apache-2.0 | Source of this fork. See `UPSTREAM.md` and `NOTICE`. |

## Build and runtime dependencies

| Component | Licence | Linkage | Required |
|---|---|---|---|
| [Boost](https://www.boost.org/) (`system`, `thread`, `serialization`, `filesystem`, `program_options`) | BSL-1.0 | Static or dynamic | Yes |
| C++ standard library (libstdc++ / libc++) | GPL-3.0 with GCC Runtime Library Exception / Apache-2.0 with LLVM exception | Dynamic | Yes |
| GCC Runtime Library (libgcc) | GPL-3.0 with GCC Runtime Library Exception | Dynamic | Yes |
| C standard library (glibc) | LGPL-2.1-or-later | Dynamic | Yes |

The GCC Runtime Library Exception and the LLVM exception both permit
distribution of binaries compiled against these libraries under any licence.
The LGPL permits dynamic linking of glibc without relicensing the program;
a statically linked glibc would need re-examining, which is why
`VYNAX_STATIC` links Boost and libstdc++ statically but not the C library.

## Python bindings

| Component | Licence | Required |
|---|---|---|
| [SWIG](https://www.swig.org/) | GPL-3.0 (generated code is unrestricted) | Build-time only |
| [NumPy](https://numpy.org/) | BSD-3-Clause | Yes |
| [setuptools](https://setuptools.pypa.io/) | MIT | Build-time only |

SWIG's own licence explicitly places no restriction on the code it generates,
so the generated bindings and the resulting binaries remain Apache-2.0.

## Development and validation tooling

Not linked into any distributed artifact. Listed for completeness.

| Component | Licence | Purpose |
|---|---|---|
| [CMake](https://cmake.org/) | BSD-3-Clause | Build system |
| [Ninja](https://ninja-build.org/) | Apache-2.0 | Build driver |
| [GoogleTest](https://github.com/google/googletest) | BSD-3-Clause | Unit tests |
| [Google Benchmark](https://github.com/google/benchmark) | Apache-2.0 | Microbenchmarks |
| [pytest](https://pytest.org/) | MIT | Scientific tests |
| [Polars](https://pola.rs/) | MIT | Benchmark analysis |
| [Plotly](https://plotly.com/python/) | MIT | Benchmark reports |
| [Ruff](https://docs.astral.sh/ruff/) | MIT | Python lint and format |
| [clang-tidy / clang-format](https://clang.llvm.org/) | Apache-2.0 with LLVM exception | C++ lint and format |
| [cppcheck](https://cppcheck.sourceforge.io/) | GPL-3.0 | Static analysis, invoked as a separate process |
| [MkDocs](https://www.mkdocs.org/) | BSD-2-Clause | Documentation |
| [Doxygen](https://www.doxygen.nl/) | GPL-2.0 | API documentation, invoked as a separate process |
| [Valgrind](https://valgrind.org/) | GPL-2.0 | Memory profiling, invoked as a separate process |
| [perf](https://perf.wiki.kernel.org/) | GPL-2.0 | CPU profiling, invoked as a separate process |

GPL-licensed tools are invoked as separate processes over documented
interfaces and no part of them is incorporated into Vynax. This is the same
boundary applied to benchmark reference engines below.

## Benchmark reference engines

Vynax benchmarks itself against other docking engines. **None of their source
code is incorporated into Vynax.** Each is invoked as an external executable
through an adapter in `benchmarks/engines/`, and each must be obtained by the
user under its own licence. Vynax redistributes none of them.

| Engine | Licence | Incorporated |
|---|---|---|
| AutoDock Vina (upstream) | Apache-2.0 | No — external executable |
| [AutoDock4 / AutoGrid4](https://autodock.scripps.edu/) | GPL-2.0 | **No** — external executable, deliberately |
| [AutoDock-GPU](https://github.com/ccsb-scripps/AutoDock-GPU) | Apache-2.0 | No — external executable |
| [QuickVina 2](https://qvina.github.io/) | Apache-2.0 | No — external executable |
| [GNINA](https://github.com/gnina/gnina) | Apache-2.0 (bundled components vary) | No — external executable |
| [Vina-GPU](https://github.com/DeltaGroupNJUPT/Vina-GPU) | Apache-2.0 | No — external executable |

The decision not to incorporate AutoDock4 is deliberate and permanent: it is
GPL-2.0, and linking it into Vynax would relicense the whole engine. See
`UPSTREAM.md` and `AGENTS.md`.

## Molecule preparation

| Component | Licence | Incorporated |
|---|---|---|
| [Meeko](https://github.com/forlilab/Meeko) | LGPL-2.1 | No — optional, used through its documented interface |
| [Open Babel](https://openbabel.org/) | GPL-2.0 | No — optional external executable |
| [RDKit](https://www.rdkit.org/) | BSD-3-Clause | No — optional, benchmark analysis only |

## Datasets

Benchmark datasets are **not** redistributed by this repository. The dataset
registry in `benchmarks/datasets/` records, for each dataset, its canonical
source URL, checksum, licence and whether commercial use is permitted; the
runner downloads it at use time. Several widely used docking datasets are
academic-use-only. Check `benchmarks/datasets/registry.yaml` before using
Vynax benchmark results in a commercial context.

## Reporting a problem

If you believe something here is wrong, incomplete, or that Vynax is
distributing something it should not, open an issue with the `license` label,
or follow `SECURITY.md` if you would rather report privately.

## AutoDock4 and AutoGrid4

Driven by `benchmarks/engines/autodock4.py` as **separate executables** over
their documented parameter-file interface. They are GPL-2.0.

No AutoDock4 or AutoGrid4 source is in this repository, and none is
redistributed. The adapter writes a GPF and a DPF, runs the two binaries it
finds on the host, and reads the DLG they produce. That process boundary is
what allows Vynax to compare itself against AutoDock4 while remaining
Apache-2.0; porting a routine out of AutoDock4 into `src/` would be a
licensing incident, and a test asserts that none has been.

Obtain them from <https://autodock.scripps.edu/>.

## Benchmark analysis dependencies

Python packages used by the benchmark framework and development tooling. None
is linked into the `vina` binary, so none affects Vynax's own licensing; they
are recorded because AGENTS.md section 8 requires a licence review for every
dependency. Versions are pinned in `requirements-dev.txt`.

| Package | Licence | Used for |
|---|---|---|
| RDKit | BSD-3-Clause | Symmetry-corrected pose RMSD |
| NumPy | BSD-3-Clause | Numerics, bootstrap resampling |
| SciPy | BSD-3-Clause | Rank correlations, Wilson intervals |
| Polars | MIT | Benchmark result analysis |
| Plotly | MIT | Benchmark reports |
| PyYAML | MIT | Configurations and the dataset registry |
| [PoseBusters](https://github.com/maabuu/posebusters) | MIT | Physical and geometric validity of predicted poses |
| pandas | BSD-3-Clause | Transitive, required by PoseBusters |

All permissive. RDKit is BSD-3-Clause rather than the GPL tooling it is
sometimes confused with; Open Babel, which is GPL, is invoked as a separate
executable and never imported.

**PoseBusters' metadata disagrees with itself.** The 0.7.1 wheel carries
`Classifier: License :: OSI Approved :: BSD License` while the `LICENSE` file
it bundles is the MIT licence, Copyright (c) 2025 Martin Buttenschoen. The
file is the licence; the classifier is a label on it, and the two were checked
by unpacking the wheel rather than by reading the project page. Both are
permissive and neither affects Vynax's Apache-2.0 licensing either way, so the
discrepancy is recorded rather than resolved.

**pandas arrives transitively**, through PoseBusters. `AGENTS.md` section 6
says Vynax's own benchmark analysis uses Polars, and it still does — pandas is
not imported by any Vynax module. It is listed here because it is installed,
and a dependency nobody wrote down is a dependency nobody reviewed.

## Benchmark datasets

**Vynax redistributes no dataset.** Each is fetched by the benchmark runner
from its original source, with its checksum recorded.

The machine-readable record — source, version, checksum, licence,
commercial-use status, split assignment and the evidence behind each licence
review — is
[`benchmarks/datasets/registry.yaml`](benchmarks/datasets/registry.yaml), which
is the source of truth. `make benchmark-datasets` prints it.

| Dataset | Licence | Commercial use | Retrieval |
|---|---|---|---|
| PoseBusters Benchmark set | CC-BY-4.0 | Permitted, with attribution | Direct, Zenodo |
| Astex Diverse Set | CCDC test set agreement | Requires the agreement | Accept the CCDC agreement |
| CASF-2016 | PDBbind-CN licence agreement | Requires the agreement | Register on PDBbind-CN |
| PDBbind | PDBbind-CN licence agreement | **Not reviewed** | Register on PDBbind-CN |
| DUD-E | Not determined | **Not reviewed** | Direct |

`Requires the agreement` means the agreement's terms have **not** been read.
Somebody must read them before any commercial claim rests on that dataset, and
the registry says so per entry rather than implying a clearance nobody did.

CASF-2016 is not licensed for redistribution by third parties, which is why
only retrieval instructions appear here and in the registry.
