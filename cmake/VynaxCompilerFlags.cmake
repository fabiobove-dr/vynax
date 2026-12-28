# Compiler flags for Vynax targets.
#
# The Release configuration must reproduce upstream's:
#     -O3 -DNDEBUG -std=c++11 -pthread
# CMake's own Release default is `-O3 -DNDEBUG`, which already matches, so
# nothing here overrides it. Flags are added only where they cannot change
# generated code.

include_guard(GLOBAL)

include(CheckCXXCompilerFlag)

set(VYNAX_WARNING_FLAGS
    -Wall
    -Wextra
    -Wno-long-long          # upstream passes this; Boost headers trip it
    -Wno-unused-parameter   # pervasive in the inherited code
    -Wno-sign-compare       # likewise
)

function(vynax_apply_compiler_flags target)
    if(NOT TARGET ${target})
        message(FATAL_ERROR "vynax_apply_compiler_flags: no such target '${target}'")
    endif()

    get_target_property(_type ${target} TYPE)
    if(_type STREQUAL "INTERFACE_LIBRARY")
        return()
    endif()

    if(VYNAX_WARNINGS)
        target_compile_options(${target} PRIVATE ${VYNAX_WARNING_FLAGS})
        if(VYNAX_WERROR)
            target_compile_options(${target} PRIVATE -Werror)
        endif()
    endif()

    # ---- Sanitizers ----------------------------------------------------------
    # Applied to compile and link alike; a sanitizer linked but not compiled in
    # reports nothing and looks like a clean run, which is worse than no run.

    if(NOT VYNAX_SANITIZER STREQUAL "none")
        set(_san_flags "")
        if(VYNAX_SANITIZER STREQUAL "address")
            set(_san_flags -fsanitize=address)
        elseif(VYNAX_SANITIZER STREQUAL "undefined")
            set(_san_flags -fsanitize=undefined -fno-sanitize-recover=undefined)
        elseif(VYNAX_SANITIZER STREQUAL "address+undefined")
            set(_san_flags -fsanitize=address,undefined -fno-sanitize-recover=undefined)
        elseif(VYNAX_SANITIZER STREQUAL "thread")
            set(_san_flags -fsanitize=thread)
        elseif(VYNAX_SANITIZER STREQUAL "memory")
            set(_san_flags -fsanitize=memory -fsanitize-memory-track-origins)
        else()
            message(FATAL_ERROR "Unknown VYNAX_SANITIZER: ${VYNAX_SANITIZER}")
        endif()

        target_compile_options(${target} PRIVATE
            ${_san_flags} -fno-omit-frame-pointer -g)
        target_link_options(${target} PRIVATE ${_san_flags})
    endif()

    # ---- Coverage ------------------------------------------------------------

    if(VYNAX_COVERAGE)
        if(CMAKE_CXX_COMPILER_ID MATCHES "Clang")
            target_compile_options(${target} PRIVATE
                -fprofile-instr-generate -fcoverage-mapping)
            target_link_options(${target} PRIVATE -fprofile-instr-generate)
        else()
            target_compile_options(${target} PRIVATE --coverage -fprofile-abs-path)
            target_link_options(${target} PRIVATE --coverage)
        endif()
    endif()

    # ---- LTO -----------------------------------------------------------------

    if(VYNAX_LTO)
        include(CheckIPOSupported)
        check_ipo_supported(RESULT _ipo_ok OUTPUT _ipo_why)
        if(_ipo_ok)
            set_property(TARGET ${target} PROPERTY INTERPROCEDURAL_OPTIMIZATION TRUE)
        else()
            message(WARNING "LTO requested but unsupported: ${_ipo_why}")
        endif()
    endif()
endfunction()
