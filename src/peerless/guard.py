"""Independent lifetime guard. stdin closes on abrupt worker death. No arguments from reviewers."""
import os, select, signal, sys, time

def watch(pid,deadline,stream):
    readable=select.select([stream],[],[],deadline)[0]
    if readable and os.read(stream.fileno(),1)==b'.':return
    for sig in [signal.SIGTERM,signal.SIGKILL]:
        try:
            if os.getpgid(pid)!=pid:return
            try:os.killpg(pid,sig)
            except PermissionError:os.kill(pid,sig)
        except ProcessLookupError:return
        time.sleep(.3)
if __name__=='__main__':watch(int(sys.argv[1]),int(sys.argv[2]),sys.stdin)
