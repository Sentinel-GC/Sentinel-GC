# libsentinel_vkglsl.a (Windows, x86-64)

A prebuilt static library that the Windows build of the Vulkan renderer links with. It contains two things:

1. **glslang 14.3.0** and its SPIR-V generator, from https://github.com/KhronosGroup/glslang (tag `14.3.0`,
   2024-06-25). glslang is licensed under BSD-3-Clause, BSD-2-Clause, MIT and Apache-2.0; `glslang_tab.cpp` is Bison
   output under the Bison special exception. The full licence text is `LICENSE.txt` in the glslang sources, and
   `LICENSES/glslang.txt` in the public release.
2. **`runtime/vk_glsl.cpp`** from this repository: the small C interface Sentinel GC uses to turn GLSL into SPIR-V.

## How it was built

glslang was configured with CMake (`CMAKE_BUILD_TYPE=Release`, `BUILD_SHARED_LIBS=OFF`, `ENABLE_HLSL=OFF`,
`ENABLE_OPT=OFF`) and compiled with the llvm-mingw toolchain for `x86_64-w64-mingw32`. Its `glslang`, `SPIRV`,
`OSDependent` and `GenericCodeGen` objects and the compiled `runtime/vk_glsl.cpp` were then joined into one archive:

```
cmake -S glslang -B build-win64 -G "Unix Makefiles" -DCMAKE_SYSTEM_NAME=Windows \
      -DCMAKE_C_COMPILER=x86_64-w64-mingw32-clang -DCMAKE_CXX_COMPILER=x86_64-w64-mingw32-clang++ \
      -DCMAKE_BUILD_TYPE=Release -DBUILD_SHARED_LIBS=OFF -DENABLE_HLSL=OFF -DENABLE_OPT=OFF \
      -DGLSLANG_TESTS=OFF -DENABLE_GLSLANG_BINARIES=OFF
cmake --build build-win64 -j
x86_64-w64-mingw32-clang++ -O2 -c runtime/vk_glsl.cpp -I glslang -o vk_glsl.o
x86_64-w64-mingw32-ar rcs libsentinel_vkglsl.a vk_glsl.o build-win64/glslang/*.obj ...   # every object of the libraries above
```

Anyone may rebuild it this way from the public glslang sources. `tools/audit/vkglsltest.py` checks the library.
