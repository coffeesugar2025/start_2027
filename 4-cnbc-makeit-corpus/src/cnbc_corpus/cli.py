import argparse, json
from pathlib import Path
from .config import Settings
from .database import connect, initialize
from .ingest import ingest_directories
from .analyze import analyze
from .reports import export_reports
from .quality import run_checks

def build_parser():
    p=argparse.ArgumentParser(prog="cnbc-corpus",description="CNBC Make It corpus V2 Advanced")
    sub=p.add_subparsers(dest="command",required=True)
    for name in ("ingest","analyze","export","check","run"):
        sp=sub.add_parser(name)
        sp.add_argument("--srt-dir",default="data/srt")
        sp.add_argument("--docx-dir",default="data/docx")
        sp.add_argument("--db-path",default="output/cnbc_v2.sqlite3")
        sp.add_argument("--out-dir",default="output/reports")
        if name=="ingest": sp.add_argument("--force",action="store_true")
    return p

def main(argv=None):
    args=build_parser().parse_args(argv)
    settings=Settings(Path(args.srt_dir),Path(args.docx_dir),Path(args.db_path),Path(args.out_dir))
    settings.ensure_dirs()
    conn=connect(settings.db_path)
    initialize(conn)
    try:
        if args.command in ("ingest","run"):
            result=ingest_directories(conn,settings.srt_dir,settings.docx_dir,getattr(args,"force",False))
            print("INGEST",json.dumps(result,ensure_ascii=False,indent=2))
        if args.command in ("analyze","run"):
            print("ANALYZE",json.dumps(analyze(conn),ensure_ascii=False,indent=2))
        if args.command in ("export","run"):
            print("EXPORT",json.dumps(export_reports(conn,settings.out_dir),ensure_ascii=False,indent=2))
        if args.command in ("check","run"):
            result=run_checks(conn)
            print("CHECK",json.dumps(result,ensure_ascii=False,indent=2))
            if not result["passed"]: raise SystemExit(2)
    finally:
        conn.close()

if __name__=="__main__":
    main()
