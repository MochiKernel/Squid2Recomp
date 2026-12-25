/* Diagnostic: the app can close without a message, because stderr reaches the console log through another thread and the last
   lines are lost when the shell kills the app. Before asking the shell to close, write down who asked, then wait 3 seconds so
   that other messages get out. Hooked in with lld --wrap=sceSystemServiceLoadExec (scripts/build.py). */
#include <stdint.h>
#include <stdio.h>

#include "hos.h"

int __real_sceSystemServiceLoadExec(const char *path, const char *const *argv);
int sceKernelUsleep(unsigned int microseconds);
void hos_ps5_klog_now(const char *fmt, ...);
uintptr_t hos_ps5_exe_base(void);

int __wrap_sceSystemServiceLoadExec(const char *path, const char *const *argv) {
    const uintptr_t base = hos_ps5_exe_base();
    HosThread *self = hos_self();
    hos_ps5_klog_now("[ps5] exitwatch: LoadExec(%s), thread %s, from %#llx", path, self ? hos_thread_name(self) : "host",
                     (unsigned long long)((uintptr_t)__builtin_return_address(0) - base));
    /* walk up the rbp chain; stop when a pointer makes no sense */
    const uintptr_t *fp = (const uintptr_t *)__builtin_frame_address(0);
    for (int i = 0; i < 16 && fp; i++) {
        const uintptr_t *next = (const uintptr_t *)fp[0];
        hos_ps5_klog_now("[ps5] exitwatch:   #%d %#llx", i, (unsigned long long)(fp[1] - base));
        if (next <= fp || (uintptr_t)next - (uintptr_t)fp > 0x100000 || ((uintptr_t)next & 7)) break;
        fp = next;
    }
    fflush(NULL);
    sceKernelUsleep(3000000);
    return __real_sceSystemServiceLoadExec(path, argv);
}
