"""네이버 클라이언트 재시도·캐시 전용 전환 테스트 (네트워크 없음)."""
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import requests  # noqa: E402

from leader import naver  # noqa: E402


class Resp:
    status_code = 200

    def json(self):
        return {"ok": 1}


class NaverRetry(unittest.TestCase):
    def setUp(self):
        self.nv = naver.Naver(tempfile.mkdtemp(), workers=1)
        self.sleep = mock.patch.object(naver.time, "sleep", lambda s: None)
        self.sleep.start()

    def tearDown(self):
        self.sleep.stop()

    def test_transient_proxy_error_is_retried_not_blocking(self):
        calls = iter([requests.exceptions.ProxyError("tunnel closed"), Resp()])

        def get(*a, **k):
            x = next(calls)
            if isinstance(x, Exception):
                raise x
            return x

        with mock.patch.object(self.nv.session, "get", side_effect=get):
            self.assertEqual(self.nv.get("stock/005930/trend", pageSize=20), {"ok": 1})
        self.assertFalse(self.nv.blocked)
        self.assertEqual(self.nv.misses, 0)

    def test_blocks_only_after_consecutive_failures(self):
        with mock.patch.object(self.nv.session, "get", side_effect=requests.exceptions.ProxyError("403")):
            for i in range(naver.Naver.BLOCK_AFTER - 1):
                self.assertIsNone(self.nv.get(f"p{i}"))
            self.assertFalse(self.nv.blocked)
            self.assertIsNone(self.nv.get("last"))
        self.assertTrue(self.nv.blocked)
        self.assertEqual(self.nv.misses, naver.Naver.BLOCK_AFTER)


class Until(unittest.TestCase):
    """장중 실행: until 이후의 미완성 봉·수급 행은 빠지고, 수급은 여전히 days개."""

    def setUp(self):
        self.nv = naver.Naver(tempfile.mkdtemp(), workers=1, until="2026-12-01")

    def test_prices_drop_rows_after_until(self):
        rows = [{"localTradedAt": f"2026-12-0{d}T00:00:00+09:00", "closePrice": "100", "highPrice": "101",
                 "accumulatedTradingVolume": "5"} for d in (2, 1)] + \
               [{"localTradedAt": "2026-11-30T00:00:00+09:00", "closePrice": "99", "highPrice": "99",
                 "accumulatedTradingVolume": "5"}]
        with mock.patch.object(self.nv, "get", return_value=rows):
            px = self.nv.prices("005930", 1)
        self.assertEqual([p["date"] for p in px], ["2026-11-30", "2026-12-01"])

    def test_trend_drops_today_and_keeps_days(self):
        rows = [{"bizdate": d} for d in ("20261202", "20261201", "20261130", "20261127")]
        with mock.patch.object(self.nv, "get", return_value=rows) as get:
            tr = self.nv.trend("005930", 3)
        self.assertEqual(get.call_args.kwargs["pageSize"], 4)
        self.assertEqual([r["bizdate"] for r in tr], ["20261201", "20261130", "20261127"])


def _pipeline():
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "run_kospi_comp", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                       "scripts", "run_kospi_comp.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class PipelineGuard(unittest.TestCase):
    def test_last_settled_day(self):
        mod = _pipeline()
        self.assertEqual(mod.last_settled_day(mod.datetime(2026, 12, 2, 10, 43, tzinfo=mod.KST)), "2026-12-01")
        self.assertEqual(mod.last_settled_day(mod.datetime(2026, 12, 2, 18, 5, tzinfo=mod.KST)), "2026-12-02")

    def test_data_gaps(self):
        mod = _pipeline()
        full = {c: 1.0 for c in mod.KEY_INPUTS}
        uni = [dict(full) for _ in range(20)]
        self.assertEqual(mod.data_gaps(uni), {})
        for s in uni[:10]:
            s["inst_net_20d"] = None  # 50% 누락 → 중단 대상
        self.assertEqual(mod.data_gaps(uni), {"inst_net_20d": 0.5})


if __name__ == "__main__":
    unittest.main()
