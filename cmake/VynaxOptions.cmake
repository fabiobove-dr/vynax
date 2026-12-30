# Build options for Vynax.
#
# Defaults are chosen so that an unmodified `cmake -S . -B build` produces a
# binary whose docking output is identical to the makefile build's. Anything
# that could change a computed number is off by default and says so.

include_guard(GLOBAL)

if(NOT CMAKE_BUILD_TYPE AND NOT CMAKE_CONFIGURATION_TYPES)
    set(CMAKE_BUILD_TYPE "Release" CACHE STRING "Build type" FORCE)
    set_property(CACHE CMAKE_BUILD_TYPE PROPERTY STRINGS
        Debug Release RelWithDebInfo MinSizeRel)
endif()

# C++11 is what upstream compiles with. Raising it is a deliberate,
# project-wide decision, not something a build configuration does quietly.
set(CMAKE_CXX_STANDARD 11 CACHE STRING "C++ standard")
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

# FORCE is needed: CMake pre-declares this cache entry empty, so a plain
# `set(... CACHE ...)` is a no-op and clang-tidy silently gets no database.
set(CMAKE_EXPORT_COMPILE_COMMANDS ON CACHE BOOL "Emit compile_commands.json" FORCE)
set(CMAKE_POSITION_INDEPENDENT_CODE ON)

option(VYNAX_STATIC
    "Link statically, as upstream's linux/release makefile did. Requires static Boost."
    OFF)

option(VYNAX_WARNINGS
    "Enable the warning set. Off by default: upstream builds nearly silent, and \
turning these on at once buries real findings in inherited noise."
    OFF)

option(VYNAX_WERROR "Treat warnings as errors." OFF)

option(VYNAX_LTO
    "Link-time optimisation. Verify output is unchanged before trusting it (#33)."
    OFF)

# Tests are off by default so an ordinary build neither needs the network for
# FetchContent nor pays for compiling them. `make test-unit` turns them on.
option(VYNAX_BUILD_TESTS "Build the test suites" OFF)

option(VYNAX_COVERAGE "Instrument for coverage. Do not benchmark a coverage build." OFF)

# Four XS atom types used in macrocycle docking read another type's van der
# Waals radius, because upstream's radius tables are written in a different
# order from the constants that index them (#70). ON builds the corrected
# order.
#
# OFF by default, and it must stay that way until somebody measures what the
# correction does: a paired before/after run on a macrocycle dataset, with
# non-macrocycle complexes verified bit-identical and failures counted. No such
# dataset is available. The option exists so that measurement becomes possible,
# not to suggest it has been made -- an ON build is a different engine, and the
# benchmark framework will tell the two apart by the binary's SHA-256.
option(VYNAX_FIX_MACROCYCLE_RADII
       "Index the macrocycle radius tables by their own constants (#70). Changes docking output."
       OFF)

set(VYNAX_SANITIZER "none" CACHE STRING
    "Sanitizer: none, address, undefined, address+undefined, thread, memory")
set_property(CACHE VYNAX_SANITIZER PROPERTY STRINGS
    none address undefined address+undefined thread memory)

# ------------------------------------------------------------------------------
# Guard rails
#
# These are not style preferences. Each one silently changes docking results,
# which makes every benchmark in the project wrong without anything failing.
# ------------------------------------------------------------------------------

set(VYNAX_FORBIDDEN_FLAGS
    "-ffast-math"
    "-funsafe-math-optimizations"
    "-fassociative-math"
    "-freciprocal-math"
    "-ffinite-math-only"
    "-Ofast"
)

function(vynax_assert_no_forbidden_flags)
    set(_all
        "${CMAKE_CXX_FLAGS}"
        "${CMAKE_CXX_FLAGS_DEBUG}"
        "${CMAKE_CXX_FLAGS_RELEASE}"
        "${CMAKE_CXX_FLAGS_RELWITHDEBINFO}"
        "${CMAKE_CXX_FLAGS_MINSIZEREL}"
    )
    foreach(_flag IN LISTS VYNAX_FORBIDDEN_FLAGS)
        foreach(_set IN LISTS _all)
            if(_set MATCHES "(^| )${_flag}($| )")
                message(FATAL_ERROR
                    "${_flag} is banned in Vynax.\n"
                    "It reassociates floating-point arithmetic, which changes docking "
                    "results while every test that would notice is comparing against "
                    "results produced the same wrong way.\n"
                    "See AGENTS.md section 7.")
            endif()
        endforeach()
    endforeach()
endfunction()

vynax_assert_no_forbidden_flags()

if(VYNAX_SANITIZER STREQUAL "thread" AND VYNAX_STATIC)
    message(FATAL_ERROR "VYNAX_SANITIZER=thread cannot be combined with VYNAX_STATIC.")
endif()

if(VYNAX_COVERAGE AND CMAKE_BUILD_TYPE STREQUAL "Release")
    message(WARNING
        "Coverage instrumentation on a Release build. The numbers will be correct "
        "but the timings will not be; never benchmark this binary.")
endif()
