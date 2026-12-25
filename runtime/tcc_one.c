/* v1.89: the whole TinyCC compiler (runtime/third_party/tcc, LGPL 2.1) in one object, for runtime/rjit.c - run-time */
/* translation turns PowerPC code a game makes while it runs into C and compiles it in memory. Only libtcc's API */

#if defined(__x86_64__) || defined(_M_X64)
#define ONE_SOURCE 1
#include "third_party/tcc/libtcc.c"
#endif
