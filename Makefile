
GAME ?= nightfire
.DEFAULT_GOAL := all
OUT  := out/$(GAME)

SRCS := $(wildcard $(OUT)/code_*.c) $(OUT)/table.c $(OUT)/engine_version.c $(OUT)/game_title.c $(wildcard $(OUT)/*/code_*.c) $(wildcard $(OUT)/*/table.c) $(wildcard runtime/*.c)
OBJS := $(patsubst %.c,build/$(GAME)/%.o,$(SRCS))
CC   ?= gcc
OPT  ?= -O2
DBG  ?= -g0


FSTAMP := build/$(GAME)/flags.txt
$(shell mkdir -p build/$(GAME); [ "$$(cat $(FSTAMP) 2>/dev/null)" = "$(OPT) $(DBG)" ] || echo "$(OPT) $(DBG)" > $(FSTAMP))
CFLAGS := $(OPT) $(DBG) -fno-strict-aliasing -fwrapv -ffp-contract=off -Iruntime -I$(OUT) -w -Werror=implicit-function-declaration


ENGINE_VER := dev (make) $(shell git describe --always --dirty 2>/dev/null) $(shell python3 tools/engine_id.py 2>/dev/null)

$(shell mkdir -p $(OUT); grep -qsF '"$(ENGINE_VER)"' $(OUT)/engine_version.c || echo 'const char g_engine_version[] = "$(ENGINE_VER)";' > $(OUT)/engine_version.c)
$(shell test -f $(OUT)/game_title.c || echo 'const char g_game_title[] = "GameCube recompilation";' > $(OUT)/game_title.c)


ifeq ($(filter gxreplay build/gxreplay gxreplay-vk build/gxreplay_vk gciso build/gciso test clean report,$(MAKECMDGOALS)),)
ifeq ($(wildcard $(OUT)/table.c),)
$(error no generated code for GAME=$(GAME) in $(OUT)/ - imported games build with tools/gcport.py / tools/build.py (games/<g>/src); 'make gxreplay' needs no game)
endif
endif

all: build/$(GAME)/$(GAME) build/gxreplay

build/$(GAME)/$(GAME): $(OBJS)
	$(CC) -o $@ $^ -lm -lpthread -lpng -ldl


build/$(GAME)/runtime/render.o: runtime/render.c runtime/mdump.inc runtime/autoscale.inc runtime/render_gl.inc runtime/render_vc.inc runtime/render_spec.inc runtime/gl_api.h runtime/ppc.h runtime/gl_alias.h runtime/prof.h
	@mkdir -p $(dir $@)
	$(CC) -O2 $(DBG) -fno-strict-aliasing -fwrapv -ffp-contract=off -Iruntime -w -c $< -o $@

build/$(GAME)/%.o: %.c runtime/ppc.h runtime/modules.h runtime/gl_api.h runtime/gl_alias.h runtime/prof.h $(FSTAMP)
	@mkdir -p $(dir $@)
	$(CC) $(CFLAGS) -c $< -o $@





SANFLAGS := -fsanitize=address,undefined -fno-sanitize-recover=undefined -fno-omit-frame-pointer -g -O1
RT_SRCS  := $(wildcard runtime/*.c)
GEN_OBJS := $(filter-out build/$(GAME)/runtime/%,$(OBJS))
SAN_OBJS := $(patsubst runtime/%.c,build/san/$(GAME)/runtime/%.o,$(RT_SRCS))
san: build/san/$(GAME)_san
build/san/$(GAME)_san: $(GEN_OBJS) $(SAN_OBJS)
	$(CC) $(SANFLAGS) -o $@ $^ -lm -lpthread -lpng -ldl
build/san/$(GAME)/runtime/%.o: runtime/%.c runtime/ppc.h runtime/modules.h runtime/render_gl.inc runtime/render_vc.inc runtime/render_spec.inc
	@mkdir -p $(dir $@)
	$(CC) $(SANFLAGS) -fno-strict-aliasing -fwrapv -ffp-contract=off -Iruntime -I$(OUT) -w -c $< -o $@



WATCH_OBJS := $(patsubst %.c,build/watch/$(GAME)/%.o,$(SRCS))
watch: build/watch/$(GAME)_watch
build/watch/$(GAME)_watch: $(WATCH_OBJS)
	$(CC) -o $@ $^ -lm -lpthread -lpng -ldl
build/watch/$(GAME)/%.o: %.c runtime/ppc.h
	@mkdir -p $(dir $@)
	$(CC) -O1 -g0 -DGC_WRITE_WATCH -DGC_MEM_OUTLINE -fno-strict-aliasing -fwrapv -ffp-contract=off -Iruntime -I$(OUT) -w -c $< -o $@

.PHONY: all gxreplay gxreplay-vk clean test report san watch gciso

gciso: build/gciso
build/gciso: tools/gciso.c
	@mkdir -p build
	$(CC) -O2 -Wall -o $@ $<

clean:
	rm -rf build/$(GAME)


test:
	cd tools/audit && python3 harness.py 300 && python3 flowtest.py


SECS ?= 20
report:
	python3 tools/bootreport.py --game $(GAME) --secs $(SECS)


gxreplay: build/gxreplay
build/gxreplay: tools/gxreplay.c runtime/gx.c runtime/render.c runtime/mdump.inc runtime/hdtex.c runtime/render_gl.inc runtime/render_vc.inc runtime/render_spec.inc runtime/gl_api.c runtime/gl_egl.c runtime/hwcov.c runtime/ppc.h runtime/gl_api.h runtime/gl_alias.h runtime/gl_submit.inc runtime/gl_rec.inc runtime/prof.h
	@mkdir -p build
	$(CC) -O2 -w -Iruntime -o $@ tools/gxreplay.c runtime/gx.c runtime/render.c runtime/hdtex.c runtime/gl_api.c runtime/gl_egl.c runtime/hwcov.c -lm -lpng -ldl -lpthread



GLSLANG ?= /home/user/vk
GLSLANG_LIBS = -L$(GLSLANG)/build-linux/glslang -L$(GLSLANG)/build-linux/SPIRV -L$(GLSLANG)/build-linux/glslang/OSDependent/Unix \
	-lSPIRV -lglslang -lMachineIndependent -lGenericCodeGen -lOSDependent -lglslang-default-resource-limits
gxreplay-vk: build/gxreplay_vk
build/gxreplay_vk: tools/gxreplay.c runtime/gx.c runtime/render.c runtime/hdtex.c runtime/render_gl.inc runtime/render_vc.inc runtime/render_vk.inc runtime/gpuprof.inc runtime/render_spec.inc runtime/gl_api.c runtime/gl_egl.c runtime/hwcov.c runtime/vk_core.c runtime/vk_core.h runtime/vk_spirv.c runtime/vk_spirv.h runtime/vk_glsl.cpp runtime/ppc.h runtime/gl_api.h runtime/gl_alias.h runtime/gl_submit.inc runtime/gl_rec.inc runtime/prof.h
	@mkdir -p build/vkobj
	$(CXX) -O2 -c -I$(GLSLANG)/glslang -I$(GLSLANG)/build-linux/include runtime/vk_glsl.cpp -o build/vkobj/vk_glsl.o
	$(CC) -O2 -w -DSENTINEL_VK -Iruntime -c runtime/vk_core.c -o build/vkobj/vk_core.o
	$(CC) -O2 -w -DSENTINEL_VK -Iruntime -c runtime/vk_spirv.c -o build/vkobj/vk_spirv.o
	$(CC) -O2 -w -DSENTINEL_VK -Iruntime -c runtime/render.c -o build/vkobj/render.o
	$(CC) -O2 -w -DSENTINEL_VK -Iruntime -o $@ tools/gxreplay.c runtime/gx.c runtime/hdtex.c runtime/gl_api.c runtime/gl_egl.c runtime/hwcov.c \
	  build/vkobj/render.o build/vkobj/vk_core.o build/vkobj/vk_spirv.o build/vkobj/vk_glsl.o $(GLSLANG_LIBS) -lstdc++ -lm -lpng -ldl -lpthread





WVK    ?= 0
WB     := build/win$(if $(filter 1,$(WVK)),vk,)
LLVM_MINGW ?= $(abspath $(CURDIR)/../toolchains/llvm-mingw)
WINCC  := $(LLVM_MINGW)/bin/x86_64-w64-mingw32-gcc
SDL2   ?= $(abspath $(CURDIR)/../toolchains/sdl2/SDL2-2.30.9/x86_64-w64-mingw32)
SDLLIBS := $(SDL2)/lib/libSDL2.a -lkernel32 -luser32 -lgdi32 -lwinmm -limm32 -lole32 -loleaut32 -lversion -luuid -ladvapi32 -lsetupapi -lshell32 -ldinput8
WOBJS  := $(patsubst %.c,$(WB)/$(GAME)/%.o,$(SRCS))

WOPT   ?= -O2 -DGC_MEM_OUTLINE
WTITLE ?= GameCube recompilation
WSTAMP := $(WB)/$(GAME)/flags.txt
$(shell mkdir -p $(WB)/$(GAME); [ "$$(cat $(WSTAMP) 2>/dev/null)" = "$(WOPT)" ] || echo "$(WOPT)" > $(WSTAMP))
WDEFS  := -DGAME_TITLE='"$(WTITLE)"'
WFLAGS := -fno-strict-aliasing -fwrapv -ffp-contract=off -DNO_PNG -Iruntime -I$(OUT) -I$(SDL2)/include -w
ifeq ($(WVK),1)
WFLAGS += -DSENTINEL_VK
WVKOBJS := $(WB)/$(GAME)/vk/vk_core.o $(WB)/$(GAME)/vk/vk_spirv.o $(WB)/$(GAME)/vk/vk_glsl.o
WVKLIBS := -L$(GLSLANG)/build-win/glslang -L$(GLSLANG)/build-win/SPIRV -L$(GLSLANG)/build-win/glslang/OSDependent/Windows \
	-lSPIRV -lglslang -lMachineIndependent -lGenericCodeGen -lOSDependent -lglslang-default-resource-limits
WLINK := $(LLVM_MINGW)/bin/x86_64-w64-mingw32-clang++
else
WVKOBJS :=
WVKLIBS :=
WLINK := $(WINCC)
endif
win: $(WB)/$(GAME).exe
$(WB)/$(GAME).exe: $(WOBJS) $(WVKOBJS)
	$(WLINK) -o $@ $^ -static $(WVKLIBS) $(SDLLIBS) -lm -lpthread -lwinmm
	$(LLVM_MINGW)/bin/x86_64-w64-mingw32-nm -n --defined-only $@ > $@.syms   # profiler names (tools/profreport.py)
	$(LLVM_MINGW)/bin/x86_64-w64-mingw32-strip -s $@
$(WB)/$(GAME)/runtime/render.o: runtime/render.c runtime/mdump.inc runtime/render_gl.inc runtime/render_vc.inc runtime/render_vk.inc runtime/gpuprof.inc runtime/render_spec.inc runtime/gl_api.h runtime/ppc.h runtime/gl_alias.h runtime/prof.h
	@mkdir -p $(dir $@)
	$(WINCC) -O2 $(WFLAGS) -c $< -o $@
$(WB)/$(GAME)/runtime/platform_sdl.o: runtime/controls.inc runtime/menu.inc runtime/menu_font.inc runtime/menu2.inc runtime/songcard.inc runtime/menu_font2.inc runtime/count_font.inc runtime/postfx.inc runtime/vk_window.inc runtime/vk_probe.inc
$(WB)/$(GAME)/vk/vk_glsl.o: runtime/vk_glsl.cpp
	@mkdir -p $(dir $@)
	$(LLVM_MINGW)/bin/x86_64-w64-mingw32-clang++ -O2 -c -I$(GLSLANG)/glslang -I$(GLSLANG)/build-win/include $< -o $@
$(WB)/$(GAME)/vk/%.o: runtime/%.c runtime/vk_core.h runtime/vk_spirv.h
	@mkdir -p $(dir $@)
	$(WINCC) -O2 $(WFLAGS) -c $< -o $@
$(WB)/$(GAME)/%.o: %.c runtime/ppc.h runtime/modules.h runtime/gl_api.h runtime/gl_alias.h runtime/prof.h $(WSTAMP)
	@mkdir -p $(dir $@)
	$(WINCC) $(WOPT) $(WFLAGS) $(WDEFS) -c $< -o $@
.PHONY: win
