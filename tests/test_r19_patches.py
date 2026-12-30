"""R19 build (v7): lru-translate-stamp-read only moves the start of the decay to the time of conversion."""
import time

from test_r5_patches import IDLES, N, need, read, restore, server, switch


def freqs(stamp, wait=0):
    with server("patched7", "allkeys-lru", lru_translate="lazy", lru_translate_stamp_read=stamp) as s:
        r = s.client
        restore(r, "IDLETIME", IDLES)
        switch(r, "allkeys-lfu")
        time.sleep(wait)
        return read(r, "FREQ", N)


def close(a, b):  # the rank comes from a random sample
    return all(abs(x - y) <= 1 for x, y in zip(a, b, strict=True))


@need("patched7", "redis-server")
def test_same_values_right_after_the_switch():
    assert close(freqs("no"), freqs("yes"))


@need("patched7", "redis-server")
def test_no_decay_before_conversion():
    now, late, old = freqs("yes"), freqs("yes", 125), freqs("no", 125)
    assert max(now) == 5 and close(late, now)
    assert max(old) in (2, 3) and min(old) == 0


@need("patched7", "redis-server")
def test_visit_to_lru_keeps_the_counters():
    with server("patched7", "allkeys-lfu", lru_translate="lazy", lru_translate_stamp_read="yes") as s:
        r = s.client
        restore(r, "FREQ", [i % 200 for i in range(N)])
        a = read(r, "FREQ", N)
        r.config_set("maxmemory-policy", "allkeys-lru")
        r.config_set("maxmemory-policy", "allkeys-lfu")
        assert read(r, "FREQ", N) == a
