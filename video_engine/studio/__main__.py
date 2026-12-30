"""python -m studio <প্রকল্প> <টুল> ['{json}' | @file.json]      python -m studio <প্রকল্প> agent "গল্পের অনুরোধ" """
import sys, json
from . import tools, agent
from .project import Project

def main(argv):
    if len(argv) < 2:
        print(__doc__, "\n".join(s for _, s in tools.TOOLS.values()), sep="\n")
        return 2
    project, name, rest = Project(argv[0]), argv[1], argv[2:]
    if name == "agent":
        print(json.dumps(agent.run(project, " ".join(rest)), ensure_ascii=False))
        return 0
    text = rest[0] if rest else "{}"
    if text.startswith("@"):
        with open(text[1:], encoding="utf-8") as f:
            text = f.read()
    result = tools.call(project, name, json.loads(text))
    print(json.dumps(result, ensure_ascii=False, indent=1))
    return 1 if isinstance(result, dict) and result.get("ok") is False else 0

sys.exit(main(sys.argv[1:]))
