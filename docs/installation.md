# Installation

Vynax has no binary release yet. Build it from source, or use the container.

## In the container (recommended for anything comparable)

The development image pins its base by digest and records its own toolchain at
`/etc/vynax-toolchain`. Use it whenever a number has to mean the same thing on
someone else's machine: `debian:bookworm` moves over time, and a result
produced under a different compiler and Boost version is not the same result.

```bash
git clone https://github.com/fabiobove-dr/vynax
cd vynax
make docker-build
make docker-run CMD="make build smoke"
```

An interactive shell:

```bash
make docker-shell
```

What the image pins:

```bash
make docker-toolchain
```

!!! note "Host and container use different build directories"

    On purpose. A CMake cache shared between the two produces failures that
    look like compiler problems. The container builds into
    `build/cmake-docker`, the host into `build/cmake`.

## On the host

Dependencies: a C++11 compiler (GCC or Clang), CMake 3.20+, Ninja, and Boost
(`system`, `thread`, `serialization`, `filesystem`, `program_options`).

```bash
make setup      # prints the package command and asks before running it
make doctor     # checks the toolchain, exits non-zero if something is missing
make build
make smoke      # docks a known complex and checks the answer is sane
```

`make doctor` is worth running first. It names what is missing rather than
letting the build fail three minutes in.

### Build options

All default to the configuration that reproduces upstream's numerical output.

| Option | Default | |
|---|---|---|
| `VYNAX_STATIC` | `OFF` | reproduces upstream's `-static` release link |
| `VYNAX_SANITIZER` | `none` | `address`, `undefined`, `address+undefined`, `thread`, `memory` |
| `VYNAX_LTO` | `OFF` | verify output is unchanged before trusting it |
| `VYNAX_COVERAGE` | `OFF` | never benchmark a coverage build |
| `VYNAX_WARNINGS` | `OFF` | inherited code is noisy; on by default would bury real findings |
| `VYNAX_BUILD_TESTS` | `OFF` | `make test-unit` turns it on |

```bash
make build BUILD_TYPE=Debug
make build CMAKE_ARGS="-DVYNAX_STATIC=ON"
```

!!! danger "`-ffast-math` is rejected at configure time"

    So are `-Ofast`, `-funsafe-math-optimizations`, `-fassociative-math`,
    `-freciprocal-math` and `-ffinite-math-only`. They reassociate
    floating-point arithmetic and silently change docking results. The build
    stops rather than producing a binary whose numbers cannot be compared with
    anything.

## Python bindings

Unchanged from upstream.

```bash
cd build/python
python setup.py build install
```

Requires SWIG and NumPy. Note that `setup.py` copies the whole of `src/lib`
into `build/python/src/` before compiling; that copy is ignored by git.

## Upstream's makefiles still work

`build/linux/`, `build/mac/` and `build/windows/` are unmodified and produce
bit-identical binaries. They are kept until CI has run on CMake long enough to
trust it. The `check-parity` job compares the two builds on every push, which
is how "the CMake migration changed nothing" stays true rather than having been
true once.

## Verifying your build

```bash
make check-determinism   # same answer across 1, 2, 4 and 8 threads
make check-parity        # CMake build matches the makefile build byte for byte
make test-unit
make test-integration
```
