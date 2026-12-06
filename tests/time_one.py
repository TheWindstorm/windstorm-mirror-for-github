"""Time one slow test from inside, read only: every sleep, child process, socket connect and URL open that takes
0.05 s or more, with the line in scripts/mirror.py (or the test) that asked for it, and each subtest's wall time.
Run from the repository root: python3 -I tests/time_one.py TEST_NAME. Prints only timings, names and line numbers."""
import os, sys, time, socket, subprocess, traceback, unittest, collections
sys.path[:0] = ["tests", "scripts"]
name = sys.argv[1]
SLOW = 0.05
tot = collections.defaultdict(lambda: [0, 0.0])
def where():
    for fr in reversed(traceback.extract_stack()[:-2]):
        if fr.filename.endswith(("mirror.py", "test_mirror.py")) and "time_one" not in fr.filename:
            return f"{os.path.basename(fr.filename)}:{fr.lineno} {fr.name}"
    return "?"
def wrap(mod, attr, kind):
    real = getattr(mod, attr)
    def timed(*a, **k):
        t = time.monotonic()
        try:
            return real(*a, **k)
        finally:
            d = time.monotonic() - t
            if d >= SLOW:
                w = where(); tot[(kind, w)][0] += 1; tot[(kind, w)][1] += d
    setattr(mod, attr, timed)
wrap(time, "sleep", "sleep"); wrap(subprocess, "run", "run"); wrap(subprocess.Popen, "wait", "wait")
wrap(subprocess.Popen, "communicate", "communicate"); wrap(socket, "create_connection", "connect")
wrap(socket.socket, "connect", "connect")
import urllib.request; wrap(urllib.request, "urlopen", "urlopen")
wrap(socket.socket, "connect_ex", "connect_ex"); wrap(socket, "getaddrinfo", "getaddrinfo")
wrap(socket, "gethostname", "gethostname")
import test_mirror
addrs = []
real_own = test_mirror.mirror.own_addresses
def counted_own(*a, **k):
    out = real_own(*a, **k); addrs.append(len(out)); return out
test_mirror.mirror.own_addresses = counted_own
steps = collections.defaultdict(lambda: [0, 0.0])
real_main = test_mirror.mirror.main
def timed_main(argv=None, *a, **k):
    t = time.monotonic()
    try:
        return real_main(argv, *a, **k)
    finally:
        key = " ".join(argv or [])[:40]; steps[key][0] += 1; steps[key][1] += time.monotonic() - t
test_mirror.mirror.main = timed_main
import contextlib
real_sub = unittest.TestCase.subTest
@contextlib.contextmanager
def timed_sub(self, msg=unittest.case._subtest_msg_sentinel, **params):
    t = time.monotonic()
    try:
        with real_sub(self, msg, **params):
            yield
    finally:
        print(f"SUBTEST {time.monotonic() - t:7.2f} s {params}")
unittest.TestCase.subTest = timed_sub
class R(unittest.TextTestResult):
    def startTest(self, test):
        self.start = time.monotonic(); super().startTest(test)
    def stopTest(self, test):
        print(f"TEST {time.monotonic() - self.start:8.2f} s {test.id()}"); super().stopTest(test)
suite = unittest.defaultTestLoader.loadTestsFromName(name, test_mirror)
res = unittest.TextTestRunner(resultclass=R, verbosity=0, stream=open(os.devnull, "w")).run(suite)
for (kind, w), (n, s) in sorted(tot.items(), key=lambda x: -x[1][1]):
    print(f"WAIT {s:8.2f} s  x{n:<5} {kind:12} {w}")
for key, (n, s_) in sorted(steps.items(), key=lambda x: -x[1][1]):
    print(f"STEP {s_:8.2f} s  x{n:<5} {key}")
if addrs:
    print(f"ADDRESSES listed per status: min {min(addrs)} max {max(addrs)} over {len(addrs)} reads")
print("RESULT", "ok" if res.wasSuccessful() else "FAIL", len(res.failures), len(res.errors))
