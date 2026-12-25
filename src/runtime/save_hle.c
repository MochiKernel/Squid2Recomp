/* Keep saves and settings outside the app's folder.

   The kit puts them in a user folder beside eboot.bin. The PS5 app stores replace that whole folder on an update, and the saves
   would go with it. So they go to /data/splatoon/user, next to the game file. The kit keeps a folder that is already set
   (host/hos_main.c), so it is set in the first thing its main() calls. If ours cannot be made, the kit's choice stays.
   Hooked in with lld --wrap (scripts/build.py). */
#include <stdio.h>
#include <stdlib.h>
#include <sys/stat.h>

#ifndef DATA_DIR
#define DATA_DIR "/data/splatoon"
#endif

extern const char *hos_user_dir; /* host/nn_fs.c */

int __real_ps5_klog_capture_stderr(const char *title);
int __wrap_ps5_klog_capture_stderr(const char *title) {
    static const char dir[] = DATA_DIR "/user";
    struct stat info;
    mkdir(DATA_DIR, 0777);
    mkdir(dir, 0777);
    const int ours = !stat(dir, &info) && S_ISDIR(info.st_mode);
    if (ours) {
        hos_user_dir = dir;
        setenv("HOS_OPTIONS_FILE", DATA_DIR "/user/longshot_options.ini", 0);
    }
    const int result = __real_ps5_klog_capture_stderr(title);
    fprintf(stderr, "saves: %s\n", ours ? dir : "beside the game (" DATA_DIR "/user could not be made)");
    return result;
}
