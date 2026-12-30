cmake_minimum_required(VERSION 3.20)

# ------------------------------------------------------------------------------
# Vynax — https://github.com/fabiobove-dr/vynax
#
# Derived from AutoDock Vina 1.2.7 (Apache-2.0), whose build used hand-written
# makefiles under build/<platform>/<config>/. This replaces them.
#
# The binaries this produces must be numerically identical to the ones the
# makefiles produced. That constraint drives several choices below; each is
# commented where it is not obvious.
# ------------------------------------------------------------------------------

project(vynax
    VERSION 0.1.0
    DESCRIPTION "A high-performance, scientifically validated molecular docking engine derived from AutoDock Vina"
    HOMEPAGE_URL "https://github.com/fabiobove-dr/vynax"
    LANGUAGES CXX
)

list(APPEND CMAKE_MODULE_PATH "${CMAKE_CURRENT_SOURCE_DIR}/cmake")

include(VynaxOptions)
include(VynaxCompilerFlags)

# ------------------------------------------------------------------------------
# Dependencies
# ------------------------------------------------------------------------------

set(VYNAX_BOOST_COMPONENTS system thread serialization filesystem program_options)

if(VYNAX_STATIC)
    set(Boost_USE_STATIC_LIBS ON)
endif()

find_package(Boost 1.74 REQUIRED COMPONENTS ${VYNAX_BOOST_COMPONENTS})
find_package(Threads REQUIRED)

message(STATUS "Boost ${Boost_VERSION} at ${Boost_INCLUDE_DIRS}")

# ------------------------------------------------------------------------------
# Version string
#
# The engine reports this through --version, and the benchmark framework records
# it as the identity of the binary that produced a result. Keep the format
# identical to the makefile build: `git describe` with 'dirty' rewritten to 'mod'
# (a bare "dirty" in a version string reads as an insult rather than a state),
# falling back to the baseline tag outside a git checkout.
# ------------------------------------------------------------------------------

# The upstream release this engine derives from. Frozen (AGENTS.md section 7):
# it moves only through a deliberate, benchmarked `upstream/` pull request, and
# never as a side effect of anything. It is a constant, not a `git describe`:
# `git describe` follows Vynax's tags and says nothing about upstream.
set(VYNAX_UPSTREAM_VERSION "1.2.7")

find_package(Git QUIET)

# Outside a git checkout there is no provenance to report, so the build says so
# rather than falling back to a number. The old fallback was the baseline tag,
# which after #77 would render as "Vynax v1.2.7" -- indistinguishable from a
# real tagged release that does not exist.
set(VYNAX_VERSION_STRING "v0.0.0-unknown")

if(GIT_FOUND AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/.git")
    execute_process(
        COMMAND "${GIT_EXECUTABLE}" describe --abbrev=7 --dirty --always --tags
        WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}"
        OUTPUT_VARIABLE _vynax_git_describe
        OUTPUT_STRIP_TRAILING_WHITESPACE
        ERROR_QUIET
    )
    if(_vynax_git_describe)
        string(REPLACE "dirty" "mod" VYNAX_VERSION_STRING "${_vynax_git_describe}")
    endif()
endif()

message(STATUS "Version string: Vynax ${VYNAX_VERSION_STRING} (AutoDock Vina ${VYNAX_UPSTREAM_VERSION})")

# ------------------------------------------------------------------------------
# Engine library
#
# This source list mirrors LIBOBJ in build/makefile_common exactly. Note what is
# absent: src/lib/parallel_progress.cpp, which upstream excludes because it
# contains no definitions — parallel_progress is entirely inline in its header.
# Adding it would be harmless but would make this list stop matching upstream's,
# and matching upstream's is the point.
#
# The makefile build compiled these objects once per binary. Here they are a
# library, which changes link order but not code generation.
# ------------------------------------------------------------------------------

add_library(vynax_core STATIC
    src/lib/ad4cache.cpp
    src/lib/cache.cpp
    src/lib/conf_independent.cpp
    src/lib/coords.cpp
    src/lib/grid.cpp
    src/lib/model.cpp
    src/lib/monte_carlo.cpp
    src/lib/mutate.cpp
    src/lib/non_cache.cpp
    src/lib/parallel_mc.cpp
    src/lib/parse_pdbqt.cpp
    src/lib/quasi_newton.cpp
    src/lib/quaternion.cpp
    src/lib/random.cpp
    src/lib/szv_grid.cpp
    src/lib/utils.cpp
    src/lib/vina.cpp
)
add_library(vynax::core ALIAS vynax_core)

