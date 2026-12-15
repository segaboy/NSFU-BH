# SPDX-License-Identifier: Apache-2.0
cmake_minimum_required(VERSION 3.21)
project(NSFUHost LANGUAGES C)
if(BOOTHUSH_LINUX_BUILD AND CMAKE_SYSTEM_NAME STREQUAL "Linux")
    add_library(BootHush::board SHARED IMPORTED)
    set_target_properties(BootHush::board PROPERTIES
        IMPORTED_LOCATION "${BOOTHUSH_LINUX_BUILD}/libboothush_board.so"
        INTERFACE_INCLUDE_DIRECTORIES "${BOOTHUSH_SOURCE}/include")
else()
    find_package(BootHushBoard 1 CONFIG REQUIRED)
endif()
add_executable(nsfu-host main.c)
target_compile_features(nsfu-host PRIVATE c_std_11)
target_link_libraries(nsfu-host PRIVATE BootHush::board)
if(WIN32)
    add_custom_command(TARGET nsfu-host POST_BUILD
        COMMAND ${CMAKE_COMMAND} -E copy_if_different "$<TARGET_FILE:BootHush::board>" "$<TARGET_FILE_DIR:nsfu-host>"
        VERBATIM)
endif()
if(NSFU_FIXTURE)
    enable_testing()
    find_package(Python3 REQUIRED COMPONENTS Interpreter)
    add_test(NAME embedded-guest COMMAND "${Python3_EXECUTABLE}" -B
        "${CMAKE_CURRENT_SOURCE_DIR}/verify.py" "$<TARGET_FILE:nsfu-host>" "${NSFU_FIXTURE}")
    set_tests_properties(embedded-guest PROPERTIES TIMEOUT 160)
endif()
