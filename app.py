from pathlib import Path

from view import LOGO, workspace
import streamlit as st

from analyzer import analyze
from cycle_preview import cycle_previews
from test_evidence import evidence

st.set_page_config(page_title="Python 의존성 지도", layout="wide")
demo_path = Path(__file__).with_name("evacuation_sample")
st.markdown("""<style>
.stApp, [data-testid=stMain], [data-testid=stHeader]{background:#11151e;color:#ecf0f8}
[data-testid=stMainBlockContainer]{max-width:1560px;padding:1.2rem clamp(.75rem,3vw,2.5rem) 2rem}
[data-testid=stHeader]{display:none}
[data-testid=stRadio] {padding:.65rem 1rem;border:1px solid #38404f;border-radius:12px;background:#191f2a}
[data-testid=stRadio] label p,[data-testid=stWidgetLabel] p{color:#e4e8f3}
[data-testid=stRadio] [role=radiogroup]{gap:.4rem 1.2rem}
[data-testid=stRadio] [role=radiogroup] label:has(input:checked) p{color:#cec5ff;font-weight:700}
[data-testid=stFileUploaderDropzone],[data-testid=stDownloadButton] button{background:#222a39;color:#f4f4fc;border:1px solid #505c72}
[data-testid=stFileUploaderDropzone] button{color:#161c25}
[data-testid=stMarkdownContainer] p{line-height:1.45}
.appbrand{display:flex;align-items:center;gap:11px}.appbrand h1{padding:0;font-size:clamp(25px,2.3vw,34px);letter-spacing:-.035em;font-weight:680;color:#f2f2fa}.appbrand>svg{display:block;flex:0 0 40px;width:40px;height:40px}
[data-testid=stRadio]{padding:4px;border-radius:9px;width:fit-content}
[data-testid=stRadio] [role=radiogroup]{gap:3px}
[data-testid=stRadio] [role=radiogroup]>label{padding:5px 10px;margin:0;border-radius:6px;position:relative}
[data-testid=stRadio] [role=radiogroup]>label>div:first-child{position:absolute;width:1px;height:1px;opacity:0}
[data-testid=stRadio] [role=radiogroup]>label:has(input:checked){background:#39354f;box-shadow:inset 0 0 0 1px #716990}
[data-testid=stRadio] [role=radiogroup]>label:focus-within{outline:2px solid #b5a4ff}
[data-testid=stRadio] [role=radiogroup]>label:hover{background:#303546}
[data-testid=stMainBlockContainer] [data-testid=stVerticalBlock]{gap:.72rem}
</style>""",unsafe_allow_html=True)
st.markdown(f'<div class="appbrand">{LOGO}<h1>Python 의존성 지도</h1></div>', unsafe_allow_html=True)
options = (["대피 프로젝트"] if demo_path.is_dir() else []) + ["순환 예제", "수정 예제", "파일 선택", "패키지 폴더"]
mode = st.radio("분석 대상", options, horizontal=True, label_visibility="collapsed")
if mode == "대피 프로젝트":
    files = {p.name:p.read_bytes() for p in Path(demo_path).glob("*.py")}
elif mode.endswith("예제"):
    files = {p.name: p.read_bytes() for p in Path(__file__).with_name("example").glob("*.py")}
    if mode == "수정 예제":
        files["stats.py"] = files["stats.py"].replace(b"from report import render\n", b"")
else:
    folder = mode == "패키지 폴더"
    uploads = st.file_uploader("Python import 경로의 기준 폴더 또는 같은 폴더의 파일을 선택하세요.",
                               type=["py"], accept_multiple_files="directory" if folder else True)
    if not uploads:
        st.stop()
    if len(uploads) > 100 or sum(f.size for f in uploads) > 5_000_000:
        st.error("한 번에 100개 파일, 합계 5 MB까지 분석할 수 있습니다.")
        st.stop()
    paths = [Path(f.name) for f in uploads]
    if folder and all(len(p.parts) > 1 for p in paths) and len({p.parts[0] for p in paths}) == 1:
        root_init = any(len(p.parts) == 2 and p.name == "__init__.py" for p in paths)
        if not root_init:
            paths = [Path(*p.parts[1:]) for p in paths]
    files = {p.as_posix(): f.getvalue() for p, f in zip(paths, uploads)}
    if len(files) != len(uploads):
        st.error("같은 이름의 파일은 패키지 폴더로 입력하세요.")
        st.stop()
try:
    graph, groups = analyze(files)
except ValueError as exc:
    st.error(str(exc))
    st.stop()
if not graph:
    st.info("Python 파일을 선택하세요.")
    st.stop()
tests = {}
report = None
if mode == "대피 프로젝트":
    report = Path(__file__).with_name("evacuation-coverage.json").read_bytes()
elif mode in {"파일 선택", "패키지 폴더"}:
    upload = st.file_uploader("테스트 실행 기록 JSON (선택)", type=["json"])
    if upload and upload.size <= 5_000_000:
        report = upload.getvalue()
    elif upload:
        st.warning("실행 기록은 5 MB까지 읽을 수 있습니다.")
if report is not None:
    try:
        tests = evidence(files, report)
        if not tests:
            st.warning("실행 기록과 일치하는 소스가 없습니다. 수정 전 소스와 그 버전의 실행 기록을 함께 선택하세요.")
    except (ValueError, RecursionError) as exc:
        st.warning(f"실행 기록을 읽지 못했습니다. {exc}")
html = workspace(graph, groups, mode, "simulate.py" if mode == "대피 프로젝트" else None, tests=tests, previews=cycle_previews(files, graph, groups),
                 test_line=123 if mode == "대피 프로젝트" and "simulate.py" in tests else None)
st.iframe(html, height="content", alt="Python 파일 의존성 탐색기")
st.download_button("분석 화면 저장 (.html)", html, file_name="python-map.html", mime="text/html")
