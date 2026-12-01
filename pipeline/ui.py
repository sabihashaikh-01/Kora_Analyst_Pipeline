"""UI polish for the Streamlit app: animated hero, live stepper, count-up stat cards.
Pure CSS animations (no JS), muted green/cream palette, respects prefers-reduced-motion."""
from __future__ import annotations
import streamlit as st

CSS = """<style>
:root{--bg:#FAFAF8;--ink:#1A1A1A;--muted:#6B6B66;--line:#E4E1DA;--green:#2F5D50;--green2:#6F9283;--soft:#DDE9E3;--sand:#B08968;--terra:#B5523B;}
@property --n{syntax:'<integer>';initial-value:0;inherits:false;}
#MainMenu,footer,[data-testid="stToolbar"]{visibility:hidden;}
.stApp{background:var(--bg);}
[data-testid="stAppViewContainer"],[data-testid="stHeader"]{background:transparent;}
.stApp::before{content:"";position:fixed;inset:-20%;z-index:0;pointer-events:none;
background:radial-gradient(38% 34% at 14% 18%,rgba(47,93,80,.15),transparent 70%),
radial-gradient(34% 30% at 86% 12%,rgba(176,137,104,.17),transparent 70%),
radial-gradient(40% 38% at 72% 92%,rgba(111,146,131,.15),transparent 70%);
animation:drift 24s ease-in-out infinite alternate;}
@keyframes drift{from{transform:translate3d(0,0,0) scale(1)}to{transform:translate3d(4%,3%,0) scale(1.1)}}
.block-container{position:relative;z-index:1;max-width:1120px;padding-top:2.4rem;padding-bottom:5rem;}
h1,h2,h3,h4{font-weight:600;letter-spacing:-.015em;}
[data-testid="stCaptionContainer"]{color:var(--muted);}
[data-testid="stElementContainer"],.element-container{animation:fadeUp .6s cubic-bezier(.2,.7,.2,1) both;}
@keyframes fadeUp{from{opacity:0;transform:translateY(14px)}to{opacity:1;transform:none}}
.hero{padding:1.2rem 0 1.6rem;}
.eyebrow{display:inline-block;font-size:12px;letter-spacing:.16em;text-transform:uppercase;color:var(--green);
background:var(--soft);padding:4px 12px;border-radius:99px;animation:fadeUp .7s both;}
.brand{font-size:clamp(3.2rem,9vw,5.6rem);line-height:1;margin:.35rem 0 .2rem;font-weight:700;letter-spacing:-.04em;
background:linear-gradient(100deg,#1A1A1A 0%,#2F5D50 30%,#6F9283 50%,#2F5D50 70%,#1A1A1A 100%);background-size:220% auto;
-webkit-background-clip:text;background-clip:text;color:transparent;animation:shine 7s linear infinite,fadeUp .8s both;}
@keyframes shine{to{background-position:220% center}}
.tag{font-size:1.2rem;color:var(--muted);margin:0 0 1.3rem;animation:fadeUp .9s .1s both;}
.tag b{font-weight:500;color:var(--ink);background:linear-gradient(var(--green),var(--green)) no-repeat 0 100%/0 2px;
animation:draw 1.1s .9s ease forwards;padding-bottom:2px;}
@keyframes draw{to{background-size:100% 2px}}
.flow{display:flex;flex-wrap:wrap;gap:8px;align-items:center;}
.flow span{font-size:13px;padding:6px 13px;border-radius:99px;border:1px solid var(--line);background:rgba(255,255,255,.75);
color:var(--muted);animation:glow 9s ease-in-out infinite;animation-delay:calc(var(--i)*1.1s);}
.flow i{color:var(--line);font-style:normal;}
@keyframes glow{0%,14%,100%{color:var(--muted);border-color:var(--line);background:rgba(255,255,255,.75);transform:none}
5%,10%{color:#fff;border-color:var(--green);background:var(--green);transform:translateY(-3px);box-shadow:0 8px 18px -8px rgba(47,93,80,.6)}}
.empty{margin:1.4rem 0;padding:2.2rem;border:1px dashed #CFCBC2;border-radius:16px;background:rgba(255,255,255,.55);text-align:center;color:var(--muted);}
.empty .ico{font-size:34px;display:inline-block;animation:float 3.2s ease-in-out infinite;}
@keyframes float{0%,100%{transform:translateY(0)}50%{transform:translateY(-10px)}}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:14px;margin:.4rem 0 1.2rem;}
.kpi{background:rgba(255,255,255,.72);backdrop-filter:blur(6px);border:1px solid var(--line);border-radius:16px;padding:16px 18px;
animation:fadeUp .7s calc(var(--d)*90ms) cubic-bezier(.2,.7,.2,1) both;transition:transform .25s,box-shadow .25s,border-color .25s;}
.kpi:hover{transform:translateY(-4px);box-shadow:0 14px 30px -16px rgba(47,93,80,.45);border-color:#BBD2C8;}
.kpi .k{font-size:12px;color:var(--muted);letter-spacing:.04em;}
.kpi .num{font-size:2rem;font-weight:700;letter-spacing:-.03em;color:var(--ink);margin:2px 0;}
.kpi .num.count{--to:0;counter-reset:n var(--n);animation:count 1.3s .2s cubic-bezier(.2,.7,.2,1) forwards;}
.kpi .num.count::after{content:counter(n);}
@keyframes count{from{--n:0}to{--n:var(--to)}}
.kpi .sub{font-size:12px;color:var(--green);}
.stepper-wrap{padding:18px 20px;border:1px solid var(--line);border-radius:16px;background:rgba(255,255,255,.75);backdrop-filter:blur(6px);}
.stepper{display:flex;flex-wrap:wrap;gap:8px;}
.chip{padding:6px 14px;border-radius:99px;border:1px solid var(--line);font-size:13px;color:var(--muted);background:#fff;transition:all .3s;}
.chip.done{color:var(--green);border-color:#BBD2C8;background:var(--soft);}
.chip.done::before{content:"✓  ";}
.chip.active{color:#fff;background:var(--green);border-color:var(--green);animation:pulse 1.2s infinite;}
@keyframes pulse{0%{box-shadow:0 0 0 0 rgba(47,93,80,.45)}70%{box-shadow:0 0 0 11px rgba(47,93,80,0)}100%{box-shadow:0 0 0 0 rgba(47,93,80,0)}}
.track{height:4px;border-radius:99px;background:var(--line);margin:14px 0 8px;overflow:hidden;}
.fill{height:100%;border-radius:99px;transition:width .4s ease;
background:linear-gradient(90deg,var(--green),var(--green2),var(--green));background-size:200% 100%;animation:slide 1.4s linear infinite;}
@keyframes slide{to{background-position:-200% 0}}
.msg{font-size:13px;color:var(--muted);}
.stButton>button,.stDownloadButton>button{border-radius:10px;border:1px solid #D9D6CF;background:rgba(255,255,255,.8);color:var(--ink);
box-shadow:none;transition:transform .2s,box-shadow .2s,border-color .2s,color .2s;}
.stButton>button:hover,.stDownloadButton>button:hover{transform:translateY(-2px);border-color:var(--green);color:var(--green);box-shadow:0 10px 20px -12px rgba(47,93,80,.55);}
.stButton>button:active{transform:translateY(0);}
.stTabs [data-baseweb="tab-list"]{gap:1.6rem;border-bottom:1px solid var(--line);}
.stTabs [data-baseweb="tab"]{padding:.55rem 0;background:transparent;transition:color .2s;}
.stTabs [data-baseweb="tab"]:hover{color:var(--green);}
.stTabs [data-baseweb="tab-highlight"]{background:var(--green);height:2px;}
.stTabs [data-baseweb="tab-panel"]{animation:fadeUp .5s both;}
[data-testid="stPlotlyChart"]{background:rgba(255,255,255,.7);border:1px solid var(--line);border-radius:16px;padding:8px;
transition:box-shadow .3s,transform .3s;animation:pop .7s cubic-bezier(.2,.7,.2,1) both;}
[data-testid="stPlotlyChart"]:hover{box-shadow:0 18px 36px -22px rgba(47,93,80,.5);transform:translateY(-2px);}
@keyframes pop{from{opacity:0;transform:scale(.97) translateY(10px)}to{opacity:1;transform:none}}
[data-testid="stDataFrame"]{border:1px solid var(--line);border-radius:12px;overflow:hidden;}
[data-testid="stFileUploaderDropzone"]{background:rgba(255,255,255,.6);border:1.5px dashed #CFCBC2;border-radius:16px;transition:all .3s;animation:breathe 4s ease-in-out infinite;}
[data-testid="stFileUploaderDropzone"]:hover{border-color:var(--green);background:var(--soft);}
@keyframes breathe{0%,100%{box-shadow:0 0 0 0 rgba(47,93,80,0)}50%{box-shadow:0 0 0 8px rgba(47,93,80,.07)}}
[data-testid="stChatMessage"]{border:1px solid var(--line);border-radius:14px;background:rgba(255,255,255,.7);animation:slideIn .45s both;}
@keyframes slideIn{from{opacity:0;transform:translateX(-12px)}to{opacity:1;transform:none}}
[data-testid="stSidebar"]{border-right:1px solid var(--line);}
hr{border-color:var(--line);}
@media (prefers-reduced-motion:reduce){*,*::before{animation-duration:.01ms!important;animation-iteration-count:1!important;transition-duration:.01ms!important;}}
</style>"""

