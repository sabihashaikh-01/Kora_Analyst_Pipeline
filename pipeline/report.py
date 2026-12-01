"""Stage 7 - Report: Jinja2 -> self-contained HTML (interactive) and optional PDF (static)."""
import base64
import html
import re
from datetime import datetime
from pathlib import Path
from jinja2 import Environment, FileSystemLoader, select_autoescape

TEMPLATE_DIR = Path(__file__).resolve().parent.parent / "templates"


def md_to_html(md: str) -> str:
    out, in_list = [], False
    for line in md.splitlines():
        line = html.escape(line.rstrip())
        line = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", line)
        line = re.sub(r"`(.+?)`", r"<code>\1</code>", line)
        if re.match(r"^\s*[-*] ", line):
            if not in_list:
                out.append("<ul>")
                in_list = True
            out.append("<li>" + re.sub(r"^\s*[-*] ", "", line) + "</li>")
            continue
        if in_list:
            out.append("</ul>")
            in_list = False
        m = re.match(r"^(#{1,4})\s+(.*)", line)
        if m:
            lvl = min(len(m.group(1)) + 1, 4)
            out.append(f"<h{lvl}>{m.group(2)}</h{lvl}>")
        elif line.strip():
            out.append(f"<p>{line}</p>")
    if in_list:
        out.append("</ul>")
    return "\n".join(out)


def _df_html(df, max_rows=15):
    return df.head(max_rows).to_html(index=False, border=0, classes="tbl", na_rep="")


def render_report(res: dict, static: bool = False, title: str = "Kora · Analyst Pipeline Report") -> str:
    info, before = res["clean_info"], res["before"]
    charts = []
    for i, c in enumerate(res["charts"]):
        item = {"title": c["title"], "reason": c["reason"], "html": None, "img": None}
        if static:
            png = c["fig"].to_image(format="png", scale=2, width=900, height=420)
            item["img"] = "data:image/png;base64," + base64.b64encode(png).decode()
        else:
            item["html"] = c["fig"].to_html(full_html=False, include_plotlyjs="cdn" if i == 0 else False,
                                            config={"displaylogo": False})
        charts.append(item)

    kpis = [
        {"label": "Rows (clean)", "value": f"{info['rows_after']:,}"},
        {"label": "Columns", "value": info["cols_after"]},
        {"label": "Duplicates removed", "value": info.get("duplicates_removed", 0)},
        {"label": "Missing cells (before → after)", "value": f"{info['missing_before']:,} → {info['missing_after']:,}"},
        {"label": "Charts selected", "value": len(charts)},
    ]
    outliers = [{"column": c, **v} for c, v in info["outliers"].items()]
    env = Environment(loader=FileSystemLoader(str(TEMPLATE_DIR)), autoescape=select_autoescape(["html"]))
    return env.get_template("report.html").render(
        title=title, generated=datetime.now().strftime("%Y-%m-%d %H:%M"), kpis=kpis,
        insights_html=md_to_html(res["insights"]), engine=res["engine"], log=info["log"],
        profile_html=_df_html(res["profile"], 60), charts=charts, outliers=outliers,
        aggregates=[(t, _df_html(d, 12)) for t, d in res.get("aggregates", {}).items()],
        features=res.get("features", []), before=before, static=static,
        money_cols=res["analysis"].get("money_cols", []))


def render_pdf(res: dict):
    """Needs `weasyprint` + `kaleido`. Returns (pdf_bytes | None, error | None)."""
    try:
        from weasyprint import HTML
        html_str = render_report(res, static=True)
        return HTML(string=html_str).write_pdf(), None
    except ImportError as e:
        return None, f"PDF export needs optional packages: pip install weasyprint kaleido ({e.name})"
    except Exception as e:
        return None, f"PDF export failed: {e}"