# PUBLIC: atom_constants.h is a header, so every translation unit that includes
# it must agree. A binary half-built with the correction would be neither
# engine, and nothing downstream could tell.
if(VYNAX_FIX_MACROCYCLE_RADII)
    target_compile_definitions(vynax_core PUBLIC VYNAX_FIX_MACROCYCLE_RADII)
endif()

target_include_directories(vynax_core PUBLIC
    "$<BUILD_INTERFACE:${CMAKE_CURRENT_SOURCE_DIR}/src/lib>"
)

target_compile_definitions(vynax_core PUBLIC
    VERSION="${VYNAX_VERSION_STRING}"
    UPSTREAM_VERSION="${VYNAX_UPSTREAM_VERSION}"
)

target_link_libraries(vynax_core PUBLIC
    Boost::system
    Boost::thread
    Boost::serialization
    Boost::filesystem
    Boost::program_options
    Threads::Threads
)

vynax_apply_compiler_flags(vynax_core)

# ------------------------------------------------------------------------------
# Executables
#
# vina_split links only its own translation unit plus Boost, as upstream's
# SPLITOBJ rule does. It does not use the engine.
# ------------------------------------------------------------------------------

add_executable(vina src/main/main.cpp)
target_link_libraries(vina PRIVATE vynax_core)
vynax_apply_compiler_flags(vina)

add_executable(vina_split src/split/split.cpp)
target_include_directories(vina_split PRIVATE src/lib)
target_compile_definitions(vina_split PRIVATE
    VERSION="${VYNAX_VERSION_STRING}"
    UPSTREAM_VERSION="${VYNAX_UPSTREAM_VERSION}")
target_link_libraries(vina_split PRIVATE
    Boost::system
    Boost::thread
    Boost::serialization
    Boost::filesystem
    Boost::program_options
    Threads::Threads
)
vynax_apply_compiler_flags(vina_split)

if(VYNAX_STATIC)
    foreach(_target vina vina_split)
        target_link_options(${_target} PRIVATE -static)
    endforeach()
endif()

# ------------------------------------------------------------------------------
# Install
# ------------------------------------------------------------------------------

include(GNUInstallDirs)

install(TARGETS vina vina_split
    RUNTIME DESTINATION "${CMAKE_INSTALL_BINDIR}"
)

install(FILES
    "${CMAKE_CURRENT_SOURCE_DIR}/LICENSE"
    "${CMAKE_CURRENT_SOURCE_DIR}/NOTICE"
    DESTINATION "${CMAKE_INSTALL_DATADIR}/vynax"
)

# ------------------------------------------------------------------------------
# Summary
# ------------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

if(VYNAX_BUILD_TESTS)
    enable_testing()
    add_subdirectory(tests)
endif()

message(STATUS "")
message(STATUS "  Vynax ${PROJECT_VERSION} (engine ${VYNAX_VERSION_STRING})")
if(VYNAX_FIX_MACROCYCLE_RADII)
    message(STATUS "  macrocycle radii: CORRECTED -- this binary does not reproduce "
                   "AutoDock Vina 1.2.7 on macrocycles (#70)")
endif()
message(STATUS "  ---------------------------------------------")
message(STATUS "  Build type      : ${CMAKE_BUILD_TYPE}")
message(STATUS "  Compiler        : ${CMAKE_CXX_COMPILER_ID} ${CMAKE_CXX_COMPILER_VERSION}")
message(STATUS "  C++ standard    : ${CMAKE_CXX_STANDARD}")
message(STATUS "  Static link     : ${VYNAX_STATIC}")
message(STATUS "  Sanitizer       : ${VYNAX_SANITIZER}")
message(STATUS "  LTO             : ${VYNAX_LTO}")
message(STATUS "  Coverage        : ${VYNAX_COVERAGE}")
message(STATUS "  Warnings        : ${VYNAX_WARNINGS}")
message(STATUS "")
