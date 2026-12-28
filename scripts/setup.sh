#!/usr/bin/env bash
# Install Vynax's build dependencies.
#
# Deliberately does not run a package manager behind your back: it prints the
# command for your platform and asks. A build script that installs system
# packages unprompted is a build script people stop running.
set -euo pipefail

packages_apt="build-essential cmake ninja-build ccache libboost-all-dev swig python3-dev python3-venv git"
packages_dnf="gcc-c++ cmake ninja-build ccache boost-devel swig python3-devel git"
packages_brew="cmake ninja ccache boost swig python git"

if command -v apt-get >/dev/null 2>&1; then
    cmd="sudo apt-get install -y $packages_apt"
elif command -v dnf >/dev/null 2>&1; then
    cmd="sudo dnf install -y $packages_dnf"
elif command -v brew >/dev/null 2>&1; then
    cmd="brew install $packages_brew"
else
    echo "Unrecognised platform. Install, by hand:"
    echo "  a C++11 compiler, CMake >= 3.20, Ninja, Boost >= 1.74, SWIG, Python >= 3.10"
    exit 1
fi

echo "This will run:"
echo
echo "    $cmd"
echo
if [ "${VYNAX_SETUP_YES:-0}" = "1" ] || [ ! -t 0 ]; then
    reply=y
else
    read -r -p "Proceed? [y/N] " reply
fi

case "$reply" in
    [yY]*) eval "$cmd" ;;
    *) echo "Nothing installed. Run the command above when you are ready."; exit 1 ;;
esac

echo
echo "Now run: make doctor"
