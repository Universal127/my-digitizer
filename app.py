
import base64
import csv
import io
from html import escape
from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st
from PIL import Image, ImageDraw
from streamlit_image_coordinates import streamlit_image_coordinates

st.set_page_config(page_title="Plot Digitizer", layout="wide")


# ---------------- background image ----------------
@st.cache_data
def _bg_b64():
    p = Path(__file__).parent / "sand_background.jpg"
    if not p.exists():
        return None
    return base64.b64encode(p.read_bytes()).decode()


def _bg_css():
    b64 = _bg_b64()
    if b64 is None:
        st.warning(
            "sand_background.jpg not found. Put it in the same folder as app.py: "
            f"{Path(__file__).parent}"
        )
        return ""
    return f"""
    <style>
    .stApp {{
        background:
            linear-gradient(rgba(0,0,0,0.25), rgba(0,0,0,0.25)),
            url("data:image/jpeg;base64,{b64}") center / cover fixed no-repeat !important;
    }}
    </style>
    """


# ---------------- styling ----------------
st.markdown(
    """
<style>
@import url('https://fonts.googleapis.com/css2?family=Pinyon+Script&display=swap');

/* fallback background (the sand photo is applied right after this block) */
.stApp { background: #1a1018 !important; }
header[data-testid="stHeader"] { background: transparent; }

/* Times New Roman everywhere */
.stApp, .stApp p, .stApp label, .stApp li, .stApp h1, .stApp h2, .stApp h3,
.stApp h4, .stApp input, .stApp textarea, .stApp button,
[data-testid="stCaptionContainer"] {
    font-family: 'Times New Roman', Times, serif !important;
}

/* light text so everything reads on the dark photo */
.stApp p, .stApp label, .stApp li,
[data-testid="stCaptionContainer"],
[data-testid="stWidgetLabel"] p {
    color: #f3e6d0 !important;
}

/* semi-transparent dark sidebar */
section[data-testid="stSidebar"] {
    background: rgba(20, 10, 20, 0.55) !important;
}

/* cursive headings */
.stApp h2, .stApp h3 {
    font-family: 'Pinyon Script', cursive !important;
    font-weight: 400 !important;
    color: #ffffff !important;
}
.stApp h2 { font-size: 2.1rem !important; }
.stApp h3 { font-size: 1.7rem !important; }

/* title block */
.hero { text-align: center; padding: 1.2rem 0 0.6rem 0; }
.hero-title {
    font-family: 'Pinyon Script', cursive;
    font-size: 4.6rem; line-height: 1.1; color: #ffffff;
    text-shadow: 0 2px 14px rgba(0,0,0,0.6);
}
.hero-sub {
    font-family: 'Times New Roman', Times, serif;
    font-style: italic; letter-spacing: 3px; text-transform: uppercase;
    font-size: 0.95rem; color: #e8d9c4; margin-top: 0.2rem;
}
.hero-line {
    width: 220px; height: 1px; margin: 1rem auto 0;
    background: linear-gradient(90deg, transparent, #ffffff, transparent);
}

/* brown buttons with sand text */
button[data-testid="stBaseButton-secondary"] {
    background: #5a3d28 !important; border: 1px solid #3a2a1c !important;
    border-radius: 3px !important;
}
button[data-testid="stBaseButton-secondary"] p { color: #f3e6d0 !important; }
button[data-testid="stBaseButton-secondary"]:hover { background: #7a5638 !important; }

/* instruction boxes */
.note {
    background: rgba(255,255,255,0.08); border-left: 3px solid #c9a27a;
    border-radius: 3px; padding: 0.8rem 1.1rem; margin: 0.4rem 0 0.8rem 0;
    font-size: 1.1rem; color: #f3e6d0;
}
</style>
<div class="hero">
  <div class="hero-title">Plot Digitizer</div>
  <div class="hero-sub">turn any graph image into data</div>
  <div class="hero-line"></div>
</div>
""",
    unsafe_allow_html=True,
)
st.markdown(_bg_css(), unsafe_allow_html=True)


def note(text):
    st.markdown(f'<div class="note">{escape(text)}</div>', unsafe_allow_html=True)


DISPLAY_WIDTH = 760
COLORS = ["#e67e22", "#9b59b6", "#16a085", "#f1c40f", "#e84393", "#2c3e50"]
ss = st.session_state


# ---------------- state ----------------
def reset_view():
    ss.zoom = 1.0
    ss.pan_x = 50
    ss.pan_y = 50