FLOW = ["Upload", "Clean", "ETL", "Analyze", "Chart", "Report", "Chat"]
STEPS = ["Profile", "Clean", "ETL", "Analyze", "Charts", "Insights"]


def inject_css():
    st.markdown(CSS, unsafe_allow_html=True)


def hero():
    chips = '<i>&rarr;</i>'.join(f'<span style="--i:{i}">{s}</span>' for i, s in enumerate(FLOW))
    st.markdown(
        '<div class="hero"><div class="eyebrow">Analyst Pipeline</div><h1 class="brand">Kora</h1>'
        '<p class="tag">Messy data in. <b>Clear answers out.</b></p>'
        f'<div class="flow">{chips}</div></div>', unsafe_allow_html=True)


def empty_state():
    st.markdown('<div class="empty"><div class="ico">&#9674;</div><p>Drop a file above, or try the sample dataset '
                'to watch the pipeline work.</p></div>', unsafe_allow_html=True)


def stepper(p: float, msg: str = "") -> str:
    idx = 0 if p < .2 else 1 if p < .4 else 2 if p < .55 else 3 if p < .7 else 4 if p < .88 else 5
    if p >= 1:
        idx = len(STEPS)
    chips = []
    for i, s in enumerate(STEPS):
        state = "done" if i < idx else ("active" if i == idx else "")
        chips.append(f'<span class="chip {state}">{s}</span>')
    return ('<div class="stepper-wrap"><div class="stepper">' + "".join(chips) + '</div>'
            f'<div class="track"><div class="fill" style="width:{int(p * 100)}%"></div></div>'
            f'<div class="msg">{msg}</div></div>')


def kpis(items):
    """items: list of (label, value, sub). Integers < 10,000 count up; others show as given."""
    cards = []
    for i, (label, value, sub) in enumerate(items):
        if isinstance(value, int) and 0 <= value < 10000:
            num = f'<div class="num count" style="--to:{value}"></div>'
        else:
            shown = f"{value:,}" if isinstance(value, int) else value
            num = f'<div class="num">{shown}</div>'
        cards.append(f'<div class="kpi" style="--d:{i}"><div class="k">{label}</div>{num}<div class="sub">{sub}</div></div>')
    st.markdown('<div class="kpis">' + "".join(cards) + '</div>', unsafe_allow_html=True)
