import queue
import json
import threading

sse_channels = {}
sse_lock = threading.Lock()


def create_channel(debate_id):
    with sse_lock:
        if debate_id not in sse_channels:
            sse_channels[debate_id] = []
    return debate_id


def add_subscriber(debate_id, q):
    with sse_lock:
        if debate_id not in sse_channels:
            sse_channels[debate_id] = []
        sse_channels[debate_id].append(q)


def remove_subscriber(debate_id, q):
    with sse_lock:
        if debate_id in sse_channels:
            try:
                sse_channels[debate_id].remove(q)
            except ValueError:
                pass


def broadcast(debate_id, data):
    msg = json.dumps(data, ensure_ascii=False)
    with sse_lock:
        channels = sse_channels.get(debate_id, [])
        dead = []
        for q in channels:
            try:
                q.put_nowait(msg)
            except Exception:
                dead.append(q)
        for q in dead:
            try:
                channels.remove(q)
            except ValueError:
                pass
