"""R16 builds: the backported pull request and the rank ablation do what the plan says."""
import pytest
from test_r5_patches import IDLES, N, need, read, restore, server, switch


@need("prfix", "redis-server")
def test_pull_request_gives_every_old_key_five():
    with server("prfix", "allkeys-lru") as s:
        r = s.client
        for i in range(N):
            r.set(f"k{i}", b"v")
        switch(r, "allkeys-lfu")
        assert set(read(r, "FREQ", N)) == {5}


@need("stock", "redis-server")
def test_stock_reads_zero():
    with server("stock", "allkeys-lru") as s:
        r = s.client
        for i in range(N):
            r.set(f"k{i}", b"v")
        switch(r, "allkeys-lfu")
        assert set(read(r, "FREQ", N)) == {0}


@need("patched6", "redis-server")
@pytest.mark.parametrize("k", [5, 15])
def test_rank_switch(k):
    for rank in ("no", "yes"):
        with server("patched6", "allkeys-lru", lru_translate="lazy", lru_translate_max=k, lru_translate_rank=rank) as s:
            r = s.client
            restore(r, "IDLETIME", IDLES)
            switch(r, "allkeys-lfu")
            got = set(read(r, "FREQ", N))
            assert got == {k} if rank == "no" else len(got) >= k
