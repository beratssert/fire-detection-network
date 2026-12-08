# Host unit tests of the firmware logic that does not touch the hardware (firmware/lib/).
# Built and run by scripts/test.sh with the host C compiler; see firmware/README.md.
cmake_minimum_required(VERSION 3.20)
project(firmware_host_tests C)

set(CMAKE_C_STANDARD 11)
set(CMAKE_C_STANDARD_REQUIRED ON)
set(CMAKE_C_EXTENSIONS OFF)

enable_testing()

add_library(unity STATIC unity/unity.c)
target_include_directories(unity PUBLIC unity)

set(FIRMWARE_LIB_DIR "${CMAKE_CURRENT_SOURCE_DIR}/../lib")

if(MSVC)
    set(HOST_TEST_WARNINGS /W4 /WX)
else()
    set(HOST_TEST_WARNINGS -Wall -Wextra -Wpedantic -Werror)
endif()

# Coverage of the tested code (GCC or Clang), used by CI for the SonarQube Cloud analysis (management/WORKFLOW.md).
option(HOST_TEST_COVERAGE "Build the host tests with coverage instrumentation" OFF)
if(HOST_TEST_COVERAGE AND NOT MSVC)
    set(HOST_TEST_COVERAGE_FLAGS --coverage -O0)
endif()

# add_host_test(<name> <source files>...): one test program, linked with Unity, registered with CTest.
# Example for a module firmware/lib/frame/:
#   add_host_test(test_frame test_frame.c ${FIRMWARE_LIB_DIR}/frame/frame.c)
function(add_host_test name)
    add_executable(${name} ${ARGN})
    target_include_directories(${name} PRIVATE "${FIRMWARE_LIB_DIR}")
    target_link_libraries(${name} PRIVATE unity)
    target_compile_options(${name} PRIVATE ${HOST_TEST_WARNINGS} ${HOST_TEST_COVERAGE_FLAGS})
    target_link_options(${name} PRIVATE ${HOST_TEST_COVERAGE_FLAGS})
    add_test(NAME ${name} COMMAND ${name})
endfunction()

add_host_test(test_example test_example.c)
add_host_test(test_sensors test_sensors.c ${FIRMWARE_LIB_DIR}/sensors/sensors.c)
add_host_test(test_gateway test_gateway.c ${FIRMWARE_LIB_DIR}/gateway/gateway.c)
add_host_test(test_airtime test_airtime.c ${FIRMWARE_LIB_DIR}/airtime/airtime.c)
add_host_test(test_frame test_frame.c ${FIRMWARE_LIB_DIR}/frame/frame.c)
add_host_test(test_node test_node.c ${FIRMWARE_LIB_DIR}/node/node.c ${FIRMWARE_LIB_DIR}/frame/frame.c ${FIRMWARE_LIB_DIR}/sensors/sensors.c)
add_host_test(test_radio test_radio.c ${FIRMWARE_LIB_DIR}/radio/radio.c ${FIRMWARE_LIB_DIR}/airtime/airtime.c)
