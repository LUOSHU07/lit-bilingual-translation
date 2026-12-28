"""技能自检：用固定样例验收脚本行为，改脚本后先跑它。

用法: python selftest.py

检查项：
 1. 主题判定：4 份样例分别判为 ml / clinical / general / general
 2. 清单核对：英文题注（**Figure 1:**）与中文题注（**图 1（Figure 1）：**）都能数到
 3. 交叉引用：无悬挂编号；有题注但正文未引用要被指出
 4. 数字闸门：正常稿退出 0；人为改掉一个数字后退出 1
 5. 单线公式段与含 $ 段落被跳过而不报错

全部通过返回 0，任一失败返回 1。
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))

# Windows GBK 控制台下，含替换字符（U+FFFD）的检查详情会让 print 抛 UnicodeEncodeError，
# 导致自检在默认终端里无法跑完；统一改为 UTF-8 输出并放宽非法字符。
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")
FIX = os.path.join(os.path.dirname(HERE), "assets", "fixtures")

CASES = [
    ("ml_loop.md", "ml"),
    ("clinical_kd.md", "clinical"),
    ("general_econ.md", "general"),
    ("general_figcaption.md", "general"),
]

failures = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"{'PASS' if ok else 'FAIL'}  {name}{('  ' + detail) if detail and not ok else ''}")
    if not ok:
        failures.append(name)


def load(path: str) -> str:
    return open(path, encoding="utf-8").read()


def run(script: str, args: list) -> tuple:
    # 子进程统一按 UTF-8 输出，与下方 encoding="utf-8" 解码对齐；
    # 否则 Windows 默认 GBK 控制台里子进程打印的是 GBK 字节，父进程按 UTF-8 解码会得到乱码，
    # 依赖中文子串的断言（术语编号、复数图/表编号）会误判为失败。
    env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}
    r = subprocess.run([sys.executable, os.path.join(HERE, script)] + args,
                       capture_output=True, text=True, encoding="utf-8", errors="replace",
                       env=env)
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def main() -> int:
    # 1) 主题判定
    sys.path.insert(0, HERE)
    import importlib.util
    spec = importlib.util.spec_from_file_location("bp", os.path.join(HERE, "build_pdf.py"))
    bp = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bp)
    for fn, want in CASES:
        got, scores = bp.detect_theme(load(os.path.join(FIX, fn)))
        check(f"主题判定 {fn} → {want}", got == want, f"实得 {got} {scores}")
    # 模型主题标注优先：md 顶部的 <!-- theme: … --> 要被读到；没有标注返回空串
    check("主题标注读取",
          bp.theme_from_mark("<!-- theme: Clinical -->\n\n## 读懂本文") == "clinical"
          and bp.theme_from_mark("没有标注的正文") == "",
          "theme_from_mark 判定不符合预期")

    # 2) 清单核对：英文题注与中文题注
    tmp = tempfile.mkdtemp()
    try:
        for fn, want_fig, want_tab in [("general_figcaption.md", 7, 2),
                                       ("general_econ.md", 0, 1),
                                       ("ml_loop.md", 1, 0),
                                       ("clinical_kd.md", 1, 1)]:
            out = os.path.join(tmp, "d.md")
            run("paper_digest.py", [os.path.join(FIX, fn), "--out", out])
            text = load(out)
            n_fig = re.search(r"- 图 (\d+) 张", text).group(1)
            n_tab = re.search(r"- 表 (\d+) 张", text).group(1)
            check(f"清单 {fn}: 图 {want_fig} 表 {want_tab}",
                  int(n_fig) == want_fig and int(n_tab) == want_tab,
                  f"实得 图 {n_fig} 表 {n_tab}")
            dangling = re.search(r"找不到图题：(.+)", text).group(1)
            check(f"交叉引用 {fn}: 无悬挂", dangling.strip() == "无", dangling)

        # 2b) 列表式引用（Figures 1 and 2 / Tables 1 and 2）与「视图 View」干扰词
        out = os.path.join(tmp, "d2.md")
        run("paper_digest.py", [os.path.join(FIX, "digest_refs.md"), "--out", out])
        t2 = load(out)
        ok = (re.search(r"- 图 (\d+) 张", t2).group(1) == "2"
              and re.search(r"- 表 (\d+) 张", t2).group(1) == "2"
              and re.search(r"找不到图题：(.+)", t2).group(1).strip() == "无"
              and re.search(r"找不到表题：(.+)", t2).group(1).strip() == "无"
              and re.search(r"有图题但正文从未引用：(.+)", t2).group(1).strip() == "无"
              and re.search(r"有表题但正文从未引用：(.+)", t2).group(1).strip() == "无")
        check("列表引用与干扰词", ok, t2[:200])

        # 2c) 行内公式保护：$…$ 里的下划线不得被 Markdown 当斜体
        html = bp.convert("相似度 $d_{\\mathrm{L2}}^2 = \\lVert f(u)-f(v) \\rVert_2^2$ 见正文。")
        check("行内公式保护", "math-inline" in html and "<em>" not in html, html[:160])

        # 3) 数字闸门：正常稿通过
        for fn, _ in CASES:
            code, _ = run("check_numbers.py", [os.path.join(FIX, fn)])
            check(f"闸门通过 {fn}", code == 0, f"退出码 {code}")

        # 4) 数字闸门：改坏一个数字必须拦下
        bad = os.path.join(tmp, "bad.md")
        src = load(os.path.join(FIX, "clinical_kd.md"))
        open(bad, "w", encoding="utf-8").write(src.replace("25%–30%", "25%–35%"))
        code, out = run("check_numbers.py", [bad])
        check("闸门拦截漏译", code == 1 and "30" in out, f"退出码 {code}")

        # 5) 术语型编号（top-1 / N-1 / GPT-4）不计入数字比对，也不报噪声
        code, out = run("check_numbers.py", [os.path.join(FIX, "noise_terms.md")])
        check("术语编号不报警", code == 0 and "漏译（英文有、中文缺）：0" in out
              and "中文多出数字：0 段" in out, out[:120])

        # 5) 复数图/表编号（Tables 11 and 12 / Figures 1, 2, and 3）两侧对称，不产生假漏译
        code, out = run("check_numbers.py", [os.path.join(FIX, "plural_refs.md")])
        check("复数图/表编号对称", code == 0 and "漏译（英文有、中文缺）：0" in out, out[:120])

        # 6) 公式段跳过不报错
        math_doc = os.path.join(tmp, "math.md")
        open(math_doc, "w", encoding="utf-8").write(
            "The effect is $\\delta = A_{\\text{Roman}} - A_{\\text{Native}}$ with 10,000 iterations.\n\n"
            "> 效应为 $\\delta = A_{\\text{拉丁}} - A_{\\text{母语}}$，共 10,000 次迭代。\n")
        code, _ = run("check_numbers.py", [math_doc])
        check("公式段与千分位处理", code == 0, f"退出码 {code}")

        # 7) 论证框架图：spec -> PNG（含跳序边，验证不报错且有产物）
        spec = os.path.join(tmp, "g.json")
        open(spec, "w", encoding="utf-8").write(json.dumps({
            "title": "测试框架",
            "nodes": [{"label": "问题", "text": "测试问题。"},
                      {"label": "方法", "text": "测试方法。"},
                      {"label": "结论", "text": "测试结论。"}],
            "edges": [[0, 1], [1, 2], [0, 2]],
        }, ensure_ascii=False))
        png = os.path.join(tmp, "g.png")
        code, out = run("guide_diagram.py", [spec, png, "--theme", "ml"])
        check("框架图生成", code == 0 and os.path.isfile(png) and os.path.getsize(png) > 1000,
              f"退出码 {code} {out[:100]}")

        # 8) 裁图题注正则：子图字母式题注（Fig. 9 a. Estimated…）要认，
        #    正文行内引用（Figure 3a shows… / Figure 1A shows…）不认
        spec = importlib.util.spec_from_file_location("cf", os.path.join(HERE, "crop_figure.py"))
        cf = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cf)
        ok = (bool(cf.CAP.match("Fig. 9 a. Estimated Marginal Means of frequency mean"))
              and not cf.CAP.match("Fig. 3a shows the results.")
              and not cf.CAP.match("Figure 1A shows the architecture"))
        check("题注正则（子图字母）", ok, "CAP 判定不符合预期")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    print()
    if failures:
        print(f"失败 {len(failures)} 项：" + "、".join(failures))
        return 1
    print("全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
