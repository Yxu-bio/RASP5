import os


def no_console_creationflags(extra_flags=0):
    # Python 3.6 accepts this Windows flag but does not export the constant.
    return extra_flags | (0x08000000 if os.name == "nt" else 0)
