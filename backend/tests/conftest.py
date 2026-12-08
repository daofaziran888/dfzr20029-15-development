"""测试隔离：在导入 app 之前把数据库指向临时目录，避免污染运行库。"""
import os
import tempfile

_TMP = tempfile.mkdtemp(prefix="workbench-test-")
os.environ.setdefault("WORKBENCH_DB", os.path.join(_TMP, "workbench.sqlite3"))
os.environ.setdefault("TRIAGE_DB", os.path.join(_TMP, "triage.sqlite3"))
