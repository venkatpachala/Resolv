"""Measure the LIVE retrieval path (uploaded PDF -> SQL chunks -> TenantRetriever).

Uses the real ingest function and the real retriever against a throwaway SQLite
database, so it never touches your dev data. Retrieval only: no model, no key.

    uv run --frozen python -m evaluation.knowledge.run_live_retrieval --label baseline
    uv run --frozen python -m evaluation.knowledge.run_live_retrieval --compare baseline after-chunker

Success for an answerable question = a retrieved chunk contains one of the gold phrases.
For an unanswerable question the policy is silent, so ANY retrieved chunk is "false evidence".
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUT_DIR = ROOT / "artifacts" / "knowledge-eval"
KS = (1, 3, 4)


def norm(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", (text or "").lower())).strip()


def first_hit_rank(docs, gold: list[str]):
    phrases = [norm(g) for g in gold]
    for rank, doc in enumerate(docs, start=1):
        text = norm(doc.page_content)
        if any(p in text for p in phrases):
            return rank
    return None


def run(label: str, embeddings: str, final_k: int) -> dict:
    tmp = tempfile.mkdtemp(prefix="knowledge-eval-")
    os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(tmp, "eval.db")).replace("\\", "/")
    os.environ["KNOWLEDGE_EMBEDDINGS"] = embeddings
    sys.path.insert(0, str(ROOT))

    from db.session import Base, engine  # noqa: E402  (must follow env setup)
    import db.models  # noqa: F401,E402
    from controlplane.knowledge import store_pdf  # noqa: E402
    from rag.managed import TenantRetriever  # noqa: E402

    Base.metadata.create_all(engine)
    data = json.loads((HERE / "dataset.json").read_text(encoding="utf-8"))

    chunk_stats = {}
    for brand, rel in data["brands"].items():
        pdf = (HERE / rel).read_bytes()
        view = store_pdf(f"eval_{brand}", Path(rel).name, pdf)
        from db.models import KnowledgeContentRow
        from db.session import SessionLocal
        with SessionLocal() as db:
            row = db.get(KnowledgeContentRow, view["id"])
            sizes = [len(c["page_content"]) for c in row.chunks_json]
        chunk_stats[brand] = {
            "chunks": len(sizes),
            "avg_chars": round(sum(sizes) / len(sizes)) if sizes else 0,
            "tiny_chunks_under_60": sum(1 for s in sizes if s < 60),
        }

    retriever = TenantRetriever()
    rows = []
    for item in data["questions"]:
        tenant = f"eval_{item['brand']}"
        docs = retriever.retrieve(item["q"], k=8, final_k=final_k, use_hybrid=True,
                                  metadata_filter={"tenant_id": tenant})
        rank = first_hit_rank(docs, item["gold"]) if item["gold"] else None
        rows.append({
            "id": item["id"], "brand": item["brand"], "kind": item["kind"], "q": item["q"],
            "returned": len(docs), "rank": rank,
            "top1": (docs[0].page_content[:110].replace("\n", " ") if docs else ""),
            "top1_citation": (docs[0].metadata.get("citation", "") if docs else ""),
        })

    return {"label": label, "when": datetime.now().isoformat(timespec="seconds"),
            "embeddings": embeddings, "final_k": final_k, "chunk_stats": chunk_stats,
            "summary": summarize(rows), "rows": rows}


def summarize(rows: list[dict]) -> dict:
    out = {}
    for kind in ("direct", "paraphrase", "all_answerable", "unanswerable"):
        if kind == "all_answerable":
            sel = [r for r in rows if r["kind"] in ("direct", "paraphrase")]
        else:
            sel = [r for r in rows if r["kind"] == kind]
        if not sel:
            continue
        if kind == "unanswerable":
            out[kind] = {"n": len(sel),
                         "false_evidence_rate": round(sum(1 for r in sel if r["returned"] > 0) / len(sel), 3)}
            continue
        entry = {"n": len(sel)}
        for k in KS:
            entry[f"hit@{k}"] = round(sum(1 for r in sel if r["rank"] and r["rank"] <= k) / len(sel), 3)
        entry["mrr"] = round(sum(1 / r["rank"] for r in sel if r["rank"]) / len(sel), 3)
        entry["miss"] = round(sum(1 for r in sel if not r["rank"]) / len(sel), 3)
        out[kind] = entry
    return out


def show(report: dict) -> None:
    print(f"\n=== {report['label']}  ({report['when']}, embeddings={report['embeddings']}, final_k={report['final_k']})")
    print("chunks per brand:", {b: f"{s['chunks']} chunks, avg {s['avg_chars']} chars, {s['tiny_chunks_under_60']} tiny" for b, s in report["chunk_stats"].items()})
    print(f"\n{'group':16} {'n':>3} {'hit@1':>7} {'hit@3':>7} {'hit@4':>7} {'mrr':>6} {'miss':>6}")
    for name, s in report["summary"].items():
        if name == "unanswerable":
            print(f"{name:16} {s['n']:>3}   false evidence returned on {s['false_evidence_rate']*100:.0f}% of questions")
        else:
            print(f"{name:16} {s['n']:>3} {s['hit@1']:>7.2f} {s['hit@3']:>7.2f} {s['hit@4']:>7.2f} {s['mrr']:>6.2f} {s['miss']:>6.2f}")
    bad = [r for r in report["rows"] if r["kind"] != "unanswerable" and not r["rank"]]
    if bad:
        print("\nMISSES (gold clause not in returned chunks):")
        for r in bad:
            got = f"top1 = {r['top1']!r}" if r["returned"] else "nothing returned"
            print(f"  {r['id']:9} {r['q'][:60]:60} -> {got[:90]}")


def compare(a: str, b: str) -> None:
    ra = json.loads((OUT_DIR / f"{a}.json").read_text(encoding="utf-8"))
    rb = json.loads((OUT_DIR / f"{b}.json").read_text(encoding="utf-8"))
    print(f"\n=== {a}  ->  {b}")
    print(f"{'group':16} {'metric':>10} {a:>12} {b:>12} {'change':>9}")
    for name in rb["summary"]:
        for metric, val in rb["summary"][name].items():
            if metric == "n":
                continue
            old = ra["summary"].get(name, {}).get(metric)
            if old is None:
                continue
            delta = val - old
            good_up = metric not in ("miss", "false_evidence_rate")
            mark = "" if abs(delta) < 1e-9 else ("  better" if (delta > 0) == good_up else "  WORSE")
            print(f"{name:16} {metric:>10} {old:>12.2f} {val:>12.2f} {delta:>+9.2f}{mark}")


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--label", default="run")
    p.add_argument("--embeddings", default="none", choices=["none", "openai"])
    p.add_argument("--final-k", type=int, default=4)
    p.add_argument("--compare", nargs=2, metavar=("OLD", "NEW"))
    args = p.parse_args()
    if args.compare:
        compare(*args.compare)
        return 0
    report = run(args.label, args.embeddings, args.final_k)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / f"{args.label}.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    show(report)
    print(f"\nsaved: artifacts/knowledge-eval/{args.label}.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
