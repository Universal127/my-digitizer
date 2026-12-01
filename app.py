import streamlit as st
from PIL import Image
from streamlit_image_coordinates import streamlit_image_coordinates

st.set_page_config(page_title="Plot Digitizer", layout="wide")
st.title("Plot Digitizer")

uploaded = st.file_uploader(
    "Upload an image of a plot",
    type=["png", "jpg", "jpeg", "gif", "tif", "tiff"],
)

if uploaded is not None:
    img = Image.open(uploaded).convert("RGB")

    st.write("Click anywhere on the image.")
    click = streamlit_image_coordinates(img, width=900, key="plot")

    if click is not None:
        # Convert from the displayed size back to the original image's pixels
        px = click["x"] * img.width / click["width"]
        py = click["y"] * img.height / click["height"]
        st.write(f"Last click: pixel ({px:.0f}, {py:.0f})")
else:
    st.info("Upload an image of a graph to get started.")