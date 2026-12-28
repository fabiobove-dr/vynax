# Development container

An identical build and test environment on any machine with Docker, and the
same one CI uses. The point is reproducibility: docking results depend on the
compiler and on Boost, so the toolchain is part of the experiment.

## Use

```bash
# one-off command
docker compose -f docker/compose.yaml run --rm dev make doctor build smoke

# interactive shell
docker compose -f docker/compose.yaml run --rm dev
```

From the repository root, `make docker-build` and `make docker-shell` are
shorthands for the same thing.

## What is pinned

The base image is pinned **by digest**, not by tag. `debian:bookworm` moves;
a result produced under a silently different toolchain is not comparable to
one produced under this image.

The image records its own toolchain at build time:

```bash
$ docker compose -f docker/compose.yaml run --rm dev cat /etc/vynax-toolchain
image_built=...
debian=12.x
gcc=12.2.0
clang=14.0.6
cmake=3.25.1
boost=1.74.0
python=3.11.2
```

The benchmark framework reads this file for the provenance block, rather than
trusting a human to transcribe it into a report.

## File ownership

`USER_UID` and `USER_GID` default to `1000`. If your host UID differs, export
it before building, or the container user will not own the mounted tree and
CMake will fail with `Unable to (re)create the private pkgRedirects directory`
— which looks like a CMake bug and is a permissions problem. GitHub runners
use UID 1001, which is exactly this case; `build.yml` passes it through.

```bash
export VYNAX_UID=$(id -u) VYNAX_GID=$(id -g)
docker compose -f docker/compose.yaml build
```

## Build directory

The container builds into `build/cmake-docker/`, the host into `build/cmake/`.
They are kept separate deliberately: a CMake cache records absolute paths, and
sharing one between the host and the container produces confusing failures
that look like compiler problems.

## ccache

Cached objects live in the `vynax-ccache` named volume and persist across
runs. To clear it:

```bash
docker volume rm vynax-ccache
```

## Updating the base image

1. Pull the new digest: `docker pull debian:bookworm && docker image inspect debian:bookworm -f '{{index .RepoDigests 0}}'`
2. Update the `FROM` line and the dated comment beside it in `Dockerfile.dev`.
3. Rebuild and run the parity check — a compiler change can alter numerical
   output, and that must be observed deliberately rather than discovered later
   in a benchmark.

A toolchain change is a change to the experiment. Treat the pull request as
one, and say in it what the old and new compiler versions were.
