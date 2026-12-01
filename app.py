import numpy as np
import pandas as pd
import streamlit as st
from PIL import Image, ImageDraw
from streamlit_image_coordinates import streamlit_image_coordinates

st.set_page_config(page_title="Plot Digitizer", layout="wide")
st.title("Plot Digitizer")

DISPLAY_WIDTH = 900

st.session_state.setdefault("cal", [])          # 3 calibration clicks (pixels)
st.session_state.setdefault("points", [])       # data clicks (pixels)
st.session_state.setdefault("last_click", None)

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


# ---------------- sidebar ----------------
with st.sidebar:
    st.header("Axis calibration")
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
    c1, c2 = st.columns(2)
    if c1.button("Undo last click"):
        if st.session_state.points:
            st.session_state.points.pop()
        elif st.session_state.cal:
            st.session_state.cal.pop()
    if c2.button("Reset all"):
        st.session_state.cal = []
        st.session_state.points = []
# ---------------- main page ----------------
uploaded = st.file_uploader(
    "Upload an image of a plot",
    type=["png", "jpg", "jpeg", "gif", "tif", "tiff"],
)

if uploaded is None:
    st.info("Upload an image of a graph to get started.")
    st.stop()

img = Image.open(uploaded).convert("RGB")
image_id = f"{uploaded.name}-{uploaded.size}"
# New image uploaded -> start fresh
if st.session_state.get("image_id") != image_id:
    st.session_state.image_id = image_id
    st.session_state.cal = []
    st.session_state.points = []
    st.session_state.last_click = None

cal = st.session_state.cal
points = st.session_state.points
steps = [
    "Click the ORIGIN point (a spot where you know both x and y).",
    "Click a point on the X axis (a spot where you know x).",
    "Click a point on the Y axis (a spot where you know y).",
    "Calibrated! Click on the data points you want to digitize.",
]
st.info(f"Step {min(len(cal) + 1, 4)}: {steps[len(cal)]}")
st.caption("Markers: red = origin, blue = x-axis point, green = y-axis point, orange = data points.")
# Draw markers on a copy of the image
marked = img.copy()
draw = ImageDraw.Draw(marked)
r = max(4, img.width // 150)
for (px, py), color in zip(cal, ["red", "blue", "green"]):
    draw.ellipse([px - r, py - r, px + r, py + r], fill=color)
for px, py in points:
    draw.ellipse([px - r, py - r, px + r, py + r], fill="orange")
click = streamlit_image_coordinates(marked, width=DISPLAY_WIDTH, key=f"plot-{image_id}")

# Handle a new click (ignore the same click being reported again)
if click is not None and click != st.session_state.last_click:
    st.session_state.last_click = click
    px = click["x"] * img.width / click["width"]
    py = click["y"] * img.height / click["height"]
    if len(cal) < 3:
        cal.append((px, py))
    else:
        points.append((px, py))
    st.rerun()
# Show digitized values
if len(cal) == 3:
    err = check_axis(x0, x1, x_scale) or check_axis(y0, y1, y_scale)
    if err:
        st.error(f"Calibration problem: {err}.")
    else:
        try:
            rows = [pixel_to_data(p, cal, x0, x1, y0, y1, x_scale, y_scale) for p in points]
            st.subheader("Digitized points")
            st.dataframe(pd.DataFrame(rows, columns=["x", "y"]), use_container_width=True)
        except np.linalg.LinAlgError:
            st.error("The three calibration points line up in a straight line. Reset and click them again.")
            