def reset_all():
    ss.cal = []
    ss.last_click = None
    ss.datasets = [{"id": ss.next_id, "name": "Dataset 1", "points": []}]
    ss.active_id = ss.next_id
    ss.next_id += 1


ss.setdefault("cal", [])
ss.setdefault("last_click", None)
ss.setdefault("next_id", 2)
ss.setdefault("datasets", [{"id": 1, "name": "Dataset 1", "points": []}])
ss.setdefault("active_id", 1)
ss.setdefault("zoom", 1.0)
ss.setdefault("pan_x", 50)
ss.setdefault("pan_y", 50)


def get_active():
    return next(d for d in ss.datasets if d["id"] == ss.active_id)


def color_of(ds):
    return COLORS[(ds["id"] - 1) % len(COLORS)]


def add_dataset():
    ds = {"id": ss.next_id, "name": f"Dataset {len(ss.datasets) + 1}", "points": []}
    ss.next_id += 1
    ss.datasets.append(ds)
    ss.active_id = ds["id"]


def delete_dataset():
    ss.datasets = [d for d in ss.datasets if d["id"] != ss.active_id]
    if not ss.datasets:
        ss.datasets = [{"id": ss.next_id, "name": "Dataset 1", "points": []}]
        ss.next_id += 1
    ss.active_id = ss.datasets[0]["id"]


def undo_point():
    pts = get_active()["points"]
    if pts:
        pts.pop()


def reset_calibration():
    ss.cal = []


# ---------------- helpers ----------------
def load_image(file):
    im = Image.open(file)
    # Put transparent images on a white background so axes stay visible
    if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
        im = im.convert("RGBA")
        bg = Image.new("RGBA", im.size, (255, 255, 255, 255))
        bg.alpha_composite(im)
        im = bg
    return im.convert("RGB")


def check_axis(v0, v1, scale):
    if v0 == v1:
        return "the two values on an axis must be different"
    if scale == "log" and (v0 <= 0 or v1 <= 0):
        return "log axes need positive values"
    return None


def axis_value(t, v0, v1, scale):
    if scale == "log":
        return 10 ** (np.log10(v0) + t * (np.log10(v1) - np.log10(v0)))
    return v0 + t * (v1 - v0)


def axis_fraction(v, v0, v1, scale):
    # Inverse of axis_value: real value -> position along the axis (0 to 1)
    if scale == "log":
        return (np.log10(v) - np.log10(v0)) / (np.log10(v1) - np.log10(v0))
    return (v - v0) / (v1 - v0)


def pixel_to_data(p, cal, x0, x1, y0, y1, x_scale, y_scale):
    # Express the clicked point in the (possibly rotated) axis directions
    O, X, Y = (np.array(c) for c in cal)
    u, v = X - O, Y - O
    a, b = np.linalg.solve(np.column_stack([u, v]), np.array(p) - O)
    return (axis_value(a, x0, x1, x_scale), axis_value(b, y0, y1, y_scale))


def data_to_pixel(xv, yv, cal, x0, x1, y0, y1, x_scale, y_scale):
    # Inverse of pixel_to_data: real values -> pixel position on the image
    O, X, Y = (np.array(c) for c in cal)
    a = axis_fraction(xv, x0, x1, x_scale)
    b = axis_fraction(yv, y0, y1, y_scale)
    p = O + a * (X - O) + b * (Y - O)
    return (float(p[0]), float(p[1]))


def apply_table_edits(key, ds_id, cal, x0, x1, y0, y1, x_scale, y_scale):
    """Runs when the table is edited: move, delete or add dots to match."""
    state = ss.get(key)
    if not state:
        return
    ds = next((d for d in ss.datasets if d["id"] == ds_id), None)
    if ds is None or len(cal) != 3:
        return
    pts = ds["points"]

    def ok(v, scale):
        return v is not None and np.isfinite(v) and (scale != "log" or v > 0)

    try:
        current = [pixel_to_data(p, cal, x0, x1, y0, y1, x_scale, y_scale) for p in pts]
        for idx, changes in state.get("edited_rows", {}).items():
            idx = int(idx)
            if idx >= len(pts):
                continue
            xv, yv = current[idx]
            xv = changes.get("x", xv)
            yv = changes.get("y", yv)
            if ok(xv, x_scale) and ok(yv, y_scale):
                pts[idx] = data_to_pixel(xv, yv, cal, x0, x1, y0, y1, x_scale, y_scale)
        for idx in sorted(state.get("deleted_rows", []), reverse=True):
            if 0 <= idx < len(pts):
                pts.pop(idx)
        for row in state.get("added_rows", []):
            xv, yv = row.get("x"), row.get("y")
            if ok(xv, x_scale) and ok(yv, y_scale):
                pts.append(data_to_pixel(xv, yv, cal, x0, x1, y0, y1, x_scale, y_scale))
    except (np.linalg.LinAlgError, ValueError, TypeError):
        pass  # ignore edits that cannot be converted


