


#define SDL_MAIN_HANDLED
#include <SDL2/SDL.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "vk_probe.inc"
int main(int argc, char **argv) {
    (void)argc; (void)argv;
    SDL_SetMainReady();
    if (SDL_Init(SDL_INIT_VIDEO) != 0) { fprintf(stderr, "[vk] RESULT SDL init failed: %s\n", SDL_GetError()); return 3; }
    int rc = vk_probe();
    SDL_Quit();
    return rc ? 3 : 0;
}
