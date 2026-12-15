# The app's native build: chiaki-ng as it is (third-party/chiaki-ng, its Android JNI library
# included), plus Orbit Play's own JNI functions compiled into that same library, and libopus for
# the microphone. The submodule is not modified; two lock fixes are applied to copies of its
# decoder sources at configure time (see below).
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

# Two lock fixes for chiaki-ng's Android decoders, applied to copies in the build folder:
# - audio-decoder.c returns without unlocking its codec lock when the codec has no free input
#   buffer (a hiccup during play), so closing the player later waited forever (ANR on Stop);
# - video-decoder.c takes its non-recursive codec lock again in kill_decoder() when the surface
#   is removed, which froze the app's main thread.
set(ORBIT_CHIAKI_CPP ${ORBIT_CHIAKI_DIR}/android/app/src/main/cpp)
function(orbit_patch name from to)
  file(READ ${ORBIT_CHIAKI_CPP}/${name} text)
  string(FIND "${text}" "${from}" at)
  if(at EQUAL -1)
    message(FATAL_ERROR "chiaki-ng's ${name} changed: review Orbit Play's fix in android/native/CMakeLists.txt")
  endif()
  string(REPLACE "${from}" "${to}" text "${text}")
  file(WRITE ${CMAKE_CURRENT_BINARY_DIR}/patched/${name} "${text}")
endfunction()
orbit_patch(audio-decoder.c
  "CHIAKI_LOGE(decoder->log, \"Failed to get input audio buffer\");\n\t\t\treturn;"
  "CHIAKI_LOGE(decoder->log, \"Failed to get input audio buffer\");\n\t\t\tgoto beach;")
orbit_patch(video-decoder.c
  "\tif(!surface)\n\t{\n\t\tif(decoder->codec)"
  "\tif(!surface)\n\t{\n\t\tchiaki_mutex_unlock(&decoder->codec_mutex);\n\t\tif(decoder->codec)")
get_target_property(orbit_sources chiaki-jni SOURCES)
list(REMOVE_ITEM orbit_sources src/main/cpp/audio-decoder.c src/main/cpp/video-decoder.c)
list(APPEND orbit_sources ${CMAKE_CURRENT_BINARY_DIR}/patched/audio-decoder.c ${CMAKE_CURRENT_BINARY_DIR}/patched/video-decoder.c)
set_property(TARGET chiaki-jni PROPERTY SOURCES ${orbit_sources})
target_include_directories(chiaki-jni PRIVATE ${ORBIT_CHIAKI_CPP})
