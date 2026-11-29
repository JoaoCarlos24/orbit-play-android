# The app's native build: chiaki-ng as it is (third-party/chiaki-ng, its Android JNI library
# included), plus Orbit Play's own JNI functions compiled into that same library, and libopus for
# the microphone. Nothing in chiaki-ng is patched.
cmake_minimum_required(VERSION 3.18)
project(orbit-play-native C CXX)

add_subdirectory(${ORBIT_CHIAKI_DIR} chiaki-ng)

set(OPUS_BUILD_SHARED_LIBRARY OFF CACHE BOOL "" FORCE)
set(OPUS_BUILD_TESTING OFF CACHE BOOL "" FORCE)
set(OPUS_BUILD_PROGRAMS OFF CACHE BOOL "" FORCE)
set(OPUS_INSTALL_PKG_CONFIG_MODULE OFF CACHE BOOL "" FORCE)
set(OPUS_INSTALL_CMAKE_CONFIG_MODULE OFF CACHE BOOL "" FORCE)
add_subdirectory(${ORBIT_OPUS_DIR} opus EXCLUDE_FROM_ALL)

target_sources(chiaki-jni PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/orbit-jni.c)
target_include_directories(chiaki-jni PRIVATE ${ORBIT_CHIAKI_DIR}/android/app/src/main/cpp)
target_link_libraries(chiaki-jni opus)