# ---------------- upload ----------------
uploaded = st.file_uploader(
    "Upload an image of a plot",
    type=["png", "jpg", "jpeg", "gif", "tif", "tiff"],
)
if uploaded is None:
    st.info("Upload an image of a graph to get started.")
    st.markdown(
        """
**How to use this digitizer**
1. Upload a plot image (PNG, JPG, GIF or TIFF, color or greyscale).
2. In the sidebar, choose linear or log for each axis and enter the real values of three reference points.
3. Click those three points on the image: the origin, a point on the x-axis, then a point on the y-axis.
4. Click the data points you want to extract. Use **Add dataset** for each extra line.
5. Use the **Zoom** slider above the image for more precise clicks.
6. Check the table next to the image. You can edit its values and the dots will move.
7. Click **Download CSV** when you are done.
"""
    )
    st.stop()

img = load_image(uploaded)
image_id = f"{uploaded.name}-{uploaded.size}"
if ss.get("image_id") != image_id:  # new image -> start fresh
    ss.image_id = image_id
    reset_all()
    reset_view()

# ---------------- sidebar ----------------
with st.sidebar:
    st.header("1. Axis labels")
    x_label = st.text_input("X axis label", value="x")
    y_label = st.text_input("Y axis label", value="y")

    st.header("2. Calibration")
    st.caption("Enter the real values of the 3 reference points you will click.")
    x_scale = st.selectbox("X axis scale", ["linear", "log"])
    y_scale = st.selectbox("Y axis scale", ["linear", "log"])
    st.subheader("Origin point")
    x0 = st.number_input("x value at origin point", value=0.0, format="%g")
    y0 = st.number_input("y value at origin point", value=0.0, format="%g")
    st.subheader("Point on the x-axis")
    x1 = st.number_input("x value at x-axis point", value=1.0, format="%g")
    st.subheader("Point on the y-axis")
    y1 = st.number_input("y value at y-axis point", value=1.0, format="%g")
    st.button("Redo calibration clicks", on_click=reset_calibration)

    st.header("3. Datasets")
    active = get_active()
    new_name = st.text_input("Name of selected dataset", value=active["name"], key=f"name_{active['id']}")
    active["name"] = new_name.strip() or active["name"]
    st.selectbox(
        "Selected dataset (new clicks go here)",
        [d["id"] for d in ss.datasets],
        key="active_id",
        format_func=lambda i: next(d["name"] for d in ss.datasets if d["id"] == i),
    )
    c1, c2 = st.columns(2)
    c1.button("Add dataset", on_click=add_dataset)
    c2.button("Delete dataset", on_click=delete_dataset)
    st.button("Undo last point", on_click=undo_point)
    st.button("Reset everything", on_click=reset_all)

# ---------------- main page ----------------
cal = ss.cal
active = get_active()

steps = [
    "Click the ORIGIN point (a spot where you know both x and y).",
    "Click a point on the X axis (a spot where you know x).",
    "Click a point on the Y axis (a spot where you know y).",
    f"Calibrated! Click data points for \"{active['name']}\".",
]
st.info(f"Step {min(len(cal) + 1, 4)}: {steps[len(cal)]}")
st.caption("Calibration markers: red = origin, blue = x-axis point, green = y-axis point.")

left, right = st.columns([3, 2])

