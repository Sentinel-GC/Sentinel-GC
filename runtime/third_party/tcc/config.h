/* Sentinel's TinyCC configuration (v1.89 runtime/rjit.c: run-time translation compiles C in memory). One source file
 * (runtime/tcc_one.c) builds the whole compiler into the engine; it only ever compiles to memory for the host CPU. */
#define TCC_VERSION "0.9.28rc"
#define TCC_TARGET_X86_64 1
#ifdef _WIN32
#define TCC_TARGET_PE 1
#define CONFIG_TRIPLET "x86_64-w64-mingw32"
#else
#define CONFIG_TRIPLET "x86_64-linux-gnu"
#endif
#define CONFIG_TCCDIR "."
#define CONFIG_TCC_PREDEFS 1
#define CONFIG_TCC_BACKTRACE 0
#define CONFIG_TCC_BCHECK 0
#define CONFIG_TCC_SEMLOCK 0
