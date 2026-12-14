'''
File:   logger/create_memory_report.py

Spec:   Report this device's storage (disk) memory in GB: available,
        used, and total, for the drive the root filesystem lives on.
        On the Raspberry Pi this is the M.2 NVMe drive. The main
        function prints a one-line summary. The helper
        create_memory_report returns the same line as a string so
        other scripts can import it.

I/O:    No input. Reads disk stats from the standard library and
        returns/prints a string in the form: "this device has XXGB
        memory available, YYGB memory used, and ZZGB memory total".

ID:     cmr

Usage:  python3 logger/create_memory_report.py
'''

import shutil

GB = 1024 ** 3  # bytes per GB (binary, matches df -h and most OS tools)
PATH = "/"      # root filesystem (the M.2 drive when booting from it)


def create_memory_report():
    """Return a one-line summary of this device's storage in GB."""
    total, _, free = shutil.disk_usage(PATH)
    used = total - free
    return (
        f"this device has {free / GB:.1f}GB memory available, "
        f"{used / GB:.1f}GB memory used, "
        f"and {total / GB:.1f}GB memory total"
    )


def main():
    print(create_memory_report())


if __name__ == "__main__":
    main()
