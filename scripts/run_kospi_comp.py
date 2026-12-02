"""Run the KOSPI screening workflow.

KOSPI 유니버스 → 모듈 1 COMP → 중간 결과(COMP 70+) → 모듈 2 섹터별 4·5팩터 F 스코어(COMP 80+) → 최종 보고.

Usage:
    python scripts/run_kospi_comp.py        # 결과: data/kospi_comp/<기준일>/, vault/리포트/
    python scripts/run_kospi_comp.py --until 2026-12-01   # 이 날짜 종가까지만 사용

장중(한국시간 18시 전)에 돌리면 오늘의 미완성 봉·수급을 빼고 직전 거래일 종가 기준으로 계산한다.

F 스코어는 DART 재무제표를 쓰므로 DART_API_KEY(.env 또는 환경변수)가 필요하다.
키가 없거나 DART 호출이 실패하면 COMP 결과만 내고 F 스코어는 '미산출'로 남긴다.
"""
import argparse
import os
import sys
import time
from datetime import date, datetime, timedelta, timezone

from dotenv import load_dotenv

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dart_api import DartApiClient, DartApiError  # noqa: E402
from kospi_comp import comp, fscore, fscore_output, report, wics  # noqa: E402
from kospi_comp import config as C  # noqa: E402
from leader import universe  # noqa: E402
from leader.naver import Naver  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KST = timezone(timedelta(hours=9))
SETTLED_HOUR = 18  # 이 시각(KST) 이후에야 그날 종가·투자자별 수급이 확정된 것으로 본다


def last_settled_day(now=None):
    """확정된 마지막 날짜(YYYY-MM-DD). 18시 전이면 어제까지 — 오늘 장중 봉을 쓰지 않는다."""
    now = now or datetime.now(KST)
    day = now.date() if now.hour >= SETTLED_HOUR else now.date() - timedelta(days=1)
    return day.isoformat()


KEY_INPUTS = ["ret_1w", "ret_12w", "ret_25w", "high52_gap", "inst_net_20d", "frgn_net_20d", "frgn_ratio_chg",
              "roe", "op_growth"]


def data_gaps(uni, limit=0.10):
    """핵심 입력값의 결측 비율이 limit를 넘는 항목 {열: 비율}. 정상 실행은 1~2% 수준."""
    n = len(uni) or 1
    shares = {c: sum(s.get(c) is None for s in uni) / n for c in KEY_INPUTS}
    return {c: round(v, 2) for c, v in shares.items() if v > limit}


def main():
    load_dotenv()
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", default=os.path.join(ROOT, "data", "cache", date.today().isoformat()))
    ap.add_argument("--vault", default=os.path.join(ROOT, "vault", "리포트"))
    ap.add_argument("--until", default=None, help="YYYY-MM-DD 이 날짜 종가까지만 사용 (기본: 확정된 마지막 날)")
    args = ap.parse_args()
    until = args.until or last_settled_day()

    t0 = time.time()
    notes = []

    def log(msg):
        notes.append(msg)
        print(f"[{time.time() - t0:5.0f}s] {msg}", flush=True)

    nv = Naver(args.cache, until=until)
    kospi = nv.prices("KOSPI", universe.HISTORY_PAGES, index=True)
    as_of = kospi[-1]["date"]
    kospi_ret = {p: universe._ret([x["close"] for x in kospi], n) for p, n in C.RS_DAYS.items()}
    log(f"기준일 {as_of}")

    # 모듈 1: COMP
    uni = universe.build(nv, log, markets=C.MARKETS)
    gaps = data_gaps(uni)
    if gaps or nv.blocked:
        log(f"네이버 데이터 누락으로 중단(받지 못한 요청 {nv.misses}건, 누락 비율 {gaps}) — 결과를 만들지 않음")
        return 1
    df = comp.score(uni, kospi_ret, date.fromisoformat(as_of))
    n_mid, n_cand = (df["comp"] >= C.COMP_REPORT).sum(), (df["comp"] >= C.COMP_FSCORE).sum()
    log(f"COMP 계산 {len(df)}종목 · {C.COMP_REPORT}점 이상 {n_mid} · {C.COMP_FSCORE}점 이상 {n_cand}")

    out_dir = os.path.join(ROOT, "data", "kospi_comp", as_of)
    report.write_csv(out_dir, df)  # 모듈 2가 실패해도 중간 결과는 남김
    report.print_mid(df)

    # 모듈 2: 섹터별 4·5팩터 F 스코어
    cand = df[df["comp"] >= C.COMP_FSCORE]
    f_results, wics_source = [], ""
    key = os.environ.get("DART_API_KEY")
    if not len(cand):
        f_status = f"COMP {C.COMP_FSCORE}점 이상 종목이 없음"
    elif not key:
        f_status = "DART_API_KEY가 없어 계산하지 않음"
    else:
        try:
            as_of_d = date.fromisoformat(as_of)
            data = fscore.DartData(DartApiClient(key), args.cache)
            corps = {c["stock_code"]: c for c in data.corp_list()}
            stocks = [{"code": c, "name": corps[c]["corp_name"], "corp_code": corps[c]["corp_code"]}
                      for c in cand.index if c in corps]
            sectors, wics_source = wics.fetch(as_of_d, os.path.join(args.cache, "wics"))
            f_results = fscore.evaluate(data, stocks, sectors, as_of_d)
            f_results += [{"code": c, "name": r["name"], "sector": sectors.get(c) or fscore.UNVERIFIED,
                           "error": "DART 고유번호 목록에 없음"} for c, r in cand.iterrows() if c not in corps]
            done = sum(1 for r in f_results if not r.get("error"))
            f_status = f"{done}/{len(cand)}종목 산출, 통과 기준 {fscore.PASS}"
        except DartApiError as e:
            f_results, f_status = [], f"DART 호출 실패로 계산하지 못함 ({e.status}: {e.message})"
    log(f"F 스코어: {f_status}")
    fs = fscore_output.frame(f_results)
    for code in cand.index.difference(fs.index):  # 산출하지 못한 후보에 사유 표시
        fs.loc[code, "f_note"] = f_status

    final = report.final_table(df, fs)
    report.write_csv(out_dir, df, fs, final)
    md = report.markdown(as_of, kospi_ret, notes, df, fs, final, f_status, f_results, wics_source)
    os.makedirs(args.vault, exist_ok=True)
    md_path = os.path.join(args.vault, f"KOSPI COMP F스코어 {as_of}.md")
    with open(md_path, "w", encoding="utf-8") as f:
        f.write(md)

    report.print_final(final)
    log(f"완료 → {md_path}")


if __name__ == "__main__":
    sys.exit(main())
