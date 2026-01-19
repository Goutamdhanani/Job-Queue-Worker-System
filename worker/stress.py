import time

def cpu_burn(load_pct: int, duration_sec: int):
    """
    Try to burn CPU at approximately load_pct for duration_sec.
    Uses busy/sleep cycles in 100ms windows.
    """
    load_pct = max(0, min(100, int(load_pct)))
    duration_sec = max(0, int(duration_sec))

    work_ratio = load_pct / 100.0
    cycle = 0.1  # 100ms

    end = time.time() + duration_sec
    while time.time() < end:
        start = time.time()
        # busy loop for "work" time
        while (time.time() - start) < (cycle * work_ratio):
            pass
        # sleep for "rest" time
        rest = cycle * (1 - work_ratio)
        if rest > 0:
            time.sleep(rest)

def memory_hold(memory_mb: int, duration_sec: int):
    """
    Allocate memory_mb and hold it for duration_sec.
    """
    memory_mb = max(0, int(memory_mb))
    duration_sec = max(0, int(duration_sec))

    if memory_mb == 0 or duration_sec == 0:
        return

    data = bytearray(memory_mb * 1024 * 1024)
    time.sleep(duration_sec)
    del data
