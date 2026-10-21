import threading

import win32event

from tools.mcp_lab.errors import LabError
from tools.mcp_lab.windows_security import ServiceMutex


def thread_probe(root, guard=None):
    results = []

    def work():
        try:
            with guard if guard is not None else ServiceMutex(root):
                results.append({'result': 'acquired', 'threadId': threading.get_native_id()})
        except LabError as error:
            results.append({'result': error.code, 'threadId': threading.get_native_id()})

    thread = threading.Thread(target=work)
    thread.start()
    thread.join(5)
    if thread.is_alive() or len(results) != 1:
        raise AssertionError('mutex probe thread did not finish cleanly')
    return results[0]


def finish_guard(guard, original, *, nested=False):
    if nested:
        guard.__exit__(None, None, None)
        win32event.ReleaseMutex(original)
        original.Close()
        guard.handle = None
    elif guard.handle is original:
        guard.__exit__(None, None, None)
    else:
        win32event.ReleaseMutex(original)
        original.Close()
        guard.handle = None
