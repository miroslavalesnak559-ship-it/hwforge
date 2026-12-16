import hashlib, json, tempfile, unittest, zipfile
from threading import Barrier
from unittest.mock import patch
from forge.engine import Project, ollama
from forge.design import validate, check_mesh, audit

DEMO = dict(
    name="Проверка",
    brief="Учебный проект",
    mode="demo",
    level=300,
    delta=40,
    profile="light",
    direction="low",
    pin=7,
    adc=1,
    width=125,
    height=65,
    fault=True,
)
AI = dict(name="Ночник", brief="Учебная задача", mode="ai", model="local")


class Native(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = tmp.name

    def job(self, c, provider=None):
        p = Project(self.root, c, provider)
        p.run()
        return p

    def test_demo(self):
        p = self.job(DEMO)
        self.assertEqual(p.info["status"], "done", p.info["error"])
        self.assertEqual([len(r["issues"]) for r in p.info["reviews"]], [1, 0])
        with zipfile.ZipFile(p.folder / "project.zip") as z:
            self.assertIsNone(z.testzip())
            self.assertIn(b"LED = 9;", z.read("history/round-1/controller.ino.txt"))
            self.assertIn(b"LED = 7;", z.read("firmware/controller/controller.ino"))
            for line in z.read("SHA256SUMS.txt").decode().splitlines():
                h, k = line.split("  ")
                self.assertEqual(h, hashlib.sha256(z.read(k)).hexdigest())

    def test_profiles(self):
        for i, profile in enumerate(("soil", "light", "temp", "custom")):
            p = self.job(
                dict(
                    DEMO,
                    profile=profile,
                    fault=False,
                    width=70 + i * 35,
                    height=45 + 25 * i,
                )
            )
            self.assertEqual(len(p.info["reviews"]), 1)
            self.assertEqual(p.info["status"], "done")
            self.assertTrue(check_mesh(p.files["mechanical/panel.stl"], p.c))
            p.files["mechanical/panel.stl"] = b"X"
            self.assertEqual(audit(p.c, p.files)[0]["owner"], 3)

    def test_input(self):
        for d in [
            dict(pin=True),
            dict(level=1020),
            dict(adc=6),
            dict(name=" "),
            dict(width=181),
        ]:
            with self.assertRaises(ValueError):
                validate(dict(DEMO, **d))

    def test_parallel(self):
        bar = Barrier(3, timeout=3)

        def provider(model, i, ctx):
            if i in (1, 2, 3):
                self.assertEqual(len(ctx["материалы"]), 1)
                bar.wait()
            if i == 5:
                self.assertEqual(len(ctx["материалы"]), 5)
            return dict(text=str(i), issues=[])

        p = self.job(AI, provider)
        self.assertEqual(p.info["roles"], ["ok"] * 7)

    def test_static_review(self):
        def provider(model, i, ctx):
            text = "документ"
            if i == 2:
                setup = "void setup() {pinMode(7, OUTPUT);}" if ctx["замечания"] else ""
                text = "```cpp\n" + setup + "\nvoid loop(){digitalWrite(7,LOW);}\n```"
            return dict(text=text, issues=[])

        p = self.job(AI, provider)
        self.assertEqual(p.info["status"], "done")
        self.assertEqual([len(r["issues"]) for r in p.info["reviews"]], [1, 0])
        self.assertIn("history/round-1/firmware/source.md", p.files)

    def test_block(self):
        p = self.job(
            AI,
            lambda m, i, c: dict(
                text="текст", issues=[dict(owner=2, message="ошибка")]
            ),
        )
        self.assertEqual(len(p.info["reviews"]), 3)
        self.assertEqual(p.info["status"], "blocked")
        self.assertFalse((p.folder / "project.zip").exists())

    def test_invalid(self):
        for answer in (
            {},
            {"text": "документ"},
            {"text": "документ", "issues": [{"owner": 9, "message": "!"}]},
        ):
            p = self.job(AI, lambda *args: answer)
            self.assertEqual(p.info["status"], "blocked")
            self.assertFalse((p.folder / "project.zip").exists())

    def test_modes(self):
        for mode, model, consent in [
            ("cloud", "a:cloud", False),
            ("ai", "a:cloud", True),
            ("router", "openrouter/free", False),
            ("router", "vendor/paid", True),
        ]:
            with self.assertRaises(ValueError):
                validate(dict(AI, mode=mode, model=model, consent=consent))

    @patch("forge.router.urllib.request.build_opener")
    def test_router(self, opener):
        key = "test-credential"
        opener.return_value.open.return_value.__enter__.return_value.read.return_value = json.dumps(
            {
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(dict(text="документ", issues=[]))
                        }
                    }
                ],
                "usage": {"cost": 0},
                "model": "m/test:free",
            }
        ).encode()
        p = self.job(
            dict(AI, mode="router", model="openrouter/free", consent=True),
            lambda m, i, c: ollama(m, i, c, router_key=key),
        )
        self.assertEqual(p.info["status"], "done")
        self.assertEqual(len(p.info["usage"]), 7)
        for f in p.folder.rglob("*"):
            if f.is_file():
                self.assertNotIn(key.encode(), f.read_bytes())
        for call in opener.return_value.open.call_args_list:
            request = call.args[0]
            data = json.loads(request.data)
            self.assertEqual(
                data["provider"]["max_price"], {"prompt": 0, "completion": 0}
            )
            self.assertNotIn(key.encode(), request.data)

    @patch("forge.engine.http.client.HTTPConnection")
    def test_ollama(self, conn):
        response = conn.return_value.getresponse.return_value
        response.status = 200
        response.read.return_value = json.dumps(
            {"message": {"content": '{"text":"ответ","issues":[]}'}}
        ).encode()
        for mode, model in [("cloud", "a:cloud"), ("ai", "local")]:
            p = self.job(dict(AI, mode=mode, model=model, consent=True), ollama)
            self.assertEqual(p.info["status"], "done")
            self.assertEqual(
                "format" in json.loads(conn.return_value.request.call_args.args[2]),
                mode == "ai",
            )
