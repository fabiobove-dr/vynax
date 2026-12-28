# Vynax test suites.
#
# Layered, and the layers do different jobs — mixing them is how a test suite
# becomes slow and uninformative at the same time:
#
#   unit        (here, #13)  pure functions, exact values, seconds
#   integration (#17)        whole workflows run, structure is well-formed
#   regression  (#14)        numbers match the frozen baseline, bit-exact
#   scientific  (#15)        poses are accurate and physically valid
#
# A test asserting an energy belongs in regression, where its provenance is
# recorded. A test asserting that a flag is still plumbed through belongs in
# integration. Unit tests assert what a function computes, nothing else.

include(FetchContent)

# Pinned. An unpinned test framework means a test can start failing because
# someone else released something, which teaches people to ignore red.
set(VYNAX_GOOGLETEST_VERSION "v1.15.2" CACHE STRING "GoogleTest version to use")

# Prefer an installed GoogleTest when there is one: it keeps offline and
# distribution builds working, and skips a download in CI. FetchContent is the
# fallback, not the first choice.
find_package(GTest QUIET)

if(GTest_FOUND)
    message(STATUS "GoogleTest: found installed ${GTest_VERSION}")
else()
    message(STATUS "GoogleTest: fetching ${VYNAX_GOOGLETEST_VERSION}")
    FetchContent_Declare(
        googletest
        GIT_REPOSITORY https://github.com/google/googletest.git
        GIT_TAG ${VYNAX_GOOGLETEST_VERSION}
        GIT_SHALLOW TRUE
    )
    set(gtest_force_shared_crt ON CACHE BOOL "" FORCE)
    set(INSTALL_GTEST OFF CACHE BOOL "" FORCE)
    FetchContent_MakeAvailable(googletest)
endif()

add_executable(vynax_unit_tests
    unit/test_potentials.cpp
    unit/test_quaternion.cpp
    unit/test_matrix.cpp
    unit/test_atom_typing.cpp
)

target_link_libraries(vynax_unit_tests PRIVATE vynax_core GTest::gtest_main)
target_include_directories(vynax_unit_tests PRIVATE ${CMAKE_SOURCE_DIR}/src/lib)

# The tests exercise engine code and must be compiled exactly as the engine is.
# In particular they must never be built with fast-math or a different
# precision, or they would assert values the shipped binary does not produce.
vynax_apply_compiler_flags(vynax_unit_tests)

include(GoogleTest)
gtest_discover_tests(vynax_unit_tests
    PROPERTIES LABELS unit
    DISCOVERY_TIMEOUT 30
)