with left:
    # --- zoom controls ---
    z1, z2, z3, z4 = st.columns([2, 2, 2, 1])
    zoom = z1.slider("Zoom", 1.0, 8.0, step=0.5, key="zoom")
    pan_x = z2.slider("View: left / right", 0, 100, key="pan_x", disabled=zoom == 1.0)
    pan_y = z3.slider("View: up / down", 0, 100, key="pan_y", disabled=zoom == 1.0)
    z4.button("Reset view", on_click=reset_view)

    # Which part of the original image is visible
    cw = max(1, int(img.width / zoom))
    ch = max(1, int(img.height / zoom))
    left_px = int((img.width - cw) * pan_x / 100)
    top_px = int((img.height - ch) * pan_y / 100)

    # Changing the view invalidates the previously reported click
    view_sig = (zoom, pan_x, pan_y)
    if ss.get("view_sig") != view_sig:
        ss.view_sig = view_sig
        ss.last_click = None

    # Draw markers on the full image, then crop to the visible part
    marked = img.copy()
    draw = ImageDraw.Draw(marked)
    r = max(3, round(img.width / 150 / zoom))  # markers keep the same size on screen
    for (px, py), color in zip(cal, ["red", "blue", "green"]):
        draw.ellipse([px - r, py - r, px + r, py + r], fill=color)
    for ds in ss.datasets:
        for px, py in ds["points"]:
            draw.ellipse([px - r, py - r, px + r, py + r], fill=color_of(ds))

    view = marked.crop((left_px, top_px, left_px + cw, top_px + ch))
    view = view.resize(
        (DISPLAY_WIDTH, max(1, round(DISPLAY_WIDTH * ch / cw))),
        Image.Resampling.LANCZOS,
    )
    click = streamlit_image_coordinates(
        view, width=DISPLAY_WIDTH, key=f"plot-{image_id}-{zoom}-{pan_x}-{pan_y}"
    )

# Handle a new click (ignore the same click being reported again)
if click is not None and click != ss.last_click:
    ss.last_click = click
    # Convert from the zoomed view back to the ORIGINAL image's pixels
    px = left_px + click["x"] * cw / click["width"]
    py = top_px + click["y"] * ch / click["height"]
    if len(cal) < 3:
        cal.append((px, py))
    else:
        active["points"].append((px, py))
    st.rerun()

# ---------------- results + CSV ----------------
with right:
    st.subheader("Datasets")
    for ds in ss.datasets:
        arrow = "▶ " if ds["id"] == ss.active_id else ""
        st.markdown(
            f'{arrow}<span style="color:{color_of(ds)}; font-size:1.3em">●</span> '
            f'**{ds["name"]}** ({len(ds["points"])} points)',
            unsafe_allow_html=True,
        )

    if len(cal) < 3:
        st.caption("Results will appear here once you have clicked the three calibration points.")
    else:
        err = check_axis(x0, x1, x_scale) or check_axis(y0, y1, y_scale)
        if err:
            st.error(f"Calibration problem: {err}.")
        else:
            try:
                data = {
                    ds["id"]: [pixel_to_data(p, cal, x0, x1, y0, y1, x_scale, y_scale) for p in ds["points"]]
                    for ds in ss.datasets
                }
            except np.linalg.LinAlgError:
                st.error("The three calibration points line up in a straight line. Redo the calibration clicks.")
                data = None

            if data is not None:
                st.subheader(f"Points: {active['name']}")
                st.caption("Edit a value and the dot moves. Select a row and press Delete to remove a point.")

                # The editor gets a new key whenever the points or calibration change,
                # so it always starts from the current data.
                sig = (
                    tuple(active["points"]), tuple(cal), x0, x1, y0, y1,
                    x_scale, y_scale, active["id"],
                )
                editor_key = f"editor-{hash(sig)}"
                table = pd.DataFrame(data[active["id"]], columns=["x", "y"], dtype=float)
                st.data_editor(
                    table,
                    key=editor_key,
                    num_rows="dynamic",
                    hide_index=True,
                    column_config={
                        "x": st.column_config.NumberColumn(x_label),
                        "y": st.column_config.NumberColumn(y_label),
                    },
                    on_change=apply_table_edits,
                    args=(editor_key, active["id"], list(cal), x0, x1, y0, y1, x_scale, y_scale),
                )

                # CSV: row 1 = dataset names, row 2 = axis labels, then x/y values
                buf = io.StringIO()
                writer = csv.writer(buf)
                writer.writerow([cell for ds in ss.datasets for cell in (ds["name"], "")])
                writer.writerow([cell for _ in ss.datasets for cell in (x_label, y_label)])
                n_rows = max(len(v) for v in data.values())
                for i in range(n_rows):
                    row = []
                    for ds in ss.datasets:
                        pts = data[ds["id"]]
                        row += [f"{pts[i][0]:.6g}", f"{pts[i][1]:.6g}"] if i < len(pts) else ["", ""]
                    writer.writerow(row)

                st.download_button(
                    "Download CSV",
                    data=buf.getvalue(),
                    file_name="digitized_data.csv",
                    mime="text/csv",
                )
                