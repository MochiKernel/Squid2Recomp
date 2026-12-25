/* Faster loading: drop one log message that is written thousands of times.

   nvn_native.c logs "ProgramSetShadersExt: stage ..." for every shader the game sets up (over 14,000 lines in one intro).
   The kit's background log writer is Windows only (host/hos_thread.c, #ifdef _WIN32), so on the PS5 the game's own thread
   waits for each line to reach the console, about 4 ms, while it holds a core that the main thread needs.
   Hooked in with lld --wrap (scripts/build.py). HOS_LOG_SHADERS=1 in the env file brings the message back. */
#include <stdarg.h>
#include "hos.h"

void __real_hos_log(const char *fmt, ...);
void __wrap_hos_log(const char *fmt, ...) {
    static const char noisy[] = "nvn: ProgramSetShadersExt: stage";
    static int keep = -1;
    if (!strncmp(fmt, noisy, sizeof noisy - 1)) {
        if (keep < 0) keep = getenv("HOS_LOG_SHADERS") && atoi(getenv("HOS_LOG_SHADERS"));
        if (!keep) return;
    }
    char line[1024];   /* (the size hos_vlog cuts a message to) */
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(line, sizeof line, fmt, ap);
    va_end(ap);
    __real_hos_log("%s", line);
}
