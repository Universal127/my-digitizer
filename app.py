import csv
import io

import numpy as np
import pandas as pd
import streamlit as st
from PIL import Image, ImageDraw
from streamlit_image_coordinates import streamlit_image_coordinates

st.set_page_config(page_title="Plot Digitizer", layout="wide")
st.title("Plot Digitizer")

DISPLAY_WIDTH = 760
COLORS = ["#e67e22", "#9b59b6", "#16a085", "#f1c40f", "#e84393", "#2c3e50"]
ss = st.session_state


# ---------------- state ----------------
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


def pixel_to_data(p, cal, x0, x1, y0, y1, x_scale, y_scale):
    # Express the clicked point in the (possibly rotated) axis directions
    O, X, Y = (np.array(c) for c in cal)
    u, v = X - O, Y - O
    a, b = np.linalg.solve(np.column_stack([u, v]), np.array(p) - O)
    return (axis_value(a, x0, x1, x_scale), axis_value(b, y0, y1, y_scale))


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
5. Check the table next to the image, then click **Download CSV**.
"""
    )
    st.stop()

img = load_image(uploaded)
image_id = f"{uploaded.name}-{uploaded.size}"
if ss.get("image_id") != image_id:  # new image -> start fresh
    ss.image_id = image_id
    reset_all()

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

# Draw markers on a copy of the image
marked = img.copy()
draw = ImageDraw.Draw(marked)
r = max(4, img.width // 150)
for (px, py), color in zip(cal, ["red", "blue", "green"]):
    draw.ellipse([px - r, py - r, px + r, py + r], fill=color)
for ds in ss.datasets:
    for px, py in ds["points"]:
        draw.ellipse([px - r, py - r, px + r, py + r], fill=color_of(ds))

left, right = st.columns([3, 2])

with left:
    click = streamlit_image_coordinates(marked, width=DISPLAY_WIDTH, key=f"plot-{image_id}")

# Handle a new click (ignore the same click being reported again)
if click is not None and click != ss.last_click:
    ss.last_click = click
    px = click["x"] * img.width / click["width"]
    py = click["y"] * img.height / click["height"]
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
                st.dataframe(pd.DataFrame(data[active["id"]], columns=[x_label, y_label]))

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