"""python3 -I release/test_demo.py COMMAND...: runs a demo in a terminal of its own. It has to show events arriving, leave on q,
on ctrl-C and when killed, and leave nothing behind. With `docker` in the command, containers are looked at instead of processes."""
import fcntl, os, pty, re, select, shutil, signal, struct, subprocess, sys, tempfile, termios, time
cmd = sys.argv[1:]; docker = "docker" in cmd[0]; tmp = tempfile.mkdtemp(prefix="demo-test-"); env = dict(os.environ, TMPDIR=tmp, TERM="xterm-256color")
def left():
    if docker: return subprocess.run(["docker", "ps", "-aq", "--filter", "label=demo-test"], capture_output=True, text=True, check=True).stdout.split()
    ps = subprocess.run(["ps", "-axo", "pid=,args="], capture_output=True, text=True, check=True).stdout
    return os.listdir(tmp) + [l for l in ps.split("\n") if tmp in l and "test_demo" not in l]
def go(how):
    pid, fd = pty.fork()
    if pid == 0: os.execvpe(cmd[0], cmd, env)
    fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", 45, 150, 0, 0)); seen = b""; end = time.time() + 60; sent = 0
    while True:
        assert time.time() < end, (how, "no end" if sent else "no events", seen[-3000:])
        if select.select([fd], [], [], .2)[0]:
            try: part = os.read(fd, 65536)
            except OSError: part = b""   # Linux says so when the other end is closed
            if not part: break
            seen += part
        # Only what changes is drawn, so this looks for drawn counts of events, as in 1,234,567.
        if not sent and b"live on port" in seen and re.search(rb"\d,\d\d\d", seen) and time.time() > end - 55:
            sent = time.time(); how == "killed" and os.kill(pid, signal.SIGTERM) or how != "killed" and os.write(fd, {"q": b"q", "ctrl-C": b"\x03"}[how])
    code = os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1]); os.close(fd); took = time.time() - sent
    assert sent, (how, code, seen[-3000:]); assert took < 15, (how, took)
    assert how == "killed" or code == 0, (how, code)
    assert b"\x1b[?1049l" in seen, (how, "the terminal wasn't restored")
    for _ in range(50):
        if not left(): break
        time.sleep(.1)
    assert not left(), (how, left())
for how in ("q", "ctrl-C", "killed"): go(how)
r = subprocess.run([c for c in cmd if c != "-it"], env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True); assert r.returncode == 1 and "needs a terminal" in r.stderr, r
shutil.rmtree(tmp); print("the demo shows events, and leaves nothing behind when it is left or killed")
