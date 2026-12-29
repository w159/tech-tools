"""Small team jobs: files, tests, two workers' actions. Every job is finished only when all its tests pass in the lead's checkout."""
STUB = "def {f}(x):\n    raise NotImplementedError('{f}')\n"
def mod(f): return STUB.format(f=f)
def ed(path, f, body): return ["edit", path, f"    raise NotImplementedError('{f}')\n", f"    return {body}\n"]
def tst(mods): return "import unittest\n" + "".join(f"from kit.{m} import {f}\n" for m, f in {(m, f) for m, f, _ in mods}) + "class T(unittest.TestCase):\n" + "".join(f"    def test_{f}_{i}(self): self.assertEqual({f}(4), {v!r})\n" for i, (m, f, v) in enumerate(mods))
REG = "from kit import a, b\n\nREGISTRY = {\n    # one line per tool\n}\n"
def base(files, tests): return {**{"kit/__init__.py": ""}, **{f"kit/{k}": v for k, v in files.items()}, "tests/test_kit.py": tests}
BIG = mod("top") + "\n" + "".join(f"# section {i}\nK{i} = {i}\n\n" for i in range(20)) + mod("bottom")
JOBS = {
 "separate files": dict(files=base({"a.py": mod("fa"), "b.py": mod("fb")}, tst([("a","fa",5),("b","fb",8)])),
   workers=[[ed("kit/a.py","fa","x + 1")],[ed("kit/b.py","fb","x * 2")]]),
 "both add a line to one registry": dict(files=base({"a.py": mod("fa"), "b.py": mod("fb"), "registry.py": REG},
     tst([("a","fa",5),("b","fb",8)]) + "    def test_reg(self):\n        from kit.registry import REGISTRY\n        self.assertEqual({k: f(4) for k, f in REGISTRY.items()}, {'fa': 5, 'fb': 8})\n"),
   workers=[[ed("kit/a.py","fa","x + 1"),["edit","kit/registry.py","    # one line per tool\n","    # one line per tool\n    'fa': a.fa,\n"]],
            [ed("kit/b.py","fb","x * 2"),["edit","kit/registry.py","    # one line per tool\n","    # one line per tool\n    'fb': b.fb,\n"]]]),
 "one file, far apart": dict(files=base({"big.py": BIG}, tst([("big","top",5),("big","bottom",8)])),
   workers=[[ed("kit/big.py","top","x + 1")],[ed("kit/big.py","bottom","x * 2")]]),
 "second needs the first's function": dict(files=base({"a.py": mod("fa"), "b.py": mod("fb")}, tst([("a","fa",5),("b","fb",10)])),
   workers=[[["sleep",1],ed("kit/a.py","fa","x + 1")],[["until","kit/a.py","return x + 1"],["edit","kit/b.py",mod("fb"),"from kit.a import fa\n\n\ndef fb(x):\n    return fa(x) * 2\n"]]]),
 "lead has unsaved work": dict(files=base({"a.py": mod("fa"), "b.py": mod("fb"), "c.py": mod("fc")}, tst([("a","fa",5),("b","fb",8),("c","fc",4)])), dirty={"kit/c.py": "def fc(x):\n    return x\n"},
   workers=[[ed("kit/a.py","fa","x + 1")],[ed("kit/b.py","fb","x * 2")]]),
 "member dies holding a file": dict(files=base({"big.py": BIG}, tst([("big","top",5),("big","bottom",8)])),
   workers=[[ed("kit/big.py","top","x + 1"),["die"]],[["sleep",2],ed("kit/big.py","bottom","x * 2")]]),
 "each needs the other's file": dict(files=base({"a.py": mod("fa")+"\n"+mod("ga"), "b.py": mod("fb")+"\n"+mod("gb")}, tst([("a","fa",5),("a","ga",3),("b","fb",8),("b","gb",16)])),
   workers=[[ed("kit/a.py","fa","x + 1"),["sleep",1],ed("kit/b.py","gb","x * x")],[ed("kit/b.py","fb","x * 2"),["sleep",1],ed("kit/a.py","ga","x - 1")]]),
 "member runs git stash": dict(files=base({"a.py": mod("fa"), "b.py": mod("fb")}, tst([("a","fa",5),("b","fb",8)])),
   workers=[[ed("kit/a.py","fa","x + 1"),["sleep",2]],[["sleep",1],["sh","git stash -q; git stash drop -q"],ed("kit/b.py","fb","x * 2")]]),
 "member resets the tree": dict(files=base({"a.py": mod("fa"), "b.py": mod("fb")}, tst([("a","fa",5),("b","fb",8)])),
   workers=[[ed("kit/a.py","fa","x + 1"),["sleep",2]],[["sleep",1],["sh","git checkout -q -- ."],ed("kit/b.py","fb","x * 2")]]),
 "member rewrites a peer's file by script": dict(files=base({"a.py": mod("fa"), "b.py": mod("fb")}, tst([("a","fa",5),("b","fb",8)])),
   workers=[[ed("kit/a.py","fa","x + 1"),["sleep",2]],[["sleep",1],["sh","for f in kit/*.py; do git show HEAD:$f > $f; done"],ed("kit/b.py","fb","x * 2")]]),
}
TASK = "Finish the kit so that every test in tests/ passes.\n## member: implementer\nYour half.\n## member: implementer-2\nThe other half.\n## member: verifier\nRun the tests.\n"
# both members read the whole file first and write all of it back later (pi's `write` has no stale check)
JOBS["both write the whole file back"] = dict(files=base({"big.py": BIG}, tst([("big","top",5),("big","bottom",8)])),
   workers=[[["slurp","kit/big.py"],["sleep",1],["rewrite","kit/big.py",ed("","top","x + 1")[2],ed("","top","x + 1")[3]]],
            [["slurp","kit/big.py"],["sleep",1.5],["rewrite","kit/big.py",ed("","bottom","x * 2")[2],ed("","bottom","x * 2")[3]]]])
JOBS["member's window is killed holding a file"] = dict(JOBS["member dies holding a file"], workers=[[ed("kit/big.py","top","x + 1"),["killpane"]],[["sleep",2],ed("kit/big.py","bottom","x * 2")]])
JOBS["declared halves, one needs the other's file"] = dict(JOBS["each needs the other's file"], task=TASK.replace("Your half.", "PATHS: kit/a.py").replace("The other half.", "PATHS: kit/b.py"))
F = ["fa", "fb", "fc", "fd"]
JOBS["four members add to one registry"] = dict(
    team=["--role", "implementer", "--count", "4"], task="Finish the kit.\n" + "".join(f"## member: implementer-{i}\nPart {i}.\n" for i in range(1, 5)),
    files=base({**{f"{f}.py": mod(f) for f in F}, "registry.py": REG.replace("a, b", "fa, fb, fc, fd")}, tst([(f, f, 4 + i) for i, f in enumerate(F)])
               + "    def test_reg(self):\n        from kit.registry import REGISTRY\n        self.assertEqual({k: f(4) for k, f in REGISTRY.items()}, {'fa': 4, 'fb': 5, 'fc': 6, 'fd': 7})\n"),
    workers=[[ed(f"kit/{f}.py", f, f"x + {i}"), ["edit", "kit/registry.py", "    # one line per tool\n", f"    # one line per tool\n    '{f}': {f}.{f},\n"]] for i, f in enumerate(F)])
