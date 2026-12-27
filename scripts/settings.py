"""The app's hookshot_test_env.txt. The runtime reads it INSTEAD of the kit's longshot_env.txt, so it holds the kit's profile and our lines."""


def settings(profile, skip_file, dump=None):
    """profile: longshot_env.txt; dump: where the .nup is, for an app that does not look for it itself"""
    for old, new in (("RX_VK_TEX_MAX_DIM=512", "RX_VK_TEX_MAX_DIM=1024"), ("RX_VK_TEX_SKIP_MB=2\n", "RX_VK_TEX_SKIP_MB=16\n")):
        profile = profile.replace(old, new)
    return profile + ("HOS_PS5_NUP=%s\n" % dump if dump else "") + """\
HOS_GAME_INTERVAL=1
# shaders that are not drawn, one ID per line; read again while the game runs
RX_VK_SKIP_FILE=%s
# real pixel counts: without them the game thinks the player always stands in enemy ink
RX_VK_OCC_QUERIES=2
RX_VK_ASYNC=1
# wait this long in a frame for a shader that is not ready, before its draw is left out: the game draws button labels only once
RX_VK_PIPE_WAIT_MS=2000
RX_VK_FRAMEGEN=0
# load each program when the game makes it; the kit can switch to loading all of them before the title, over a minute each time
RX_VK_LOAD=create
# picture: 1 = handheld mode; the display size; the most lines the 3D is drawn at (1440 is lighter)
HOS_HANDHELD=0
HOS_PS5_DISPLAY=2560x1440
HOS_DOCKED_LINES=2160
# room for the render textures in MB; the game's own 300 MB is too small for 2160 lines
HOS_RT_POOL_MB=512
HOS_RES_TIER=0
RX_VK_UPSCALE_LOG=1
RX_VK_EXPOSURE_LOG=1
""" % skip_file
