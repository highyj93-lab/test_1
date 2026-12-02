"""Thin cached client for Naver's mobile stock API (m.stock.naver.com)."""
import hashlib
import json
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor

import requests

BASE = "https://m.stock.naver.com/api"
PAGE = 60  # the price endpoint rejects pageSize > 60


def num(v):
    """Parse '1,234', '+9,285', '0.42%', '-' etc. into float (None if not numeric)."""
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    m = re.search(r"[-+]?[\d,]*\.?\d+", str(v))
    return float(m.group().replace(",", "")) if m else None


def hangeul_eok(v):
    """'6조 1,567억' / '88.1억' -> value in 억원."""
    if not v:
        return None
    total = 0.0
    jo = re.search(r"([\d,.]+)\s*조", v)
    eok = re.search(r"([\d,.]+)\s*억", v)
    if jo:
        total += float(jo.group(1).replace(",", "")) * 10000
    if eok:
        total += float(eok.group(1).replace(",", ""))
    return total if (jo or eok) else None


class Naver:
    BLOCK_AFTER = 5  # 연속 실패 요청 수가 이만큼이면 접속이 막힌 것으로 보고 캐시만 사용

    def __init__(self, cache_dir, workers=12, until=None):
        """until: 'YYYY-MM-DD'. 이 날짜 이후의 일별 행(장중 미완성 봉 등)은 prices·trend에서 뺀다."""
        self.cache_dir = cache_dir
        self.until = until
        os.makedirs(cache_dir, exist_ok=True)
        self.session = requests.Session()
        self.workers = workers
        self.blocked = False  # 요청이 연속으로 실패하면(접속 차단 등) 이후 요청은 캐시만 사용
        self.misses = 0       # 재시도 후에도 받지 못한 요청 수(캐시 전용 모드에서 건너뛴 요청 포함)
        self.fail_streak = 0

    def get(self, path, **params):
        key = path + "?" + "&".join(f"{k}={v}" for k, v in sorted(params.items()))
        fp = os.path.join(self.cache_dir, hashlib.md5(key.encode()).hexdigest() + ".json")
        if os.path.exists(fp):
            with open(fp, encoding="utf-8") as f:
                return json.load(f)
        if self.blocked:
            self.misses += 1
            return None
        for attempt in range(4):
            try:
                r = self.session.get(f"{BASE}/{path}", params=params, timeout=20)
                if r.status_code == 200:
                    data = r.json()
                    with open(fp, "w", encoding="utf-8") as f:
                        json.dump(data, f, ensure_ascii=False)
                    self.fail_streak = 0
                    return data
                if r.status_code in (400, 404):
                    self.fail_streak = 0
                    return None
            except (requests.RequestException, ValueError):
                pass  # 프록시 오류도 일시적일 수 있으니 다른 네트워크 오류처럼 재시도
            time.sleep(2 ** attempt)
        self.misses += 1
        self.fail_streak += 1
        if self.fail_streak >= self.BLOCK_AFTER:
            self.blocked = True
        return None

    def pmap(self, fn, items):
        with ThreadPoolExecutor(self.workers) as ex:
            return list(ex.map(fn, items))

    # --- endpoints -------------------------------------------------------
    def prices(self, code, pages, index=False):
        """Daily OHLCV, oldest first. pages*60 trading days at most."""
        path = f"index/{code}/price" if index else f"stock/{code}/price"
        rows = []
        for p in range(1, pages + 1):
            chunk = self.get(path, pageSize=PAGE, page=p) or []
            rows += chunk
            if len(chunk) < PAGE:
                break
        out = {}
        for x in rows:
            out[x["localTradedAt"][:10]] = {
                "date": x["localTradedAt"][:10],
                "close": num(x["closePrice"]),
                "high": num(x.get("highPrice")),
                "volume": num(x.get("accumulatedTradingVolume")) or 0.0,
            }
        return [out[k] for k in sorted(out) if self.until is None or k <= self.until]

    def trend(self, code, days=20):
        """Investor net-buy quantities per day (newest first), until 이후 행 제외."""
        if self.until is None:
            return self.get(f"stock/{code}/trend", pageSize=days) or []
        cut = self.until.replace("-", "")
        rows = self.get(f"stock/{code}/trend", pageSize=days + 1) or []
        return [r for r in rows if str(r.get("bizdate", "")) <= cut][:days]

    def integration(self, code):
        return self.get(f"stock/{code}/integration")

    def finance_annual(self, code):
        return self.get(f"stock/{code}/finance/annual")

    def finance_quarter(self, code):
        return self.get(f"stock/{code}/finance/quarter")

    def industries(self):
        return (self.get("stocks/industry", page=1, pageSize=100) or {}).get("groups", [])

    def industry_stocks(self, no):
        out, page = [], 1
        while True:
            d = self.get(f"stocks/industry/{no}", page=page, pageSize=100) or {}
            out += d.get("stocks", [])
            if page * 100 >= d.get("totalCount", 0):
                return out
            page += 1
