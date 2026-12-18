"""Hep açık Python oturumu (çocuk süreç). Değişkenler adımlar arasında durur.

Protokol (satır satır, base64):
  gelen:  R <no> <kod>        çalıştır
          A <json>            programdan istenen bir şeyin yanıtı
  giden:  O <no> <satır>      çıktı satırı
          C <no> <json>       programdan istek (onay, gizli bilgi, soru)
          E <no> ok|hata      adım bitti
"""
import ast
import base64
import io
import json
import os
import sys
import traceback

wire = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", write_through=True)
inbox = io.TextIOWrapper(sys.stdin.buffer, encoding="utf-8")
hidden: set[str] = set()


def b64(text: str) -> str:
    return base64.b64encode(text.encode("utf-8", "replace")).decode()


class Lines(io.TextIOBase):
    number = "0"
    rest = ""

    def writable(self):
        return True

    def write(self, text):
        self.rest += str(text)
        while "\n" in self.rest:
            line, self.rest = self.rest.split("\n", 1)
            self.send(line)
        return len(text)

    def send(self, line):
        for value in hidden:
            if value:
                line = line.replace(value, "••••")
        wire.write(f"O {self.number} {b64(line)}\n")

    def finish(self):
        if self.rest:
            self.send(self.rest)
            self.rest = ""

    def isatty(self):
        return False

    @property
    def encoding(self):
        return "utf-8"


out = Lines()
sys.stdout = sys.stderr = out
sys.stdin = io.StringIO("")


def program(kind: str, **data):
    """Ana programdan bir şey ister ve yanıtını bekler (onay kartı, gizli kutu, soru)."""
    out.finish()
    wire.write(f"C {out.number} {b64(json.dumps({'tur': kind, **data}, ensure_ascii=False, default=str))}\n")
    line = inbox.readline()
    if not line.startswith("A "):
        raise RuntimeError("program yanıt vermedi")
    answer = json.loads(base64.b64decode(line[2:]).decode("utf-8"))
    if answer.get("hata"):
        raise RuntimeError(answer["hata"])
    value = answer.get("sonuc")
    if kind == "gizli" and isinstance(value, str):
        hidden.add(value)
    return value


here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(here))
os.environ.setdefault("PYTHONIOENCODING", "utf-8")
space = {"__name__": "__main__"}
try:
    from skycomet import sky as _sky

    _sky._bind(program)
    space["sky"] = _sky
except Exception as error:  # noqa: BLE001
    print(f"[sky yüklenemedi: {error}]")


def run(code: str) -> bool:
    tree = ast.parse(code, "<skycomet>", "exec")
    tail = None
    if tree.body and isinstance(tree.body[-1], ast.Expr):
        tail = ast.Expression(tree.body.pop().value)
    exec(compile(tree, "<skycomet>", "exec"), space)
    if tail is not None:
        value = eval(compile(tail, "<skycomet>", "eval"), space)
        if value is not None:
            print(repr(value) if not isinstance(value, str) else value)
    return True


for raw in inbox:
    if not raw.startswith("R "):
        continue
    _, number, payload = raw.strip().split(" ", 2)
    out.number = number
    ok = True
    try:
        run(base64.b64decode(payload).decode("utf-8"))
    except SystemExit:
        pass
    except KeyboardInterrupt:
        ok = False
        print("Durduruldu.")
    except BaseException:  # noqa: BLE001
        ok = False
        lines = traceback.format_exc().splitlines()
        # Kendi çerçevelerimizi göstermeyelim: yalnız kullanıcının kodu.
        keep = [ln for ln in lines if "kernel_child.py" not in ln]
        print("\n".join(keep[-25:]))
    out.finish()
    wire.write(f"E {number} {'ok' if ok else 'hata'}\n")
