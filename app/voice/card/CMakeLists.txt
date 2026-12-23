# Whisper on the graphics card: koloni-card.dll (Windows x64, through Vulkan) and libkoloni-card.dylib
# (macOS on Apple silicon, through Metal). Built on GitHub by .github/workflows/voice-card.yml:
#   cmake -S app/voice/card -B built && cmake --build built --config Release --target koloni-card
cmake_minimum_required(VERSION 3.24)
set(CMAKE_POLICY_DEFAULT_CMP0091 NEW)
set(CMAKE_MSVC_RUNTIME_LIBRARY MultiThreaded) # no library of the compiler to install
if(CMAKE_HOST_APPLE) # (set on Windows too, ggml takes that for ARM)
  set(CMAKE_OSX_ARCHITECTURES arm64 CACHE STRING "" FORCE)
  set(CMAKE_OSX_DEPLOYMENT_TARGET 13.3 CACHE STRING "" FORCE) # the oldest ggml's own releases are made for
endif()
project(koloni-card C CXX)

if(APPLE)
  set(GGML_METAL ON CACHE BOOL "" FORCE)
  set(GGML_METAL_EMBED_LIBRARY ON CACHE BOOL "" FORCE) # no file beside it
else()
  set(GGML_VULKAN ON CACHE BOOL "" FORCE)
endif()
foreach(off BUILD_SHARED_LIBS GGML_NATIVE GGML_OPENMP WHISPER_BUILD_TESTS WHISPER_BUILD_EXAMPLES WHISPER_BUILD_SERVER)
  set(${off} OFF CACHE BOOL "" FORCE)
endforeach()

include(FetchContent)
FetchContent_Declare(whisper
  GIT_REPOSITORY https://github.com/ggml-org/whisper.cpp
  GIT_TAG 96ec4d9823e9d0211944172da35f9f29134af990) # v1.9.6
FetchContent_MakeAvailable(whisper)

add_library(koloni-card SHARED card.cpp)
target_compile_features(koloni-card PRIVATE cxx_std_17)
target_link_libraries(koloni-card PRIVATE whisper)
if(APPLE) # its two functions alone are seen from outside, as on Windows
  target_link_options(koloni-card PRIVATE -Wl,-exported_symbol,_koloni_open -Wl,-exported_symbol,_koloni_hear)
endif()
