cmake_minimum_required(VERSION 3.22)

#
# This file is generated only once,
# and is not re-generated if converter is called multiple times.
#
# User is free to modify the file as much as necessary
#

# Setup compiler settings
set(CMAKE_C_STANDARD 11)
set(CMAKE_C_STANDARD_REQUIRED ON)
set(CMAKE_C_EXTENSIONS ON)


# Define the build type
if(NOT CMAKE_BUILD_TYPE)
    set(CMAKE_BUILD_TYPE "Debug")
endif()

# Set the project name
set(CMAKE_PROJECT_NAME firmware)

# Enable compile command to ease indexing with e.g. clangd
set(CMAKE_EXPORT_COMPILE_COMMANDS TRUE)

# Core project settings
project(${CMAKE_PROJECT_NAME})
message("Build type: " ${CMAKE_BUILD_TYPE})

# Enable CMake support for ASM and C languages
enable_language(C ASM)

# Create an executable object type
add_executable(${CMAKE_PROJECT_NAME})

# Add STM32CubeMX generated sources
add_subdirectory(cmake/stm32cubemx)

# Link directories setup
target_link_directories(${CMAKE_PROJECT_NAME} PRIVATE
    # Add user defined library search paths
)

# Add sources to executable
target_sources(${CMAKE_PROJECT_NAME} PRIVATE
    lib/sensors/sensors.c
    lib/gateway/gateway.c
    lib/airtime/airtime.c
    lib/frame/frame.c
    lib/node/node.c
    lib/radio/radio.c
    Core/Src/subghz_radio.c
)

# Add include paths
target_include_directories(${CMAKE_PROJECT_NAME} PRIVATE
    lib
)

# Version of the firmware for the start line (docs/serial-protocol.md): the git commit hash, "-dirty" with
# uncommitted changes, never a tag name. Read when CMake configures; scripts/build-firmware.sh configures every time.
execute_process(
    COMMAND git describe --always --dirty --exclude=*
    WORKING_DIRECTORY ${CMAKE_CURRENT_SOURCE_DIR}
    OUTPUT_VARIABLE FIRMWARE_VERSION
    OUTPUT_STRIP_TRAILING_WHITESPACE
    ERROR_QUIET
)
if(NOT FIRMWARE_VERSION)
    set(FIRMWARE_VERSION unknown)
endif()
message(STATUS "Firmware version: ${FIRMWARE_VERSION}")

# Role of the board: gateway (default) or node, e.g. cmake --preset Debug -DFIRMWARE_ROLE=node
set(FIRMWARE_ROLE gateway CACHE STRING "Role of the board: gateway or node")
set_property(CACHE FIRMWARE_ROLE PROPERTY STRINGS gateway node)
if(FIRMWARE_ROLE STREQUAL "node")
    set(FIRMWARE_ROLE_NODE 1)
elseif(FIRMWARE_ROLE STREQUAL "gateway")
    set(FIRMWARE_ROLE_NODE 0)
else()
    message(FATAL_ERROR "FIRMWARE_ROLE must be gateway or node, not ${FIRMWARE_ROLE}")
endif()
set(NODE_ID 1 CACHE STRING "Node id of a node board (1..65535)")
message(STATUS "Firmware role: ${FIRMWARE_ROLE}")

# Add project symbols (macros)
target_compile_definitions(${CMAKE_PROJECT_NAME} PRIVATE
    # Add user defined symbols
    FIRMWARE_VERSION="${FIRMWARE_VERSION}"
    FIRMWARE_ROLE_NODE=${FIRMWARE_ROLE_NODE}
    NODE_ID=${NODE_ID}U
)

# Remove wrong libob.a library dependency when using cpp files
list(REMOVE_ITEM CMAKE_C_IMPLICIT_LINK_LIBRARIES ob)

# Add linked libraries
target_link_libraries(${CMAKE_PROJECT_NAME}
    stm32cubemx

    # Add user defined libraries
)
