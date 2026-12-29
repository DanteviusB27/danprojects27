"""Deep purple to black background used behind each PDF page."""
import numpy as np
from PIL import Image


def gradient_background(width=1920, height=1080, top=(60, 0, 80)):
    grad_array = np.zeros((height, width, 3), dtype=np.uint8)
    for y in range(height):
        t = y / height
        grad_array[y, :] = [int(c * (1 - t)) for c in top]
    return Image.fromarray(grad_array, "RGB")


if __name__ == "__main__":
    gradient_background().save("gradient.png")
